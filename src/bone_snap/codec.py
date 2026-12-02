"""Spec-strict binary glTF 2.0 (.glb) parser, accessor decoder, and lossless packer."""

from __future__ import annotations

import base64
import copy
import json
import struct
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .errors import GLBFormatError

GLB_MAGIC = 0x46546C67
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

CT_BYTE = 5120
CT_UNSIGNED_BYTE = 5121
CT_SHORT = 5122
CT_UNSIGNED_SHORT = 5123
CT_UNSIGNED_INT = 5125
CT_FLOAT = 5126

_COMPONENT_DTYPES: dict[int, np.dtype[Any]] = {
    CT_BYTE: np.dtype("<i1"),
    CT_UNSIGNED_BYTE: np.dtype("<u1"),
    CT_SHORT: np.dtype("<i2"),
    CT_UNSIGNED_SHORT: np.dtype("<u2"),
    CT_UNSIGNED_INT: np.dtype("<u4"),
    CT_FLOAT: np.dtype("<f4"),
}

_TYPE_COUNTS: dict[str, int] = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}

_MATRIX_DIMS: dict[str, int] = {
    "MAT2": 2,
    "MAT3": 3,
    "MAT4": 4,
}


@dataclass
class GLBDocument:
    """In-memory representation of a parsed binary glTF 2.0 (.glb) container."""

    json_doc: dict[str, Any]
    bin_data: bytearray
    extra_buffers: dict[int, bytes] = field(default_factory=dict)
    diagnostics: list[str] = field(default_factory=list)

    def clone(self) -> GLBDocument:
        """Create an independent deep copy suitable for non-destructive export."""
        return GLBDocument(
            json_doc=copy.deepcopy(self.json_doc),
            bin_data=bytearray(self.bin_data),
            extra_buffers=dict(self.extra_buffers),
            diagnostics=list(self.diagnostics),
        )

    def get_buffer_bytes(self, buffer_index: int) -> bytes | bytearray:
        """Return backing byte store for the given glTF buffer index."""
        if buffer_index in self.extra_buffers:
            return self.extra_buffers[buffer_index]
        if buffer_index == 0:
            return self.bin_data
        raise GLBFormatError(f"Missing binary buffer index {buffer_index} in .glb container.")


def _decode_data_uri(uri: str) -> bytes:
    if not uri.startswith("data:"):
        raise GLBFormatError(
            f"External buffer URI {uri!r} is not supported; input must be a self-contained .glb."
        )
    header, sep, payload = uri.partition(",")
    if not sep or ";base64" not in header.lower():
        raise GLBFormatError(f"Unsupported non-base64 data URI in buffer: {header!r}")
    try:
        return base64.b64decode(payload, validate=True)
    except Exception as exc:
        raise GLBFormatError(f"Invalid base64 data URI buffer: {exc}") from exc


