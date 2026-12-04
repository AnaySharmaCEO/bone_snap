"""Vectorized world-space kinematic retargeting core and lossless GLB animation packer."""

from __future__ import annotations

import numpy as np

from .chains import (
    apply_clavicle_carryover,
    apply_ntom_spine_chain,
    apply_twist_distribution,
    compute_limb_pose_alignment,
    extract_slot_maps,
)
from .codec import CT_FLOAT, GLBDocument, append_buffer_accessor, pack_glb
from .errors import NoAnimationError
from .math3d import (
    decompose_mat4,
    mat3_to_quat,
    polar_pure_rotation,
    quat_normalize,
    sample_channel,
    trs_to_mat4,
    unwrap_quat_hemisphere,
)
from .skeleton import SceneGraphData, compute_mapped_leg_length
from .types import AnimationClip, CanonicalBone, MappingPlan, RetargetConfig, Skeleton


def select_animation_clip(clips: list[AnimationClip], config: RetargetConfig) -> AnimationClip:
    """Select the target source AnimationClip by name or index."""
    if not clips:
        raise NoAnimationError("Source .glb contains no skeletal animation clips.")
    if config.animation_name is not None:
        for clip in clips:
            if clip.name == config.animation_name:
                return clip
        available = [c.name for c in clips]
        raise NoAnimationError(
            f"Animation {config.animation_name!r} not found; available clips: {available}."
        )
    if not (0 <= config.animation_index < len(clips)):
        raise NoAnimationError(
            f"animation_index {config.animation_index} out of range (found {len(clips)} clip(s))."
        )
    return clips[config.animation_index]


def build_sample_times(clip: AnimationClip, target_fps: float | None = None) -> np.ndarray:
    """Build sorted query timestamps (T,) from native keyframes or target FPS."""
    if clip.duration <= 1e-9:
        return np.array([0.0], dtype=np.float64)
    if target_fps is not None:
        count = max(2, int(round(clip.duration * target_fps)) + 1)
        return np.linspace(0.0, clip.duration, count, dtype=np.float64)

    all_ts = [ch.sampler.timestamps for ch in clip.channels if len(ch.sampler.timestamps) > 0]
    if not all_ts:
        return np.array([0.0], dtype=np.float64)
    merged = np.sort(np.concatenate(all_ts))
    # Deduplicate timestamps closer than 1e-6 s
    keep = np.concatenate([[True], np.diff(merged) > 1e-6])
    return merged[keep]


