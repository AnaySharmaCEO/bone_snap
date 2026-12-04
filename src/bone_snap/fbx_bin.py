"""Cleanroom MIT binary & ASCII Autodesk FBX container parser and Binary 7400 writer."""

from __future__ import annotations

import re
import struct
import zlib
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .errors import FBXFormatError

FBX_MAGIC_PREFIX = b"Kaydara FBX Binary  \x00"
FBX_HEADER = b"Kaydara FBX Binary  \x00\x1a\x00"
FBX_KTIME_PER_SEC = 46186158000.0

_FOOT_UNKNOWN = bytes.fromhex("fabcab09d0c8d466b176fb831cf7267e")
_FOOT_MAGIC = bytes.fromhex("f85a8c6adef5d97eece90ce3758f290b")

_ARRAY_DTYPES: dict[str, tuple[np.dtype[Any], int]] = {
    "f": (np.dtype("<f4"), 4),
    "d": (np.dtype("<f8"), 8),
    "l": (np.dtype("<i8"), 8),
    "i": (np.dtype("<i4"), 4),
    "b": (np.dtype("u1"), 1),
    "c": (np.dtype("u1"), 1),
}


@dataclass
class FBXNode:
    """Hierarchical node in an FBX AST (shared by Binary and ASCII parsers & Binary writer)."""

    name: str
    props: list[tuple[str, Any]] = field(default_factory=list)
    children: list[FBXNode] = field(default_factory=list)
    has_block: bool | None = None

    def child(self, name: str) -> FBXNode | None:
        for ch in self.children:
            if ch.name == name:
                return ch
        return None

    def children_named(self, name: str) -> list[FBXNode]:
        return [ch for ch in self.children if ch.name == name]

    def prop_val(self, idx: int, default: Any = None) -> Any:
        if 0 <= idx < len(self.props):
            return self.props[idx][1]
        return default

    def array_prop(self, idx: int = 0) -> np.ndarray:
        val = self.prop_val(idx)
        if val is None:
            return np.empty(0, dtype=np.float64)
        return np.asarray(val)

    def get_properties70(self) -> dict[str, tuple[str, str, str, list[Any]]]:
        """Parse Properties70 child ``P`` entries into {prop_name: (t1, t2, flags, values)}."""
        p70 = self.child("Properties70")
        if p70 is None:
            return {}
        out: dict[str, tuple[str, str, str, list[Any]]] = {}
        for ch in p70.children:
            if ch.name != "P" or len(ch.props) < 4:
                continue
            pname = str(ch.props[0][1])
            t1 = str(ch.props[1][1])
            t2 = str(ch.props[2][1])
            flags = str(ch.props[3][1])
            vals = [p[1] for p in ch.props[4:]]
            out[pname] = (t1, t2, flags, vals)
        return out

    def set_property70(
        self,
        prop_name: str,
        ptype1: str,
        ptype2: str,
        flags: str,
        typed_vals: list[tuple[str, Any]],
    ) -> None:
        """Create or update a Properties70 ``P`` child entry cleanly."""
        p70 = self.child("Properties70")
        if p70 is None:
            p70 = FBXNode("Properties70", has_block=True)
            self.children.append(p70)
        new_props: list[tuple[str, Any]] = [
            ("S", prop_name),
            ("S", ptype1),
            ("S", ptype2),
            ("S", flags),
            *typed_vals,
        ]
        for ch in p70.children:
            if ch.name == "P" and ch.props and str(ch.props[0][1]) == prop_name:
                ch.props = new_props
                return
        p70.children.append(FBXNode("P", props=new_props, has_block=False))


def fbx_name_split(raw_name: str) -> tuple[str, str]:
    """Split FBX packed name ``Display\\x00\\x01Class`` (or ``Class::Display``) into (short, cls)."""
    if "\x00\x01" in raw_name:
        short, _, cls_name = raw_name.partition("\x00\x01")
        return short, cls_name
    if "::" in raw_name:
        cls_name, _, short = raw_name.partition("::")
        return short, cls_name
    return raw_name, ""