def parse_glb(raw: bytes) -> GLBDocument:
    """Parse and validate a binary glTF 2.0 (.glb) payload."""
    if len(raw) < 20:
        raise GLBFormatError(f"File too small ({len(raw)} bytes) to be a valid .glb.")

    magic, version, total_length = struct.unpack_from("<III", raw, 0)
    if magic != GLB_MAGIC:
        raise GLBFormatError(f"Invalid GLB magic {hex(magic)} (expected {hex(GLB_MAGIC)}).")
    if version != GLB_VERSION:
        raise GLBFormatError(f"Unsupported glTF version {version} (only version 2 is supported).")
    if total_length > len(raw):
        raise GLBFormatError(
            f"Truncated .glb file: header claims {total_length} bytes, got {len(raw)}."
        )

    diagnostics: list[str] = []
    if total_length < len(raw):
        diagnostics.append(
            f"Ignored {len(raw) - total_length} trailing byte(s) beyond GLB header length."
        )

    json_len, json_type = struct.unpack_from("<II", raw, 12)
    if json_type != CHUNK_JSON:
        raise GLBFormatError(f"First GLB chunk must be JSON ({hex(CHUNK_JSON)}), got {hex(json_type)}.")
    if 20 + json_len > total_length:
        raise GLBFormatError("JSON chunk extends beyond declared GLB total length.")

    json_slice = raw[20 : 20 + json_len]
    try:
        json_doc = json.loads(json_slice.decode("utf-8").rstrip(" \x00"))
    except Exception as exc:
        raise GLBFormatError(f"Malformed GLB JSON chunk: {exc}") from exc
    if not isinstance(json_doc, dict):
        raise GLBFormatError("GLB JSON root must be an object.")

    asset_version = str(json_doc.get("asset", {}).get("version", ""))
    if not asset_version.startswith("2."):
        raise GLBFormatError(f"Unsupported glTF asset version {asset_version!r}; expected '2.x'.")

    bin_data = bytearray()
    cursor = 20 + json_len
    found_bin = False
    while cursor < total_length:
        if cursor + 8 > total_length:
            raise GLBFormatError("Truncated GLB chunk header.")
        chunk_len, chunk_type = struct.unpack_from("<II", raw, cursor)
        chunk_start = cursor + 8
        chunk_end = chunk_start + chunk_len
        if chunk_end > total_length:
            raise GLBFormatError("GLB chunk extends beyond total file length.")
        if chunk_type == CHUNK_BIN and not found_bin:
            bin_data = bytearray(raw[chunk_start:chunk_end])
            found_bin = True
        cursor = chunk_end

    extra_buffers: dict[int, bytes] = {}
    for idx, buf in enumerate(json_doc.get("buffers", [])):
        uri = buf.get("uri")
        if uri is not None:
            extra_buffers[idx] = _decode_data_uri(uri)
        elif idx != 0:
            raise GLBFormatError(f"Buffer {idx} has no uri and is not chunk 1 BIN.")

    return GLBDocument(
        json_doc=json_doc,
        bin_data=bin_data,
        extra_buffers=extra_buffers,
        diagnostics=diagnostics,
    )


def _dequantize_if_normalized(arr: np.ndarray, component_type: int, normalized: bool) -> np.ndarray:
    if not normalized:
        return arr.astype(np.float64, copy=False) if component_type == CT_FLOAT else arr
    if component_type == CT_UNSIGNED_BYTE:
        return arr.astype(np.float64) / 255.0
    if component_type == CT_BYTE:
        return np.maximum(arr.astype(np.float64) / 127.0, -1.0)
    if component_type == CT_UNSIGNED_SHORT:
        return arr.astype(np.float64) / 65535.0
    if component_type == CT_SHORT:
        return np.maximum(arr.astype(np.float64) / 32767.0, -1.0)
    raise GLBFormatError(f"Normalized attribute invalid for componentType {component_type}.")