def evaluate_scene_world_matrices(
    graph: SceneGraphData,
    skeleton: Skeleton,
    clip: AnimationClip,
    query_times: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Evaluate vectorized (T, N, 4, 4) world matrices and local TRS for a scene clip."""
    t_len = len(query_times)
    n_nodes = graph.node_count

    local_t = np.broadcast_to(
        np.array([trs.translation for trs in graph.local_trs], dtype=np.float64),
        (t_len, n_nodes, 3),
    ).copy()
    local_q = np.broadcast_to(
        np.array([trs.rotation for trs in graph.local_trs], dtype=np.float64),
        (t_len, n_nodes, 4),
    ).copy()
    local_s = np.broadcast_to(
        np.array([trs.scale for trs in graph.local_trs], dtype=np.float64),
        (t_len, n_nodes, 3),
    ).copy()

    # Repair dirty unanimated skeleton joints from IBM^{-1} before applying channels
    if skeleton.ibm_mismatch_max_deg > 1e-3:
        clean_local = compute_clean_bind_local_mats(graph, skeleton)
        for j in skeleton.joints:
            if j.ibm_present and j.rest_divergence_deg > 1e-3:
                t_c, q_c, s_c, _ = decompose_mat4(clean_local[j.node_index])
                local_t[:, j.node_index, :] = t_c
                local_q[:, j.node_index, :] = q_c
                local_s[:, j.node_index, :] = s_c

    for ch in clip.channels:
        sampled = sample_channel(ch.sampler, query_times, ch.path)
        if ch.path == "translation":
            local_t[:, ch.target_node, :] = sampled
        elif ch.path == "rotation":
            local_q[:, ch.target_node, :] = sampled
        elif ch.path == "scale":
            local_s[:, ch.target_node, :] = sampled

    world_mats = np.zeros((t_len, n_nodes, 4, 4), dtype=np.float64)
    for node_idx in graph.topo_order:
        m_loc = trs_to_mat4(local_t[:, node_idx], local_q[:, node_idx], local_s[:, node_idx])
        parent = graph.parent_of[node_idx]
        if parent is None:
            world_mats[:, node_idx] = m_loc
        else:
            world_mats[:, node_idx] = world_mats[:, parent] @ m_loc

    return world_mats, local_t, local_q, local_s


def compute_clean_bind_local_mats(graph: SceneGraphData, skeleton: Skeleton) -> np.ndarray:
    """Reconstruct local (N, 4, 4) matrices from IBM bind_world_matrix where available."""
    bind_world = graph.world_matrices.copy()
    for j in skeleton.joints:
        if j.ibm_present:
            bind_world[j.node_index] = j.bind_world_matrix

    local_mats = graph.local_matrices.copy()
    for node_idx in graph.topo_order:
        if node_idx in skeleton.joint_by_node:
            parent = graph.parent_of[node_idx]
            parent_w = bind_world[parent] if parent is not None else np.eye(4, dtype=np.float64)
            local_mats[node_idx] = np.linalg.inv(parent_w) @ bind_world[node_idx]
    return local_mats


def solve_world_retarget(
    src_graph: SceneGraphData,
    src_skel: Skeleton,
    src_clip: AnimationClip,
    tgt_graph: SceneGraphData,
    tgt_skel: Skeleton,
    node_mapping: dict[int, int] | None,
    config: RetargetConfig,
    *,
    mapping_plan: MappingPlan | None = None,
    query_times: np.ndarray | None = None,
    pose_align_world_mats: dict[int, np.ndarray] | None = None,
) -> tuple[np.ndarray, dict[int, np.ndarray], dict[int, np.ndarray]]:
    """Solve vectorized target local rotations & root translations from source motion.

    Returns:
        ``(times, rot_tracks, trans_tracks)`` where ``rot_tracks[node]`` is ``(T, 4)``
        ``[x, y, z, w]`` and ``trans_tracks[node]`` is ``(T, 3)``.
    """
    times, rot_tracks, trans_tracks, _, _, _ = solve_world_kinematics(
        src_graph=src_graph,
        src_skel=src_skel,
        src_clip=src_clip,
        tgt_graph=tgt_graph,
        tgt_skel=tgt_skel,
        node_mapping=node_mapping,
        config=config,
        mapping_plan=mapping_plan,
        query_times=query_times,
        pose_align_world_mats=pose_align_world_mats,
    )
    return times, rot_tracks, trans_tracks


def solve_world_kinematics(
    src_graph: SceneGraphData,
    src_skel: Skeleton,
    src_clip: AnimationClip,
    tgt_graph: SceneGraphData,
    tgt_skel: Skeleton,
    node_mapping: dict[int, int] | None,
    config: RetargetConfig,
    *,
    mapping_plan: MappingPlan | None = None,
    query_times: np.ndarray | None = None,
    pose_align_world_mats: dict[int, np.ndarray] | None = None,
) -> tuple[
    np.ndarray,
    dict[int, np.ndarray],
    dict[int, np.ndarray],
    np.ndarray,
    dict[str, float],
    dict[CanonicalBone, int],
]:
    """Solve full vectorized FK world matrices and local tracks, plus rest alignment telemetry."""
    times = query_times if query_times is not None else build_sample_times(src_clip, config.target_fps)
    t_len = len(times)
    src_world, _, _, _ = evaluate_scene_world_matrices(src_graph, src_skel, src_clip, times)

    tgt_slot_to_node: dict[CanonicalBone, int] = {}
    src_slot_to_node: dict[CanonicalBone, int] = {}
    if mapping_plan is not None:
        plan_map, tgt_slot_to_node, src_slot_to_node = extract_slot_maps(mapping_plan)
        active_map = plan_map if node_mapping is None else node_mapping
    else:
        active_map = node_mapping or {}

    rest_pose_deltas_deg: dict[str, float] = {}
    align_mats = pose_align_world_mats
    if align_mats is None and config.rest_pose_align and mapping_plan is not None:
        align_mats, rest_pose_deltas_deg = compute_limb_pose_alignment(
            src_skel, tgt_skel, src_slot_to_node, tgt_slot_to_node, active_map
        )

    r_src_canon = src_skel.canonical_frame_rotation
    r_tgt_canon = tgt_skel.canonical_frame_rotation
    same_canon_frame = np.allclose(r_src_canon, r_tgt_canon, atol=1e-7)

    # Precompute desired target world linear orientation L_tgt_world[node] (T, 3, 3)
    desired_world_lin: dict[int, np.ndarray] = {}
    for tgt_node, src_node in active_map.items():
        s_bind = src_skel.joint_by_node[src_node].bind_world_matrix[:3, :3]
        t_bind = tgt_skel.joint_by_node[tgt_node].bind_world_matrix[:3, :3]

        # Matrix delta cancels any uniform/0.01/mirrored scale on source cleanly
        delta_src = polar_pure_rotation(src_world[:, src_node, :3, :3] @ np.linalg.inv(s_bind))
        if same_canon_frame:
            delta_tgt = delta_src
        else:
            delta_canon = r_src_canon @ delta_src @ r_src_canon.T
            delta_tgt = r_tgt_canon.T @ delta_canon @ r_tgt_canon

        if align_mats and tgt_node in align_mats:
            aligned_bind = align_mats[tgt_node] @ t_bind
        else:
            aligned_bind = t_bind
        desired_world_lin[tgt_node] = delta_tgt @ aligned_bind

    if mapping_plan is not None:
        apply_ntom_spine_chain(
            desired_world_lin,
            src_world,
            src_skel,
            tgt_skel,
            src_slot_to_node,
            tgt_slot_to_node,
            active_map,
        )
        apply_clavicle_carryover(
            desired_world_lin,
            src_world,
            src_skel,
            tgt_skel,
            src_slot_to_node,
            tgt_slot_to_node,
            active_map,
            config.clavicle_carryover,
        )
        apply_twist_distribution(
            desired_world_lin,
            tgt_skel,
            tgt_slot_to_node,
            active_map,
            config.twist_distribution,
        )

    # Root hips translation transfer (uses mapped HIPS slot when available so outer Root stays separate)
    tgt_hips = tgt_slot_to_node.get(CanonicalBone.HIPS, tgt_skel.root_joint_index)
    src_hips = active_map.get(tgt_hips)
    desired_hips_world_pos: np.ndarray | None = None
    desired_outer_root_delta: np.ndarray | None = None
    outer_root_node: int | None = None

    if src_hips is not None:
        src_hips_bind_pos = src_skel.joint_by_node[src_hips].bind_world_matrix[:3, 3]
        tgt_hips_bind_pos = tgt_skel.joint_by_node[tgt_hips].bind_world_matrix[:3, 3]
        disp_src_world = src_world[:, src_hips, :3, 3] - src_hips_bind_pos[None, :]
        disp_canon = disp_src_world @ r_src_canon.T
        src_leg_len = (
            compute_mapped_leg_length(src_skel, src_slot_to_node)
            if src_slot_to_node
            else src_skel.leg_length_m
        )
        tgt_leg_len = (
            compute_mapped_leg_length(tgt_skel, tgt_slot_to_node)
            if tgt_slot_to_node
            else tgt_skel.leg_length_m
        )
        leg_alpha = (tgt_leg_len / src_leg_len) if src_leg_len > 1e-4 else 1.0
        scaled_canon = disp_canon * leg_alpha

        mode = config.root_motion_mode
        if mode == "none":
            scaled_canon = np.zeros_like(scaled_canon)
        elif mode == "in_place":
            scaled_canon[:, 0] = 0.0
            scaled_canon[:, 2] = 0.0
        elif mode == "bake_to_root":
            anc = tgt_graph.parent_of[tgt_hips]
            if anc is not None:
                outer_root_node = anc
                xz_canon = scaled_canon.copy()
                xz_canon[:, 1] = 0.0
                desired_outer_root_delta = xz_canon @ r_tgt_canon
                scaled_canon[:, 0] = 0.0
                scaled_canon[:, 2] = 0.0

        desired_hips_world_pos = tgt_hips_bind_pos[None, :] + scaled_canon @ r_tgt_canon

    # Prepare clean target base local TRS (healing dirty node.rotation from IBM^{-1} if enabled)
    clean_local_mats = (
        compute_clean_bind_local_mats(tgt_graph, tgt_skel)
        if config.bake_dirty_rest_poses
        else tgt_graph.local_matrices
    )

    tgt_world = np.zeros((t_len, tgt_graph.node_count, 4, 4), dtype=np.float64)
    rot_tracks: dict[int, np.ndarray] = {}
    trans_tracks: dict[int, np.ndarray] = {}

    for node_idx in tgt_graph.topo_order:
        parent = tgt_graph.parent_of[node_idx]
        w_parent = (
            tgt_world[:, parent]
            if parent is not None
            else np.broadcast_to(np.eye(4, dtype=np.float64), (t_len, 4, 4))
        )

        base_trs = tgt_graph.local_trs[node_idx]
        j_info = tgt_skel.joint_by_node.get(node_idx)
        if (
            config.bake_dirty_rest_poses
            and j_info is not None
            and j_info.ibm_present
            and j_info.rest_divergence_deg > 1e-3
        ):
            t_c, q_c, s_c, _ = decompose_mat4(clean_local_mats[node_idx])
        else:
            t_c, q_c, s_c = base_trs.translation, base_trs.rotation, base_trs.scale

        base_scale = np.broadcast_to(s_c, (t_len, 3)).copy()
        base_t = np.broadcast_to(t_c, (t_len, 3)).copy()
        base_q = np.broadcast_to(q_c, (t_len, 4)).copy()

        solved_t = base_t
        if node_idx == tgt_hips and desired_hips_world_pos is not None:
            parent_inv = np.linalg.inv(w_parent)
            solved_t = np.einsum("tij,tj->ti", parent_inv[:, :3, :3], desired_hips_world_pos) + parent_inv[:, :3, 3]
            trans_tracks[node_idx] = solved_t
        elif node_idx == outer_root_node and desired_outer_root_delta is not None:
            parent_inv = np.linalg.inv(w_parent)
            solved_t = base_t + np.einsum("tij,tj->ti", parent_inv[:, :3, :3], desired_outer_root_delta)
            trans_tracks[node_idx] = solved_t

        solved_q = base_q
        if node_idx in desired_world_lin:
            parent_lin_inv = np.linalg.inv(w_parent[:, :3, :3])
            local_lin = parent_lin_inv @ desired_world_lin[node_idx]
            if np.any(np.abs(base_scale[0] - 1.0) > 1e-6):
                inv_s = 1.0 / np.where(np.abs(base_scale) > 1e-9, base_scale, 1.0)
                local_lin = local_lin * inv_s[:, None, :]
            solved_q = unwrap_quat_hemisphere(mat3_to_quat(polar_pure_rotation(local_lin)))
            rot_tracks[node_idx] = solved_q
        elif (
            config.bake_dirty_rest_poses
            and node_idx in tgt_skel.joint_by_node
            and tgt_skel.joint_by_node[node_idx].rest_divergence_deg > 1e-2
        ):
            rot_tracks[node_idx] = unwrap_quat_hemisphere(solved_q)

        m_loc = trs_to_mat4(solved_t, solved_q, base_scale)
        tgt_world[:, node_idx] = w_parent @ m_loc

    return times, rot_tracks, trans_tracks, tgt_world, rest_pose_deltas_deg, tgt_slot_to_node


def pack_retargeted_glb(
    target_doc: GLBDocument,
    target_graph: SceneGraphData,
    times: np.ndarray,
    rot_tracks: dict[int, np.ndarray | tuple[np.ndarray, np.ndarray]],
    trans_tracks: dict[int, np.ndarray | tuple[np.ndarray, np.ndarray]],
    *,
    animation_name: str = "bone_snap_retargeted",
    replace_animations: bool = True,
    export_scale: float = 1.0,
) -> bytes:
    """Write retargeted animation channels losslessly onto target GLBDocument.

    Accepts either uniform ``(T, C)`` arrays or decimated ``(times_i, values_i)`` pairs
    per channel, deduplicating shared timestamp accessors automatically.
    """
    out_doc = target_doc.clone()
    nodes = out_doc.json_doc.get("nodes", [])

    # glTF 2.0 §3.7.2: animated nodes cannot keep a "matrix" property
    animated_nodes = set(rot_tracks.keys()) | set(trans_tracks.keys())
    for n_idx in animated_nodes:
        if 0 <= n_idx < len(nodes) and "matrix" in nodes[n_idx]:
            nodes[n_idx].pop("matrix", None)
            trs = target_graph.local_trs[n_idx]
            nodes[n_idx]["translation"] = [float(v) for v in trs.translation]
            nodes[n_idx]["rotation"] = [float(v) for v in trs.rotation]
            nodes[n_idx]["scale"] = [float(v) for v in trs.scale]

    time_acc_cache: dict[bytes, int] = {}

    def _get_time_accessor(ts_arr: np.ndarray) -> int:
        f32 = np.ascontiguousarray(ts_arr, dtype=np.float32)
        key = f32.tobytes()
        if key not in time_acc_cache:
            time_acc_cache[key] = append_buffer_accessor(
                out_doc,
                f32,
                accessor_type="SCALAR",
                component_type=CT_FLOAT,
                include_minmax=True,
            )
        return time_acc_cache[key]

    samplers: list[dict[str, object]] = []
    channels: list[dict[str, object]] = []

    for node_idx in sorted(trans_tracks.keys()):
        raw_t = trans_tracks[node_idx]
        ch_times, ch_vals = raw_t if isinstance(raw_t, tuple) else (times, raw_t)
        acc_in = _get_time_accessor(ch_times)
        acc_t = append_buffer_accessor(
            out_doc,
            ch_vals.astype(np.float32),
            accessor_type="VEC3",
            component_type=CT_FLOAT,
        )
        samplers.append({"input": acc_in, "interpolation": "LINEAR", "output": acc_t})
        channels.append(
            {"sampler": len(samplers) - 1, "target": {"node": node_idx, "path": "translation"}}
        )

    for node_idx in sorted(rot_tracks.keys()):
        raw_r = rot_tracks[node_idx]
        ch_times, ch_vals = raw_r if isinstance(raw_r, tuple) else (times, raw_r)
        acc_in = _get_time_accessor(ch_times)
        q_out = unwrap_quat_hemisphere(quat_normalize(ch_vals)).astype(np.float32)
        acc_r = append_buffer_accessor(
            out_doc,
            q_out,
            accessor_type="VEC4",
            component_type=CT_FLOAT,
        )
        samplers.append({"input": acc_in, "interpolation": "LINEAR", "output": acc_r})
        channels.append(
            {"sampler": len(samplers) - 1, "target": {"node": node_idx, "path": "rotation"}}
        )

    new_anim = {
        "name": animation_name,
        "samplers": samplers,
        "channels": channels,
    }
    if replace_animations or "animations" not in out_doc.json_doc:
        out_doc.json_doc["animations"] = [new_anim]
    else:
        out_doc.json_doc["animations"].append(new_anim)

    if abs(export_scale - 1.0) > 1e-6:
        scenes = out_doc.json_doc.setdefault("scenes", [{"nodes": list(target_graph.scene_roots)}])
        scene_idx = int(out_doc.json_doc.get("scene", 0))
        if 0 <= scene_idx < len(scenes):
            old_roots = list(scenes[scene_idx].get("nodes", target_graph.scene_roots))
            new_root_idx = len(nodes)
            nodes.append(
                {
                    "name": "BoneSnap_NormalizedScale",
                    "children": old_roots,
                    "scale": [float(export_scale), float(export_scale), float(export_scale)],
                }
            )
            scenes[scene_idx]["nodes"] = [new_root_idx]

    return pack_glb(out_doc)
