"""Slice 3A kinematic chain solvers: A/T-pose rest alignment, N-to-M spine, clavicle, and twist roll."""

from __future__ import annotations

import numpy as np

from .math3d import (
    mat3_to_quat,
    polar_pure_rotation,
    quat_angle_deg,
    quat_geodesic_power,
    quat_mul,
    quat_shortest_arc,
    quat_to_mat3,
    swing_twist_decompose,
)
from .types import CanonicalBone, MappingPlan, RetargetConfig, Skeleton

# Pairs (joint_slot, child_slot_defining_segment_dir) eligible for limb A/T-pose alignment
_LIMB_SEGMENT_DEFS: tuple[tuple[CanonicalBone, CanonicalBone], ...] = (
    (CanonicalBone.LEFT_CLAVICLE, CanonicalBone.LEFT_UPPER_ARM),
    (CanonicalBone.LEFT_UPPER_ARM, CanonicalBone.LEFT_FOREARM),
    (CanonicalBone.LEFT_FOREARM, CanonicalBone.LEFT_HAND),
    (CanonicalBone.RIGHT_CLAVICLE, CanonicalBone.RIGHT_UPPER_ARM),
    (CanonicalBone.RIGHT_UPPER_ARM, CanonicalBone.RIGHT_FOREARM),
    (CanonicalBone.RIGHT_FOREARM, CanonicalBone.RIGHT_HAND),
    (CanonicalBone.LEFT_THIGH, CanonicalBone.LEFT_SHIN),
    (CanonicalBone.LEFT_SHIN, CanonicalBone.LEFT_FOOT),
    (CanonicalBone.RIGHT_THIGH, CanonicalBone.RIGHT_SHIN),
    (CanonicalBone.RIGHT_SHIN, CanonicalBone.RIGHT_FOOT),
)

# Terminal & secondary children inheriting parent alignment
_INHERITED_ALIGN_PARENTS: tuple[tuple[CanonicalBone, CanonicalBone], ...] = (
    (CanonicalBone.LEFT_HAND, CanonicalBone.LEFT_FOREARM),
    (CanonicalBone.RIGHT_HAND, CanonicalBone.RIGHT_FOREARM),
    (CanonicalBone.LEFT_FOOT, CanonicalBone.LEFT_SHIN),
    (CanonicalBone.RIGHT_FOOT, CanonicalBone.RIGHT_SHIN),
    (CanonicalBone.LEFT_TOES, CanonicalBone.LEFT_FOOT),
    (CanonicalBone.RIGHT_TOES, CanonicalBone.RIGHT_FOOT),
    (CanonicalBone.LEFT_UPPER_ARM_TWIST, CanonicalBone.LEFT_UPPER_ARM),
    (CanonicalBone.LEFT_FOREARM_TWIST, CanonicalBone.LEFT_FOREARM),
    (CanonicalBone.RIGHT_UPPER_ARM_TWIST, CanonicalBone.RIGHT_UPPER_ARM),
    (CanonicalBone.RIGHT_FOREARM_TWIST, CanonicalBone.RIGHT_FOREARM),
    (CanonicalBone.LEFT_THIGH_TWIST, CanonicalBone.LEFT_THIGH),
    (CanonicalBone.LEFT_SHIN_TWIST, CanonicalBone.LEFT_SHIN),
    (CanonicalBone.RIGHT_THIGH_TWIST, CanonicalBone.RIGHT_THIGH),
    (CanonicalBone.RIGHT_SHIN_TWIST, CanonicalBone.RIGHT_SHIN),
)

_SPINE_SLOTS_ORDER: tuple[CanonicalBone, ...] = (
    CanonicalBone.SPINE,
    CanonicalBone.SPINE_1,
    CanonicalBone.SPINE_2,
    CanonicalBone.CHEST,
    CanonicalBone.UPPER_CHEST,
)