def _read_strided_elements(
    doc: GLBDocument,
    *,
    buffer_view_idx: int,
    extra_byte_offset: int,
    count: int,
    component_type: int,
    num_components: int,
    allow_byte_stride: bool = True,
) -> np.ndarray:
    buffer_views = doc.json_doc.get("bufferViews", [])
    if not (0 <= buffer_view_idx < len(buffer_views)):
        raise GLBFormatError(f"Invalid bufferView index {buffer_view_idx}.")
    bv = buffer_views[buffer_view_idx]

    if component_type not in _COMPONENT_DTYPES:
        raise GLBFormatError(f"Unsupported accessor componentType {component_type}.")
    dtype = _COMPONENT_DTYPES[component_type]
    elem_bytes = dtype.itemsize * num_components
    bv_offset = int(bv.get("byteOffset", 0))
    bv_len = int(bv["byteLength"])
    start = bv_offset + extra_byte_offset
    raw_buf = doc.get_buffer_bytes(int(bv.get("buffer", 0)))

    if count == 0:
        return np.empty((0, num_components), dtype=dtype)

    byte_stride = bv.get("byteStride") if allow_byte_stride else None
    if byte_stride is None or int(byte_stride) == elem_bytes:
        needed = start + count * elem_bytes
        if start < 0 or needed > bv_offset + bv_len or needed > len(raw_buf):
            raise GLBFormatError(
                f"Accessor slice [{start}:{needed}] out of bounds for bufferView {buffer_view_idx}."
            )
        flat = np.frombuffer(raw_buf, dtype=dtype, count=count * num_components, offset=start)
        return flat.reshape(count, num_components).copy()

    stride = int(byte_stride)
    if stride < elem_bytes:
        raise GLBFormatError(f"bufferView {buffer_view_idx} byteStride {stride} < element size {elem_bytes}.")
    needed = start + (count - 1) * stride + elem_bytes
    if start < 0 or needed > bv_offset + bv_len or needed > len(raw_buf):
        raise GLBFormatError(
            f"Strided accessor slice [{start}:{needed}] out of bounds for bufferView {buffer_view_idx}."
        )
    # Pad tail up to full count * stride so view reshaping is safe and vectorized
    slice_bytes = bytes(raw_buf[start:needed])
    pad_tail = count * stride - len(slice_bytes)
    if pad_tail > 0:
        slice_bytes += b"\x00" * pad_tail
    packed_rows = np.frombuffer(slice_bytes, dtype=np.uint8).reshape(count, stride)[:, :elem_bytes]
    return np.ascontiguousarray(packed_rows).view(dtype).reshape(count, num_components).copy()


def decode_accessor(doc: GLBDocument, accessor_index: int, *, as_float: bool = False) -> np.ndarray:
    """Decode a glTF accessor into a dense NumPy array.

    Handles ``bufferView.byteOffset``, ``accessor.byteOffset``, ``byteStride``,
    ``normalized`` integers, column-major ``MATn`` transposition, and ``sparse``
    accessor overrides. ``SCALAR`` returns shape ``(N,)``; ``VECn`` returns
    ``(N, n)``; ``MATn`` returns row-major ``(N, d, d)`` acting on column vectors.
    """
    accessors = doc.json_doc.get("accessors", [])
    if not (0 <= accessor_index < len(accessors)):
        raise GLBFormatError(f"Invalid accessor index {accessor_index}.")
    acc = accessors[accessor_index]

    acc_type = acc["type"]
    if acc_type not in _TYPE_COUNTS:
        raise GLBFormatError(f"Unsupported accessor type {acc_type!r}.")
    num_comp = _TYPE_COUNTS[acc_type]
    comp_type = int(acc["componentType"])
    count = int(acc["count"])
    normalized = bool(acc.get("normalized", False))

    if "bufferView" in acc:
        base = _read_strided_elements(
            doc,
            buffer_view_idx=int(acc["bufferView"]),
            extra_byte_offset=int(acc.get("byteOffset", 0)),
            count=count,
            component_type=comp_type,
            num_components=num_comp,
        )
    else:
        if comp_type not in _COMPONENT_DTYPES:
            raise GLBFormatError(f"Unsupported accessor componentType {comp_type}.")
        base = np.zeros((count, num_comp), dtype=_COMPONENT_DTYPES[comp_type])

    if "sparse" in acc:
        sparse = acc["sparse"]
        sp_count = int(sparse["count"])
        sp_idx_info = sparse["indices"]
        sp_val_info = sparse["values"]
        sp_indices = _read_strided_elements(
            doc,
            buffer_view_idx=int(sp_idx_info["bufferView"]),
            extra_byte_offset=int(sp_idx_info.get("byteOffset", 0)),
            count=sp_count,
            component_type=int(sp_idx_info["componentType"]),
            num_components=1,
            allow_byte_stride=False,
        ).reshape(-1)
        if np.any(sp_indices < 0) or np.any(sp_indices >= count):
            raise GLBFormatError("Sparse accessor index out of range.")
        sp_values = _read_strided_elements(
            doc,
            buffer_view_idx=int(sp_val_info["bufferView"]),
            extra_byte_offset=int(sp_val_info.get("byteOffset", 0)),
            count=sp_count,
            component_type=comp_type,
            num_components=num_comp,
            allow_byte_stride=False,
        )
        base[sp_indices] = sp_values

    arr = _dequantize_if_normalized(base, comp_type, normalized)
    if as_float and arr.dtype != np.float64:
        arr = arr.astype(np.float64)

    if acc_type == "SCALAR":
        return arr.reshape(count)
    if acc_type in _MATRIX_DIMS:
        dim = _MATRIX_DIMS[acc_type]
        return arr.reshape(count, dim, dim).transpose(0, 2, 1).copy()
    return arr


