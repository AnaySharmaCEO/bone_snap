"""Cleanroom MIT Autodesk FBX scene decoder -> GLBDocument + ParsedAsset."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .codec import (
    CT_FLOAT,
    CT_UNSIGNED_INT,
    CT_UNSIGNED_SHORT,
    GLBDocument,
    append_buffer_accessor,
    pack_glb,
)
from .errors import FBXFormatError
from .fbx_bin import FBX_KTIME_PER_SEC, FBXNode, fbx_name_split, parse_fbx
from .math3d import (
    decompose_mat4,
    euler_deg_to_mat3,
    trs_to_mat4,
    unwrap_quat_hemisphere,
)
from .skeleton import SceneGraphData, extract_animations, extract_scene_graph, extract_skeleton
from .types import AnimationClip, SceneInspection

# FBX GlobalSettings UpAxis constants: 0=X, 1=Y, 2=Z
_DEFAULT_PBR_BASE = [0.70, 0.75, 0.82, 1.0]


@dataclass
class FBXNodeXformMeta:
    """Original FBX transform properties kept per node for lossless FBX pass-through."""

    fbx_id: int | str
    name: str
    model_subtype: str
    rotation_order: int
    pre_rotation_deg: np.ndarray
    post_rotation_deg: np.ndarray
    lcl_translation_raw: np.ndarray
    lcl_rotation_deg: np.ndarray
    lcl_scaling: np.ndarray
    rotation_offset_raw: np.ndarray
    rotation_pivot_raw: np.ndarray
    scaling_offset_raw: np.ndarray
    scaling_pivot_raw: np.ndarray


@dataclass
class FBXSourceBundle:
    """Preserved parsed FBX AST & per-node metadata attached to ParsedAsset."""

    version: int
    root_nodes: list[FBXNode]
    unit_scale_m: float
    up_axis: int
    glb_node_to_fbx_id: dict[int, int | str] = field(default_factory=dict)
    fbx_id_to_glb_node: dict[int | str, int] = field(default_factory=dict)
    node_xform_meta: dict[int, FBXNodeXformMeta] = field(default_factory=dict)
    root_model_ids: list[int | str] = field(default_factory=list)


def _prop70_vec3(props70: dict[str, tuple[str, str, str, list[Any]]], key: str, default: list[float]) -> np.ndarray:
    if key not in props70:
        return np.asarray(default, dtype=np.float64)
    vals = props70[key][3]
    if len(vals) >= 3:
        return np.array([float(vals[0]), float(vals[1]), float(vals[2])], dtype=np.float64)
    return np.asarray(default, dtype=np.float64)


def _prop70_scalar(props70: dict[str, tuple[str, str, str, list[Any]]], key: str, default: Any) -> Any:
    if key not in props70:
        return default
    vals = props70[key][3]
    return vals[0] if vals else default


def _trans_mat4(v: np.ndarray) -> np.ndarray:
    m = np.eye(4, dtype=np.float64)
    m[:3, 3] = v
    return m


def _rot_mat4(m3: np.ndarray) -> np.ndarray:
    m = np.eye(4, dtype=np.float64)
    m[:3, :3] = m3
    return m


def _scale_mat4(s: np.ndarray) -> np.ndarray:
    m = np.eye(4, dtype=np.float64)
    m[0, 0], m[1, 1], m[2, 2] = float(s[0]), float(s[1]), float(s[2])
    return m


def compute_fbx_local_matrix(
    meta: FBXNodeXformMeta,
    *,
    unit_scale_m: float,
    t_override_raw: np.ndarray | None = None,
    r_override_deg: np.ndarray | None = None,
    s_override: np.ndarray | None = None,
) -> np.ndarray:
    """Evaluate exact Autodesk FBX local transform matrix in meters."""
    t = (t_override_raw if t_override_raw is not None else meta.lcl_translation_raw) * unit_scale_m
    r_deg = r_override_deg if r_override_deg is not None else meta.lcl_rotation_deg
    s = s_override if s_override is not None else meta.lcl_scaling

    roff = meta.rotation_offset_raw * unit_scale_m
    rp = meta.rotation_pivot_raw * unit_scale_m
    soff = meta.scaling_offset_raw * unit_scale_m
    sp = meta.scaling_pivot_raw * unit_scale_m

    r_pre = euler_deg_to_mat3(meta.pre_rotation_deg, order=0)
    r_lcl = euler_deg_to_mat3(r_deg, order=meta.rotation_order)
    r_post_inv = euler_deg_to_mat3(meta.post_rotation_deg, order=0).T

    rp_inv = -rp
    sp_inv = -sp
    rot_block = _rot_mat4(r_pre @ r_lcl @ r_post_inv)

    return (
        _trans_mat4(t)
        @ _trans_mat4(roff)
        @ _trans_mat4(rp)
        @ rot_block
        @ _trans_mat4(rp_inv)
        @ _trans_mat4(soff)
        @ _trans_mat4(sp)
        @ _scale_mat4(s)
        @ _trans_mat4(sp_inv)
    )


def _decode_layer_vec_attr(
    geo_node: FBXNode,
    layer_name: str,
    data_name: str,
    index_name: str,
    width: int,
    num_ctrl: int,
    poly_ctrl_indices: list[int],
    poly_ids: list[int],
) -> np.ndarray | None:
    layer = geo_node.child(layer_name)
    if layer is None:
        return None
    mapping_node = layer.child("MappingInformationType")
    ref_node = layer.child("ReferenceInformationType")
    data_node = layer.child(data_name)
    if data_node is None:
        return None

    mapping_type = str(mapping_node.prop_val(0, "ByPolygonVertex")) if mapping_node else "ByPolygonVertex"
    ref_type = str(ref_node.prop_val(0, "Direct")) if ref_node else "Direct"

    raw_vals = data_node.array_prop(0).astype(np.float64)
    if raw_vals.size == 0 or raw_vals.size % width != 0:
        return None
    vals = raw_vals.reshape(-1, width)

    idx_node = layer.child(index_name)
    idx_arr = idx_node.array_prop(0).astype(np.int64) if idx_node is not None else None
    n_pv = len(poly_ctrl_indices)

    if ref_type == "IndexToDirect" and idx_arr is not None and idx_arr.size > 0:
        safe_idx = np.clip(idx_arr, 0, len(vals) - 1)
        vals_mapped = vals[safe_idx]
    else:
        vals_mapped = vals

    if mapping_type == "AllSame":
        return np.broadcast_to(vals_mapped[0], (n_pv, width)).copy()
    if mapping_type in ("ByVertice", "ByVertex"):
        ctrl_arr = np.asarray(poly_ctrl_indices, dtype=np.int64)
        if len(vals_mapped) < num_ctrl:
            pad = np.zeros((num_ctrl, width), dtype=np.float64)
            pad[: len(vals_mapped)] = vals_mapped
            vals_mapped = pad
        return vals_mapped[np.clip(ctrl_arr, 0, len(vals_mapped) - 1)]
    if mapping_type == "ByPolygon":
        p_arr = np.asarray(poly_ids, dtype=np.int64)
        return vals_mapped[np.clip(p_arr, 0, len(vals_mapped) - 1)]
    # Default: ByPolygonVertex
    if len(vals_mapped) >= n_pv:
        return vals_mapped[:n_pv]
    out = np.zeros((n_pv, width), dtype=np.float64)
    out[: len(vals_mapped)] = vals_mapped
    return out


def _detect_image_mime(blob: bytes) -> str | None:
    if blob.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if blob.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return None


def _read_curve_arrays(curve_node: FBXNode) -> tuple[np.ndarray, np.ndarray]:
    kt_node = curve_node.child("KeyTime")
    kv_node = curve_node.child("KeyValueFloat")
    if kt_node is None or kv_node is None:
        return np.empty(0, dtype=np.float64), np.empty(0, dtype=np.float64)
    kt = kt_node.array_prop(0).astype(np.float64)
    kv = kv_node.array_prop(0).astype(np.float64)
    n = min(len(kt), len(kv))
    if n == 0:
        return np.empty(0, dtype=np.float64), np.empty(0, dtype=np.float64)
    ts = kt[:n] / FBX_KTIME_PER_SEC
    vs = kv[:n]
    order = np.argsort(ts, kind="mergesort")
    ts = ts[order]
    vs = vs[order]
    keep = np.concatenate([[True], np.diff(ts) > 1e-7])
    return ts[keep], vs[keep]


def _parse_pose_matrices(pose_node: FBXNode, unit_scale_m: float) -> dict[int | str, np.ndarray]:
    out: dict[int | str, np.ndarray] = {}
    for ch in pose_node.children_named("PoseNode"):
        n_ref = ch.child("Node")
        m_node = ch.child("Matrix")
        if n_ref is None or m_node is None:
            continue
        ref_id = n_ref.prop_val(0)
        m_arr = m_node.array_prop(0).astype(np.float64)
        if ref_id is None or m_arr.size != 16:
            continue
        mat = m_arr.reshape(4, 4).T.copy()
        mat[:3, 3] *= unit_scale_m
        out[ref_id] = mat
    return out


def inspect_fbx_bytes(
    raw: bytes,
) -> tuple[GLBDocument, SceneGraphData, list[AnimationClip], SceneInspection, FBXSourceBundle, bytes]:
    """Decode Binary or ASCII FBX bytes into unified GLBDocument + solver structures + preview GLB."""
    version, root_nodes = parse_fbx(raw)

    # 1. GlobalSettings (UnitScaleFactor defaults to 1.0 -> centimeters)
    unit_scale_factor = 1.0
    up_axis = 1
    for rn in root_nodes:
        if rn.name == "GlobalSettings":
            gs = rn.get_properties70()
            unit_scale_factor = float(_prop70_scalar(gs, "UnitScaleFactor", 1.0))
            up_axis = int(_prop70_scalar(gs, "UpAxis", 1))
            break
    if unit_scale_factor <= 0.0:
        unit_scale_factor = 1.0
    unit_scale_m = unit_scale_factor * 0.01

    objects_root = next((n for n in root_nodes if n.name == "Objects"), None)
    conns_root = next((n for n in root_nodes if n.name == "Connections"), None)
    if objects_root is None:
        raise FBXFormatError("FBX file contains no 'Objects' block.")

    # 2. Index Objects and Connections (handles integer IDs and ASCII string keys uniformly)
    obj_by_id: dict[int | str, FBXNode] = {}
    obj_class: dict[int | str, str] = {}
    obj_subtype: dict[int | str, str] = {}
    obj_short_name: dict[int | str, str] = {}
    alias_to_id: dict[str, int | str] = {}
    models_ordered: list[int | str] = []
    poses: list[FBXNode] = []
    anim_stacks: list[int | str] = []

    for obj in objects_root.children:
        raw_id = obj.prop_val(0)
        has_int_id = isinstance(raw_id, int) and not isinstance(raw_id, bool)
        if has_int_id:
            obj_id: int | str = int(raw_id)
            name_prop = str(obj.prop_val(1, ""))
            subtype_prop = str(obj.prop_val(2, ""))
        else:
            name_prop = str(raw_id) if raw_id is not None else str(obj.prop_val(1, ""))
            subtype_prop = str(obj.prop_val(1, "")) if raw_id is not None else str(obj.prop_val(2, ""))
            obj_id = name_prop
        short_name, _cls_suffix = fbx_name_split(name_prop)
        if obj_id == "":
            continue
        obj_by_id[obj_id] = obj
        obj_class[obj_id] = obj.name
        obj_subtype[obj_id] = subtype_prop
        obj_short_name[obj_id] = short_name or f"{obj.name}_{obj_id}"
        if name_prop:
            alias_to_id.setdefault(name_prop, obj_id)
        if short_name:
            alias_to_id.setdefault(f"{obj.name}::{short_name}", obj_id)
        if obj.name == "Model":
            models_ordered.append(obj_id)
        elif obj.name == "Pose":
            poses.append(obj)
        elif obj.name == "AnimationStack":
            anim_stacks.append(obj_id)

    def _resolve_conn_id(val: Any) -> Any:
        if val in obj_by_id:
            return val
        if isinstance(val, str) and val in alias_to_id:
            return alias_to_id[val]
        return val

    # Connections: C: type, child_id, parent_id[, property_name]
    oo_children: dict[int | str, list[int | str]] = {}
    oo_parents: dict[int | str, list[int | str]] = {}
    op_to_parent: dict[int | str, list[tuple[int | str, str]]] = {}
    op_from_child: dict[int | str, list[tuple[int | str, str]]] = {}

    if conns_root is not None:
        for cnode in conns_root.children_named("C"):
            ctype = str(cnode.prop_val(0, "OO"))
            child_id = _resolve_conn_id(cnode.prop_val(1))
            parent_id = _resolve_conn_id(cnode.prop_val(2))
            if child_id is None or parent_id is None:
                continue
            if ctype == "OO":
                oo_children.setdefault(parent_id, []).append(child_id)
                oo_parents.setdefault(child_id, []).append(parent_id)
            elif ctype == "OP":
                prop_name = str(cnode.prop_val(3, ""))
                op_to_parent.setdefault(child_id, []).append((parent_id, prop_name))
                op_from_child.setdefault(parent_id, []).append((child_id, prop_name))

    # 3. Build Scene Tree over Model nodes (ignore parent id 0 root sentinel)
    model_set = set(models_ordered)
    model_parent: dict[int | str, int | str | None] = {}
    model_children: dict[int | str, list[int | str]] = {mid: [] for mid in models_ordered}
    root_models: list[int | str] = []

    for mid in models_ordered:
        parent_candidates = [p for p in oo_parents.get(mid, []) if p in model_set]
        pid = parent_candidates[0] if parent_candidates else None
        model_parent[mid] = pid
        if pid is not None:
            model_children[pid].append(mid)
        else:
            root_models.append(mid)

    # Topological node list mapping glTF node index -> fbx_id
    topo_model_ids: list[int | str] = []
    seen_models: set[int | str] = set()

    def _visit(mid: int | str) -> None:
        if mid in seen_models:
            return
        seen_models.add(mid)
        topo_model_ids.append(mid)
        for ch in model_children.get(mid, []):
            _visit(ch)

    for r_id in root_models:
        _visit(r_id)
    for mid in models_ordered:
        _visit(mid)

    fbx_to_glb = {mid: idx for idx, mid in enumerate(topo_model_ids)}
    glb_to_fbx = {idx: mid for mid, idx in fbx_to_glb.items()}

    # Extract transform metadata + build glTF JSON doc shell
    node_meta: dict[int, FBXNodeXformMeta] = {}
    gltf_nodes: list[dict[str, Any]] = []
    world_rest: dict[int, np.ndarray] = {}

    for g_idx, mid in enumerate(topo_model_ids):
        mnode = obj_by_id[mid]
        p70 = mnode.get_properties70()
        subtype = obj_subtype.get(mid, "")
        meta = FBXNodeXformMeta(
            fbx_id=mid,
            name=obj_short_name[mid],
            model_subtype=subtype,
            rotation_order=int(_prop70_scalar(p70, "RotationOrder", 0)),
            pre_rotation_deg=_prop70_vec3(p70, "PreRotation", [0.0, 0.0, 0.0]),
            post_rotation_deg=_prop70_vec3(p70, "PostRotation", [0.0, 0.0, 0.0]),
            lcl_translation_raw=_prop70_vec3(p70, "Lcl Translation", [0.0, 0.0, 0.0]),
            lcl_rotation_deg=_prop70_vec3(p70, "Lcl Rotation", [0.0, 0.0, 0.0]),
            lcl_scaling=_prop70_vec3(p70, "Lcl Scaling", [1.0, 1.0, 1.0]),
            rotation_offset_raw=_prop70_vec3(p70, "RotationOffset", [0.0, 0.0, 0.0]),
            rotation_pivot_raw=_prop70_vec3(p70, "RotationPivot", [0.0, 0.0, 0.0]),
            scaling_offset_raw=_prop70_vec3(p70, "ScalingOffset", [0.0, 0.0, 0.0]),
            scaling_pivot_raw=_prop70_vec3(p70, "ScalingPivot", [0.0, 0.0, 0.0]),
        )
        node_meta[g_idx] = meta
        m_loc = compute_fbx_local_matrix(meta, unit_scale_m=unit_scale_m)
        t_v, q_v, s_v, _ = decompose_mat4(m_loc)

        pid = model_parent[mid]
        p_world = world_rest[fbx_to_glb[pid]] if pid is not None else np.eye(4, dtype=np.float64)
        world_rest[g_idx] = p_world @ m_loc

        child_indices = [fbx_to_glb[c] for c in model_children.get(mid, []) if c in fbx_to_glb]
        nd: dict[str, Any] = {
            "name": meta.name,
            "translation": [float(v) for v in t_v],
            "rotation": [float(v) for v in q_v],
            "scale": [float(v) for v in s_v],
        }
        if child_indices:
            nd["children"] = child_indices
        gltf_nodes.append(nd)

    bind_pose_mats: dict[int | str, np.ndarray] = {}
    for pnode in poses:
        pid = pnode.prop_val(0)
        ptype = obj_subtype.get(pid, "") or str(pnode.prop_val(2, ""))
        if ptype == "BindPose" or not bind_pose_mats:
            bind_pose_mats.update(_parse_pose_matrices(pnode, unit_scale_m))

    json_doc: dict[str, Any] = {
        "asset": {"version": "2.0", "generator": "bone-snap-fbx-reader"},
        "scene": 0,
        "scenes": [{"nodes": [fbx_to_glb[r] for r in root_models if r in fbx_to_glb]}],
        "nodes": gltf_nodes,
        "buffers": [{"byteLength": 0}],
        "bufferViews": [],
        "accessors": [],
    }
    doc = GLBDocument(json_doc=json_doc, bin_data=bytearray())

    # 4. Decode Materials & Embedded Videos/Textures into glTF materials
    mat_id_to_gltf: dict[int | str, int] = {}
    video_cache: dict[int | str, int] = {}
    tex_cache: dict[int | str, int] = {}

    def _get_or_create_gltf_texture(tex_id: int | str) -> int | None:
        if tex_id in tex_cache:
            return tex_cache[tex_id]
        vid_ids = [cid for cid in oo_children.get(tex_id, []) if obj_class.get(cid) == "Video"]
        if not vid_ids:
            return None
        vid_id = vid_ids[0]
        if vid_id not in video_cache:
            vnode = obj_by_id[vid_id]
            content_node = vnode.child("Content")
            if content_node is None or not content_node.props:
                return None
            blob = content_node.prop_val(0)
            if not isinstance(blob, (bytes, bytearray)):
                return None
            blob_b = bytes(blob)
            mime = _detect_image_mime(blob_b)
            if mime is None:
                return None
            rem = len(doc.bin_data) % 4
            if rem:
                doc.bin_data.extend(b"\x00" * (4 - rem))
            b_off = len(doc.bin_data)
            doc.bin_data.extend(blob_b)
            bvs = doc.json_doc["bufferViews"]
            bv_idx = len(bvs)
            bvs.append({"buffer": 0, "byteOffset": b_off, "byteLength": len(blob_b)})
            imgs = doc.json_doc.setdefault("images", [])
            img_idx = len(imgs)
            imgs.append({"bufferView": bv_idx, "mimeType": mime})
            video_cache[vid_id] = img_idx

        texs = doc.json_doc.setdefault("textures", [])
        tex_idx = len(texs)
        texs.append({"source": video_cache[vid_id]})
        tex_cache[tex_id] = tex_idx
        return tex_idx

    for oid, onode in obj_by_id.items():
        if obj_class.get(oid) != "Material":
            continue
        p70 = onode.get_properties70()
        diff = _prop70_vec3(p70, "DiffuseColor", _DEFAULT_PBR_BASE[:3])
        if float(np.max(diff)) > 1.0:
            diff = np.clip(diff / 255.0, 0.0, 1.0)
        alpha = float(_prop70_scalar(p70, "Opacity", 1.0))
        pbr: dict[str, Any] = {
            "baseColorFactor": [float(diff[0]), float(diff[1]), float(diff[2]), float(np.clip(alpha, 0.0, 1.0))],
            "metallicFactor": 0.12,
            "roughnessFactor": 0.58,
        }
        for tid, prop_name in op_from_child.get(oid, []):
            if obj_class.get(tid) == "Texture" and "Diffuse" in prop_name:
                t_idx = _get_or_create_gltf_texture(tid)
                if t_idx is not None:
                    pbr["baseColorTexture"] = {"index": t_idx}
                break
        mats = doc.json_doc.setdefault("materials", [])
        m_idx = len(mats)
        mats.append({"name": obj_short_name[oid], "pbrMetallicRoughness": pbr})
        mat_id_to_gltf[oid] = m_idx

    # 5. Decode Geometry + Skin/Clusters attached to Mesh Model nodes
    gltf_meshes: list[dict[str, Any]] = []
    gltf_skins: list[dict[str, Any]] = []

    for g_idx, mid in enumerate(topo_model_ids):
        geo_ids = [cid for cid in oo_children.get(mid, []) if obj_class.get(cid) == "Geometry"]
        if not geo_ids:
            continue
        geo_id = geo_ids[0]
        geo_node = obj_by_id[geo_id]
        v_node = geo_node.child("Vertices")
        idx_node = geo_node.child("PolygonVertexIndex")
        if v_node is None or idx_node is None:
            continue

        raw_verts = v_node.array_prop(0).astype(np.float64) * unit_scale_m
        raw_pvi = idx_node.array_prop(0).astype(np.int64)
        if raw_verts.size < 9 or raw_pvi.size < 3:
            continue
        ctrl_pts = raw_verts.reshape(-1, 3)
        n_ctrl = len(ctrl_pts)

        # Unpack polygons into flat PolygonVertex list + triangulated corner tuples
        poly_ctrl: list[int] = []
        poly_ids: list[int] = []
        tri_corner_idx: list[int] = []
        tri_poly_ids: list[int] = []

        cur_poly: list[int] = []
        poly_no = 0
        for raw_ix in raw_pvi.tolist():
            is_end = raw_ix < 0
            c_idx = (~raw_ix) if is_end else raw_ix
            cur_poly.append(len(poly_ctrl))
            poly_ctrl.append(int(np.clip(c_idx, 0, n_ctrl - 1)))
            poly_ids.append(poly_no)
            if is_end:
                if len(cur_poly) >= 3:
                    for k in range(1, len(cur_poly) - 1):
                        tri_corner_idx.extend([cur_poly[0], cur_poly[k], cur_poly[k + 1]])
                        tri_poly_ids.append(poly_no)
                cur_poly = []
                poly_no += 1

        if len(tri_corner_idx) < 3:
            continue

        # Decode normals & UVs at polygon-vertex level so seams stay crisp
        normals_pv = _decode_layer_vec_attr(
            geo_node, "LayerElementNormal", "Normals", "NormalsIndex", 3, n_ctrl, poly_ctrl, poly_ids
        )
        uvs_pv = _decode_layer_vec_attr(
            geo_node, "LayerElementUV", "UV", "UVIndex", 2, n_ctrl, poly_ctrl, poly_ids
        )
        mat_pv = _decode_layer_vec_attr(
            geo_node, "LayerElementMaterial", "Materials", "Materials", 1, n_ctrl, poly_ctrl, poly_ids
        )

        # Skin Deformer / Clusters
        skin_ids = [cid for cid in oo_children.get(geo_id, []) if obj_class.get(cid) == "Deformer" and obj_subtype.get(cid) == "Skin"]
        joint_nodes: list[int] = []
        ibm_list: list[np.ndarray] = []
        ctrl_weights: list[list[tuple[int, float]]] = [[] for _ in range(n_ctrl)]

        if skin_ids:
            skin_id = skin_ids[0]
            cluster_ids = [cid for cid in oo_children.get(skin_id, []) if obj_class.get(cid) == "Deformer"]
            skin_mesh_b = world_rest[g_idx].copy()
            for cid in cluster_ids:
                cl_node = obj_by_id[cid]
                linked_bones = [bid for bid in oo_children.get(cid, []) if bid in fbx_to_glb]
                if not linked_bones:
                    continue
                bone_glb_idx = fbx_to_glb[linked_bones[0]]
                j_pos_in_skin = len(joint_nodes)
                joint_nodes.append(bone_glb_idx)

                # Transform = mesh world at bind, TransformLink = joint world at bind
                t_node = cl_node.child("Transform")
                tl_node = cl_node.child("TransformLink")
                if t_node is not None and t_node.array_prop(0).size == 16:
                    m_mesh_b = t_node.array_prop(0).astype(np.float64).reshape(4, 4).T.copy()
                    m_mesh_b[:3, 3] *= unit_scale_m
                else:
                    m_mesh_b = world_rest[g_idx].copy()
                if j_pos_in_skin == 0:
                    skin_mesh_b = m_mesh_b.copy()

                if tl_node is not None and tl_node.array_prop(0).size == 16:
                    m_bone_b = tl_node.array_prop(0).astype(np.float64).reshape(4, 4).T.copy()
                    m_bone_b[:3, 3] *= unit_scale_m
                elif linked_bones[0] in bind_pose_mats:
                    m_bone_b = bind_pose_mats[linked_bones[0]]
                else:
                    m_bone_b = world_rest[bone_glb_idx].copy()

                ibm = np.linalg.inv(m_bone_b) @ m_mesh_b
                ibm_list.append(ibm)

                idx_c = cl_node.child("Indexes")
                wt_c = cl_node.child("Weights")
                if idx_c is not None and wt_c is not None:
                    v_idxs = idx_c.array_prop(0).astype(np.int64)
                    v_wts = wt_c.array_prop(0).astype(np.float64)
                    for vi, wv in zip(v_idxs.tolist(), v_wts.tolist()):
                        if 0 <= vi < n_ctrl and wv > 1e-6:
                            ctrl_weights[vi].append((j_pos_in_skin, float(wv)))

            # Complete partial-skinned armatures so non-deforming LimbNode/Skeleton children remain retargetable
            if joint_nodes:
                joint_set = set(joint_nodes)
                skel_roots: list[int | str] = []
                for j_idx in joint_nodes:
                    cur: int | str | None = glb_to_fbx[j_idx]
                    while cur is not None:
                        pid = model_parent.get(cur)
                        if pid is None or obj_subtype.get(pid, "") == "Mesh":
                            if cur not in skel_roots:
                                skel_roots.append(cur)
                            break
                        cur = pid
                stack = list(skel_roots)
                while stack:
                    cur_mid = stack.pop(0)
                    cur_glb = fbx_to_glb.get(cur_mid)
                    if cur_glb is None:
                        continue
                    cur_st = node_meta[cur_glb].model_subtype
                    if cur_st != "Mesh" and cur_glb not in joint_set and cur_glb != g_idx:
                        if cur_st in ("LimbNode", "Skeleton", "Root", "Null", ""):
                            joint_set.add(cur_glb)
                            joint_nodes.append(cur_glb)
                            m_bone_b = bind_pose_mats.get(cur_mid, world_rest[cur_glb])
                            ibm_list.append(np.linalg.inv(m_bone_b) @ skin_mesh_b)
                    for ch_mid in model_children.get(cur_mid, []):
                        ch_glb = fbx_to_glb.get(ch_mid)
                        if ch_glb is not None and node_meta[ch_glb].model_subtype != "Mesh":
                            stack.append(ch_mid)

        # Pack top-4 normalized skin weights per control point
        ctrl_j4 = np.zeros((n_ctrl, 4), dtype=np.uint16)
        ctrl_w4 = np.zeros((n_ctrl, 4), dtype=np.float32)
        if joint_nodes:
            for vi in range(n_ctrl):
                pairs = sorted(ctrl_weights[vi], key=lambda x: -x[1])[:4]
                tot = sum(w for _, w in pairs)
                if tot > 1e-8:
                    for k, (ji, wv) in enumerate(pairs):
                        ctrl_j4[vi, k] = ji
                        ctrl_w4[vi, k] = float(wv / tot)
                else:
                    ctrl_w4[vi, 0] = 1.0

        # Expand corners into dense vertex buffers grouped cleanly by material index
        tri_corners = np.asarray(tri_corner_idx, dtype=np.int64)
        ctrl_idx_flat = np.asarray([poly_ctrl[c] for c in tri_corners], dtype=np.int64)
        pos_flat = ctrl_pts[ctrl_idx_flat].astype(np.float32)

        if normals_pv is not None:
            nrm_flat = normals_pv[tri_corners].astype(np.float32)
            norms_l = np.linalg.norm(nrm_flat, axis=-1, keepdims=True)
            nrm_flat = np.where(norms_l > 1e-6, nrm_flat / np.where(norms_l > 1e-6, norms_l, 1.0), np.array([0.0, 1.0, 0.0], dtype=np.float32))
        else:
            # Flat geometric triangle normals fallback
            p_tris = pos_flat.reshape(-1, 3, 3)
            e1 = p_tris[:, 1] - p_tris[:, 0]
            e2 = p_tris[:, 2] - p_tris[:, 0]
            fn = np.cross(e1, e2)
            fl = np.linalg.norm(fn, axis=-1, keepdims=True)
            fn = np.where(fl > 1e-9, fn / np.where(fl > 1e-9, fl, 1.0), np.array([0.0, 1.0, 0.0], dtype=np.float32))
            nrm_flat = np.repeat(fn, 3, axis=0)

        if uvs_pv is not None:
            uv_flat = uvs_pv[tri_corners].copy()
            # Flip V from FBX bottom-left origin to glTF top-left origin
            uv_flat[:, 1] = 1.0 - uv_flat[:, 1]
            uv_flat = uv_flat.astype(np.float32)
        else:
            uv_flat = None

        model_mats = [cid for cid in oo_children.get(mid, []) if cid in mat_id_to_gltf]
        n_tris = len(tri_corners) // 3
        if mat_pv is not None and model_mats:
            tri_mat_local = np.array([int(mat_pv[tri_corners[t * 3], 0]) for t in range(n_tris)], dtype=np.int64)
        else:
            tri_mat_local = np.zeros(n_tris, dtype=np.int64)

        primitives: list[dict[str, Any]] = []
        for local_m in sorted(set(tri_mat_local.tolist())):
            t_mask = tri_mat_local == local_m
            v_indices = np.flatnonzero(np.repeat(t_mask, 3))
            sub_pos = pos_flat[v_indices]
            sub_nrm = nrm_flat[v_indices]
            sub_idx = np.arange(len(v_indices), dtype=np.uint32)

            acc_pos = append_buffer_accessor(doc, sub_pos, accessor_type="VEC3", component_type=CT_FLOAT, include_minmax=True)
            acc_nrm = append_buffer_accessor(doc, sub_nrm, accessor_type="VEC3", component_type=CT_FLOAT)
            acc_idx = append_buffer_accessor(doc, sub_idx, accessor_type="SCALAR", component_type=CT_UNSIGNED_INT)
            attrs: dict[str, int] = {"POSITION": acc_pos, "NORMAL": acc_nrm}
            if uv_flat is not None:
                attrs["TEXCOORD_0"] = append_buffer_accessor(doc, uv_flat[v_indices], accessor_type="VEC2", component_type=CT_FLOAT)
            if joint_nodes:
                sub_ctrl = ctrl_idx_flat[v_indices]
                attrs["JOINTS_0"] = append_buffer_accessor(doc, ctrl_j4[sub_ctrl], accessor_type="VEC4", component_type=CT_UNSIGNED_SHORT)
                attrs["WEIGHTS_0"] = append_buffer_accessor(doc, ctrl_w4[sub_ctrl], accessor_type="VEC4", component_type=CT_FLOAT)

            prim: dict[str, Any] = {"attributes": attrs, "indices": acc_idx}
            mat_gltf_idx: int | None = None
            if 0 <= local_m < len(model_mats):
                mat_gltf_idx = mat_id_to_gltf[model_mats[local_m]]
            elif model_mats:
                mat_gltf_idx = mat_id_to_gltf[model_mats[0]]
            if mat_gltf_idx is not None:
                prim["material"] = mat_gltf_idx
                mat_list = doc.json_doc.get("materials", [])
                if mat_gltf_idx < len(mat_list) and "TEXCOORD_0" not in attrs:
                    if "baseColorTexture" in mat_list[mat_gltf_idx].get("pbrMetallicRoughness", {}):
                        attrs["TEXCOORD_0"] = append_buffer_accessor(
                            doc,
                            np.zeros((len(v_indices), 2), dtype=np.float32),
                            accessor_type="VEC2",
                            component_type=CT_FLOAT,
                        )
            primitives.append(prim)

        mesh_idx = len(gltf_meshes)
        gltf_meshes.append({"name": obj_short_name[mid], "primitives": primitives})
        gltf_nodes[g_idx]["mesh"] = mesh_idx

        if joint_nodes:
            ibm_cols = np.stack([m.T.astype(np.float32) for m in ibm_list], axis=0)
            acc_ibm = append_buffer_accessor(doc, ibm_cols.reshape(len(joint_nodes), 16), accessor_type="MAT4", component_type=CT_FLOAT)
            skin_idx = len(gltf_skins)
            gltf_skins.append({"joints": joint_nodes, "inverseBindMatrices": acc_ibm})
            gltf_nodes[g_idx]["skin"] = skin_idx

    limb_nodes = [
        g_idx
        for g_idx in range(len(topo_model_ids))
        if node_meta[g_idx].model_subtype in ("LimbNode", "Skeleton", "Root")
    ]
    if limb_nodes:
        doc.json_doc["extras"] = {"boneSnapLimbNodes": limb_nodes}

    if gltf_meshes:
        doc.json_doc["meshes"] = gltf_meshes
    if gltf_skins:
        doc.json_doc["skins"] = gltf_skins
    if "materials" not in doc.json_doc and gltf_meshes:
        doc.json_doc["materials"] = [
            {"name": "FBX_Default", "pbrMetallicRoughness": {"baseColorFactor": _DEFAULT_PBR_BASE, "roughnessFactor": 0.65}}
        ]
        for m in gltf_meshes:
            for p in m["primitives"]:
                p.setdefault("material", 0)

    # 6. Decode AnimationStacks -> glTF animation clips cleanly (PreRotation-aware)
    gltf_anims: list[dict[str, Any]] = []
    for st_idx, stack_id in enumerate(anim_stacks):
        layer_ids = [cid for cid in oo_children.get(stack_id, []) if obj_class.get(cid) == "AnimationLayer"]
        if not layer_ids:
            continue
        # Primary layer first (base motion clip)
        layer_id = layer_ids[0]
        curve_nodes = [cid for cid in oo_children.get(layer_id, []) if obj_class.get(cid) == "AnimationCurveNode"]

        # Group by target glTF node -> ("T" | "R" | "S") -> {axis_idx: (ts, vs)}
        node_tracks: dict[int, dict[str, dict[int, tuple[np.ndarray, np.ndarray]]]] = {}
        for cn_id in curve_nodes:
            cn_obj = obj_by_id.get(cn_id)
            if cn_obj is None:
                continue
            cn_p70 = cn_obj.get_properties70()
            default_xyz = [
                float(_prop70_scalar(cn_p70, "d|X", 0.0)),
                float(_prop70_scalar(cn_p70, "d|Y", 0.0)),
                float(_prop70_scalar(cn_p70, "d|Z", 0.0)),
            ]
            curves_xyz: dict[int, tuple[np.ndarray, np.ndarray]] = {}
            for curve_id, chan_name in op_from_child.get(cn_id, []):
                if obj_class.get(curve_id) != "AnimationCurve":
                    continue
                ax = 0 if chan_name.endswith("X") else (1 if chan_name.endswith("Y") else (2 if chan_name.endswith("Z") else -1))
                if ax < 0:
                    continue
                ts_c, vs_c = _read_curve_arrays(obj_by_id[curve_id])
                if len(ts_c) > 0:
                    curves_xyz[ax] = (ts_c, vs_c)
            if not curves_xyz:
                continue

            for parent_mid, prop_name in op_to_parent.get(cn_id, []):
                if parent_mid not in fbx_to_glb:
                    continue
                g_idx = fbx_to_glb[parent_mid]
                kind = (
                    "T" if "Translation" in prop_name
                    else ("R" if "Rotation" in prop_name else ("S" if "Scaling" in prop_name else ""))
                )
                if not kind:
                    continue
                # Fill missing XYZ axes with default channel constant
                merged_t = np.sort(np.concatenate([c[0] for c in curves_xyz.values()]))
                keep_t = np.concatenate([[True], np.diff(merged_t) > 1e-6])
                ts_u = merged_t[keep_t]
                vals_u = np.zeros((len(ts_u), 3), dtype=np.float64)
                for ax in range(3):
                    if ax in curves_xyz:
                        vals_u[:, ax] = np.interp(ts_u, curves_xyz[ax][0], curves_xyz[ax][1])
                    else:
                        vals_u[:, ax] = default_xyz[ax]
                node_tracks.setdefault(g_idx, {})[kind] = {0: (ts_u, vals_u[:, 0]), 1: (ts_u, vals_u[:, 1]), 2: (ts_u, vals_u[:, 2])}

        samplers: list[dict[str, Any]] = []
        channels: list[dict[str, Any]] = []
        ts_cache: dict[bytes, int] = {}

        def _time_acc(ts_arr: np.ndarray) -> int:
            f32 = np.ascontiguousarray(ts_arr, dtype=np.float32)
            k = f32.tobytes()
            if k not in ts_cache:
                ts_cache[k] = append_buffer_accessor(doc, f32, accessor_type="SCALAR", component_type=CT_FLOAT, include_minmax=True)
            return ts_cache[k]

        for g_idx, kinds in sorted(node_tracks.items()):
            meta = node_meta[g_idx]
            if "T" in kinds:
                ts_u = kinds["T"][0][0]
                t_raw = np.column_stack([kinds["T"][ax][1] for ax in range(3)])
                if np.allclose(meta.rotation_offset_raw, 0.0) and np.allclose(meta.rotation_pivot_raw, 0.0):
                    t_m = (t_raw * unit_scale_m).astype(np.float32)
                else:
                    t_m = np.empty_like(t_raw, dtype=np.float32)
                    for i in range(len(ts_u)):
                        mat_i = compute_fbx_local_matrix(meta, unit_scale_m=unit_scale_m, t_override_raw=t_raw[i])
                        t_m[i] = mat_i[:3, 3].astype(np.float32)
                acc_in = _time_acc(ts_u)
                acc_out = append_buffer_accessor(doc, t_m, accessor_type="VEC3", component_type=CT_FLOAT)
                samplers.append({"input": acc_in, "interpolation": "LINEAR", "output": acc_out})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": g_idx, "path": "translation"}})

            if "R" in kinds:
                ts_u = kinds["R"][0][0]
                r_deg = np.column_stack([kinds["R"][ax][1] for ax in range(3)])
                # Evaluate full PreRotation * R_lcl * PostRotation^-1 into glTF local quaternions
                r_pre = euler_deg_to_mat3(meta.pre_rotation_deg, order=0)
                r_post_inv = euler_deg_to_mat3(meta.post_rotation_deg, order=0).T
                r_lcl = euler_deg_to_mat3(r_deg, order=meta.rotation_order)
                r_full = r_pre[None, :, :] @ r_lcl @ r_post_inv[None, :, :]
                from .math3d import mat3_to_quat
                q_arr = unwrap_quat_hemisphere(mat3_to_quat(r_full)).astype(np.float32)
                acc_in = _time_acc(ts_u)
                acc_out = append_buffer_accessor(doc, q_arr, accessor_type="VEC4", component_type=CT_FLOAT)
                samplers.append({"input": acc_in, "interpolation": "LINEAR", "output": acc_out})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": g_idx, "path": "rotation"}})

            if "S" in kinds:
                ts_u = kinds["S"][0][0]
                s_raw = np.column_stack([kinds["S"][ax][1] for ax in range(3)]).astype(np.float32)
                acc_in = _time_acc(ts_u)
                acc_out = append_buffer_accessor(doc, s_raw, accessor_type="VEC3", component_type=CT_FLOAT)
                samplers.append({"input": acc_in, "interpolation": "LINEAR", "output": acc_out})
                channels.append({"sampler": len(samplers) - 1, "target": {"node": g_idx, "path": "scale"}})

        if channels:
            gltf_anims.append(
                {
                    "name": obj_short_name.get(stack_id, f"FBX_Anim_{st_idx}"),
                    "samplers": samplers,
                    "channels": channels,
                }
            )

    if gltf_anims:
        doc.json_doc["animations"] = gltf_anims

    # 7. Finalize GLBDocument -> inspect with exact glTF skeleton/clip core + pack preview GLB
    preview_glb = pack_glb(doc)
    diagnostics = [f"Parsed FBX v{version / 1000.0:.1f} ({len(topo_model_ids)} nodes, unitScale={unit_scale_factor:g})."]
    scene_graph = extract_scene_graph(doc)
    clips = extract_animations(doc, diagnostics=diagnostics)
    skeleton = extract_skeleton(doc, scene_graph, clips, diagnostics=diagnostics)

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
        has_draco=False,
        diagnostics=diagnostics,
        source_format="fbx",
    )
    bundle = FBXSourceBundle(
        version=version,
        root_nodes=root_nodes,
        unit_scale_m=unit_scale_m,
        up_axis=up_axis,
        glb_node_to_fbx_id=glb_to_fbx,
        fbx_id_to_glb_node=fbx_to_glb,
        node_xform_meta=node_meta,
        root_model_ids=root_models,
    )
    return doc, scene_graph, clips, inspection, bundle, preview_glb