def extract_slot_maps(
    plan: MappingPlan,
) -> tuple[dict[int, int], dict[CanonicalBone, int], dict[CanonicalBone, int]]:
    """Return (tgt_node->src_node, tgt_slot->tgt_node, src_slot->src_node) from MappingPlan."""
    node_mapping: dict[int, int] = {}
    tgt_slot_to_node: dict[CanonicalBone, int] = dict(plan.target_slot_to_node)
    src_slot_to_node: dict[CanonicalBone, int] = dict(plan.source_slot_to_node)

    for entry in plan.entries:
        if entry.canonical_slot is not None and entry.canonical_slot not in tgt_slot_to_node:
            tgt_slot_to_node[entry.canonical_slot] = entry.target_node_index
        if entry.source_node_index is not None:
            node_mapping[entry.target_node_index] = entry.source_node_index
            if entry.canonical_slot is not None and entry.canonical_slot not in src_slot_to_node:
                src_slot_to_node[entry.canonical_slot] = entry.source_node_index

    return node_mapping, tgt_slot_to_node, src_slot_to_node


def compute_limb_pose_alignment(
    src_skel: Skeleton,
    tgt_skel: Skeleton,
    src_slot_to_node: dict[CanonicalBone, int],
    tgt_slot_to_node: dict[CanonicalBone, int],
    node_mapping: dict[int, int],
) -> tuple[dict[int, np.ndarray], dict[str, float]]:
    """Compute canonical-space limb-only A/T-pose alignment matrices (S2A).

    Returns ``(align_world_mats, rest_pose_deltas_deg)`` keyed by target node index
    and target bone name respectively. Terminal hands/feet/toes inherit parent alignment.
    """
    align_world: dict[int, np.ndarray] = {}
    deltas_deg: dict[str, float] = {}
    align_by_slot: dict[CanonicalBone, np.ndarray] = {}

    r_src_canon = src_skel.canonical_frame_rotation
    r_tgt_canon = tgt_skel.canonical_frame_rotation

    for seg_slot, child_slot in _LIMB_SEGMENT_DEFS:
        t_node = tgt_slot_to_node.get(seg_slot)
        t_child = tgt_slot_to_node.get(child_slot)
        if t_node is None or t_child is None:
            continue
        s_node = node_mapping.get(t_node, src_slot_to_node.get(seg_slot))
        s_child = node_mapping.get(t_child, src_slot_to_node.get(child_slot))
        if s_node is None or s_child is None:
            continue

        d_tgt_world = (
            tgt_skel.joint_by_node[t_child].bind_world_matrix[:3, 3]
            - tgt_skel.joint_by_node[t_node].bind_world_matrix[:3, 3]
        )
        d_src_world = (
            src_skel.joint_by_node[s_child].bind_world_matrix[:3, 3]
            - src_skel.joint_by_node[s_node].bind_world_matrix[:3, 3]
        )
        if np.linalg.norm(d_tgt_world) < 1e-5 or np.linalg.norm(d_src_world) < 1e-5:
            continue

        d_tgt_canon = r_tgt_canon @ d_tgt_world
        d_src_canon = r_src_canon @ d_src_world
        q_align_canon = quat_shortest_arc(d_tgt_canon, d_src_canon)
        ang_deg = float(quat_angle_deg(np.array([0.0, 0.0, 0.0, 1.0]), q_align_canon))

        m_align_world = r_tgt_canon.T @ quat_to_mat3(q_align_canon) @ r_tgt_canon
        align_by_slot[seg_slot] = m_align_world
        align_world[t_node] = m_align_world
        if ang_deg > 0.25:
            deltas_deg[tgt_skel.joint_by_node[t_node].name] = round(ang_deg, 2)

    # Propagate alignment cleanly down to hands, feet, toes, twist helpers, and fingers
    for term_slot, parent_slot in _INHERITED_ALIGN_PARENTS:
        t_node = tgt_slot_to_node.get(term_slot)
        if t_node is not None and parent_slot in align_by_slot:
            align_by_slot[term_slot] = align_by_slot[parent_slot]
            align_world[t_node] = align_by_slot[parent_slot]

    for side in ("left", "right"):
        hand_slot = CanonicalBone(f"{side}_hand")
        if hand_slot in align_by_slot:
            for finger in ("thumb", "index", "middle", "ring", "pinky"):
                for seg in (1, 2, 3):
                    f_slot = CanonicalBone(f"{side}_{finger}_{seg}")
                    t_node = tgt_slot_to_node.get(f_slot)
                    if t_node is not None:
                        align_world[t_node] = align_by_slot[hand_slot]

    return align_world, deltas_deg


