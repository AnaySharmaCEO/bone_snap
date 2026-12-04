"""Slice 3C analytical 2-bone leg IK, foot-contact stance locking, and slide telemetry."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .math3d import (
    mat3_to_quat,
    polar_pure_rotation,
    quat_mul,
    quat_normalize,
    quat_shortest_arc,
    quat_to_mat3,
    trs_to_mat4,
    unwrap_quat_hemisphere,
)
from .skeleton import SceneGraphData
from .types import CanonicalBone, RetargetConfig, Skeleton


@dataclass
class FootIKMetrics:
    """Quantitative stance contact and foot-sliding measurements."""

    foot_slide_before_cm_s: float
    foot_slide_after_cm_s: float
    ik_saturation_pct: float
    foot_contact_frames: dict[str, list[bool]]


def _hermite_smoothstep(u: np.ndarray) -> np.ndarray:
    c = np.clip(u, 0.0, 1.0)
    return c * c * (3.0 - 2.0 * c)


def _detect_stance_weights(
    foot_pos: np.ndarray,
    times: np.ndarray,
    leg_length_m: float,
    up_axis_world: np.ndarray,
    hips_pos: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Detect ground stance masks (T,) and smooth Hermite lock weights [0, 1]."""
    t_len = len(times)
    if t_len < 3 or leg_length_m < 1e-4:
        return np.zeros(t_len, dtype=bool), np.zeros(t_len, dtype=np.float64)

    heights = foot_pos @ up_axis_world
    min_h = float(np.percentile(heights, 5))
    h_thresh = min_h + 0.075 * leg_length_m

    dt = np.maximum(np.gradient(times), 1e-4)
    vel = np.gradient(foot_pos, axis=0) / dt[:, None]
    vel_vert = (vel @ up_axis_world)[:, None] * up_axis_world[None, :]
    horiz_speed = np.linalg.norm(vel - vel_vert, axis=-1)

    # Check if clip itself is static or treadmill-in-place (proportional to leg_length_m for 0.02m..500m rigs)
    if float(np.ptp(heights)) < 0.015 * leg_length_m and float(np.max(horiz_speed)) < 0.08 * leg_length_m:
        return np.zeros(t_len, dtype=bool), np.zeros(t_len, dtype=np.float64)

    in_place_src = False
    if hips_pos is not None:
        h_vert = (hips_pos @ up_axis_world)[:, None] * up_axis_world[None, :]
        hips_xz = hips_pos - h_vert
        if float(np.max(np.ptp(hips_xz, axis=0))) < 0.05 * leg_length_m:
            in_place_src = True

    if in_place_src:
        # In treadmill clips, stance phase is the low-height half where foot moves backward
        raw = heights <= h_thresh
    else:
        min_v = float(np.percentile(horiz_speed, 10))
        v_thresh = max(0.32 * leg_length_m, min_v + 0.16 * leg_length_m, 0.06 * leg_length_m)
        raw = (heights <= h_thresh) & (horiz_speed <= v_thresh)

    # Hysteresis: fill 1-frame gaps and drop isolated 1-frame spikes
    stance = raw.copy()
    for t in range(1, t_len - 1):
        if raw[t - 1] and raw[t + 1]:
            stance[t] = True
        elif not raw[t - 1] and not raw[t + 1]:
            stance[t] = False

    # Smooth plant transition weights per contiguous stance block so interior reaches 1.0
    weights = np.zeros(t_len, dtype=np.float64)
    idx = 0
    while idx < t_len:
        if not stance[idx]:
            idx += 1
            continue
        end = idx
        while end + 1 < t_len and stance[end + 1]:
            end += 1
        blk_len = end - idx + 1
        ramp = min(2, (blk_len - 1) // 2)
        for k in range(idx, end + 1):
            if ramp == 0:
                weights[k] = 1.0
            else:
                edge_dist = min(k - idx + 1, end - k + 1)
                if edge_dist <= ramp:
                    weights[k] = float(_hermite_smoothstep(np.array(edge_dist / (ramp + 1))))
                else:
                    weights[k] = 1.0
        idx = end + 1
    return stance, weights


def _solve_analytical_two_bone(
    h_pos: np.ndarray,
    k_fk: np.ndarray,
    a_fk: np.ndarray,
    goal: np.ndarray,
    l1: float,
    l2: float,
    fwd_pole_world: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, bool]:
    """Solve single-frame analytical 2-bone IK returning (K_ik, A_ik, saturated)."""
    to_goal = goal - h_pos
    dist_raw = float(np.linalg.norm(to_goal))
    if dist_raw < 1e-7:
        return k_fk.copy(), a_fk.copy(), False

    d_max = 0.995 * (l1 + l2)
    d_min = max(abs(l1 - l2) + 1e-4, 0.05 * (l1 + l2))
    saturated = dist_raw > d_max
    d = float(np.clip(dist_raw, d_min, d_max))
    u_goal = to_goal / dist_raw
    a_ik = h_pos + d * u_goal

    # Safe pole direction: blend FK knee bend with canonical forward pole to prevent 0/0 NaNs
    v_ha_fk = a_fk - h_pos
    ha_norm = float(np.linalg.norm(v_ha_fk))
    b_fk = np.zeros(3, dtype=np.float64)
    if ha_norm > 1e-6:
        u_ha = v_ha_fk / ha_norm
        b_fk = (k_fk - h_pos) - float(np.dot(k_fk - h_pos, u_ha)) * u_ha
    b_fk_len = float(np.linalg.norm(b_fk))

    b_fwd = fwd_pole_world - float(np.dot(fwd_pole_world, u_goal)) * u_goal
    b_fwd_len = float(np.linalg.norm(b_fwd))
    if b_fwd_len > 1e-6:
        b_fwd /= b_fwd_len
    else:
        ortho = np.cross(u_goal, np.array([1.0, 0.0, 0.0]))
        if np.linalg.norm(ortho) < 1e-3:
            ortho = np.cross(u_goal, np.array([0.0, 1.0, 0.0]))
        b_fwd = ortho / np.maximum(np.linalg.norm(ortho), 1e-12)

    b_fk_proj = b_fk - float(np.dot(b_fk, u_goal)) * u_goal
    b_fk_proj_len = float(np.linalg.norm(b_fk_proj))
    if b_fk_proj_len > 1e-6:
        b_fk_dir = b_fk_proj / b_fk_proj_len
    else:
        b_fk_dir = b_fwd

    fwd_blend = float(np.clip(1.0 - b_fk_len / max(0.04 * (l1 + l2), 1e-4), 0.05, 1.0))
    pole_vec = (1.0 - fwd_blend) * b_fk_dir + fwd_blend * b_fwd
    pole_len = float(np.linalg.norm(pole_vec))
    pole_dir = pole_vec / pole_len if pole_len > 1e-6 else b_fwd

    cos_alpha = float(np.clip((l1 * l1 + d * d - l2 * l2) / max(2.0 * l1 * d, 1e-8), -1.0, 1.0))
    sin_alpha = float(np.sqrt(max(0.0, 1.0 - cos_alpha * cos_alpha)))
    k_ik = h_pos + l1 * (cos_alpha * u_goal + sin_alpha * pole_dir)
    return k_ik, a_ik, saturated


def _stance_slide_cm_s(foot_pos: np.ndarray, times: np.ndarray, stance: np.ndarray, up_vec: np.ndarray) -> float:
    if len(times) < 2 or not np.any(stance):
        return 0.0
    pair_mask = stance[:-1] & stance[1:]
    if not np.any(pair_mask):
        return 0.0
    dt = np.maximum(np.diff(times), 1e-4)[pair_mask]
    dp = np.diff(foot_pos, axis=0)[pair_mask]
    dp_v = (dp @ up_vec)[:, None] * up_vec[None, :]
    h_speed = np.linalg.norm(dp - dp_v, axis=-1) / dt
    return float(np.mean(h_speed) * 100.0)


def _rebuild_world_from_local(
    graph: SceneGraphData,
    tgt_world: np.ndarray,
    rot_tracks: dict[int, np.ndarray],
    trans_tracks: dict[int, np.ndarray],
    dirty_rest_locals: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]],
) -> np.ndarray:
    """Recompute (T, N, 4, 4) target world matrices from current rot_tracks/trans_tracks."""
    t_len = tgt_world.shape[0]
    out = np.zeros_like(tgt_world)
    for node_idx in graph.topo_order:
        if node_idx in trans_tracks:
            t_v = trans_tracks[node_idx]
        elif node_idx in dirty_rest_locals:
            t_v = np.broadcast_to(dirty_rest_locals[node_idx][0], (t_len, 3))
        else:
            t_v = np.broadcast_to(graph.local_trs[node_idx].translation, (t_len, 3))

        if node_idx in rot_tracks:
            q_v = rot_tracks[node_idx]
        elif node_idx in dirty_rest_locals:
            q_v = np.broadcast_to(dirty_rest_locals[node_idx][1], (t_len, 4))
        else:
            q_v = np.broadcast_to(graph.local_trs[node_idx].rotation, (t_len, 4))

        s_v = np.broadcast_to(
            dirty_rest_locals[node_idx][2] if node_idx in dirty_rest_locals else graph.local_trs[node_idx].scale,
            (t_len, 3),
        )
        m_loc = trs_to_mat4(t_v, q_v, s_v)
        parent = graph.parent_of[node_idx]
        out[:, node_idx] = m_loc if parent is None else out[:, parent] @ m_loc
    return out