def fbx_pack_name(short_name: str, class_name: str) -> str:
    """Pack display name and FBX class into standard Binary FBX ``short\\x00\\x01class`` form."""
    if not class_name:
        return short_name
    return f"{short_name}\x00\x01{class_name}"


def is_fbx_bytes(raw: bytes) -> bool:
    """Return True if raw payload starts with FBX binary header or ASCII FBX markers."""
    if raw[:21] == FBX_MAGIC_PREFIX:
        return True
    head = raw[:4096].lstrip()
    if head.startswith(b"; FBX") or (b"FBXHeaderExtension:" in head and b"FBXVersion:" in raw[:16384]):
        return True
    return False


def detect_fbx_encoding(raw: bytes) -> str:
    """Return 'binary' or 'ascii' or raise FBXFormatError."""
    if raw[:21] == FBX_MAGIC_PREFIX:
        return "binary"
    head = raw[:16384]
    if b"FBXHeaderExtension:" in head or (b"Objects:" in head and b"Connections:" in head):
        return "ascii"
    raise FBXFormatError("Unrecognized .fbx file header (expected Kaydara binary or ASCII FBX).")


def _read_binary_prop(raw: bytes, pos: int) -> tuple[tuple[str, Any], int]:
    if pos >= len(raw):
        raise FBXFormatError("Unexpected EOF reading FBX property header.")
    tc = chr(raw[pos])
    pos += 1

    if tc == "Y":
        val = struct.unpack_from("<h", raw, pos)[0]
        return (tc, int(val)), pos + 2
    if tc == "C":
        val = raw[pos] != 0
        return (tc, bool(val)), pos + 1
    if tc == "I":
        val = struct.unpack_from("<i", raw, pos)[0]
        return (tc, int(val)), pos + 4
    if tc == "F":
        val = struct.unpack_from("<f", raw, pos)[0]
        return (tc, float(val)), pos + 4
    if tc == "D":
        val = struct.unpack_from("<d", raw, pos)[0]
        return (tc, float(val)), pos + 8
    if tc == "L":
        val = struct.unpack_from("<q", raw, pos)[0]
        return (tc, int(val)), pos + 8
    if tc == "S":
        slen = struct.unpack_from("<I", raw, pos)[0]
        pos += 4
        if pos + slen > len(raw):
            raise FBXFormatError("FBX string property exceeds file length.")
        sval = raw[pos : pos + slen].decode("utf-8", errors="replace")
        return (tc, sval), pos + slen
    if tc == "R":
        blen = struct.unpack_from("<I", raw, pos)[0]
        pos += 4
        if pos + blen > len(raw):
            raise FBXFormatError("FBX binary blob property exceeds file length.")
        return (tc, raw[pos : pos + blen]), pos + blen
    if tc in _ARRAY_DTYPES:
        arr_len, encoding, comp_len = struct.unpack_from("<III", raw, pos)
        pos += 12
        if pos + comp_len > len(raw):
            raise FBXFormatError(f"FBX array '{tc}' payload exceeds file length.")
        blob = raw[pos : pos + comp_len]
        pos += comp_len
        if encoding == 1:
            try:
                blob = zlib.decompress(blob)
            except zlib.error as exc:
                raise FBXFormatError(f"Corrupted zlib stream in FBX array '{tc}': {exc}") from exc
        elif encoding != 0:
            raise FBXFormatError(f"Unsupported FBX array compression encoding {encoding}.")

        dtype, item_sz = _ARRAY_DTYPES[tc]
        needed = arr_len * item_sz
        if len(blob) < needed:
            raise FBXFormatError(
                f"FBX array '{tc}' truncated: expected {needed} bytes, got {len(blob)}."
            )
        arr = np.frombuffer(blob, dtype=dtype, count=arr_len).copy()
        if tc in ("b", "c"):
            arr = arr != 0
        return (tc, arr), pos

    raise FBXFormatError(f"Unsupported FBX binary property type {tc!r} at offset {pos - 1}.")