def _ordered_spine_nodes(
    skel: Skeleton,
    slot_to_node: dict[CanonicalBone, int],
) -> list[int]:
    """Collect unique spine-chain nodes ordered bottom-to-top."""
    seen: set[int] = set()
    nodes: list[int] = []
    for slot in _SPINE_SLOTS_ORDER:
        n = slot_to_node.get(slot)
        if n is not None and n not in seen:
            seen.add(n)
            nodes.append(n)
    # Sort bottom-to-top in canonical height so ordering is always pelvis -> chest
    nodes.sort(key=lambda idx: float(skel.joint_by_node[idx].canonical_pos[1]))
    return nodes


def apply_ntom_spine_chain(
    desired_world_lin: dict[int, np.ndarray],
    src_world: np.ndarray,
    src_skel: Skeleton,
    tgt_skel: Skeleton,
    src_slot_to_node: dict[CanonicalBone, int],
    tgt_slot_to_node: dict[CanonicalBone, int],
    node_mapping: dict[int, int],
) -> None:
    """Redistribute N-bone source spine curl cumulatively across M-bone target spine."""
    src_spine = _ordered_spine_nodes(src_skel, src_slot_to_node)
    tgt_spine = _ordered_spine_nodes(tgt_skel, tgt_slot_to_node)
    if not src_spine or not tgt_spine or len(src_spine) == len(tgt_spine):
        return

    src_hips = src_slot_to_node.get(CanonicalBone.HIPS, src_skel.root_joint_index)
    tgt_hips = tgt_slot_to_node.get(CanonicalBone.HIPS, tgt_skel.root_joint_index)

    # Source hips & tip world deltas
    s_hips_bind = src_skel.joint_by_node[src_hips].bind_world_matrix[:3, :3]
    delta_s_hips = polar_pure_rotation(src_world[:, src_hips, :3, :3] @ np.linalg.inv(s_hips_bind))
    src_tip = src_spine[-1]
    s_tip_bind = src_skel.joint_by_node[src_tip].bind_world_matrix[:3, :3]
    delta_s_tip = polar_pure_rotation(src_world[:, src_tip, :3, :3] @ np.linalg.inv(s_tip_bind))

    # Relative spine bend above hips, transferred to target canonical frame
    delta_rel_src = np.swapaxes(delta_s_hips, -1, -2) @ delta_s_tip
    r_src_c = src_skel.canonical_frame_rotation
    r_tgt_c = tgt_skel.canonical_frame_rotation
    delta_rel_tgt = r_tgt_c.T @ (r_src_c @ delta_rel_src @ r_src_c.T) @ r_tgt_c
    q_rel_tgt = mat3_to_quat(delta_rel_tgt)

    # Target hips animated delta
    t_hips_bind = tgt_skel.joint_by_node[tgt_hips].bind_world_matrix[:3, :3]
    if tgt_hips in desired_world_lin:
        delta_t_hips = polar_pure_rotation(desired_world_lin[tgt_hips] @ np.linalg.inv(t_hips_bind))
    else:
        s_h_mapped = node_mapping.get(tgt_hips, src_hips)
        s_hb = src_skel.joint_by_node[s_h_mapped].bind_world_matrix[:3, :3]
        d_sh = polar_pure_rotation(src_world[:, s_h_mapped, :3, :3] @ np.linalg.inv(s_hb))
        delta_t_hips = r_tgt_c.T @ (r_src_c @ d_sh @ r_src_c.T) @ r_tgt_c

    m_cnt = len(tgt_spine)
    for m_idx, tgt_node in enumerate(tgt_spine):
        cum_weight = float(m_idx + 1) / float(m_cnt)
        q_cum = quat_geodesic_power(q_rel_tgt, cum_weight)
        delta_cum_world = delta_t_hips @ quat_to_mat3(q_cum)
        t_bind = tgt_skel.joint_by_node[tgt_node].bind_world_matrix[:3, :3]
        desired_world_lin[tgt_node] = delta_cum_world @ t_bind