def apply_foot_lock_ik(
    times: np.ndarray,
    rot_tracks: dict[int, np.ndarray],
    trans_tracks: dict[int, np.ndarray],
    tgt_world: np.ndarray,
    tgt_graph: SceneGraphData,
    tgt_skel: Skeleton,
    tgt_slot_to_node: dict[CanonicalBone, int],
    src_world: np.ndarray | None,
    src_skel: Skeleton,
    src_slot_to_node: dict[CanonicalBone, int],
    config: RetargetConfig,
    dirty_rest_locals: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]] | None = None,
) -> FootIKMetrics:
    """Apply contact-aware analytical 2-bone leg IK and return real foot-sliding telemetry."""
    t_len = len(times)
    rest_locals = dirty_rest_locals or {}
    empty_metrics = FootIKMetrics(0.0, 0.0, 0.0, {"left": [False] * t_len, "right": [False] * t_len})

    if t_len < 3:
        return empty_metrics

    r_tgt_c = tgt_skel.canonical_frame_rotation
    up_world = r_tgt_c[1]
    fwd_world_base = r_tgt_c[2]

    tgt_hips = tgt_slot_to_node.get(CanonicalBone.HIPS, tgt_skel.root_joint_index)
    hips_bind_rot = polar_pure_rotation(tgt_skel.joint_by_node[tgt_hips].bind_world_matrix[:3, :3])
    hips_anim_rot = polar_pure_rotation(tgt_world[:, tgt_hips, :3, :3])
    hips_delta = hips_anim_rot @ np.swapaxes(hips_bind_rot, -1, -2)

    contact_frames: dict[str, list[bool]] = {}
    before_slides: list[float] = []
    after_slides: list[float] = []
    sat_count = 0
    total_ik_checks = 0

    world_curr = tgt_world.copy()
    is_in_place = config.root_motion_mode in ("in_place", "none")

    # First pass: collect stance weights & anchor goals for both legs so hips can yield vertically if over-stretched
    leg_plans: list[tuple[str, int, int, int, float, float, np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = []
    hips_drop_y = np.zeros(t_len, dtype=np.float64)

    for side in ("left", "right"):
        hip_n = tgt_slot_to_node.get(CanonicalBone(f"{side}_thigh"))
        knee_n = tgt_slot_to_node.get(CanonicalBone(f"{side}_shin"))
        ankle_n = tgt_slot_to_node.get(CanonicalBone(f"{side}_foot"))
        if hip_n is None or knee_n is None or ankle_n is None:
            contact_frames[side] = [False] * t_len
            continue

        h_bind = tgt_skel.joint_by_node[hip_n].bind_world_matrix[:3, 3]
        k_bind = tgt_skel.joint_by_node[knee_n].bind_world_matrix[:3, 3]
        a_bind = tgt_skel.joint_by_node[ankle_n].bind_world_matrix[:3, 3]
        l1 = float(np.linalg.norm(k_bind - h_bind))
        l2 = float(np.linalg.norm(a_bind - k_bind))
        if l1 < 1e-4 or l2 < 1e-4:
            contact_frames[side] = [False] * t_len
            continue

        a_fk_pos = world_curr[:, ankle_n, :3, 3].copy()
        s_ankle_n = src_slot_to_node.get(CanonicalBone(f"{side}_foot"))
        s_hips_n = src_slot_to_node.get(CanonicalBone.HIPS, src_skel.root_joint_index)
        if src_world is not None and s_ankle_n is not None:
            src_a_pos = src_world[:, s_ankle_n, :3, 3]
            src_h_pos = src_world[:, s_hips_n, :3, 3]
            stance, weights = _detect_stance_weights(
                src_a_pos, times, src_skel.leg_length_m, src_skel.canonical_frame_rotation[1], src_h_pos
            )
        else:
            stance, weights = _detect_stance_weights(
                a_fk_pos, times, tgt_skel.leg_length_m, up_world, world_curr[:, tgt_hips, :3, 3]
            )

        contact_frames[side] = [bool(x) for x in stance]
        if not np.any(stance):
            continue

        before_slides.append(_stance_slide_cm_s(a_fk_pos, times, stance, up_world))
        y_rest_ankle = float(a_bind @ up_world)
        goals = a_fk_pos.copy()

        t_idx = 0
        while t_idx < t_len:
            if not stance[t_idx]:
                t_idx += 1
                continue
            t_end = t_idx
            while t_end + 1 < t_len and stance[t_end + 1]:
                t_end += 1

            anchor = a_fk_pos[t_idx].copy()
            cur_y = float(anchor @ up_world)
            if cur_y < y_rest_ankle:
                anchor += (y_rest_ankle - cur_y) * up_world

            for k in range(t_idx, t_end + 1):
                w = float(weights[k])
                if is_in_place:
                    fk_y = float(a_fk_pos[k] @ up_world)
                    target_y = max(y_rest_ankle, float(anchor @ up_world))
                    locked = a_fk_pos[k] + (target_y - fk_y) * up_world
                else:
                    locked = anchor
                goals[k] = (1.0 - w) * a_fk_pos[k] + w * locked
            t_idx = t_end + 1

        # Compute minimum downward hips adjustment needed so stance leg can reach goal without popping
        h_fk_pos = world_curr[:, hip_n, :3, 3]
        max_reach = 0.99 * (l1 + l2)
        for t in range(t_len):
            if weights[t] <= 1e-4:
                continue
            diff = goals[t] - h_fk_pos[t]
            horiz = diff - float(np.dot(diff, up_world)) * up_world
            horiz_sq = float(np.dot(horiz, horiz))
            vert_dist = float(-np.dot(diff, up_world))
            if horiz_sq < max_reach * max_reach and vert_dist > 0.0:
                allowed_vert = float(np.sqrt(max(0.0, max_reach * max_reach - horiz_sq)))
                if vert_dist > allowed_vert:
                    need_drop = min(vert_dist - allowed_vert, 0.20 * (l1 + l2))
                    hips_drop_y[t] = max(hips_drop_y[t], need_drop * float(weights[t]))

        leg_plans.append((side, hip_n, knee_n, ankle_n, l1, l2, stance, weights, goals, a_bind))

    # Apply smooth stance hip-drop into hips translation track when legs reach max extension
    if np.any(hips_drop_y > 1e-5) and tgt_hips in trans_tracks:
        hips_parent = tgt_graph.parent_of[tgt_hips]
        drop_world = -hips_drop_y[:, None] * up_world[None, :]
        if hips_parent is None:
            trans_tracks[tgt_hips] = trans_tracks[tgt_hips] + drop_world
        else:
            p_inv_lin = np.linalg.inv(world_curr[:, hips_parent, :3, :3])
            trans_tracks[tgt_hips] = trans_tracks[tgt_hips] + np.einsum("tij,tj->ti", p_inv_lin, drop_world)
        world_curr = _rebuild_world_from_local(tgt_graph, world_curr, rot_tracks, trans_tracks, rest_locals)

    for _, hip_n, knee_n, ankle_n, l1, l2, stance, weights, goals, a_bind in leg_plans:
        a_fk_pos = world_curr[:, ankle_n, :3, 3].copy()
        k_fk_pos = world_curr[:, knee_n, :3, 3].copy()
        h_fk_pos = world_curr[:, hip_n, :3, 3].copy()
        y_rest_ankle = float(a_bind @ up_world)

        # Solve 2-bone leg IK per frame using exact linear world matrix updates (mirror-safe)
        hip_parent = tgt_graph.parent_of[hip_n]
        s_th = rest_locals[hip_n][2] if hip_n in rest_locals else tgt_graph.local_trs[hip_n].scale
        s_sh = rest_locals[knee_n][2] if knee_n in rest_locals else tgt_graph.local_trs[knee_n].scale
        s_ft = rest_locals[ankle_n][2] if ankle_n in rest_locals else tgt_graph.local_trs[ankle_n].scale
        inv_s_th = np.diag(1.0 / np.where(np.abs(s_th) > 1e-9, s_th, 1.0))
        inv_s_sh = np.diag(1.0 / np.where(np.abs(s_sh) > 1e-9, s_sh, 1.0))
        inv_s_ft = np.diag(1.0 / np.where(np.abs(s_ft) > 1e-9, s_ft, 1.0))

        new_thigh_local = rot_tracks.get(hip_n, np.broadcast_to(tgt_graph.local_trs[hip_n].rotation, (t_len, 4))).copy()
        new_shin_local = rot_tracks.get(knee_n, np.broadcast_to(tgt_graph.local_trs[knee_n].rotation, (t_len, 4))).copy()
        new_foot_local = rot_tracks.get(ankle_n, np.broadcast_to(tgt_graph.local_trs[ankle_n].rotation, (t_len, 4))).copy()

        for t in range(t_len):
            if weights[t] <= 1e-4 and float(a_fk_pos[t] @ up_world) >= y_rest_ankle - 1e-4:
                continue
            total_ik_checks += 1
            pole_fwd = hips_delta[t] @ fwd_world_base
            k_ik, a_ik, is_sat = _solve_analytical_two_bone(
                h_fk_pos[t], k_fk_pos[t], a_fk_pos[t], goals[t], l1, l2, pole_fwd
            )
            if is_sat:
                sat_count += 1

            v_th_fk = k_fk_pos[t] - h_fk_pos[t]
            v_th_ik = k_ik - h_fk_pos[t]
            m_sw_h = quat_to_mat3(quat_shortest_arc(v_th_fk, v_th_ik))

            v_sh_mid = m_sw_h @ (a_fk_pos[t] - k_fk_pos[t])
            v_sh_ik = a_ik - k_ik
            m_sw_k = quat_to_mat3(quat_shortest_arc(v_sh_mid, v_sh_ik))

            l_th_new = m_sw_h @ world_curr[t, hip_n, :3, :3]
            l_sh_new = m_sw_k @ m_sw_h @ world_curr[t, knee_n, :3, :3]
            l_ft_new = world_curr[t, ankle_n, :3, :3]

            l_hp = world_curr[t, hip_parent, :3, :3] if hip_parent is not None else np.eye(3, dtype=np.float64)
            new_thigh_local[t] = mat3_to_quat(polar_pure_rotation(np.linalg.inv(l_hp) @ l_th_new @ inv_s_th))

            # Handle direct parent or inline thigh_twist between thigh and shin
            sh_parent = tgt_graph.parent_of[knee_n]
            if sh_parent == hip_n or sh_parent is None:
                l_sh_parent = l_th_new
            else:
                l_sh_parent = m_sw_h @ world_curr[t, sh_parent, :3, :3]
            new_shin_local[t] = mat3_to_quat(polar_pure_rotation(np.linalg.inv(l_sh_parent) @ l_sh_new @ inv_s_sh))

            ft_parent = tgt_graph.parent_of[ankle_n]
            if ft_parent == knee_n or ft_parent is None:
                l_ft_parent = l_sh_new
            else:
                l_ft_parent = m_sw_k @ m_sw_h @ world_curr[t, ft_parent, :3, :3]
            new_foot_local[t] = mat3_to_quat(polar_pure_rotation(np.linalg.inv(l_ft_parent) @ l_ft_new @ inv_s_ft))

        rot_tracks[hip_n] = unwrap_quat_hemisphere(quat_normalize(new_thigh_local))
        rot_tracks[knee_n] = unwrap_quat_hemisphere(quat_normalize(new_shin_local))
        rot_tracks[ankle_n] = unwrap_quat_hemisphere(quat_normalize(new_foot_local))

        world_curr = _rebuild_world_from_local(tgt_graph, world_curr, rot_tracks, trans_tracks, rest_locals)
        a_ik_pos = world_curr[:, ankle_n, :3, 3]
        after_slides.append(_stance_slide_cm_s(a_ik_pos, times, stance, up_world))

    tgt_world[:] = world_curr
    return FootIKMetrics(
        foot_slide_before_cm_s=float(np.mean(before_slides)) if before_slides else 0.0,
        foot_slide_after_cm_s=float(np.mean(after_slides)) if after_slides else 0.0,
        ik_saturation_pct=(100.0 * sat_count / total_ik_checks) if total_ik_checks > 0 else 0.0,
        foot_contact_frames=contact_frames,
    )