def _parse_binary_fbx(raw: bytes) -> tuple[int, list[FBXNode]]:
    if len(raw) < 27 or raw[:21] != FBX_MAGIC_PREFIX:
        raise FBXFormatError("Invalid binary FBX magic header.")
    version = struct.unpack_from("<I", raw, 23)[0]
    if version < 7000 or version > 9999:
        raise FBXFormatError(
            f"Unsupported binary FBX version {version} (expected 7000..7700). "
            "Please re-export as FBX 2014+ binary or .glb."
        )

    is_64 = version >= 7500
    hdr_struct = struct.Struct("<QQQ" if is_64 else "<III")
    sentinel_len = 25 if is_64 else 13
    raw_len = len(raw)

    def read_node(pos: int) -> tuple[FBXNode | None, int]:
        if pos + hdr_struct.size + 1 > raw_len:
            raise FBXFormatError(f"Truncated FBX node header at offset {pos}.")
        end_offset, num_props, prop_list_len = hdr_struct.unpack_from(raw, pos)
        name_len = raw[pos + hdr_struct.size]
        cur = pos + hdr_struct.size + 1

        if end_offset == 0 and num_props == 0 and prop_list_len == 0 and name_len == 0:
            return None, pos + sentinel_len

        if cur + name_len > raw_len or end_offset > raw_len:
            raise FBXFormatError(f"FBX node '{pos}' extends past EOF ({end_offset} > {raw_len}).")

        name = raw[cur : cur + name_len].decode("utf-8", errors="replace")
        cur += name_len
        prop_end = cur + prop_list_len
        if prop_end > end_offset:
            raise FBXFormatError(f"FBX node {name!r} properties overflow node bounds.")

        props: list[tuple[str, Any]] = []
        for _ in range(num_props):
            p, cur = _read_binary_prop(raw, cur)
            props.append(p)
        if cur != prop_end:
            cur = prop_end

        children: list[FBXNode] = []
        has_block = False
        if cur < end_offset:
            has_block = True
            while cur < end_offset:
                child_node, cur = read_node(cur)
                if child_node is None:
                    break
                children.append(child_node)
            if cur != end_offset:
                cur = end_offset

        return FBXNode(name=name, props=props, children=children, has_block=has_block), end_offset

    roots: list[FBXNode] = []
    pos = 27
    while pos + sentinel_len <= raw_len:
        node, pos = read_node(pos)
        if node is None:
            break
        roots.append(node)
    if not roots:
        raise FBXFormatError("Binary FBX contains no root records or is truncated.")
    return int(version), roots


# ---- Cleanroom ASCII FBX Tokenizer & Parser ----

_ASCII_TOKEN_RE = re.compile(
    r"""
      (?P<WS>\s+)
    | (?P<COMMENT>;[^\r\n]*)
    | (?P<STR>"(?:[^"\\]|\\.)*")
    | (?P<LBRACE>\{)
    | (?P<RBRACE>\})
    | (?P<COLON>:)
    | (?P<COMMA>,)
    | (?P<STAR>\*\d+)
    | (?P<NUM>[+-]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][+-]?\d+)?)
    | (?P<IDENT>[A-Za-z_.$][A-Za-z0-9_.$-]*)
    """,
    re.VERBOSE,
)


def _tokenize_ascii_fbx(text: str) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = _ASCII_TOKEN_RE.match(text, pos)
        if m is None:
            raise FBXFormatError(f"Unexpected character {text[pos]!r} in ASCII FBX at pos {pos}.")
        pos = m.end()
        kind = m.lastgroup or ""
        if kind in ("WS", "COMMENT"):
            continue
        tokens.append((kind, m.group(kind)))
    return tokens


def _ascii_num_to_prop(raw_val: str) -> tuple[str, Any]:
    if any(ch in raw_val for ch in (".", "e", "E")):
        return ("D", float(raw_val))
    iv = int(raw_val)
    if -(2**31) <= iv < 2**31:
        return ("I", iv)
    return ("L", iv)