def append_buffer_accessor(
    doc: GLBDocument,
    array: np.ndarray,
    *,
    accessor_type: str,
    component_type: int = CT_FLOAT,
    include_minmax: bool = False,
) -> int:
    """Append a dense array onto chunk 1 BIN without disturbing existing offsets."""
    buffers = doc.json_doc.setdefault("buffers", [])
    if buffers and "uri" in buffers[0] and 0 in doc.extra_buffers and len(doc.bin_data) == 0:
        doc.bin_data.extend(doc.extra_buffers.pop(0))
        buffers[0].pop("uri", None)

    dtype = _COMPONENT_DTYPES[component_type]
    arr = np.ascontiguousarray(array, dtype=dtype)

    rem = len(doc.bin_data) % 4
    if rem:
        doc.bin_data.extend(b"\x00" * (4 - rem))

    byte_offset = len(doc.bin_data)
    raw = arr.tobytes()
    doc.bin_data.extend(raw)

    buffer_views = doc.json_doc.setdefault("bufferViews", [])
    bv_idx = len(buffer_views)
    buffer_views.append(
        {
            "buffer": 0,
            "byteOffset": byte_offset,
            "byteLength": len(raw),
        }
    )

    accessors = doc.json_doc.setdefault("accessors", [])
    acc_idx = len(accessors)
    acc: dict[str, Any] = {
        "bufferView": bv_idx,
        "componentType": component_type,
        "count": int(arr.shape[0]),
        "type": accessor_type,
    }
    if include_minmax and arr.shape[0] > 0:
        acc["min"] = [float(v) for v in np.atleast_1d(arr.min(axis=0))]
        acc["max"] = [float(v) for v in np.atleast_1d(arr.max(axis=0))]
    accessors.append(acc)
    return acc_idx


def pack_glb(doc: GLBDocument) -> bytes:
    """Serialize a GLBDocument into a 4-byte-aligned binary glTF 2.0 (.glb)."""
    json_copy = copy.deepcopy(doc.json_doc)
    rem_bin = len(doc.bin_data) % 4
    bin_bytes = bytes(doc.bin_data) + (b"\x00" * ((4 - rem_bin) % 4))

    buffers = json_copy.setdefault("buffers", [])
    if len(bin_bytes) > 0:
        if not buffers:
            buffers.append({"byteLength": len(doc.bin_data)})
        elif "uri" not in buffers[0]:
            buffers[0]["byteLength"] = len(doc.bin_data)

    json_raw = json.dumps(json_copy, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_pad = (4 - (len(json_raw) % 4)) % 4
    json_chunk = json_raw + (b" " * json_pad)

    total_len = 12 + 8 + len(json_chunk) + (8 + len(bin_bytes) if len(bin_bytes) > 0 else 0)
    parts = [
        struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_len),
        struct.pack("<II", len(json_chunk), CHUNK_JSON),
        json_chunk,
    ]
    if len(bin_bytes) > 0:
        parts.append(struct.pack("<II", len(bin_bytes), CHUNK_BIN))
        parts.append(bin_bytes)
    return b"".join(parts)