def apply_clavicle_carryover(
    desired_world_lin: dict[int, np.ndarray],
    src_world: np.ndarray,
    src_skel: Skeleton,
    tgt_skel: Skeleton,
    src_slot_to_node: dict[CanonicalBone, int],
    tgt_slot_to_node: dict[CanonicalBone, int],
    node_mapping: dict[int, int],
    carryover: float,
) -> None:
    """Blend clavicle shrug carryover when Source has a clavicle and Target does not."""
    if carryover >= 0.999:
        return
    r_src_c = src_skel.canonical_frame_rotation
    r_tgt_c = tgt_skel.canonical_frame_rotation

    src_chest = (
        src_slot_to_node.get(CanonicalBone.UPPER_CHEST)
        or src_slot_to_node.get(CanonicalBone.CHEST)
        or src_slot_to_node.get(CanonicalBone.SPINE_2)
        or src_slot_to_node.get(CanonicalBone.SPINE)
    )
    tgt_chest = (
        tgt_slot_to_node.get(CanonicalBone.UPPER_CHEST)
        or tgt_slot_to_node.get(CanonicalBone.CHEST)
        or tgt_slot_to_node.get(CanonicalBone.SPINE_2)
        or tgt_slot_to_node.get(CanonicalBone.SPINE)
    )
    if src_chest is None or tgt_chest is None:
        return
    s_ch_bind = src_skel.joint_by_node[src_chest].bind_world_matrix[:3, :3]
    delta_s_chest = polar_pure_rotation(src_world[:, src_chest, :3, :3] @ np.linalg.inv(s_ch_bind))
    t_ch_bind = tgt_skel.joint_by_node[tgt_chest].bind_world_matrix[:3, :3]
    delta_t_chest = (
        polar_pure_rotation(desired_world_lin[tgt_chest] @ np.linalg.inv(t_ch_bind))
        if tgt_chest in desired_world_lin
        else np.broadcast_to(np.eye(3, dtype=np.float64), delta_s_chest.shape)
    )

    for side in ("left", "right"):
        clav_slot = CanonicalBone(f"{side}_clavicle")
        ua_slot = CanonicalBone(f"{side}_upper_arm")
        if clav_slot in tgt_slot_to_node or ua_slot not in tgt_slot_to_node:
            continue
        src_clav = src_slot_to_node.get(clav_slot)
        tgt_ua = tgt_slot_to_node[ua_slot]
        if src_clav is None or tgt_ua not in desired_world_lin:
            continue

        s_cl_bind = src_skel.joint_by_node[src_clav].bind_world_matrix[:3, :3]
        delta_s_clav = polar_pure_rotation(src_world[:, src_clav, :3, :3] @ np.linalg.inv(s_cl_bind))
        # Relative clavicle shrug in source chest frame -> scale down (1 - carryover) in target chest frame
        clav_rel_src = np.swapaxes(delta_s_chest, -1, -2) @ delta_s_clav
        clav_rel_tgt = r_tgt_c.T @ (r_src_c @ clav_rel_src @ r_src_c.T) @ r_tgt_c
        q_clav_tgt = mat3_to_quat(clav_rel_tgt)
        q_remove = quat_geodesic_power(q_clav_tgt, -(1.0 - float(np.clip(carryover, 0.0, 1.0))))
        m_remove_world = delta_t_chest @ quat_to_mat3(q_remove) @ np.swapaxes(delta_t_chest, -1, -2)
        desired_world_lin[tgt_ua] = m_remove_world @ desired_world_lin[tgt_ua]
    _ = node_mapping