def _parse_ascii_fbx(raw: bytes) -> tuple[int, list[FBXNode]]:
    text = raw.decode("utf-8", errors="replace")
    tokens = _tokenize_ascii_fbx(text)
    n = len(tokens)
    idx = 0

    def parse_block() -> list[FBXNode]:
        nonlocal idx
        nodes: list[FBXNode] = []
        while idx < n:
            kind, val = tokens[idx]
            if kind == "RBRACE":
                idx += 1
                break
            if kind not in ("IDENT", "STR"):
                raise FBXFormatError(f"Unexpected ASCII FBX token {val!r} ({kind}) expecting node name.")
            name = val[1:-1] if kind == "STR" else val
            idx += 1
            if idx >= n or tokens[idx][0] != "COLON":
                raise FBXFormatError(f"Expected ':' after ASCII FBX node {name!r}.")
            idx += 1

            props: list[tuple[str, Any]] = []
            children: list[FBXNode] = []
            has_block = False

            # Handle ASCII array literal: NodeName: *N { a: v0, v1, ... }
            if idx < n and tokens[idx][0] == "STAR":
                idx += 1  # consume *N
                if idx >= n or tokens[idx][0] != "LBRACE":
                    raise FBXFormatError(f"Expected '{{' after ASCII array marker on {name!r}.")
                idx += 1
                if idx + 1 < n and tokens[idx][0] == "IDENT" and tokens[idx + 1][0] == "COLON":
                    idx += 2  # skip 'a:'
                raw_nums: list[str] = []
                while idx < n and tokens[idx][0] != "RBRACE":
                    tk, tv = tokens[idx]
                    idx += 1
                    if tk == "COMMA":
                        continue
                    if tk == "NUM":
                        raw_nums.append(tv)
                if idx < n and tokens[idx][0] == "RBRACE":
                    idx += 1
                has_block = True
                if raw_nums:
                    is_float = any(("." in x or "e" in x or "E" in x) for x in raw_nums)
                    if is_float:
                        props.append(("d", np.array([float(x) for x in raw_nums], dtype=np.float64)))
                    else:
                        vals = [int(x) for x in raw_nums]
                        if any(abs(v) >= 2**31 for v in vals):
                            props.append(("l", np.array(vals, dtype=np.int64)))
                        else:
                            props.append(("i", np.array(vals, dtype=np.int32)))
                else:
                    props.append(("d", np.empty(0, dtype=np.float64)))
                nodes.append(FBXNode(name=name, props=props, children=[], has_block=True))
                continue

            # Parse comma-separated inline properties up to '{' or next node ('IDENT' followed by ':') or '}'
            while idx < n:
                tk, tv = tokens[idx]
                if tk == "LBRACE":
                    has_block = True
                    idx += 1
                    children = parse_block()
                    break
                if tk == "RBRACE":
                    break
                if tk == "IDENT" and idx + 1 < n and tokens[idx + 1][0] == "COLON":
                    break
                if tk == "COMMA":
                    idx += 1
                    continue
                if tk == "STR":
                    props.append(("S", tv[1:-1]))
                    idx += 1
                elif tk == "NUM":
                    props.append(_ascii_num_to_prop(tv))
                    idx += 1
                elif tk == "IDENT":
                    props.append(("S", tv))
                    idx += 1
                else:
                    idx += 1

            # Normalize ASCII Connections::Model -> Binary `short\x00\x01Model` & Properties70 names
            if name in ("Model", "Geometry", "Deformer", "Material", "Texture", "Video", "NodeAttribute",
                        "AnimationStack", "AnimationLayer", "AnimationCurveNode", "AnimationCurve", "Pose"):
                if len(props) >= 2 and isinstance(props[1][1], str) and "::" in props[1][1]:
                    cls_part, _, short_part = props[1][1].partition("::")
                    props[1] = ("S", fbx_pack_name(short_part, cls_part))
                elif len(props) >= 1 and isinstance(props[0][1], str) and "::" in props[0][1]:
                    cls_part, _, short_part = props[0][1].partition("::")
                    props[0] = ("S", fbx_pack_name(short_part, cls_part))

            nodes.append(FBXNode(name=name, props=props, children=children, has_block=has_block))
        return nodes

    roots = parse_block()
    version = 7400
    for rn in roots:
        if rn.name == "FBXHeaderExtension":
            ver_node = rn.child("FBXVersion")
            if ver_node and isinstance(ver_node.prop_val(0), int):
                version = int(ver_node.prop_val(0))
                break
    if version < 7000:
        raise FBXFormatError(f"Unsupported ASCII FBX version {version} (< 7000).")
    return version, roots


