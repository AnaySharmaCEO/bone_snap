"""Generate stylized PBR sample .glb characters, motions, and pre-snapped default hero result."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import bone_snap  # noqa: E402
from adversarial_glb import (  # noqa: E402
    CT_FLOAT,
    CT_UNSIGNED_BYTE,
    CT_UNSIGNED_SHORT,
    TARGET_ARRAY_BUFFER,
    TARGET_ELEMENT_ARRAY_BUFFER,
    _GLBBuilder,
    _NAME_TABLES,
    _axis_angle_to_quat,
    _build_joint_spec_tree,
    _mat3_to_quat,
    _quat_mul,
    _quat_to_mat3,
    _trs_matrix,
    RigVariantSpec,
)
from test_stage3_mapper import _build_non_humanoid_spider_glb  # noqa: E402


def _make_tapered_prism_segment(
    p0: np.ndarray,
    p1: np.ndarray,
    r0: float,
    r1: float,
    joint_idx: int,
    sides: int = 8,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Build an 8-sided tapered stylized armor/limb segment with sharp beveled caps."""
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
    rot = np.column_stack([x_dir, y_dir, z_dir])

    angles = np.linspace(0.0, 2.0 * np.pi, sides, endpoint=False)
    ring_b = np.column_stack([r0 * np.cos(angles), np.zeros(sides), r0 * np.sin(angles)])
    ring_t = np.column_stack([r1 * np.cos(angles), np.full(sides, length), r1 * np.sin(angles)])

    positions: list[np.ndarray] = []
    normals: list[np.ndarray] = []
    indices: list[int] = []

    # Side quads (flat-faceted for crisp stylized mech shading)
    for i in range(sides):
        ni = (i + 1) % sides
        v0 = p0 + rot @ ring_b[i]
        v1 = p0 + rot @ ring_b[ni]
        v2 = p0 + rot @ ring_t[ni]
        v3 = p0 + rot @ ring_t[i]
        n = np.cross(v1 - v0, v3 - v0)
        n /= np.maximum(np.linalg.norm(n), 1e-12)
        base = len(positions)
        positions.extend([v0, v1, v2, v3])
        normals.extend([n, n, n, n])
        indices.extend([base, base + 1, base + 2, base, base + 2, base + 3])

    # Bottom cap
    b_center = p0
    b_base = len(positions)
    positions.append(b_center)
    normals.append(-y_dir)
    for i in range(sides):
        positions.append(p0 + rot @ ring_b[i])
        normals.append(-y_dir)
    for i in range(sides):
        indices.extend([b_base, b_base + 1 + ((i + 1) % sides), b_base + 1 + i])

    # Top cap
    t_center = p0 + y_dir * length
    t_base = len(positions)
    positions.append(t_center)
    normals.append(y_dir)
    for i in range(sides):
        positions.append(p0 + rot @ ring_t[i])
        normals.append(y_dir)
    for i in range(sides):
        indices.extend([t_base, t_base + 1 + i, t_base + 1 + ((i + 1) % sides)])

    vc = len(positions)
    joints = np.zeros((vc, 4), dtype=np.uint8)
    joints[:, 0] = joint_idx
    weights = np.zeros((vc, 4), dtype=np.float32)
    weights[:, 0] = 1.0
    return (
        np.asarray(positions, dtype=np.float32),
        np.asarray(normals, dtype=np.float32),
        joints,
        weights,
        np.asarray(indices, dtype=np.uint16),
    )