def apply_twist_distribution(
    desired_world_lin: dict[int, np.ndarray],
    tgt_skel: Skeleton,
    tgt_slot_to_node: dict[CanonicalBone, int],
    node_mapping: dict[int, int],
    twist_distribution: float,
) -> None:
    """Distribute longitudinal roll via swing-twist onto unmapped forearm/upperarm/thigh/shin twist bones."""
    beta = float(np.clip(twist_distribution, 0.0, 1.0))
    if beta <= 1e-6:
        return

    twist_specs = (
        (CanonicalBone.LEFT_FOREARM, CanonicalBone.LEFT_FOREARM_TWIST, CanonicalBone.LEFT_HAND, False),
        (CanonicalBone.RIGHT_FOREARM, CanonicalBone.RIGHT_FOREARM_TWIST, CanonicalBone.RIGHT_HAND, False),
        (CanonicalBone.LEFT_UPPER_ARM, CanonicalBone.LEFT_UPPER_ARM_TWIST, CanonicalBone.LEFT_FOREARM, True),
        (CanonicalBone.RIGHT_UPPER_ARM, CanonicalBone.RIGHT_UPPER_ARM_TWIST, CanonicalBone.RIGHT_FOREARM, True),
        (CanonicalBone.LEFT_THIGH, CanonicalBone.LEFT_THIGH_TWIST, CanonicalBone.LEFT_SHIN, True),
        (CanonicalBone.RIGHT_THIGH, CanonicalBone.RIGHT_THIGH_TWIST, CanonicalBone.RIGHT_SHIN, True),
        (CanonicalBone.LEFT_SHIN, CanonicalBone.LEFT_SHIN_TWIST, CanonicalBone.LEFT_FOOT, False),
        (CanonicalBone.RIGHT_SHIN, CanonicalBone.RIGHT_SHIN_TWIST, CanonicalBone.RIGHT_FOOT, False),
    )

    for parent_slot, twist_slot, child_slot, split_parent_roll in twist_specs:
        p_node = tgt_slot_to_node.get(parent_slot)
        tw_node = tgt_slot_to_node.get(twist_slot)
        c_node = tgt_slot_to_node.get(child_slot)
        if p_node is None or tw_node is None or c_node is None:
            continue
        # Preserve direct 1-to-1 source twist animation when the source already has that twist bone
        if tw_node in node_mapping:
            continue
        if p_node not in desired_world_lin or c_node not in desired_world_lin:
            continue

        p_bind = tgt_skel.joint_by_node[p_node].bind_world_matrix
        tw_bind = tgt_skel.joint_by_node[tw_node].bind_world_matrix
        c_bind = tgt_skel.joint_by_node[c_node].bind_world_matrix
        p_rot_bind = polar_pure_rotation(p_bind[:3, :3])
        c_rot_bind = polar_pure_rotation(c_bind[:3, :3])

        bone_vec_world = c_bind[:3, 3] - p_bind[:3, 3]
        if np.linalg.norm(bone_vec_world) < 1e-5:
            continue
        axis_p_local = p_rot_bind.T @ (bone_vec_world / np.linalg.norm(bone_vec_world))

        r_p_des = polar_pure_rotation(desired_world_lin[p_node])
        r_c_des = polar_pure_rotation(desired_world_lin[c_node])
        rel_p_to_tw = np.linalg.inv(p_bind[:3, :3]) @ tw_bind[:3, :3]

        if split_parent_roll:
            delta_p_local = p_rot_bind.T @ r_p_des
            q_swing, q_twist = swing_twist_decompose(mat3_to_quat(delta_p_local), axis_p_local)
            q_parent_keep = quat_mul(q_swing, quat_geodesic_power(q_twist, 1.0 - beta))
            desired_world_lin[p_node] = p_rot_bind @ quat_to_mat3(q_parent_keep) @ (
                p_rot_bind.T @ p_bind[:3, :3]
            )
            desired_world_lin[tw_node] = desired_world_lin[p_node] @ rel_p_to_tw
        else:
            q_rel_anim = mat3_to_quat(np.swapaxes(r_p_des, -1, -2) @ r_c_des)
            q_rel_bind = mat3_to_quat(p_rot_bind.T @ c_rot_bind)
            q_wrist_local = quat_mul(
                q_rel_anim,
                np.array([-q_rel_bind[0], -q_rel_bind[1], -q_rel_bind[2], q_rel_bind[3]]),
            )
            _, q_twist = swing_twist_decompose(q_wrist_local, axis_p_local)
            m_tw_world = r_p_des @ quat_to_mat3(quat_geodesic_power(q_twist, beta)) @ np.swapaxes(r_p_des, -1, -2)
            desired_world_lin[tw_node] = m_tw_world @ desired_world_lin[p_node] @ rel_p_to_tw