def parse_fbx(raw: bytes) -> tuple[int, list[FBXNode]]:
    """Parse Binary or ASCII FBX bytes into ``(version, root_nodes)``."""
    enc = detect_fbx_encoding(raw)
    if enc == "binary":
        return _parse_binary_fbx(raw)
    return _parse_ascii_fbx(raw)


def _pack_prop(tc: str, val: Any, *, compress_threshold: int = 8) -> bytes:
    if tc == "Y":
        return b"Y" + struct.pack("<h", int(val))
    if tc == "C":
        return b"C" + (b"\x01" if bool(val) else b"\x00")
    if tc == "I":
        return b"I" + struct.pack("<i", int(val))
    if tc == "F":
        return b"F" + struct.pack("<f", float(val))
    if tc == "D":
        return b"D" + struct.pack("<d", float(val))
    if tc == "L":
        return b"L" + struct.pack("<q", int(val))
    if tc == "S":
        b = str(val).encode("utf-8")
        return b"S" + struct.pack("<I", len(b)) + b
    if tc == "R":
        b = bytes(val)
        return b"R" + struct.pack("<I", len(b)) + b
    if tc in _ARRAY_DTYPES:
        dtype, _ = _ARRAY_DTYPES[tc]
        arr = np.ascontiguousarray(val, dtype=dtype).reshape(-1)
        arr_len = int(arr.size)
        raw_arr = arr.tobytes()
        if arr_len >= compress_threshold:
            comp = zlib.compress(raw_arr, level=6)
            return tc.encode("ascii") + struct.pack("<III", arr_len, 1, len(comp)) + comp
        return tc.encode("ascii") + struct.pack("<III", arr_len, 0, len(raw_arr)) + raw_arr
    raise FBXFormatError(f"Unsupported FBX property type {tc!r} when packing.")


def pack_fbx_bin(root_nodes: list[FBXNode], *, version: int = 7400) -> bytes:
    """Serialize an FBX node tree into a valid Binary FBX 7.4 (``version=7400``) payload."""
    if version >= 7500:
        # Emit clean 7400 container offsets for maximum compatibility across DCC & game engines
        version = 7400

    sentinel = b"\x00" * 13
    hdr_struct = struct.Struct("<IIIB")
    out = bytearray(FBX_HEADER + struct.pack("<I", version))

    def write_node(node: FBXNode) -> None:
        hdr_pos = len(out)
        out.extend(b"\x00" * hdr_struct.size)
        name_bytes = node.name.encode("utf-8")
        out.extend(name_bytes)

        props_start = len(out)
        for tc, val in node.props:
            out.extend(_pack_prop(tc, val))
        props_len = len(out) - props_start

        need_block = bool(node.children) or (node.has_block is True and node.name in {
            "Objects", "Connections", "Definitions", "Takes", "Documents", "Relations", "References", "Properties70"
        })
        if need_block:
            for ch in node.children:
                write_node(ch)
            out.extend(sentinel)

        end_offset = len(out)
        hdr_struct.pack_into(out, hdr_pos, end_offset, len(node.props), props_len, len(name_bytes))

    for rn in root_nodes:
        write_node(rn)
    out.extend(sentinel)

    # Standard Binary FBX footer padding & 16-byte alignment
    out.extend(_FOOT_UNKNOWN)
    rem = (len(out) + 140) % 16
    pad = (16 - rem) if rem else 16
    out.extend(b"\x00" * pad)
    out.extend(struct.pack("<I", version))
    out.extend(b"\x00" * 120)
    out.extend(_FOOT_MAGIC)
    return bytes(out)
