"""Scene graph traversal, animation clip decoding, and bind-pose skeleton extraction."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from .codec import GLBDocument, decode_accessor, parse_glb
from .errors import GLBFormatError, NoSkeletonError
from .math3d import (
    decompose_mat4,
    polar_pure_rotation,
    quat_angle_deg,
    mat3_to_quat,
    trs_to_mat4,
)
from .types import (
    AnimationChannelData,
    AnimationClip,
    AnimationSamplerData,
    CanonicalBone,
    JointNode,
    SceneInspection,
    Skeleton,
    TransformTRS,
)


@dataclass
class SceneGraphData:
    """Extracted scene node hierarchy and default rest transforms."""

    node_count: int
    node_names: list[str]
    parent_of: list[int | None]
    children_of: list[list[int]]
    scene_roots: list[int]
    topo_order: list[int]
    local_trs: list[TransformTRS]
    local_matrices: np.ndarray  # (N, 4, 4)
    world_matrices: np.ndarray  # (N, 4, 4)
    uses_matrix_nodes: list[bool]


def extract_scene_graph(doc: GLBDocument) -> SceneGraphData:
    """Parse glTF scene node hierarchy, decomposing ``matrix`` nodes and checking cycles."""
    nodes = doc.json_doc.get("nodes", [])
    n_nodes = len(nodes)
    parent_of: list[int | None] = [None] * n_nodes
    children_of: list[list[int]] = [[] for _ in range(n_nodes)]
    node_names: list[str] = []
    local_trs: list[TransformTRS] = []
    local_mats = np.zeros((n_nodes, 4, 4), dtype=np.float64)
    uses_matrix_nodes: list[bool] = [False] * n_nodes

    for idx, node in enumerate(nodes):
        node_names.append(str(node.get("name") or f"Node_{idx}"))
        children = [int(c) for c in node.get("children", [])]
        for child in children:
            if not (0 <= child < n_nodes):
                raise GLBFormatError(f"Node {idx} references out-of-range child {child}.")
            if parent_of[child] is not None:
                raise GLBFormatError(f"Node {child} has multiple parents (non-tree hierarchy).")
            parent_of[child] = idx
        children_of[idx] = children

        if "matrix" in node:
            uses_matrix_nodes[idx] = True
            mat_arr = np.asarray(node["matrix"], dtype=np.float64)
            if mat_arr.shape != (16,):
                raise GLBFormatError(f"Node {idx} matrix must have 16 floats.")
            mat = mat_arr.reshape(4, 4).T.copy()
            t, q, s, _ = decompose_mat4(mat)
            local_trs.append(TransformTRS(translation=t, rotation=q, scale=s))
            local_mats[idx] = mat
        else:
            t = np.asarray(node.get("translation", [0.0, 0.0, 0.0]), dtype=np.float64)
            q = np.asarray(node.get("rotation", [0.0, 0.0, 0.0, 1.0]), dtype=np.float64)
            s = np.asarray(node.get("scale", [1.0, 1.0, 1.0]), dtype=np.float64)
            local_trs.append(TransformTRS(translation=t, rotation=q, scale=s))
            local_mats[idx] = trs_to_mat4(t=t, q=q, s=s)

    scenes = doc.json_doc.get("scenes", [])
    scene_idx = int(doc.json_doc.get("scene", 0)) if scenes else -1
    if 0 <= scene_idx < len(scenes) and "nodes" in scenes[scene_idx]:
        scene_roots = [int(r) for r in scenes[scene_idx]["nodes"]]
    else:
        scene_roots = [i for i, p in enumerate(parent_of) if p is None]

    # Cycle detection & topological traversal from all roots (plus any orphan nodes)
    state = [0] * n_nodes  # 0=unvisited, 1=visiting, 2=done
    topo_order: list[int] = []
    world_mats = np.zeros((n_nodes, 4, 4), dtype=np.float64)

    def dfs(idx: int, parent_world: np.ndarray) -> None:
        if state[idx] == 1:
            raise GLBFormatError(f"Cyclic parent-child hierarchy detected at node {idx}.")
        if state[idx] == 2:
            return
        state[idx] = 1
        topo_order.append(idx)
        world_mats[idx] = parent_world @ local_mats[idx]
        for child in children_of[idx]:
            dfs(child, world_mats[idx])
        state[idx] = 2

    ident = np.eye(4, dtype=np.float64)
    for r in scene_roots:
        if not (0 <= r < n_nodes):
            raise GLBFormatError(f"Scene root node {r} out of range.")
        dfs(r, ident)
    for i in range(n_nodes):
        if state[i] == 0 and parent_of[i] is None:
            dfs(i, ident)
    for i in range(n_nodes):
        if state[i] == 0:
            raise GLBFormatError(f"Disconnected cyclic component containing node {i}.")

    return SceneGraphData(
        node_count=n_nodes,
        node_names=node_names,
        parent_of=parent_of,
        children_of=children_of,
        scene_roots=scene_roots,
        topo_order=topo_order,
        local_trs=local_trs,
        local_matrices=local_mats,
        world_matrices=world_mats,
        uses_matrix_nodes=uses_matrix_nodes,
    )


def extract_animations(doc: GLBDocument, diagnostics: list[str] | None = None) -> list[AnimationClip]:
    """Decode all skeletal animation clips from a GLBDocument."""
    n_nodes = len(doc.json_doc.get("nodes", []))
    clips: list[AnimationClip] = []
    for anim_idx, anim in enumerate(doc.json_doc.get("animations", [])):
        name = str(anim.get("name") or f"Animation_{anim_idx}")
        samplers_raw = anim.get("samplers", [])
        channels: list[AnimationChannelData] = []
        max_time = 0.0

        for ch in anim.get("channels", []):
            target = ch.get("target", {})
            if "node" not in target:
                continue
            target_node = int(target["node"])
            path = str(target.get("path", ""))
            if path not in ("translation", "rotation", "scale"):
                continue
            if not (0 <= target_node < n_nodes):
                if diagnostics is not None:
                    diagnostics.append(f"Skipped channel targeting out-of-range node {target_node}.")
                continue

            sampler_idx = int(ch["sampler"])
            if not (0 <= sampler_idx < len(samplers_raw)):
                raise GLBFormatError(f"Invalid sampler index {sampler_idx} in animation {name!r}.")
            s_raw = samplers_raw[sampler_idx]
            interp = str(s_raw.get("interpolation", "LINEAR")).upper()

            times = decode_accessor(doc, int(s_raw["input"]), as_float=True)
            values = decode_accessor(doc, int(s_raw["output"]), as_float=True)
            if times.ndim != 1 or len(times) == 0:
                raise GLBFormatError(f"Animation {name!r} sampler {sampler_idx} has empty timestamps.")
            if not (np.all(np.isfinite(times)) and np.all(np.isfinite(values))):
                raise GLBFormatError(f"Animation {name!r} sampler {sampler_idx} contains NaN/Inf values.")
            if np.any(np.diff(times) < -1e-7):
                raise GLBFormatError(f"Animation {name!r} sampler {sampler_idx} has decreasing timestamps.")

            k = len(times)
            if interp == "CUBICSPLINE":
                if values.shape[0] != 3 * k:
                    raise GLBFormatError(
                        f"CUBICSPLINE output length {values.shape[0]} != 3 * keyframe count {k}."
                    )
                values = values.reshape(k, 3, -1)
            elif values.shape[0] != k:
                raise GLBFormatError(
                    f"Sampler output length {values.shape[0]} != keyframe count {k}."
                )

            max_time = max(max_time, float(times[-1]))
            channels.append(
                AnimationChannelData(
                    target_node=target_node,
                    path=path,
                    sampler=AnimationSamplerData(
                        timestamps=times,
                        values=values,
                        interpolation=interp,
                    ),
                )
            )

        clips.append(AnimationClip(name=name, duration=max_time, channels=channels))
    return clips


def _find_root_in_set(joint_set: set[int], parent_of: list[int | None], ordered: list[int]) -> int:
    roots = [idx for idx in ordered if parent_of[idx] not in joint_set]
    if roots:
        return roots[0]
    return ordered[0]


def _nearest_axis_label(vec: np.ndarray) -> str:
    idx = int(np.argmax(np.abs(vec)))
    sign = "+" if vec[idx] >= 0.0 else "-"
    return f"{sign}{('X', 'Y', 'Z')[idx]}"


def _infer_canonical_frame(
    positions: np.ndarray,
    names: list[str],
    root_pos: np.ndarray,
) -> tuple[np.ndarray, str, str, float]:
    """Estimate (R_canon, up_axis, forward_axis, height_m) aligning biped to +Y up, +Z forward.

    ``R_canon`` maps scene world vectors into canonical body space (+X left, +Y up, +Z forward).
    """
    if len(positions) < 2:
        return np.eye(3, dtype=np.float64), "+Y", "+Z", 0.0

    # Determine up direction: favor world +Y unless Z-span dominates Y-span (unapplied Z-up)
    spans = np.ptp(positions, axis=0)
    up_idx = 2 if (spans[2] > spans[1] * 1.25 and spans[1] < 0.65) else 1
    up_vec = np.zeros(3, dtype=np.float64)
    up_vec[up_idx] = 1.0

    # Check if lexical head vs foot confirms upright polarity
    head_ys = [positions[i, up_idx] for i, n in enumerate(names) if "head" in n.lower()]
    foot_ys = [
        positions[i, up_idx]
        for i, n in enumerate(names)
        if any(tok in n.lower() for tok in ("foot", "toe", "ankle"))
    ]
    if head_ys and foot_ys and np.mean(head_ys) < np.mean(foot_ys):
        up_vec[up_idx] = -1.0
    up_axis = _nearest_axis_label(up_vec)

    # Project onto horizontal plane orthogonal to up_vec to detect forward vs lateral
    horiz_axes = [i for i in range(3) if i != up_idx]
    h_spans = np.array([spans[horiz_axes[0]], spans[horiz_axes[1]]], dtype=np.float64)

    # Try lexical Left vs Right lateral axis first (strongest disambiguation when named)
    left_pts = [
        positions[i]
        for i, n in enumerate(names)
        if ("left" in n.lower() or n.lower().endswith((".l", "_l")) or "_l_" in n.lower())
    ]
    right_pts = [
        positions[i]
        for i, n in enumerate(names)
        if ("right" in n.lower() or n.lower().endswith((".r", "_r")) or "_r_" in n.lower())
    ]

    left_vec: np.ndarray | None = None
    if left_pts and right_pts:
        diff = np.mean(left_pts, axis=0) - np.mean(right_pts, axis=0)
        diff = diff - np.dot(diff, up_vec) * up_vec
        if np.linalg.norm(diff) > 1e-4:
            left_vec = diff / np.linalg.norm(diff)

    # Geometric forward cue: toes/feet in lower 20% extend forward relative to root_pos
    height_vals = positions @ up_vec
    min_h, max_h = float(np.min(height_vals)), float(np.max(height_vals))
    height_m = max(0.0, max_h - min_h)
    low_mask = height_vals <= (min_h + 0.18 * max(height_m, 1e-3))

    if left_vec is not None:
        fwd_raw = np.cross(left_vec, up_vec)
        fwd_vec = fwd_raw / np.maximum(np.linalg.norm(fwd_raw), 1e-12)
        # Verify forward polarity against lower-foot extension if toes exist
        if np.any(low_mask):
            foot_offset = np.mean(positions[low_mask], axis=0) - root_pos
            foot_offset -= np.dot(foot_offset, up_vec) * up_vec
            if abs(float(np.dot(foot_offset, fwd_vec))) > 0.02 and float(np.dot(foot_offset, fwd_vec)) < 0.0:
                # Only flip if lexical left/right was absent; if left_vec is lexically known, trust cross(left, up)
                pass
    else:
        # Unnamed skeleton: lateral axis has larger spread than front-to-back depth
        lat_axis = horiz_axes[0] if h_spans[0] >= h_spans[1] else horiz_axes[1]
        fwd_axis = horiz_axes[1] if lat_axis == horiz_axes[0] else horiz_axes[0]
        fwd_vec = np.zeros(3, dtype=np.float64)
        fwd_vec[fwd_axis] = 1.0
        if np.any(low_mask):
            foot_offset = np.mean(positions[low_mask], axis=0) - root_pos
            if float(foot_offset[fwd_axis]) < -0.015:
                fwd_vec[fwd_axis] = -1.0
        left_vec = np.cross(up_vec, fwd_vec)
        left_vec /= np.maximum(np.linalg.norm(left_vec), 1e-12)

    # Guarantee exact right-handed orthonormal basis [left, up, forward]
    fwd_vec = np.cross(left_vec, up_vec)
    fwd_vec /= np.maximum(np.linalg.norm(fwd_vec), 1e-12)
    left_vec = np.cross(up_vec, fwd_vec)
    left_vec /= np.maximum(np.linalg.norm(left_vec), 1e-12)

    # Rows map scene-world -> canonical (+X=left, +Y=up, +Z=forward)
    r_canon = np.vstack([left_vec, up_vec, fwd_vec])
    forward_axis = _nearest_axis_label(fwd_vec)
    return r_canon, up_axis, forward_axis, height_m


def _has_side_token(name: str, side: str) -> bool:
    low = name.lower()
    if side == "l":
        return (
            "left" in low
            or low.endswith((".l", "_l", "-l"))
            or "_l_" in low
            or ".l." in low
            or low.startswith("l_")
        )
    return (
        "right" in low
        or low.endswith((".r", "_r", "-r"))
        or "_r_" in low
        or ".r." in low
        or low.startswith("r_")
    )


def _estimate_leg_length(
    joint_nodes: list[JointNode],
    root_idx: int,
    up_vec: np.ndarray,
    height_m: float,
) -> float:
    by_idx = {j.node_index: j for j in joint_nodes}
    root = by_idx[root_idx]
    root_pos = root.bind_world_matrix[:3, 3]
    root_h = float(root_pos @ up_vec)
    min_h = min(float(j.bind_world_matrix[:3, 3] @ up_vec) for j in joint_nodes)

    # Prefer lexical thigh->shin->foot segment lengths when available across Mixamo/Rigify/VRM
    thigh_l = next(
        (
            j
            for j in joint_nodes
            if _has_side_token(j.name, "l")
            and any(k in j.name.lower() for k in ("upleg", "upperleg", "upper_leg", "thigh"))
        ),
        None,
    )
    shin_l = next(
        (
            j
            for j in joint_nodes
            if _has_side_token(j.name, "l")
            and (
                any(k in j.name.lower() for k in ("lowerleg", "lower_leg", "shin", "calf"))
                or (
                    "leg" in j.name.lower()
                    and not any(ex in j.name.lower() for ex in ("upleg", "upper", "thigh"))
                )
            )
        ),
        None,
    )
    foot_l = next(
        (
            j
            for j in joint_nodes
            if _has_side_token(j.name, "l")
            and any(k in j.name.lower() for k in ("foot", "ankle"))
        ),
        None,
    )
    if thigh_l and shin_l and foot_l:
        l1 = float(np.linalg.norm(shin_l.bind_world_matrix[:3, 3] - thigh_l.bind_world_matrix[:3, 3]))
        l2 = float(np.linalg.norm(foot_l.bind_world_matrix[:3, 3] - shin_l.bind_world_matrix[:3, 3]))
        if l1 + l2 > 0.05:
            return l1 + l2

    # Geometric fallback: root/hips vertical height above floor (excluding ankle height)
    leg_span = max(0.0, root_h - min_h)
    return leg_span if leg_span > 0.05 else max(height_m * 0.5, 0.1)


def compute_mapped_leg_length(skeleton: Skeleton, slots: dict[CanonicalBone, int]) -> float:
    """Compute metric thigh+shin leg length from mapped canonical joints (averaged L/R)."""
    lengths: list[float] = []
    for thigh_s, shin_s, foot_s in (
        (CanonicalBone.LEFT_THIGH, CanonicalBone.LEFT_SHIN, CanonicalBone.LEFT_FOOT),
        (CanonicalBone.RIGHT_THIGH, CanonicalBone.RIGHT_SHIN, CanonicalBone.RIGHT_FOOT),
    ):
        if thigh_s in slots and shin_s in slots and foot_s in slots:
            p_h = skeleton.joint_by_node[slots[thigh_s]].bind_world_matrix[:3, 3]
            p_k = skeleton.joint_by_node[slots[shin_s]].bind_world_matrix[:3, 3]
            p_a = skeleton.joint_by_node[slots[foot_s]].bind_world_matrix[:3, 3]
            l_leg = float(np.linalg.norm(p_k - p_h) + np.linalg.norm(p_a - p_k))
            if l_leg > 0.05:
                lengths.append(l_leg)
    return float(np.mean(lengths)) if lengths else skeleton.leg_length_m


def extract_skeleton(
    doc: GLBDocument,
    scene_graph: SceneGraphData,
    clips: list[AnimationClip],
    diagnostics: list[str],
) -> Skeleton:
    """Reconstruct unified Skeleton from single/multi-skin IBMs or skinless animation nodes."""
    skins = doc.json_doc.get("skins", [])
    nodes = doc.json_doc.get("nodes", [])

    skin_indices: list[int] = []
    mesh_node_indices: list[int] = []
    bind_by_node: dict[int, np.ndarray] = {}
    ibm_nodes: set[int] = set()
    ordered_joint_nodes: list[int] = []

    if skins:
        # Collect mesh nodes per skin
        skin_to_mesh_node: dict[int, int] = {}
        for n_idx, node in enumerate(nodes):
            if "skin" in node:
                s_idx = int(node["skin"])
                skin_to_mesh_node.setdefault(s_idx, n_idx)

        primary_skin_idx = max(range(len(skins)), key=lambda i: len(skins[i].get("joints", [])))
        primary_joints = [int(j) for j in skins[primary_skin_idx].get("joints", [])]
        primary_set = set(primary_joints)
        if not primary_joints:
            raise NoSkeletonError("Skin entry contains zero joints.", diagnostics=diagnostics)

        for s_idx, skin in enumerate(skins):
            s_joints = [int(j) for j in skin.get("joints", [])]
            if s_idx != primary_skin_idx and not (primary_set & set(s_joints)):
                continue
            skin_indices.append(s_idx)
            mesh_node = skin_to_mesh_node.get(s_idx)
            if mesh_node is not None:
                mesh_node_indices.append(mesh_node)
            w_mesh = (
                scene_graph.world_matrices[mesh_node]
                if mesh_node is not None
                else np.eye(4, dtype=np.float64)
            )
            ibm_acc = skin.get("inverseBindMatrices")
            if ibm_acc is not None:
                ibms = decode_accessor(doc, int(ibm_acc), as_float=True)
                if ibms.shape != (len(s_joints), 4, 4):
                    raise GLBFormatError(
                        f"Skin {s_idx} inverseBindMatrices shape {ibms.shape} != ({len(s_joints)}, 4, 4)."
                    )
                for k, j_node in enumerate(s_joints):
                    if j_node in bind_by_node:
                        continue
                    try:
                        bind_world = w_mesh @ np.linalg.inv(ibms[k])
                    except np.linalg.LinAlgError as exc:
                        raise GLBFormatError(f"Singular IBM matrix for joint {j_node} in skin {s_idx}.") from exc
                    bind_by_node[j_node] = bind_world
                    ibm_nodes.add(j_node)
            else:
                for j_node in s_joints:
                    bind_by_node.setdefault(j_node, scene_graph.world_matrices[j_node].copy())

            for j_node in s_joints:
                if j_node not in ordered_joint_nodes:
                    ordered_joint_nodes.append(j_node)

        is_skinless = False
        primary_mesh_node = skin_to_mesh_node.get(primary_skin_idx)
        mesh_world = (
            scene_graph.world_matrices[primary_mesh_node].copy()
            if primary_mesh_node is not None
            else np.eye(4, dtype=np.float64)
        )
        if len(skins) > len(skin_indices):
            diagnostics.append(
                f"Detected {len(skins)} disjoint skins; selected primary humanoid skin {primary_skin_idx}."
            )
    else:
        # Skinless animation-only GLB or explicit FBX LimbNode rig: build connected hierarchy
        extras_obj = doc.json_doc.get("extras")
        limb_hints = (
            [int(i) for i in extras_obj.get("boneSnapLimbNodes", []) if isinstance(i, int)]
            if isinstance(extras_obj, dict)
            else []
        )
        animated_nodes = {ch.target_node for clip in clips for ch in clip.channels}
        seed_nodes = set(limb_hints) if limb_hints else animated_nodes
        if not seed_nodes:
            raise NoSkeletonError(
                "No skins and no skeletal animation channels found in .glb.",
                diagnostics=diagnostics,
            )
        # Include bridge ancestors AND all descendant leaf joints under the skeleton root(s)
        selected = set(seed_nodes)
        for node_idx in list(seed_nodes):
            curr = scene_graph.parent_of[node_idx]
            while curr is not None:
                if curr in seed_nodes or any(
                    c in selected for c in scene_graph.children_of[curr] if c != node_idx
                ):
                    selected.add(curr)
                curr = scene_graph.parent_of[curr]

        # Expand downward from skeleton roots (topmost selected nodes) to capture static leaf joints
        roots_in_sel = [n for n in selected if scene_graph.parent_of[n] not in selected]
        stack = list(roots_in_sel)
        visited: set[int] = set()
        while stack:
            curr = stack.pop()
            if curr in visited:
                continue
            visited.add(curr)
            selected.add(curr)
            for child in scene_graph.children_of[curr]:
                if child not in visited:
                    stack.append(child)

        # Keep nodes in topological scene order
        ordered_joint_nodes = [n for n in scene_graph.topo_order if n in selected]
        for j_node in ordered_joint_nodes:
            bind_by_node[j_node] = scene_graph.world_matrices[j_node].copy()
        is_skinless = True
        primary_skin_idx = None
        primary_mesh_node = None
        mesh_world = np.eye(4, dtype=np.float64)
        diagnostics.append("Extracted skinless animation skeleton from node hierarchy.")

    joint_set = set(ordered_joint_nodes)
    root_joint_idx = _find_root_in_set(joint_set, scene_graph.parent_of, ordered_joint_nodes)

    # Check ancestor transforms (Armature 0.01 scale, non-uniform, negative/mirrored)
    armature_scale = 1.0
    has_non_uniform = False
    has_negative = False
    anc = scene_graph.parent_of[root_joint_idx]
    while anc is not None:
        s_anc = scene_graph.local_trs[anc].scale
        abs_s = np.abs(s_anc)
        if np.any(s_anc < 0.0):
            has_negative = True
        if np.max(abs_s) / np.maximum(np.min(abs_s), 1e-9) > 1.02:
            has_non_uniform = True
        armature_scale *= float(np.cbrt(np.prod(np.maximum(abs_s, 1e-12))))
        anc = scene_graph.parent_of[anc]

    if abs(armature_scale - 1.0) > 1e-3:
        diagnostics.append(f"Detected ancestor Armature scale factor {armature_scale:g}.")
    if has_negative:
        diagnostics.append("Detected mirrored negative scale (det < 0) in skeleton hierarchy.")
    if has_non_uniform:
        diagnostics.append("Detected non-uniform scale in skeleton hierarchy.")

    # Build JointNode list & check IBM vs node.TRS divergence
    joint_nodes: list[JointNode] = []
    max_div_deg = 0.0
    for j_node in ordered_joint_nodes:
        w_node = scene_graph.world_matrices[j_node]
        b_node = bind_by_node[j_node]
        if float(np.linalg.det(b_node[:3, :3])) < 0.0:
            has_negative = True

        div_deg = 0.0
        if j_node in ibm_nodes:
            q_node = mat3_to_quat(polar_pure_rotation(w_node[:3, :3]))
            q_bind = mat3_to_quat(polar_pure_rotation(b_node[:3, :3]))
            div_deg = float(quat_angle_deg(q_node, q_bind))
            max_div_deg = max(max_div_deg, div_deg)

        joint_nodes.append(
            JointNode(
                node_index=j_node,
                name=scene_graph.node_names[j_node],
                parent_index=scene_graph.parent_of[j_node],
                children_indices=list(scene_graph.children_of[j_node]),
                local_trs=scene_graph.local_trs[j_node],
                world_matrix=w_node.copy(),
                bind_world_matrix=b_node.copy(),
                ibm_present=(j_node in ibm_nodes),
                rest_divergence_deg=div_deg,
            )
        )

    if max_div_deg > 1.0:
        diagnostics.append(
            f"Dirty node TRS differs from IBM bind pose by up to {max_div_deg:.1f} deg; using IBM bind."
        )

    # Canonical body frame normalization + canonical 1.8m modal dot positions
    positions = np.array([j.bind_world_matrix[:3, 3] for j in joint_nodes], dtype=np.float64)
    names = [j.name for j in joint_nodes]
    root_pos = bind_by_node[root_joint_idx][:3, 3]
    r_canon, up_axis, fwd_axis, height_m = _infer_canonical_frame(positions, names, root_pos)

    canon_pts = (positions - root_pos) @ r_canon.T
    min_y = float(np.min(canon_pts[:, 1])) if len(canon_pts) else 0.0
    canon_pts[:, 1] -= min_y
    scale_to_18 = (1.8 / height_m) if height_m > 1e-4 else 1.0
    canon_pts *= scale_to_18
    for j, c_pos in zip(joint_nodes, canon_pts):
        j.canonical_pos = c_pos

    # Build column-major 4x4 matrix mapping scene world -> canonical 1.8m upright +Z space
    m_canon = np.eye(4, dtype=np.float64)
    m_canon[:3, :3] = scale_to_18 * r_canon
    m_canon[:3, 3] = scale_to_18 * (-r_canon @ root_pos + np.array([0.0, -min_y, 0.0]))
    canonical_matrix = [float(v) for v in m_canon.T.reshape(-1)]

    # Compute L/R spatial mirror indices for Manual Mapping Modal Auto-Mirror
    for idx_j, j in enumerate(joint_nodes):
        cx = float(j.canonical_pos[0])
        if abs(cx) < 0.03:
            continue
        target_pt = np.array([-cx, float(j.canonical_pos[1]), float(j.canonical_pos[2])], dtype=np.float64)
        best_m: int | None = None
        best_dist = 0.22
        for idx_other, other in enumerate(joint_nodes):
            if idx_other == idx_j:
                continue
            if float(other.canonical_pos[0]) * cx >= 0.0:
                continue
            d = float(np.linalg.norm(target_pt - other.canonical_pos))
            if d < best_dist:
                best_dist = d
                best_m = other.node_index
        j.mirror_node_index = best_m

    up_vec_world = r_canon[1]
    leg_length_m = _estimate_leg_length(joint_nodes, root_joint_idx, up_vec_world, height_m)

    return Skeleton(
        joints=joint_nodes,
        root_joint_index=root_joint_idx,
        skin_index=primary_skin_idx,
        mesh_node_index=primary_mesh_node,
        mesh_world_matrix=mesh_world,
        armature_scale=armature_scale,
        has_non_uniform_scale=has_non_uniform,
        up_axis=up_axis,
        forward_axis=fwd_axis,
        height_m=height_m,
        leg_length_m=leg_length_m,
        ibm_mismatch_max_deg=max_div_deg,
        skin_indices=skin_indices,
        mesh_node_indices=mesh_node_indices,
        canonical_frame_rotation=r_canon,
        canonical_matrix=canonical_matrix,
        is_skinless=is_skinless,
        has_negative_scale=has_negative,
    )


def inspect_glb_bytes(raw: bytes) -> tuple[GLBDocument, SceneGraphData, list[AnimationClip], SceneInspection]:
    """Parse GLB bytes and return internal structures plus public ``SceneInspection``."""
    doc = parse_glb(raw)
    diagnostics = list(doc.diagnostics)
    scene_graph = extract_scene_graph(doc)
    clips = extract_animations(doc, diagnostics=diagnostics)
    skeleton = extract_skeleton(doc, scene_graph, clips, diagnostics=diagnostics)

    has_draco = "KHR_draco_mesh_compression" in doc.json_doc.get("extensionsUsed", [])
    anim_meta = [
        {
            "index": idx,
            "name": clip.name,
            "duration": round(float(clip.duration), 4),
            "channelCount": len(clip.channels),
        }
        for idx, clip in enumerate(clips)
    ]
    inspection = SceneInspection(
        skeleton=skeleton,
        animations=anim_meta,
        node_count=scene_graph.node_count,
        mesh_count=len(doc.json_doc.get("meshes", [])),
        has_draco=has_draco,
        diagnostics=diagnostics,
    )
    return doc, scene_graph, clips, inspection
