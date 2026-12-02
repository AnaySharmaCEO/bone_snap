"""Programmatic spec-strict & adversarial binary glTF 2.0 (.glb) generator.

Builds genuine skinned humanoid .glb assets (meshes, normals, skinning weights,
inverseBindMatrices, hierarchies, and animations) exhibiting real-world traps:
- 0.01 Armature scale wrappers (FBX -> Mixamo pattern)
- 45-deg A-pose vs T-pose rest stances
- Arbitrary random SO(3) local bone axis scrambling
- Z-up root wrappers and unnamed Bone.001..N hierarchies
- Missing clavicles, 1-vs-3 spine chains, forearm twist bones
- CUBICSPLINE tangents, normalized SHORT rotations, byteStride, SPARSE accessors
- Antipodal quaternion flips (-q) and dirty node.rotation vs IBM bind poses
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from typing import Any

import numpy as np


GLB_MAGIC = 0x46546C67
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

# glTF component types
CT_BYTE = 5120
CT_UNSIGNED_BYTE = 5121
CT_SHORT = 5122
CT_UNSIGNED_SHORT = 5123
CT_UNSIGNED_INT = 5125
CT_FLOAT = 5126

TARGET_ARRAY_BUFFER = 34962
TARGET_ELEMENT_ARRAY_BUFFER = 34963


def _axis_angle_to_quat(axis: np.ndarray, angle_rad: float) -> np.ndarray:
    """Convert unit axis + angle (rad) to [x, y, z, w] quaternion."""
    axis = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(axis)
    if norm < 1e-12:
        return np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)
    axis = axis / norm
    half = 0.5 * angle_rad
    s = np.sin(half)
    return np.array([axis[0] * s, axis[1] * s, axis[2] * s, np.cos(half)], dtype=np.float64)


def _quat_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Multiply two [x, y, z, w] quaternions."""
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return np.array(
        [
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz,
        ],
        dtype=np.float64,
    )


def _quat_to_mat3(q: np.ndarray) -> np.ndarray:
    """Convert [x, y, z, w] quaternion to 3x3 rotation matrix."""
    x, y, z, w = q / np.linalg.norm(q)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ],
        dtype=np.float64,
    )


def _mat3_to_quat(m: np.ndarray) -> np.ndarray:
    """Convert orthonormal 3x3 rotation matrix to [x, y, z, w] quaternion."""
    tr = float(np.trace(m))
    if tr > 0.0:
        s = np.sqrt(tr + 1.0) * 2.0
        w = 0.25 * s
        x = (m[2, 1] - m[1, 2]) / s
        y = (m[0, 2] - m[2, 0]) / s
        z = (m[1, 0] - m[0, 1]) / s
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = np.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2.0
        w = (m[2, 1] - m[1, 2]) / s
        x = 0.25 * s
        y = (m[0, 1] + m[1, 0]) / s
        z = (m[0, 2] + m[2, 0]) / s
    elif m[1, 1] > m[2, 2]:
        s = np.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2.0
        w = (m[0, 2] - m[2, 0]) / s
        x = (m[0, 1] + m[1, 0]) / s
        y = 0.25 * s
        z = (m[1, 2] + m[2, 1]) / s
    else:
        s = np.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2.0
        w = (m[1, 0] - m[0, 1]) / s
        x = (m[0, 2] + m[2, 0]) / s
        y = (m[1, 2] + m[2, 1]) / s
        z = 0.25 * s
    q = np.array([x, y, z, w], dtype=np.float64)
    return q / np.linalg.norm(q)


def _trs_matrix(
    t: np.ndarray | None = None,
    q: np.ndarray | None = None,
    s: np.ndarray | None = None,
) -> np.ndarray:
    m = np.eye(4, dtype=np.float64)
    if q is not None:
        m[:3, :3] = _quat_to_mat3(q)
    if s is not None:
        m[:3, :3] = m[:3, :3] * np.asarray(s, dtype=np.float64)[None, :]
    if t is not None:
        m[:3, 3] = np.asarray(t, dtype=np.float64)
    return m


def _random_so3(rng: np.random.Generator) -> np.ndarray:
    """Sample uniform-ish 3x3 proper rotation matrix (det=+1)."""
    q = rng.normal(size=4)
    q = q / np.linalg.norm(q)
    return _quat_to_mat3(q)