def _make_visor_box(
    center: np.ndarray,
    half_extents: np.ndarray,
    yaw_mat: np.ndarray,
    joint_idx: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    hx, hy, hz = half_extents
    face_specs = [
        (np.array([0, 0, 1]), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        (np.array([0, 0, -1]), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
        (np.array([1, 0, 0]), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)]),
        (np.array([-1, 0, 0]), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)]),
        (np.array([0, 1, 0]), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
        (np.array([0, -1, 0]), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
    ]
    positions, normals, indices = [], [], []
    for f_idx, (nl, corners) in enumerate(face_specs):
        nw = yaw_mat @ nl
        base = f_idx * 4
        for cx, cy, cz in corners:
            positions.append(center + yaw_mat @ np.array([cx, cy, cz]))
            normals.append(nw)
        indices.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    vc = len(positions)
    jt = np.zeros((vc, 4), dtype=np.uint8)
    jt[:, 0] = joint_idx
    wt = np.zeros((vc, 4), dtype=np.float32)
    wt[:, 0] = 1.0
    return (
        np.asarray(positions, dtype=np.float32),
        np.asarray(normals, dtype=np.float32),
        jt,
        wt,
        np.asarray(indices, dtype=np.uint16),
    )


def _build_stylized_bot(
    spec: RigVariantSpec,
    *,
    primary_color: list[float],
    accent_color: list[float],
    visor_color: list[float],
    motion_style: str | None = None,  # "strut" | "combat" | "wave" | None
    fps: int = 30,
    duration_s: float = 1.6,
) -> bytes:
    joint_specs = _build_joint_spec_tree(spec)
    n_joints = len(joint_specs)
    slot_to_jidx = {slot: idx for idx, (slot, _, _) in enumerate(joint_specs)}

    if spec.name_style == "unnamed":
        joint_names = [f"Bone.{idx + 1:03d}" for idx in range(n_joints)]
    else:
        table = _NAME_TABLES[spec.name_style]
        joint_names = [table[slot] for slot, _, _ in joint_specs]

    yaw_mat = _quat_to_mat3(_axis_angle_to_quat(np.array([0.0, 1.0, 0.0]), np.deg2rad(spec.facing_yaw_deg)))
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

    has_wrapper = abs(spec.armature_scale - 1.0) > 1e-9 or spec.z_up_wrapper
    joint_node_offset = 2 if has_wrapper else 1
    wrapper_mat = np.eye(4, dtype=np.float64)
    wrapper_trs: dict[str, Any] = {"name": "Armature"}
    if has_wrapper:
        q_wrap = (
            _axis_angle_to_quat(np.array([1.0, 0.0, 0.0]), -0.5 * np.pi)
            if spec.z_up_wrapper
            else np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)
        )
        s_wrap = np.full(3, spec.armature_scale, dtype=np.float64)
        wrapper_mat = _trs_matrix(q=q_wrap, s=s_wrap)
        wrapper_trs["rotation"] = [float(v) for v in q_wrap]
        wrapper_trs["scale"] = [float(v) for v in s_wrap]
        wrapper_trs["children"] = [joint_node_offset]
    wrapper_inv = np.linalg.inv(wrapper_mat)
    q_wrap_mat = wrapper_mat[:3, :3] / spec.armature_scale

    children_map: dict[int, list[int]] = {j: [] for j in range(n_joints)}
    local_bind_trs: list[tuple[np.ndarray, np.ndarray]] = []
    for j, (_, parent_slot, _) in enumerate(joint_specs):
        if parent_slot is None:
            t_loc = wrapper_inv[:3, :3] @ world_pos[j]
            r_loc = _mat3_to_quat(q_wrap_mat.T @ world_rot[j])
        else:
            p_idx = slot_to_jidx[parent_slot]
            children_map[p_idx].append(joint_node_offset + j)
            t_loc = (world_rot[p_idx].T @ (world_pos[j] - world_pos[p_idx])) / spec.armature_scale
            r_loc = _mat3_to_quat(world_rot[p_idx].T @ world_rot[j])
        local_bind_trs.append((t_loc, r_loc))

    world_bind_mats = [np.eye(4, dtype=np.float64) for _ in range(n_joints)]
    for j, (_, parent_slot, _) in enumerate(joint_specs):
        t_loc, r_loc = local_bind_trs[j]
        local_m = _trs_matrix(t=t_loc, q=r_loc)
        world_bind_mats[j] = (
            wrapper_mat @ local_m if parent_slot is None else world_bind_mats[slot_to_jidx[parent_slot]] @ local_m
        )

    # Build 3 material primitives: primary chassis (0), accent armor/joints (1), emissive visor (2)
    groups: list[tuple[list[np.ndarray], list[np.ndarray], list[np.ndarray], list[np.ndarray], list[np.ndarray], list[int]]] = [
        ([], [], [], [], [], [0]),
        ([], [], [], [], [], [0]),
        ([], [], [], [], [], [0]),
    ]

    def _push(mat_id: int, p: np.ndarray, n: np.ndarray, jt: np.ndarray, wt: np.ndarray, idx: np.ndarray) -> None:
        g = groups[mat_id]
        g[0].append(p)
        g[1].append(n)
        g[2].append(jt)
        g[3].append(wt)
        g[4].append((idx + g[5][0]).astype(np.uint16))
        g[5][0] += p.shape[0]

    for j, (slot, _, _) in enumerate(joint_specs):
        wpos = world_pos[j]
        ch_indices = [c - joint_node_offset for c in children_map[j]]
        if ch_indices:
            p_end = world_pos[ch_indices[0]]
        elif slot == "head":
            p_end = wpos + yaw_mat @ np.array([0.0, 0.19, 0.0])
        elif "hand" in slot:
            sign = 1.0 if "left" in slot else -1.0
            p_end = wpos + yaw_mat @ np.array([0.09 * sign, 0.0, 0.0])
        elif "toes" in slot:
            p_end = wpos + yaw_mat @ np.array([0.0, 0.0, 0.08])
        else:
            p_end = wpos + yaw_mat @ np.array([0.0, 0.08, 0.0])

        is_chibi = spec.leg_scale < 0.75
        if slot == "hips":
            r0, r1, mat = (0.14 if is_chibi else 0.11), (0.12 if is_chibi else 0.10), 1
        elif "spine" in slot:
            r0, r1, mat = (0.14 if is_chibi else 0.11), (0.17 if is_chibi else 0.14), 0
        elif slot == "neck":
            r0, r1, mat = 0.055, 0.05, 1
        elif slot == "head":
            r0, r1, mat = (0.135 if is_chibi else 0.105), (0.115 if is_chibi else 0.09), 0
        elif "clavicle" in slot:
            r0, r1, mat = 0.055, 0.06, 1
        elif "upper_arm" in slot or "thigh" in slot:
            r0, r1, mat = (0.065 if is_chibi else 0.052), (0.052 if is_chibi else 0.044), 0
        elif "forearm" in slot or "shin" in slot:
            r0, r1, mat = (0.052 if is_chibi else 0.044), (0.042 if is_chibi else 0.036), 1
        else:
            r0, r1, mat = 0.046, 0.036, 0

        p, n, jt, wt, idx = _make_tapered_prism_segment(wpos, p_end, r0, r1, j, sides=10)
        _push(mat, p, n, jt, wt, idx)

        # Glowing visor on head so facing direction (+Z vs -Z) is unmistakable!
        if slot == "head":
            visor_c = wpos + yaw_mat @ np.array([0.0, 0.095, 0.11 if is_chibi else 0.085])
            vp, vn, vjt, vwt, vidx = _make_visor_box(
                visor_c,
                np.array([0.09 if is_chibi else 0.072, 0.025, 0.02]),
                yaw_mat,
                j,
            )
            _push(2, vp, vn, vjt, vwt, vidx)

    builder = _GLBBuilder()
    primitives: list[dict[str, Any]] = []
    for mat_id, (ps, ns, jts, wts, idxs, _) in enumerate(groups):
        if not ps:
            continue
        acc_p = builder.add_accessor(np.vstack(ps), accessor_type="VEC3", component_type=CT_FLOAT, target=TARGET_ARRAY_BUFFER, include_minmax=True)
        acc_n = builder.add_accessor(np.vstack(ns), accessor_type="VEC3", component_type=CT_FLOAT, target=TARGET_ARRAY_BUFFER)
        acc_j = builder.add_accessor(np.vstack(jts), accessor_type="VEC4", component_type=CT_UNSIGNED_BYTE, target=TARGET_ARRAY_BUFFER)
        acc_w = builder.add_accessor(np.vstack(wts), accessor_type="VEC4", component_type=CT_FLOAT, target=TARGET_ARRAY_BUFFER)
        acc_i = builder.add_accessor(np.concatenate(idxs), accessor_type="SCALAR", component_type=CT_UNSIGNED_SHORT, target=TARGET_ELEMENT_ARRAY_BUFFER)
        primitives.append(
            {
                "attributes": {"POSITION": acc_p, "NORMAL": acc_n, "JOINTS_0": acc_j, "WEIGHTS_0": acc_w},
                "indices": acc_i,
                "material": mat_id,
            }
        )

    ibms = np.array([np.linalg.inv(m).T for m in world_bind_mats], dtype=np.float32)
    acc_ibm = builder.add_accessor(ibms.reshape(n_joints, 16), accessor_type="MAT4", component_type=CT_FLOAT)

    nodes: list[dict[str, Any]] = [{"name": f"{spec.name}_Mesh", "mesh": 0, "skin": 0}]
    if has_wrapper:
        nodes.append(wrapper_trs)
    for j in range(n_joints):
        t_loc, r_loc = local_bind_trs[j]
        nd: dict[str, Any] = {
            "name": joint_names[j],
            "translation": [float(v) for v in t_loc],
            "rotation": [float(v) for v in r_loc],
        }
        if children_map[j]:
            nd["children"] = children_map[j]
        nodes.append(nd)

    animations: list[dict[str, Any]] = []
    if motion_style is not None:
        k_frames = int(fps * duration_s) + 1
        times = np.linspace(0.0, duration_s, k_frames, dtype=np.float32)
        acc_time = builder.add_accessor(times, accessor_type="SCALAR", component_type=CT_FLOAT, include_minmax=True)
        ph = 2.0 * np.pi * (times / duration_s)

        samplers: list[dict[str, Any]] = []
        channels: list[dict[str, Any]] = []

        # Hips root motion
        hips_t0, _ = local_bind_trs[0]
        if motion_style == "strut":
            hip_disp = np.column_stack([0.02 * np.sin(ph), 0.045 * np.abs(np.sin(ph)), 0.75 * (times / duration_s)]) @ yaw_mat.T
        elif motion_style == "combat":
            hip_disp = np.column_stack([0.05 * np.sin(ph), -0.06 + 0.04 * np.cos(2 * ph), np.zeros_like(ph)]) @ yaw_mat.T
        else:  # "wave"
            hip_disp = np.column_stack([0.03 * np.sin(ph), 0.05 * np.maximum(0.0, np.sin(2 * ph)), np.zeros_like(ph)]) @ yaw_mat.T

        hip_trans = np.array([hips_t0 + wrapper_inv[:3, :3] @ d for d in hip_disp], dtype=np.float32)
        acc_ht = builder.add_accessor(hip_trans, accessor_type="VEC3", component_type=CT_FLOAT)
        samplers.append({"input": acc_time, "interpolation": "LINEAR", "output": acc_ht})
        channels.append({"sampler": 0, "target": {"node": joint_node_offset, "path": "translation"}})

        # Build stylized expressive joint curves in canonical world delta
        def _rot_curve(slot: str) -> np.ndarray | None:
            if motion_style == "strut":
                if slot == "hips":
                    return np.array([_axis_angle_to_quat([0, 1, 0], 0.09 * np.sin(p)) for p in ph])
                if slot == "spine_1":
                    return np.array([_axis_angle_to_quat([1, 0, 0], 0.08) for _ in ph])
                if slot == "spine_2":
                    return np.array([_axis_angle_to_quat([0, 1, 0], -0.14 * np.sin(p)) for p in ph])
                if slot == "head":
                    return np.array([_axis_angle_to_quat([0, 1, 0], 0.12 * np.sin(p)) for p in ph])
                if slot == "left_thigh":
                    return np.array([_axis_angle_to_quat([1, 0, 0], -0.52 * np.sin(p)) for p in ph])
                if slot == "right_thigh":
                    return np.array([_axis_angle_to_quat([1, 0, 0], 0.52 * np.sin(p)) for p in ph])
                if slot == "left_shin":
                    return np.array([_axis_angle_to_quat([1, 0, 0], max(0.05, 0.72 * np.sin(p - 0.6))) for p in ph])
                if slot == "right_shin":
                    return np.array([_axis_angle_to_quat([1, 0, 0], max(0.05, -0.72 * np.sin(p - 0.6))) for p in ph])
                if slot == "left_upper_arm":
                    return np.array([
                        _quat_mul(_axis_angle_to_quat([0, 0, 1], -1.15), _axis_angle_to_quat([1, 0, 0], 0.48 * np.sin(p)))
                        for p in ph
                    ])
                if slot == "right_upper_arm":
                    return np.array([
                        _quat_mul(_axis_angle_to_quat([0, 0, 1], 1.15), _axis_angle_to_quat([1, 0, 0], -0.48 * np.sin(p)))
                        for p in ph
                    ])
                if slot == "left_forearm":
                    return np.array([_axis_angle_to_quat([0, 1, 0], 0.35 + 0.20 * np.sin(p)) for p in ph])
                if slot == "right_forearm":
                    return np.array([_axis_angle_to_quat([0, 1, 0], -0.35 + 0.20 * np.sin(p)) for p in ph])
            elif motion_style == "combat":
                if slot == "spine":
                    return np.array([_axis_angle_to_quat([1, 0, 0], 0.18) for _ in ph])
                if slot == "spine_2":
                    return np.array([_axis_angle_to_quat([0, 1, 0], 0.45 * np.sin(p)) for p in ph])
                if slot == "left_thigh":
                    return np.array([_axis_angle_to_quat([1, 0, 0], -0.42 + 0.08 * np.sin(2 * p)) for p in ph])
                if slot == "right_thigh":
                    return np.array([_axis_angle_to_quat([1, 0, 0], -0.20 - 0.08 * np.sin(2 * p)) for p in ph])
                if slot == "left_shin":
                    return np.array([_axis_angle_to_quat([1, 0, 0], 0.55) for _ in ph])
                if slot == "right_shin":
                    return np.array([_axis_angle_to_quat([1, 0, 0], 0.45) for _ in ph])
                if slot == "left_upper_arm":
                    return np.array([
                        _quat_mul(_axis_angle_to_quat([0, 1, 0], -0.7 + 0.65 * np.maximum(0.0, np.sin(p))), _axis_angle_to_quat([0, 0, 1], -0.75))
                        for p in ph
                    ])
                if slot == "right_upper_arm":
                    return np.array([
                        _quat_mul(_axis_angle_to_quat([0, 1, 0], 0.7 - 0.65 * np.maximum(0.0, -np.sin(p))), _axis_angle_to_quat([0, 0, 1], 0.75))
                        for p in ph
                    ])
                if slot == "left_forearm":
                    return np.array([_axis_angle_to_quat([0, 1, 0], 1.4 - 1.1 * np.maximum(0.0, np.sin(p))) for p in ph])
                if slot == "right_forearm":
                    return np.array([_axis_angle_to_quat([0, 1, 0], -1.4 + 1.1 * np.maximum(0.0, -np.sin(p))) for p in ph])
            elif motion_style == "wave":
                if slot == "spine_1":
                    return np.array([_axis_angle_to_quat([0, 0, 1], 0.08 * np.sin(p)) for p in ph])
                if slot == "left_upper_arm":
                    return np.array([_axis_angle_to_quat([0, 0, 1], -1.25) for _ in ph])
                if slot == "right_upper_arm":
                    return np.array([_axis_angle_to_quat([0, 0, 1], -0.65 + 0.15 * np.sin(2 * p)) for p in ph])
                if slot == "right_forearm":
                    return np.array([_axis_angle_to_quat([0, 0, 1], -0.95 + 0.35 * np.sin(2 * p)) for p in ph])
                if slot == "right_hand":
                    return np.array([_axis_angle_to_quat([1, 0, 0], 0.75 * np.sin(2 * p)) for p in ph])
                if slot == "left_thigh":
                    return np.array([_axis_angle_to_quat([1, 0, 0], -0.18 * np.maximum(0.0, np.sin(2 * p))) for p in ph])
                if slot == "right_thigh":
                    return np.array([_axis_angle_to_quat([1, 0, 0], -0.18 * np.maximum(0.0, np.sin(2 * p))) for p in ph])
                if slot == "left_shin":
                    return np.array([_axis_angle_to_quat([1, 0, 0], 0.28 * np.maximum(0.0, np.sin(2 * p))) for p in ph])
                if slot == "right_shin":
                    return np.array([_axis_angle_to_quat([1, 0, 0], 0.28 * np.maximum(0.0, np.sin(2 * p))) for p in ph])
            return None

        for j, (slot, parent_slot, _) in enumerate(joint_specs):
            dq_world_arr = _rot_curve(slot)
            if dq_world_arr is None:
                continue
            _, r_bind_loc = local_bind_trs[j]
            parent_idx = slot_to_jidx[parent_slot] if parent_slot else None
            q_p = _mat3_to_quat(world_rot[parent_idx]) if parent_idx is not None else np.array([0, 0, 0, 1.0])
            if parent_idx is None and spec.z_up_wrapper:
                q_p = _axis_angle_to_quat(np.array([1.0, 0.0, 0.0]), -0.5 * np.pi)
            q_p_inv = np.array([-q_p[0], -q_p[1], -q_p[2], q_p[3]])

            quats = []
            for dq_c in dq_world_arr:
                dq_w = _mat3_to_quat(yaw_mat @ _quat_to_mat3(dq_c) @ yaw_mat.T)
                dq_loc = _quat_mul(_quat_mul(q_p_inv, dq_w), q_p)
                qa = _quat_mul(dq_loc, r_bind_loc)
                quats.append(qa / np.linalg.norm(qa))
            q_arr = np.asarray(quats, dtype=np.float32)
            acc_r = builder.add_accessor(q_arr, accessor_type="VEC4", component_type=CT_FLOAT)
            samplers.append({"input": acc_time, "interpolation": "LINEAR", "output": acc_r})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": joint_node_offset + j, "path": "rotation"}})

        animations.append({"name": f"{spec.name}_{motion_style}", "samplers": samplers, "channels": channels})

    scene_roots = [0, 1] if has_wrapper else [0, joint_node_offset]
    doc: dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "bone-snap-sample-studio"},
        "scene": 0,
        "scenes": [{"nodes": scene_roots}],
        "nodes": nodes,
        "materials": [
            {
                "name": "ChassisMat",
                "pbrMetallicRoughness": {"baseColorFactor": primary_color, "metallicFactor": 0.25, "roughnessFactor": 0.42},
            },
            {
                "name": "JointMat",
                "pbrMetallicRoughness": {"baseColorFactor": accent_color, "metallicFactor": 0.65, "roughnessFactor": 0.32},
            },
            {
                "name": "VisorMat",
                "pbrMetallicRoughness": {"baseColorFactor": [0.05, 0.08, 0.12, 1.0], "metallicFactor": 0.1, "roughnessFactor": 0.2},
                "emissiveFactor": visor_color,
            },
        ],
        "meshes": [{"name": f"{spec.name}_Geo", "primitives": primitives}],
        "skins": [{"name": "Skeleton", "skeleton": joint_node_offset, "inverseBindMatrices": acc_ibm, "joints": [joint_node_offset + j for j in range(n_joints)]}],
    }
    if animations:
        doc["animations"] = animations
    return builder.pack_glb(doc)


def main() -> None:
    out_dir = ROOT / "frontend" / "public" / "samples"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 3 Source Animations (cyan/slate T-pose Runner)
    anim_strut = _build_stylized_bot(
        RigVariantSpec(name="CyberRunner_TPose", name_style="mixamo"),
        primary_color=[0.18, 0.72, 0.86, 1.0],
        accent_color=[0.14, 0.18, 0.24, 1.0],
        visor_color=[0.15, 0.95, 1.0],
        motion_style="strut",
    )
    anim_combat = _build_stylized_bot(
        RigVariantSpec(name="CyberRunner_Combat", name_style="mixamo"),
        primary_color=[0.18, 0.72, 0.86, 1.0],
        accent_color=[0.14, 0.18, 0.24, 1.0],
        visor_color=[0.15, 0.95, 1.0],
        motion_style="combat",
    )
    anim_wave = _build_stylized_bot(
        RigVariantSpec(name="CyberRunner_Wave", name_style="mixamo"),
        primary_color=[0.18, 0.72, 0.86, 1.0],
        accent_color=[0.14, 0.18, 0.24, 1.0],
        visor_color=[0.15, 0.95, 1.0],
        motion_style="wave",
    )

    # 3 Contrasting Target Humanoid Characters + 1 Non-Humanoid Arachnid Drone
    char_chibi = _build_stylized_bot(
        RigVariantSpec(
            name="MechChibi_45APose",
            name_style="rigify",
            arm_abduction_deg=45.0,
            leg_scale=0.56,
            shoulder_width_scale=1.32,
            spine_count=2,
        ),
        primary_color=[0.95, 0.58, 0.16, 1.0],
        accent_color=[0.16, 0.18, 0.22, 1.0],
        visor_color=[0.2, 0.95, 0.85],
    )
    char_unnamed = _build_stylized_bot(
        RigVariantSpec(
            name="Unnamed_ZUp_Dummy",
            name_style="unnamed",
            z_up_wrapper=True,
            spine_count=1,
            include_clavicles=False,
            include_twist_bones=True,
            arm_abduction_deg=35.0,
        ),
        primary_color=[0.22, 0.78, 0.54, 1.0],
        accent_color=[0.15, 0.20, 0.18, 1.0],
        visor_color=[0.98, 0.85, 0.25],
    )
    char_sentinel = _build_stylized_bot(
        RigVariantSpec(
            name="Sentinel_001_NegZ",
            name_style="vrm",
            armature_scale=0.01,
            facing_yaw_deg=180.0,
            arm_abduction_deg=25.0,
            leg_scale=1.12,
        ),
        primary_color=[0.52, 0.45, 0.92, 1.0],
        accent_color=[0.15, 0.15, 0.22, 1.0],
        visor_color=[1.0, 0.35, 0.65],
    )
    char_spider = _build_non_humanoid_spider_glb()

    # Pre-snapped default hero outputs (in-place loop so they run cleanly in card & hero!)
    default_snapped = bone_snap.retarget_bytes(
        anim_strut,
        char_chibi,
        config=bone_snap.RetargetConfig(root_motion_mode="in_place", ik_foot_lock=True),
    ).output_bytes

    run_forward_fbx = bone_snap.retarget_bytes(
        anim_strut,
        anim_strut,
        config=bone_snap.RetargetConfig(
            root_motion_mode="preserve",
            ik_foot_lock=False,
            rest_pose_align=False,
            output_format="fbx",
            normalize_scale=False,
            compress_tolerance=0.0,
        ),
    ).output_bytes
    # Also ensure clean clip inspection for Run_Forward.fbx
    bone_snap.inspect_rig(run_forward_fbx)

    sentinel_snapped = bone_snap.retarget_bytes(
        run_forward_fbx,
        char_sentinel,
        config=bone_snap.RetargetConfig(root_motion_mode="in_place", ik_foot_lock=True, output_format="glb"),
    ).output_bytes

    assets = {
        "anim_hero_strut.glb": anim_strut,
        "Run_Forward.fbx": run_forward_fbx,
        "anim_combat_ready.glb": anim_combat,
        "anim_wave_victory.glb": anim_wave,
        "char_mech_chibi.glb": char_chibi,
        "char_unnamed_zup.glb": char_unnamed,
        "char_sentinel_001.glb": char_sentinel,
        "char_arachnid_bot.glb": char_spider,
        "default_snapped.glb": default_snapped,
        "sentinel_snapped.glb": sentinel_snapped,
    }
    paths = []
    glb_paths = []
    total_kb = 0.0
    for fname, data in assets.items():
        p = out_dir / fname
        p.write_bytes(data)
        paths.append(str(p))
        if fname.endswith(".glb"):
            glb_paths.append(str(p))
        total_kb += len(data) / 1024.0
        print(f"Wrote {fname} ({len(data) / 1024.0:.1f} KB)")
    print(f"Total sample bundle size: {total_kb:.1f} KB")

    # Validate every generated sample .glb against official Khronos gltf-validator
    validator = ROOT / "tools" / "gltf_validator" / "validate.cjs"
    node_bin = shutil.which("node")
    if validator.exists() and node_bin and (ROOT / "tools" / "gltf_validator" / "node_modules").exists():
        proc = subprocess.run([node_bin, str(validator), *glb_paths], capture_output=True, text=True, check=False)
        report = json.loads(proc.stdout)
        assert proc.returncode == 0 and report["totalErrors"] == 0, proc.stdout
        print(f"Khronos gltf-validator: 0 errors across all {len(glb_paths)} sample .glb files!")


if __name__ == "__main__":
    main()