def _make_box_segment(
    p0: np.ndarray,
    p1: np.ndarray,
    half_width: float,
    joint_idx: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Create a 3D oriented box along segment p0->p1 weighted to one joint."""
    vec = p1 - p0
    length = float(np.linalg.norm(vec))
    if length < 1e-4:
        vec = np.array([0.0, 0.08, 0.0], dtype=np.float64)
        length = 0.08
    y_dir = vec / length
    ref = np.array([1.0, 0.0, 0.0]) if abs(y_dir[0]) < 0.8 else np.array([0.0, 0.0, 1.0])
    x_dir = np.cross(y_dir, ref)
    x_dir /= np.linalg.norm(x_dir)
    z_dir = np.cross(x_dir, y_dir)

    mid = 0.5 * (p0 + p1)
    rot = np.column_stack([x_dir, y_dir, z_dir])
    hx, hy, hz = half_width, 0.5 * length, half_width

    # 6 faces x 4 vertices = 24 vertices for sharp face normals
    face_specs = [
        (np.array([0, 0, 1]), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        (np.array([0, 0, -1]), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
        (np.array([1, 0, 0]), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)]),
        (np.array([-1, 0, 0]), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)]),
        (np.array([0, 1, 0]), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
        (np.array([0, -1, 0]), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
    ]
    positions = []
    normals = []
    indices = []
    for f_idx, (n_local, corners) in enumerate(face_specs):
        n_world = rot @ n_local
        base = f_idx * 4
        for cx, cy, cz in corners:
            pos = mid + rot @ np.array([cx, cy, cz], dtype=np.float64)
            positions.append(pos)
            normals.append(n_world)
        indices.extend([base, base + 1, base + 2, base, base + 2, base + 3])

    v_count = len(positions)
    joints = np.zeros((v_count, 4), dtype=np.uint8)
    joints[:, 0] = joint_idx
    weights = np.zeros((v_count, 4), dtype=np.float32)
    weights[:, 0] = 1.0
    return (
        np.asarray(positions, dtype=np.float32),
        np.asarray(normals, dtype=np.float32),
        joints,
        weights,
        np.asarray(indices, dtype=np.uint16),
    )


@dataclass
class RigVariantSpec:
    """Configuration for synthesizing a clean or cursed humanoid .glb rig."""

    name: str = "clean_tpose_walk"
    name_style: str = "mixamo"  # "mixamo" | "rigify" | "vrm" | "unnamed"
    arm_abduction_deg: float = 0.0  # 0 = T-pose, 45 = A-pose
    leg_scale: float = 1.0
    shoulder_width_scale: float = 1.0
    spine_count: int = 3  # 1 | 2 | 3
    include_clavicles: bool = True
    include_twist_bones: bool = False
    armature_scale: float = 1.0
    z_up_wrapper: bool = False
    mirrored_x_scale: bool = False
    facing_yaw_deg: float = 0.0
    scramble_local_axes_seed: int | None = None
    dirty_node_pose_deg: float = 0.0
    include_walk_animation: bool = True
    skinless: bool = False
    multi_skin: bool = False
    use_matrix_nodes: bool = False
    pack_shared_buffer_view: bool = False
    interpolation: str = "LINEAR"  # "LINEAR" | "CUBICSPLINE" | "STEP"
    quantized_short_rotations: bool = False
    byte_stride_interleave: bool = False
    sparse_translation: bool = False
    inject_antipodal_flips: bool = False
    fps: int = 24
    duration_s: float = 1.0


_NAME_TABLES: dict[str, dict[str, str]] = {
    "mixamo": {
        "hips": "mixamorig:Hips",
        "spine": "mixamorig:Spine",
        "spine_1": "mixamorig:Spine1",
        "spine_2": "mixamorig:Spine2",
        "neck": "mixamorig:Neck",
        "head": "mixamorig:Head",
        "left_clavicle": "mixamorig:LeftShoulder",
        "left_upper_arm": "mixamorig:LeftArm",
        "left_forearm": "mixamorig:LeftForeArm",
        "left_forearm_twist": "mixamorig:LeftForeArmRoll",
        "left_hand": "mixamorig:LeftHand",
        "right_clavicle": "mixamorig:RightShoulder",
        "right_upper_arm": "mixamorig:RightArm",
        "right_forearm": "mixamorig:RightForeArm",
        "right_forearm_twist": "mixamorig:RightForeArmRoll",
        "right_hand": "mixamorig:RightHand",
        "left_thigh": "mixamorig:LeftUpLeg",
        "left_shin": "mixamorig:LeftLeg",
        "left_foot": "mixamorig:LeftFoot",
        "left_toes": "mixamorig:LeftToeBase",
        "right_thigh": "mixamorig:RightUpLeg",
        "right_shin": "mixamorig:RightLeg",
        "right_foot": "mixamorig:RightFoot",
        "right_toes": "mixamorig:RightToeBase",
    },
    "rigify": {
        "hips": "pelvis",
        "spine": "spine_01",
        "spine_1": "spine_02",
        "spine_2": "chest",
        "neck": "neck_01",
        "head": "head",
        "left_clavicle": "clavicle.L",
        "left_upper_arm": "upper_arm.L",
        "left_forearm": "forearm.L",
        "left_forearm_twist": "forearm_twist.L",
        "left_hand": "hand.L",
        "right_clavicle": "clavicle.R",
        "right_upper_arm": "upper_arm.R",
        "right_forearm": "forearm.R",
        "right_forearm_twist": "forearm_twist.R",
        "right_hand": "hand.R",
        "left_thigh": "thigh.L",
        "left_shin": "shin.L",
        "left_foot": "foot.L",
        "left_toes": "toe.L",
        "right_thigh": "thigh.R",
        "right_shin": "shin.R",
        "right_foot": "foot.R",
        "right_toes": "toe.R",
    },
    "vrm": {
        "hips": "J_Bip_C_Hips",
        "spine": "J_Bip_C_Spine",
        "spine_1": "J_Bip_C_Chest",
        "spine_2": "J_Bip_C_UpperChest",
        "neck": "J_Bip_C_Neck",
        "head": "J_Bip_C_Head",
        "left_clavicle": "J_Bip_L_Shoulder",
        "left_upper_arm": "J_Bip_L_UpperArm",
        "left_forearm": "J_Bip_L_LowerArm",
        "left_forearm_twist": "J_Bip_L_LowerArmTwist",
        "left_hand": "J_Bip_L_Hand",
        "right_clavicle": "J_Bip_R_Shoulder",
        "right_upper_arm": "J_Bip_R_UpperArm",
        "right_forearm": "J_Bip_R_LowerArm",
        "right_forearm_twist": "J_Bip_R_LowerArmTwist",
        "right_hand": "J_Bip_R_Hand",
        "left_thigh": "J_Bip_L_UpperLeg",
        "left_shin": "J_Bip_L_LowerLeg",
        "left_foot": "J_Bip_L_Foot",
        "left_toes": "J_Bip_L_ToeBase",
        "right_thigh": "J_Bip_R_UpperLeg",
        "right_shin": "J_Bip_R_LowerLeg",
        "right_foot": "J_Bip_R_Foot",
        "right_toes": "J_Bip_R_ToeBase",
    },
}


class _GLBBuilder:
    """Packs binary glTF 2.0 buffers, bufferViews, accessors, and chunks cleanly."""

    def __init__(self) -> None:
        self.bin_data = bytearray()
        self.buffer_views: list[dict[str, Any]] = []
        self.accessors: list[dict[str, Any]] = []

    def _align4(self) -> None:
        rem = len(self.bin_data) % 4
        if rem:
            self.bin_data.extend(b"\x00" * (4 - rem))

    def append_bytes(
        self,
        raw: bytes,
        *,
        target: int | None = None,
        byte_stride: int | None = None,
    ) -> int:
        self._align4()
        offset = len(self.bin_data)
        self.bin_data.extend(raw)
        bv: dict[str, Any] = {
            "buffer": 0,
            "byteOffset": offset,
            "byteLength": len(raw),
        }
        if target is not None:
            bv["target"] = target
        if byte_stride is not None:
            bv["byteStride"] = byte_stride
        self.buffer_views.append(bv)
        return len(self.buffer_views) - 1

    def add_accessor(
        self,
        array: np.ndarray,
        *,
        accessor_type: str,
        component_type: int,
        normalized: bool = False,
        target: int | None = None,
        byte_stride: int | None = None,
        include_minmax: bool = False,
    ) -> int:
        arr = np.ascontiguousarray(array)
        if byte_stride is not None:
            row_bytes = arr[0].nbytes if arr.ndim > 1 else arr[:1].nbytes
            if byte_stride < row_bytes or byte_stride % 4 != 0:
                raise ValueError("Invalid byteStride")
            padded = np.zeros((arr.shape[0], byte_stride), dtype=np.uint8)
            raw_rows = arr.view(np.uint8).reshape(arr.shape[0], row_bytes)
            padded[:, :row_bytes] = raw_rows
            raw = padded.tobytes()
        else:
            raw = arr.tobytes()

        bv_idx = self.append_bytes(raw, target=target, byte_stride=byte_stride)
        acc: dict[str, Any] = {
            "bufferView": bv_idx,
            "componentType": component_type,
            "count": int(arr.shape[0]),
            "type": accessor_type,
        }
        if normalized:
            acc["normalized"] = True
        if include_minmax:
            acc["min"] = [float(v) for v in np.atleast_1d(arr.min(axis=0))]
            acc["max"] = [float(v) for v in np.atleast_1d(arr.max(axis=0))]
        self.accessors.append(acc)
        return len(self.accessors) - 1

    def add_packed_accessors(
        self,
        arrays: list[tuple[np.ndarray, str, int, bool]],
        *,
        target: int | None = None,
    ) -> list[int]:
        """Pack multiple arrays sequentially inside one shared bufferView using accessor.byteOffset."""
        chunks: list[bytes] = []
        offsets: list[int] = []
        cursor = 0
        for arr, _, _, _ in arrays:
            arr_c = np.ascontiguousarray(arr)
            pad = (4 - (cursor % 4)) % 4
            if pad:
                chunks.append(b"\x00" * pad)
                cursor += pad
            offsets.append(cursor)
            raw = arr_c.tobytes()
            chunks.append(raw)
            cursor += len(raw)

        bv_idx = self.append_bytes(b"".join(chunks), target=target)
        out_indices: list[int] = []
        for (arr, accessor_type, component_type, include_minmax), offset in zip(arrays, offsets):
            arr_c = np.ascontiguousarray(arr)
            acc: dict[str, Any] = {
                "bufferView": bv_idx,
                "byteOffset": offset,
                "componentType": component_type,
                "count": int(arr_c.shape[0]),
                "type": accessor_type,
            }
            if include_minmax:
                acc["min"] = [float(v) for v in np.atleast_1d(arr_c.min(axis=0))]
                acc["max"] = [float(v) for v in np.atleast_1d(arr_c.max(axis=0))]
            self.accessors.append(acc)
            out_indices.append(len(self.accessors) - 1)
        return out_indices

    def add_sparse_vec3_accessor(self, full_array: np.ndarray) -> int:
        """Encode a VEC3 float32 accessor using a glTF SPARSE override (with zero base)."""
        arr = np.asarray(full_array, dtype=np.float32)
        non_zero = np.any(np.abs(arr) > 1e-7, axis=1)
        indices = np.nonzero(non_zero)[0].astype(np.uint16)
        if len(indices) == 0:
            indices = np.array([0], dtype=np.uint16)
        values = np.ascontiguousarray(arr[indices], dtype=np.float32)
        idx_bv = self.append_bytes(indices.tobytes())
        val_bv = self.append_bytes(values.tobytes())
        acc: dict[str, Any] = {
            "componentType": CT_FLOAT,
            "count": int(arr.shape[0]),
            "type": "VEC3",
            "sparse": {
                "count": int(len(indices)),
                "indices": {"bufferView": idx_bv, "componentType": CT_UNSIGNED_SHORT},
                "values": {"bufferView": val_bv},
            },
        }
        self.accessors.append(acc)
        return len(self.accessors) - 1

    def pack_glb(self, doc: dict[str, Any]) -> bytes:
        self._align4()
        doc["buffers"] = [{"byteLength": len(self.bin_data)}]
        doc["bufferViews"] = self.buffer_views
        doc["accessors"] = self.accessors

        json_bytes = json.dumps(doc, separators=(",", ":")).encode("utf-8")
        json_pad = (4 - (len(json_bytes) % 4)) % 4
        json_chunk = json_bytes + (b" " * json_pad)

        bin_bytes = bytes(self.bin_data)
        bin_pad = (4 - (len(bin_bytes) % 4)) % 4
        bin_chunk = bin_bytes + (b"\x00" * bin_pad)

        total_len = 12 + 8 + len(json_chunk) + 8 + len(bin_chunk)
        header = struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_len)
        json_hdr = struct.pack("<II", len(json_chunk), CHUNK_JSON)
        bin_hdr = struct.pack("<II", len(bin_chunk), CHUNK_BIN)
        return header + json_hdr + json_chunk + bin_hdr + bin_chunk


def _build_joint_spec_tree(spec: RigVariantSpec) -> list[tuple[str, str | None, np.ndarray]]:
    """Build ordered (canonical_slot, parent_slot, world_bind_pos) for a humanoid rig."""
    ls = spec.leg_scale
    ws = spec.shoulder_width_scale
    hip_y = 0.95 * ls
    knee_y = 0.50 * ls
    ankle_y = 0.08 * ls
    hip_x = 0.10 * ws

    nodes: list[tuple[str, str | None, np.ndarray]] = [
        ("hips", None, np.array([0.0, hip_y, 0.0], dtype=np.float64)),
    ]
    spine_base_y = hip_y + 0.12
    spine_top_y = hip_y + 0.45
    if spec.spine_count == 1:
        nodes.append(("spine", "hips", np.array([0.0, 0.5 * (spine_base_y + spine_top_y), 0.0])))
        chest_slot = "spine"
    elif spec.spine_count == 2:
        nodes.append(("spine", "hips", np.array([0.0, spine_base_y, 0.0])))
        nodes.append(("spine_1", "spine", np.array([0.0, spine_top_y, 0.0])))
        chest_slot = "spine_1"
    else:
        nodes.append(("spine", "hips", np.array([0.0, spine_base_y, 0.0])))
        nodes.append(("spine_1", "spine", np.array([0.0, 0.5 * (spine_base_y + spine_top_y), 0.0])))
        nodes.append(("spine_2", "spine_1", np.array([0.0, spine_top_y, 0.0])))
        chest_slot = "spine_2"

    neck_y = spine_top_y + 0.12
    head_y = neck_y + 0.12
    nodes.append(("neck", chest_slot, np.array([0.0, neck_y, 0.0])))
    nodes.append(("head", "neck", np.array([0.0, head_y, 0.0])))

    # Arms with configurable abduction (T-pose = 0 deg, A-pose = 45 deg down)
    shoulder_y = spine_top_y + 0.05
    theta = np.deg2rad(spec.arm_abduction_deg)
    upper_len, fore_len, hand_len = 0.28, 0.25, 0.10
    for side, sign in (("left", 1.0), ("right", -1.0)):
        clav_x = 0.06 * ws * sign
        sh_x = 0.18 * ws * sign
        if spec.include_clavicles:
            nodes.append((f"{side}_clavicle", chest_slot, np.array([clav_x, shoulder_y, 0.0])))
            arm_parent = f"{side}_clavicle"
        else:
            arm_parent = chest_slot

        ua_pos = np.array([sh_x, shoulder_y, 0.0])
        dir_arm = np.array([sign * np.cos(theta), -np.sin(theta), 0.0])
        fa_pos = ua_pos + dir_arm * upper_len
        hand_pos = fa_pos + dir_arm * fore_len
        nodes.append((f"{side}_upper_arm", arm_parent, ua_pos))
        nodes.append((f"{side}_forearm", f"{side}_upper_arm", fa_pos))
        if spec.include_twist_bones:
            twist_pos = fa_pos + dir_arm * (0.5 * fore_len)
            nodes.append((f"{side}_forearm_twist", f"{side}_forearm", twist_pos))
            nodes.append((f"{side}_hand", f"{side}_forearm_twist", hand_pos))
        else:
            nodes.append((f"{side}_hand", f"{side}_forearm", hand_pos))

        # Legs
        nodes.append((f"{side}_thigh", "hips", np.array([hip_x * sign, hip_y - 0.03, 0.0])))
        nodes.append((f"{side}_shin", f"{side}_thigh", np.array([hip_x * sign, knee_y, 0.0])))
        nodes.append((f"{side}_foot", f"{side}_shin", np.array([hip_x * sign, ankle_y, 0.0])))
        nodes.append((f"{side}_toes", f"{side}_foot", np.array([hip_x * sign, 0.01, 0.12])))

    return nodes


def generate_adversarial_glb(spec: RigVariantSpec) -> bytes:
    """Synthesize a spec-compliant humanoid .glb exhibiting the requested edge cases."""
    joint_specs = _build_joint_spec_tree(spec)
    n_joints = len(joint_specs)
    slot_to_jidx = {slot: idx for idx, (slot, _, _) in enumerate(joint_specs)}

    # Assign joint names
    joint_names: list[str] = []
    if spec.name_style == "unnamed":
        joint_names = [f"Bone.{idx + 1:03d}" for idx in range(n_joints)]
    else:
        table = _NAME_TABLES[spec.name_style]
        joint_names = [table[slot] for slot, _, _ in joint_specs]

    # World bind positions & rest rotations in canonical metric space
    yaw_rad = np.deg2rad(spec.facing_yaw_deg)
    yaw_mat = _quat_to_mat3(_axis_angle_to_quat(np.array([0.0, 1.0, 0.0]), yaw_rad))
    world_pos = [yaw_mat @ pos.copy() for _, _, pos in joint_specs]
    world_rot = [yaw_mat.copy() for _ in range(n_joints)]
    if abs(spec.arm_abduction_deg) > 1e-6:
        ang = np.deg2rad(spec.arm_abduction_deg)
        q_l = _axis_angle_to_quat(np.array([0.0, 0.0, 1.0]), -ang)
        q_r = _axis_angle_to_quat(np.array([0.0, 0.0, 1.0]), ang)
        for j, (slot, _, _) in enumerate(joint_specs):
            if slot.startswith("left_") and any(k in slot for k in ("upper_arm", "forearm", "hand")):
                world_rot[j] = yaw_mat @ _quat_to_mat3(q_l)
            elif slot.startswith("right_") and any(k in slot for k in ("upper_arm", "forearm", "hand")):
                world_rot[j] = yaw_mat @ _quat_to_mat3(q_r)

    # Apply random SO(3) local frame scrambling if requested
    if spec.scramble_local_axes_seed is not None:
        rng = np.random.default_rng(spec.scramble_local_axes_seed)
        scramble_mats = [_random_so3(rng) for _ in range(n_joints)]
        world_rot = [world_rot[j] @ scramble_mats[j] for j in range(n_joints)]
    else:
        scramble_mats = [np.eye(3, dtype=np.float64) for _ in range(n_joints)]

    # Build node tree: optional Mesh node(s), optional Wrapper (Armature/Z-up/Mirror), then joints
    wrapper_mat = np.eye(4, dtype=np.float64)
    wrapper_trs: dict[str, Any] = {"name": "Armature"}
    has_wrapper = (
        abs(spec.armature_scale - 1.0) > 1e-9
        or spec.z_up_wrapper
        or spec.mirrored_x_scale
    )
    mesh_node_count = 0 if spec.skinless else (2 if spec.multi_skin else 1)
    wrapper_node_idx = mesh_node_count
    joint_node_offset = mesh_node_count + (1 if has_wrapper else 0)

    if has_wrapper:
        q_wrap = (
            _axis_angle_to_quat(np.array([1.0, 0.0, 0.0]), -0.5 * np.pi)
            if spec.z_up_wrapper
            else np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)
        )
        s_x = -spec.armature_scale if spec.mirrored_x_scale else spec.armature_scale
        s_wrap = np.array([s_x, spec.armature_scale, spec.armature_scale], dtype=np.float64)
        wrapper_mat = _trs_matrix(q=q_wrap, s=s_wrap)
        wrapper_trs["rotation"] = [float(v) for v in q_wrap]
        wrapper_trs["scale"] = [float(v) for v in s_wrap]
        wrapper_trs["children"] = [joint_node_offset]

    wrapper_inv = np.linalg.inv(wrapper_mat)

    # Compute local TRS relative to parent (or wrapper for root joint 0), then
    # reconstruct exact actual world bind matrices via forward kinematics so IBMs
    # match the glTF 2.0 skinning identity even under 0.01/mirrored Armature wrappers.
    local_bind_trs: list[tuple[np.ndarray, np.ndarray]] = []
    children_map: dict[int, list[int]] = {j: [] for j in range(n_joints)}
    wrap_lin_inv = wrapper_inv[:3, :3]

    for j, (_, parent_slot, _) in enumerate(joint_specs):
        if parent_slot is None:
            t_loc = wrap_lin_inv @ world_pos[j]
            r_loc = _mat3_to_quat(world_rot[j])
        else:
            p_idx = slot_to_jidx[parent_slot]
            children_map[p_idx].append(joint_node_offset + j)
            t_loc = world_rot[p_idx].T @ wrap_lin_inv @ (world_pos[j] - world_pos[p_idx])
            r_loc = _mat3_to_quat(world_rot[p_idx].T @ world_rot[j])
        local_bind_trs.append((t_loc, r_loc))

    world_bind_mats: list[np.ndarray] = [np.eye(4, dtype=np.float64) for _ in range(n_joints)]
    for j, (_, parent_slot, _) in enumerate(joint_specs):
        t_loc, r_loc = local_bind_trs[j]
        local_m = _trs_matrix(t=t_loc, q=r_loc)
        if parent_slot is None:
            world_bind_mats[j] = wrapper_mat @ local_m
        else:
            p_idx = slot_to_jidx[parent_slot]
            world_bind_mats[j] = world_bind_mats[p_idx] @ local_m

    builder = _GLBBuilder()
    acc_pos = acc_norm = acc_joints = acc_weights = acc_idx = acc_ibm = None
    acc_armor_pos = acc_armor_idx = None

    if not spec.skinless:
        all_pos, all_norm, all_joints, all_weights, all_idx = [], [], [], [], []
        vert_cursor = 0
        for j, (slot, _, pos) in enumerate(joint_specs):
            child_indices = [
                c_node - joint_node_offset for c_node in children_map[j]
            ]
            if child_indices:
                p_end = world_pos[child_indices[0]]
            elif slot == "head":
                p_end = pos + yaw_mat @ np.array([0.0, 0.18, 0.0])
            elif "hand" in slot:
                sign = 1.0 if "left" in slot else -1.0
                p_end = pos + yaw_mat @ np.array([0.08 * sign, 0.0, 0.0])
            elif "toes" in slot:
                p_end = pos + yaw_mat @ np.array([0.0, 0.0, 0.06])
            else:
                p_end = pos + yaw_mat @ np.array([0.0, 0.08, 0.0])

            half_w = 0.09 if slot in ("hips", "spine", "spine_1", "spine_2", "head") else 0.045
            p, n, jt, wt, idx = _make_box_segment(pos, p_end, half_w, j)
            all_pos.append(p)
            all_norm.append(n)
            all_joints.append(jt)
            all_weights.append(wt)
            all_idx.append((idx + vert_cursor).astype(np.uint16))
            vert_cursor += p.shape[0]

        pos_arr = np.vstack(all_pos)
        norm_arr = np.vstack(all_norm)
        joints_arr = np.vstack(all_joints)
        weights_arr = np.vstack(all_weights)
        idx_arr = np.concatenate(all_idx)

        if spec.pack_shared_buffer_view:
            # Interleave POSITION (12B) + NORMAL (12B) in one bufferView with byteStride=24
            interleaved = np.hstack(
                [
                    pos_arr.astype(np.float32),
                    norm_arr.astype(np.float32),
                ]
            )
            bv_idx = builder.append_bytes(
                np.ascontiguousarray(interleaved).tobytes(),
                target=TARGET_ARRAY_BUFFER,
                byte_stride=24,
            )
            acc_pos_dict: dict[str, Any] = {
                "bufferView": bv_idx,
                "byteOffset": 0,
                "componentType": CT_FLOAT,
                "count": int(pos_arr.shape[0]),
                "type": "VEC3",
                "min": [float(v) for v in pos_arr.min(axis=0)],
                "max": [float(v) for v in pos_arr.max(axis=0)],
            }
            builder.accessors.append(acc_pos_dict)
            acc_pos = len(builder.accessors) - 1
            builder.accessors.append(
                {
                    "bufferView": bv_idx,
                    "byteOffset": 12,
                    "componentType": CT_FLOAT,
                    "count": int(norm_arr.shape[0]),
                    "type": "VEC3",
                }
            )
            acc_norm = len(builder.accessors) - 1
        else:
            acc_pos = builder.add_accessor(
                pos_arr,
                accessor_type="VEC3",
                component_type=CT_FLOAT,
                target=TARGET_ARRAY_BUFFER,
                byte_stride=16 if spec.byte_stride_interleave else None,
                include_minmax=True,
            )
            acc_norm = builder.add_accessor(
                norm_arr,
                accessor_type="VEC3",
                component_type=CT_FLOAT,
                target=TARGET_ARRAY_BUFFER,
                byte_stride=16 if spec.byte_stride_interleave else None,
            )

        acc_joints = builder.add_accessor(
            joints_arr,
            accessor_type="VEC4",
            component_type=CT_UNSIGNED_BYTE,
            target=TARGET_ARRAY_BUFFER,
        )
        acc_weights = builder.add_accessor(
            weights_arr,
            accessor_type="VEC4",
            component_type=CT_FLOAT,
            target=TARGET_ARRAY_BUFFER,
        )
        acc_idx = builder.add_accessor(
            idx_arr,
            accessor_type="SCALAR",
            component_type=CT_UNSIGNED_SHORT,
            target=TARGET_ELEMENT_ARRAY_BUFFER,
        )

        if spec.multi_skin:
            # Second skinned mesh (e.g. chest armor box weighted to spine/hips)
            ap, _, _, _, aidx = _make_box_segment(
                world_pos[0], world_pos[1], 0.12, 1
            )
            acc_armor_pos = builder.add_accessor(
                ap,
                accessor_type="VEC3",
                component_type=CT_FLOAT,
                target=TARGET_ARRAY_BUFFER,
                include_minmax=True,
            )
            acc_armor_idx = builder.add_accessor(
                aidx,
                accessor_type="SCALAR",
                component_type=CT_UNSIGNED_SHORT,
                target=TARGET_ELEMENT_ARRAY_BUFFER,
            )

        ibms = np.array(
            [np.linalg.inv(m).T for m in world_bind_mats],
            dtype=np.float32,
        )
        acc_ibm = builder.add_accessor(
            ibms.reshape(n_joints, 16),
            accessor_type="MAT4",
            component_type=CT_FLOAT,
        )

    # Construct glTF nodes
    nodes: list[dict[str, Any]] = []
    if not spec.skinless:
        nodes.append({"name": "CharacterMesh", "mesh": 0, "skin": 0})
        if spec.multi_skin:
            nodes.append({"name": "ArmorMesh", "mesh": 1, "skin": 1})
    if has_wrapper:
        if spec.use_matrix_nodes:
            nodes.append(
                {
                    "name": "Armature",
                    "matrix": [float(v) for v in wrapper_mat.T.reshape(-1)],
                    "children": [joint_node_offset],
                }
            )
        else:
            nodes.append(wrapper_trs)

    for j in range(n_joints):
        t_loc, r_loc = local_bind_trs[j]
        if abs(spec.dirty_node_pose_deg) > 1e-6 and "upper_arm" in joint_specs[j][0]:
            delta_q = _axis_angle_to_quat(
                np.array([1.0, 0.0, 0.0]),
                np.deg2rad(spec.dirty_node_pose_deg),
            )
            r_loc = _quat_mul(delta_q, r_loc)

        if spec.use_matrix_nodes:
            node_mat = _trs_matrix(t=t_loc, q=r_loc)
            node_dict: dict[str, Any] = {
                "name": joint_names[j],
                "matrix": [float(v) for v in node_mat.T.reshape(-1)],
            }
        else:
            node_dict = {
                "name": joint_names[j],
                "translation": [float(v) for v in t_loc],
                "rotation": [float(v) for v in r_loc],
            }
        if children_map[j]:
            node_dict["children"] = children_map[j]
        nodes.append(node_dict)

    animations: list[dict[str, Any]] = []
    if spec.include_walk_animation:
        k_frames = max(5, int(spec.fps * spec.duration_s) + 1)
        times = np.linspace(0.0, spec.duration_s, k_frames, dtype=np.float32)
        phase = 2.0 * np.pi * (times / spec.duration_s)

        samplers: list[dict[str, Any]] = []
        channels: list[dict[str, Any]] = []

        # Root hip walk bob + forward travel in canonical yaw direction
        hips_t0, _ = local_bind_trs[0]
        hip_disp_world = np.column_stack(
            [
                np.zeros_like(phase),
                0.04 * np.abs(np.sin(phase)),
                0.6 * (times / spec.duration_s),
            ]
        ) @ yaw_mat.T
        inv_wrap_linear = wrapper_inv[:3, :3]
        hip_trans = np.array(
            [hips_t0 + inv_wrap_linear @ d for d in hip_disp_world],
            dtype=np.float32,
        )

        if spec.pack_shared_buffer_view and not spec.sparse_translation:
            acc_time, acc_hip_t = builder.add_packed_accessors(
                [
                    (times, "SCALAR", CT_FLOAT, True),
                    (hip_trans, "VEC3", CT_FLOAT, False),
                ]
            )
        else:
            acc_time = builder.add_accessor(
                times, accessor_type="SCALAR", component_type=CT_FLOAT, include_minmax=True
            )
            if spec.sparse_translation:
                acc_hip_t = builder.add_sparse_vec3_accessor(hip_trans)
            else:
                acc_hip_t = builder.add_accessor(
                    hip_trans, accessor_type="VEC3", component_type=CT_FLOAT
                )
        samplers.append({"input": acc_time, "interpolation": "LINEAR", "output": acc_hip_t})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": joint_node_offset, "path": "translation"}})

        # Joint swing animations in world delta -> local frame
        joint_swing_axes: dict[str, tuple[np.ndarray, float, float]] = {
            "spine": (yaw_mat @ np.array([1.0, 0.0, 0.0]), 0.08, 0.0),
            "left_thigh": (yaw_mat @ np.array([1.0, 0.0, 0.0]), 0.45, 0.0),
            "right_thigh": (yaw_mat @ np.array([1.0, 0.0, 0.0]), 0.45, np.pi),
            "left_shin": (yaw_mat @ np.array([1.0, 0.0, 0.0]), -0.45, -0.4),
            "right_shin": (yaw_mat @ np.array([1.0, 0.0, 0.0]), -0.45, np.pi - 0.4),
            "left_upper_arm": (yaw_mat @ np.array([1.0, 0.0, 0.0]), 0.35, np.pi),
            "right_upper_arm": (yaw_mat @ np.array([1.0, 0.0, 0.0]), 0.35, 0.0),
            "left_forearm": (yaw_mat @ np.array([1.0, 0.0, 0.0]), 0.25, np.pi),
            "right_forearm": (yaw_mat @ np.array([1.0, 0.0, 0.0]), 0.25, 0.0),
        }

        for j, (slot, parent_slot, _) in enumerate(joint_specs):
            if slot not in joint_swing_axes:
                continue
            axis, amp, phi = joint_swing_axes[slot]
            _, r_bind_loc = local_bind_trs[j]
            parent_idx = slot_to_jidx[parent_slot] if parent_slot else None
            parent_lin_world = (
                world_bind_mats[parent_idx][:3, :3]
                if parent_idx is not None
                else wrapper_mat[:3, :3]
            )
            parent_lin_inv = np.linalg.inv(parent_lin_world)

            quats = []
            for ph in phase:
                ang = amp * np.sin(ph + phi)
                if "shin" in slot or "forearm" in slot:
                    ang = -abs(amp * np.sin(ph + phi))
                dq_world = _quat_to_mat3(_axis_angle_to_quat(axis, float(ang)))
                dq_local_mat = parent_lin_inv @ dq_world @ parent_lin_world
                dq_local = _mat3_to_quat(dq_local_mat)
                q_anim = _quat_mul(dq_local, r_bind_loc)
                q_anim = q_anim / np.linalg.norm(q_anim)
                quats.append(q_anim)
            quats_arr = np.asarray(quats, dtype=np.float64)
            # Enforce continuous hemisphere before taking spline derivatives
            for k in range(1, len(quats_arr)):
                if np.dot(quats_arr[k - 1], quats_arr[k]) < 0.0:
                    quats_arr[k] = -quats_arr[k]

            if spec.interpolation == "CUBICSPLINE":
                # Pack [inTangent, value, outTangent] triplets (K, 3, 4) before antipodal flips
                tangents = np.gradient(quats_arr, float(spec.duration_s / (k_frames - 1)), axis=0)
                cubic = np.zeros((k_frames, 3, 4), dtype=np.float64)
                cubic[:, 0, :] = tangents
                cubic[:, 1, :] = quats_arr
                cubic[:, 2, :] = tangents
                if spec.inject_antipodal_flips:
                    cubic[1::2] *= -1.0
                acc_rot = builder.add_accessor(
                    cubic.astype(np.float32).reshape(k_frames * 3, 4),
                    accessor_type="VEC4",
                    component_type=CT_FLOAT,
                )
            elif spec.quantized_short_rotations:
                if spec.inject_antipodal_flips:
                    quats_arr[1::2] *= -1.0
                q_short = np.clip(np.round(quats_arr * 32767.0), -32767, 32767).astype(np.int16)
                acc_rot = builder.add_accessor(
                    q_short,
                    accessor_type="VEC4",
                    component_type=CT_SHORT,
                    normalized=True,
                )
            else:
                if spec.inject_antipodal_flips:
                    quats_arr[1::2] *= -1.0
                acc_rot = builder.add_accessor(
                    quats_arr.astype(np.float32),
                    accessor_type="VEC4",
                    component_type=CT_FLOAT,
                )

            samplers.append({"input": acc_time, "interpolation": spec.interpolation, "output": acc_rot})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": joint_node_offset + j, "path": "rotation"}})

        animations.append({"name": f"{spec.name}_Walk", "samplers": samplers, "channels": channels})

    scene_roots: list[int] = []
    if not spec.skinless:
        scene_roots.append(0)
        if spec.multi_skin:
            scene_roots.append(1)
    scene_roots.append(wrapper_node_idx if has_wrapper else joint_node_offset)

    doc: dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "bone-snap-adversarial-generator"},
        "scene": 0,
        "scenes": [{"nodes": scene_roots}],
        "nodes": nodes,
    }
    if not spec.skinless:
        meshes: list[dict[str, Any]] = [
            {
                "name": "AdversarialCharacter",
                "primitives": [
                    {
                        "attributes": {
                            "POSITION": acc_pos,
                            "NORMAL": acc_norm,
                            "JOINTS_0": acc_joints,
                            "WEIGHTS_0": acc_weights,
                        },
                        "indices": acc_idx,
                    }
                ],
            }
        ]
        joint_list = [joint_node_offset + j for j in range(n_joints)]
        skins: list[dict[str, Any]] = [
            {
                "name": "CharacterSkin",
                "skeleton": joint_node_offset,
                "inverseBindMatrices": acc_ibm,
                "joints": joint_list,
            }
        ]
        if spec.multi_skin:
            # Share joints/weights/ibms cleanly for second armor mesh
            armor_v = 24
            acc_armor_j = builder.add_accessor(
                np.tile(np.array([1, 0, 0, 0], dtype=np.uint8), (armor_v, 1)),
                accessor_type="VEC4",
                component_type=CT_UNSIGNED_BYTE,
                target=TARGET_ARRAY_BUFFER,
            )
            acc_armor_w = builder.add_accessor(
                np.tile(np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32), (armor_v, 1)),
                accessor_type="VEC4",
                component_type=CT_FLOAT,
                target=TARGET_ARRAY_BUFFER,
            )
            meshes.append(
                {
                    "name": "ArmorMesh",
                    "primitives": [
                        {
                            "attributes": {
                                "POSITION": acc_armor_pos,
                                "JOINTS_0": acc_armor_j,
                                "WEIGHTS_0": acc_armor_w,
                            },
                            "indices": acc_armor_idx,
                        }
                    ],
                }
            )
            skins.append(
                {
                    "name": "ArmorSkin",
                    "skeleton": joint_node_offset,
                    "inverseBindMatrices": acc_ibm,
                    "joints": joint_list,
                }
            )
        doc["meshes"] = meshes
        doc["skins"] = skins
    if animations:
        doc["animations"] = animations

    return builder.pack_glb(doc)


def build_default_adversarial_corpus() -> dict[str, bytes]:
    """Generate the full Stage 1/2 adversarial test suite of valid .glb binaries."""
    specs = [
        RigVariantSpec(name="clean_tpose_walk"),
        RigVariantSpec(
            name="apose_45_short_chibi",
            name_style="rigify",
            arm_abduction_deg=45.0,
            leg_scale=0.55,
            shoulder_width_scale=1.35,
            spine_count=2,
            include_walk_animation=False,
        ),
        RigVariantSpec(
            name="armature_001_scale",
            name_style="mixamo",
            armature_scale=0.01,
        ),
        RigVariantSpec(
            name="scrambled_local_axes",
            name_style="vrm",
            scramble_local_axes_seed=42,
        ),
        RigVariantSpec(
            name="cubicspline_antipodal",
            name_style="mixamo",
            interpolation="CUBICSPLINE",
            inject_antipodal_flips=True,
        ),
        RigVariantSpec(
            name="quantized_short_stride_sparse",
            name_style="rigify",
            quantized_short_rotations=True,
            byte_stride_interleave=True,
            sparse_translation=True,
        ),
        RigVariantSpec(
            name="unnamed_zup_cursed",
            name_style="unnamed",
            z_up_wrapper=True,
            spine_count=1,
            include_clavicles=False,
            include_twist_bones=True,
            arm_abduction_deg=35.0,
        ),
        RigVariantSpec(
            name="dirty_node_vs_ibm",
            name_style="vrm",
            dirty_node_pose_deg=30.0,
            include_walk_animation=False,
        ),
        RigVariantSpec(
            name="skinless_anim_only",
            name_style="mixamo",
            skinless=True,
        ),
        RigVariantSpec(
            name="multi_skin_accessor_offset",
            name_style="rigify",
            multi_skin=True,
            pack_shared_buffer_view=True,
        ),
        RigVariantSpec(
            name="matrix_nodes_only",
            name_style="vrm",
            use_matrix_nodes=True,
            include_walk_animation=False,
        ),
        RigVariantSpec(
            name="neg_z_facing",
            name_style="mixamo",
            facing_yaw_deg=180.0,
        ),
        RigVariantSpec(
            name="mirrored_negative_scale",
            name_style="rigify",
            mirrored_x_scale=True,
        ),
    ]
    return {s.name: generate_adversarial_glb(s) for s in specs}
