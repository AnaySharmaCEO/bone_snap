"""Cleanroom MIT Binary FBX 7.4 writer (pass-through target.fbx + GLB->FBX synthesis)."""

from __future__ import annotations

import copy
from typing import Any

import numpy as np

from .codec import GLBDocument, decode_accessor
from .fbx_bin import FBX_KTIME_PER_SEC, FBXNode, fbx_pack_name, pack_fbx_bin
from .fbx_reader import FBXSourceBundle
from .math3d import (
    euler_deg_to_mat3,
    mat3_to_euler_deg,
    polar_pure_rotation,
    quat_to_euler_deg,
    quat_to_mat3,
    trs_to_mat4,
)
from .skeleton import SceneGraphData


class _IdGen:
    def __init__(self, start: int = 1000000) -> None:
        self._cur = int(start)

    def next(self) -> int:
        self._cur += 1
        return self._cur


def _p70_vec3(name: str, ptype1: str, ptype2: str, xyz: np.ndarray | list[float], flags: str = "A") -> FBXNode:
    return FBXNode(
        "P",
        props=[
            ("S", name),
            ("S", ptype1),
            ("S", ptype2),
            ("S", flags),
            ("D", float(xyz[0])),
            ("D", float(xyz[1])),
            ("D", float(xyz[2])),
        ],
        has_block=False,
    )


def _p70_num(name: str, ptype1: str, ptype2: str, tc: str, val: Any, flags: str = "") -> FBXNode:
    return FBXNode(
        "P",
        props=[("S", name), ("S", ptype1), ("S", ptype2), ("S", flags), (tc, val)],
        has_block=False,
    )


def _make_fbx_header(version: int = 7400) -> FBXNode:
    return FBXNode(
        "FBXHeaderExtension",
        children=[
            FBXNode("FBXHeaderVersion", [("I", 1003)], has_block=False),
            FBXNode("FBXVersion", [("I", version)], has_block=False),
            FBXNode("EncryptionType", [("I", 0)], has_block=False),
            FBXNode("Creator", [("S", "bone-snap v0.1.0")], has_block=False),
        ],
        has_block=True,
    )


def _make_global_settings(stop_ktime: int, unit_scale_factor: float = 1.0) -> FBXNode:
    p70 = FBXNode(
        "Properties70",
        children=[
            _p70_num("UpAxis", "int", "Integer", "I", 1),
            _p70_num("UpAxisSign", "int", "Integer", "I", 1),
            _p70_num("FrontAxis", "int", "Integer", "I", 2),
            _p70_num("FrontAxisSign", "int", "Integer", "I", 1),
            _p70_num("CoordAxis", "int", "Integer", "I", 0),
            _p70_num("CoordAxisSign", "int", "Integer", "I", 1),
            _p70_num("OriginalUpAxis", "int", "Integer", "I", 1),
            _p70_num("OriginalUpAxisSign", "int", "Integer", "I", 1),
            _p70_num("UnitScaleFactor", "double", "Number", "D", float(unit_scale_factor)),
            _p70_num("OriginalUnitScaleFactor", "double", "Number", "D", float(unit_scale_factor)),
            _p70_num("TimeSpanStart", "KTime", "Time", "L", 0),
            _p70_num("TimeSpanStop", "KTime", "Time", "L", int(stop_ktime)),
        ],
        has_block=True,
    )
    return FBXNode(
        "GlobalSettings",
        children=[FBXNode("Version", [("I", 1000)], has_block=False), p70],
        has_block=True,
    )


def _make_documents(doc_id: int = 1001) -> FBXNode:
    p70 = FBXNode(
        "Properties70",
        children=[
            FBXNode("P", [("S", "SourceObject"), ("S", "object"), ("S", ""), ("S", "")], has_block=False),
            _p70_num("ActiveAnimStackName", "KString", "", "S", ""),
        ],
        has_block=True,
    )
    doc_node = FBXNode(
        "Document",
        props=[("L", doc_id), ("S", "Scene"), ("S", "Scene")],
        children=[p70, FBXNode("RootNode", [("L", 0)], has_block=False)],
        has_block=True,
    )
    return FBXNode(
        "Documents",
        children=[FBXNode("Count", [("I", 1)], has_block=False), doc_node],
        has_block=True,
    )


def _make_takes(anim_name: str, stop_ktime: int) -> FBXNode:
    take = FBXNode(
        "Take",
        props=[("S", anim_name)],
        children=[
            FBXNode("FileName", [("S", f"{anim_name}.tak")], has_block=False),
            FBXNode("LocalTime", [("L", 0), ("L", int(stop_ktime))], has_block=False),
            FBXNode("ReferenceTime", [("L", 0), ("L", int(stop_ktime))], has_block=False),
        ],
        has_block=True,
    )
    return FBXNode(
        "Takes",
        children=[FBXNode("Current", [("S", anim_name)], has_block=False), take],
        has_block=True,
    )


def _make_anim_curve(ids: _IdGen, ts_sec: np.ndarray, vals: np.ndarray) -> tuple[int, FBXNode]:
    cid = ids.next()
    k_times = np.rint(np.asarray(ts_sec, dtype=np.float64) * FBX_KTIME_PER_SEC).astype(np.int64)
    k_vals = np.asarray(vals, dtype=np.float32)
    n_keys = int(len(k_times))
    default_v = float(k_vals[0]) if n_keys > 0 else 0.0
    flags = np.full(max(1, n_keys), 8456, dtype=np.int32)  # eInterpolationLinear
    node = FBXNode(
        "AnimationCurve",
        props=[("L", cid), ("S", fbx_pack_name("", "AnimCurve")), ("S", "")],
        children=[
            FBXNode("Default", [("D", default_v)], has_block=False),
            FBXNode("KeyVer", [("I", 4008)], has_block=False),
            FBXNode("KeyTime", [("l", k_times)], has_block=False),
            FBXNode("KeyValueFloat", [("f", k_vals)], has_block=False),
            FBXNode("KeyAttrFlags", [("i", flags)], has_block=False),
            FBXNode("KeyAttrDataFloat", [("f", np.zeros(4, dtype=np.float32))], has_block=False),
            FBXNode("KeyAttrRefCount", [("i", np.array([max(1, n_keys)], dtype=np.int32))], has_block=False),
        ],
        has_block=True,
    )
    return cid, node


def _add_anim_channel_tracks(
    ids: _IdGen,
    objects: FBXNode,
    conns: FBXNode,
    *,
    anim_name: str,
    duration_sec: float,
    model_rot_tracks: dict[int | str, tuple[np.ndarray, np.ndarray]],
    model_trans_tracks: dict[int | str, tuple[np.ndarray, np.ndarray]],
) -> dict[str, int]:
    """Append AnimationStack, AnimationLayer, CurveNodes, and Curves; return added object counts."""
    stop_ktime = max(1, int(round(duration_sec * FBX_KTIME_PER_SEC)))
    stack_id = ids.next()
    layer_id = ids.next()

    stack_p70 = FBXNode(
        "Properties70",
        children=[
            _p70_num("LocalStart", "KTime", "Time", "L", 0),
            _p70_num("LocalStop", "KTime", "Time", "L", stop_ktime),
            _p70_num("ReferenceStart", "KTime", "Time", "L", 0),
            _p70_num("ReferenceStop", "KTime", "Time", "L", stop_ktime),
        ],
        has_block=True,
    )
    objects.children.append(
        FBXNode(
            "AnimationStack",
            props=[("L", stack_id), ("S", fbx_pack_name(anim_name, "AnimStack")), ("S", "")],
            children=[stack_p70],
            has_block=True,
        )
    )
    objects.children.append(
        FBXNode(
            "AnimationLayer",
            props=[("L", layer_id), ("S", fbx_pack_name("BaseLayer", "AnimLayer")), ("S", "")],
            children=[],
            has_block=True,
        )
    )
    conns.children.append(FBXNode("C", [("S", "OO"), ("L", layer_id), ("L", stack_id)], has_block=False))

    cn_count = 0
    curve_count = 0

    def _emit_xyz_curvenode(
        target_model_id: int | str,
        fbx_prop: str,
        short_lbl: str,
        ts: np.ndarray,
        xyz: np.ndarray,
    ) -> None:
        nonlocal cn_count, curve_count
        cn_id = ids.next()
        cn_count += 1
        d0 = xyz[0] if len(xyz) > 0 else np.zeros(3)
        cn_p70 = FBXNode(
            "Properties70",
            children=[
                _p70_num("d|X", "Number", "", "D", float(d0[0])),
                _p70_num("d|Y", "Number", "", "D", float(d0[1])),
                _p70_num("d|Z", "Number", "", "D", float(d0[2])),
            ],
            has_block=True,
        )
        objects.children.append(
            FBXNode(
                "AnimationCurveNode",
                props=[("L", cn_id), ("S", fbx_pack_name(short_lbl, "AnimCurveNode")), ("S", "")],
                children=[cn_p70],
                has_block=True,
            )
        )
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", cn_id), ("L", layer_id)], has_block=False))
        id_tc = "S" if isinstance(target_model_id, str) else "L"
        conns.children.append(
            FBXNode("C", [("S", "OP"), ("L", cn_id), (id_tc, target_model_id), ("S", fbx_prop)], has_block=False)
        )

        for ax, ch_lbl in enumerate(("d|X", "d|Y", "d|Z")):
            cid, cnode = _make_anim_curve(ids, ts, xyz[:, ax])
            curve_count += 1
            objects.children.append(cnode)
            conns.children.append(FBXNode("C", [("S", "OP"), ("L", cid), ("L", cn_id), ("S", ch_lbl)], has_block=False))

    for mid, (ts_t, t_raw) in model_trans_tracks.items():
        _emit_xyz_curvenode(mid, "Lcl Translation", "T", ts_t, t_raw)
    for mid, (ts_r, r_deg) in model_rot_tracks.items():
        _emit_xyz_curvenode(mid, "Lcl Rotation", "R", ts_r, r_deg)

    return {
        "AnimationStack": 1,
        "AnimationLayer": 1,
        "AnimationCurveNode": cn_count,
        "AnimationCurve": curve_count,
    }


def _update_definitions_counts(root_nodes: list[FBXNode], object_counts: dict[str, int]) -> None:
    defs = next((n for n in root_nodes if n.name == "Definitions"), None)
    if defs is None:
        defs = FBXNode("Definitions", has_block=True)
        defs.children.append(FBXNode("Version", [("I", 100)], has_block=False))
        defs.children.append(FBXNode("Count", [("I", 0)], has_block=False))
        root_nodes.append(defs)

    existing_ot = {str(ch.prop_val(0)): ch for ch in defs.children_named("ObjectType")}
    for obj_type, cnt in object_counts.items():
        if obj_type in existing_ot:
            ot = existing_ot[obj_type]
            cnode = ot.child("Count")
            if cnode is not None:
                cnode.props = [("I", int(cnt))]
            else:
                ot.children.append(FBXNode("Count", [("I", int(cnt))], has_block=False))
        elif cnt > 0:
            defs.children.append(
                FBXNode(
                    "ObjectType",
                    props=[("S", obj_type)],
                    children=[FBXNode("Count", [("I", int(cnt))], has_block=False)],
                    has_block=True,
                )
            )

    total_cnt = sum(
        int(ch.child("Count").prop_val(0, 0))
        for ch in defs.children_named("ObjectType")
        if ch.child("Count") is not None
    )
    tot_node = defs.child("Count")
    if tot_node is not None:
        tot_node.props = [("I", total_cnt)]


def _max_object_id(objects: FBXNode) -> int:
    max_id = 1000000
    for ch in objects.children:
        v = ch.prop_val(0)
        if isinstance(v, int) and v > max_id:
            max_id = v
    return max_id


def pack_retargeted_fbx_passthrough(
    fbx_bundle: FBXSourceBundle,
    times: np.ndarray,
    rot_tracks: dict[int, np.ndarray | tuple[np.ndarray, np.ndarray]],
    trans_tracks: dict[int, np.ndarray | tuple[np.ndarray, np.ndarray]],
    *,
    animation_name: str = "bone_snap_retargeted",
    scale_multiplier: float = 1.0,
) -> bytes:
    """Losslessly inject retargeted tracks into a parsed target FBX container, writing Binary FBX 7.4."""
    root_nodes = copy.deepcopy(fbx_bundle.root_nodes)
    objects = next((n for n in root_nodes if n.name == "Objects"), None)
    conns = next((n for n in root_nodes if n.name == "Connections"), None)
    if objects is None or conns is None:
        raise FBXFormatError("Target FBX missing 'Objects' or 'Connections' during pass-through export.")

    # Scale original target geometry & rest translations cleanly only if export scale normalization was requested
    if abs(scale_multiplier - 1.0) > 1e-6:
        for obj in objects.children:
            if obj.name == "Model":
                p70 = obj.get_properties70()
                for pname in ("Lcl Translation", "RotationOffset", "RotationPivot", "ScalingOffset", "ScalingPivot"):
                    if pname in p70:
                        vals = [float(v) * scale_multiplier for v in p70[pname][3][:3]]
                        obj.set_property70(
                            pname, p70[pname][0], p70[pname][1], p70[pname][2], [("D", v) for v in vals]
                        )
            elif obj.name == "Geometry":
                vnode = obj.child("Vertices")
                if vnode is not None and vnode.props:
                    tc, arr = vnode.props[0]
                    vnode.props[0] = (tc, np.asarray(arr, dtype=np.float64) * scale_multiplier)
            elif obj.name == "Deformer" and obj.prop_val(2) == "Cluster":
                for mname in ("Transform", "TransformLink"):
                    mn = obj.child(mname)
                    if mn is not None and mn.array_prop(0).size == 16:
                        tc = mn.props[0][0]
                        arr = np.asarray(mn.props[0][1], dtype=np.float64).copy()
                        arr[12:15] *= scale_multiplier
                        mn.props[0] = (tc, arr)
            elif obj.name == "Pose":
                for pnode in obj.children_named("PoseNode"):
                    mn = pnode.child("Matrix")
                    if mn is not None and mn.array_prop(0).size == 16:
                        tc = mn.props[0][0]
                        arr = np.asarray(mn.props[0][1], dtype=np.float64).copy()
                        arr[12:15] *= scale_multiplier
                        mn.props[0] = (tc, arr)

    # Strip old animation objects & connections while leaving meshes, skins, materials, and models intact
    anim_types = {"AnimationStack", "AnimationLayer", "AnimationCurveNode", "AnimationCurve"}
    removed_ids: set[Any] = set()
    kept_objs: list[FBXNode] = []
    for ch in objects.children:
        if ch.name in anim_types:
            oid = ch.prop_val(0)
            if oid is not None:
                removed_ids.add(oid)
            if ch.prop_val(1) is not None:
                removed_ids.add(ch.prop_val(1))
        else:
            kept_objs.append(ch)
    objects.children = kept_objs

    conns.children = [
        c
        for c in conns.children
        if c.prop_val(1) not in removed_ids and c.prop_val(2) not in removed_ids
    ]

    # Convert solved metric translations & PreRotation-compensated quaternions back into FBX units/Euler degrees
    inv_fbx_scale = (scale_multiplier / fbx_bundle.unit_scale_m) if fbx_bundle.unit_scale_m > 1e-12 else 100.0
    model_trans: dict[int | str, tuple[np.ndarray, np.ndarray]] = {}
    model_rot: dict[int | str, tuple[np.ndarray, np.ndarray]] = {}
    max_t = float(times[-1]) if len(times) > 0 else 0.0

    for g_idx, raw_t in trans_tracks.items():
        if g_idx not in fbx_bundle.glb_node_to_fbx_id:
            continue
        fbx_id = fbx_bundle.glb_node_to_fbx_id[g_idx]
        ch_t, ch_v = raw_t if isinstance(raw_t, tuple) else (times, raw_t)
        if len(ch_t) > 0:
            max_t = max(max_t, float(ch_t[-1]))
        model_trans[fbx_id] = (ch_t, np.asarray(ch_v, dtype=np.float64) * inv_fbx_scale)

    for g_idx, raw_r in rot_tracks.items():
        if g_idx not in fbx_bundle.glb_node_to_fbx_id:
            continue
        fbx_id = fbx_bundle.glb_node_to_fbx_id[g_idx]
        meta = fbx_bundle.node_xform_meta.get(g_idx)
        ch_t, ch_q = raw_r if isinstance(raw_r, tuple) else (times, raw_r)
        if len(ch_t) > 0:
            max_t = max(max_t, float(ch_t[-1]))

        r_full = quat_to_mat3(ch_q)
        if meta is not None:
            r_pre = euler_deg_to_mat3(meta.pre_rotation_deg, order=0)
            r_post = euler_deg_to_mat3(meta.post_rotation_deg, order=0)
            # Undo PreRotation & inv(PostRotation): R_curve = R_pre^T @ R_full @ R_post
            r_curve = np.swapaxes(r_pre, -1, -2)[None, :, :] @ r_full @ r_post[None, :, :]
            eul_deg = mat3_to_euler_deg(r_curve, order=meta.rotation_order, unwrap=True)
        else:
            eul_deg = mat3_to_euler_deg(r_full, order=0, unwrap=True)
        model_rot[fbx_id] = (ch_t, eul_deg)

    ids = _IdGen(_max_object_id(objects))
    anim_counts = _add_anim_channel_tracks(
        ids,
        objects,
        conns,
        anim_name=animation_name,
        duration_sec=max_t,
        model_rot_tracks=model_rot,
        model_trans_tracks=model_trans,
    )

    # Update GlobalSettings timespan & Takes
    stop_ktime = max(1, int(round(max_t * FBX_KTIME_PER_SEC)))
    for rn in root_nodes:
        if rn.name == "GlobalSettings":
            rn.set_property70("TimeSpanStart", "KTime", "Time", "", [("L", 0)])
            rn.set_property70("TimeSpanStop", "KTime", "Time", "", [("L", stop_ktime)])
    root_nodes = [rn for rn in root_nodes if rn.name != "Takes"]
    root_nodes.append(_make_takes(animation_name, stop_ktime))

    # Count all Objects per type cleanly
    counts: dict[str, int] = dict(anim_counts)
    for ch in objects.children:
        if ch.name not in anim_types:
            counts[ch.name] = counts.get(ch.name, 0) + 1
    _update_definitions_counts(root_nodes, counts)

    return pack_fbx_bin(root_nodes, version=7400)


def pack_glb_as_fbx(
    tgt_doc: GLBDocument,
    tgt_graph: SceneGraphData,
    times: np.ndarray,
    rot_tracks: dict[int, np.ndarray | tuple[np.ndarray, np.ndarray]],
    trans_tracks: dict[int, np.ndarray | tuple[np.ndarray, np.ndarray]],
    *,
    animation_name: str = "bone_snap_retargeted",
    scale_multiplier: float = 1.0,
) -> bytes:
    """Synthesize a Unity/UE5/Blender-compatible Binary FBX 7.4 file from a retargeted GLB."""
    # FBX defaults to centimeters (UnitScaleFactor = 1.0): convert glTF meters -> cm
    fbx_scale = 100.0 * scale_multiplier
    ids = _IdGen(1000000)

    objects = FBXNode("Objects", has_block=True)
    conns = FBXNode("Connections", has_block=True)

    counts: dict[str, int] = {
        "Model": 0,
        "NodeAttribute": 0,
        "Geometry": 0,
        "Material": 0,
        "Texture": 0,
        "Video": 0,
        "Deformer": 0,
        "Pose": 0,
    }

    # 1. Compute global matrices in FBX cm coordinates for Cluster/BindPose
    world_cm = np.zeros((tgt_graph.node_count, 4, 4), dtype=np.float64)
    for n_idx in tgt_graph.topo_order:
        trs = tgt_graph.local_trs[n_idx]
        m_loc = trs_to_mat4(trs.translation * fbx_scale, trs.rotation, trs.scale)
        p = tgt_graph.parent_of[n_idx]
        world_cm[n_idx] = m_loc if p is None else world_cm[p] @ m_loc

    # Collect skin joints so bone nodes get LimbNode attributes cleanly
    skinned_joint_set: set[int] = set()
    for sk in tgt_doc.json_doc.get("skins", []):
        for j in sk.get("joints", []):
            skinned_joint_set.add(int(j))

    nodes_raw = tgt_doc.json_doc.get("nodes", [])
    glb_to_model_id: dict[int, int] = {}

    # 2. Emit Model nodes & NodeAttributes
    for n_idx in range(tgt_graph.node_count):
        mid = ids.next()
        glb_to_model_id[n_idx] = mid
        counts["Model"] += 1
        nd = nodes_raw[n_idx]
        trs = tgt_graph.local_trs[n_idx]
        eul_deg = quat_to_euler_deg(trs.rotation[None, :], order=0, unwrap=False)[0]
        is_mesh = "mesh" in nd
        is_limb = n_idx in skinned_joint_set
        subtype = "Mesh" if is_mesh else ("LimbNode" if is_limb else "Null")

        p70 = FBXNode(
            "Properties70",
            children=[
                _p70_vec3("Lcl Translation", "Lcl Translation", "", trs.translation * fbx_scale),
                _p70_vec3("Lcl Rotation", "Lcl Rotation", "", eul_deg),
                _p70_vec3("Lcl Scaling", "Lcl Scaling", "", trs.scale),
                _p70_num("RotationOrder", "enum", "", "I", 0),
                _p70_num("InheritType", "enum", "", "I", 1),
            ],
            has_block=True,
        )
        m_node = FBXNode(
            "Model",
            props=[("L", mid), ("S", fbx_pack_name(tgt_graph.node_names[n_idx], "Model")), ("S", subtype)],
            children=[
                FBXNode("Version", [("I", 232)], has_block=False),
                p70,
                FBXNode("Shading", [("C", True)], has_block=False),
                FBXNode("Culling", [("S", "CullingOff")], has_block=False),
            ],
            has_block=True,
        )
        objects.children.append(m_node)

        if is_limb:
            na_id = ids.next()
            counts["NodeAttribute"] += 1
            objects.children.append(
                FBXNode(
                    "NodeAttribute",
                    props=[("L", na_id), ("S", fbx_pack_name(tgt_graph.node_names[n_idx], "NodeAttribute")), ("S", "LimbNode")],
                    children=[FBXNode("TypeFlags", [("S", "Skeleton")], has_block=False)],
                    has_block=True,
                )
            )
            conns.children.append(FBXNode("C", [("S", "OO"), ("L", na_id), ("L", mid)], has_block=False))

    for n_idx in range(tgt_graph.node_count):
        parent = tgt_graph.parent_of[n_idx]
        p_id = glb_to_model_id[parent] if parent is not None else 0
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", glb_to_model_id[n_idx]), ("L", p_id)], has_block=False))

    # 3. Emit Materials & Embedded PNG/JPG Images/Textures
    gltf_mat_to_fbx: dict[int, int] = {}
    gltf_tex_to_fbx: dict[int, int] = {}
    images_json = tgt_doc.json_doc.get("images", [])
    textures_json = tgt_doc.json_doc.get("textures", [])
    bvs_json = tgt_doc.json_doc.get("bufferViews", [])

    def _get_image_bytes(img_idx: int) -> bytes | None:
        if not (0 <= img_idx < len(images_json)):
            return None
        img = images_json[img_idx]
        if "bufferView" in img:
            bv = bvs_json[int(img["bufferView"])]
            raw_b = tgt_doc.get_buffer_bytes(int(bv.get("buffer", 0)))
            off = int(bv.get("byteOffset", 0))
            return bytes(raw_b[off : off + int(bv["byteLength"])])
        uri = img.get("uri")
        if isinstance(uri, str) and uri.startswith("data:"):
            from .codec import _decode_data_uri
            return _decode_data_uri(uri)
        return None

    for t_idx, tex in enumerate(textures_json):
        src_img = tex.get("source")
        if src_img is None:
            continue
        blob = _get_image_bytes(int(src_img))
        if not blob:
            continue
        vid_id = ids.next()
        tex_id = ids.next()
        counts["Video"] += 1
        counts["Texture"] += 1
        mime = str(images_json[int(src_img)].get("mimeType", "image/png"))
        ext = "jpg" if "jpeg" in mime else "png"
        fname = f"tex_{t_idx}.{ext}"
        objects.children.append(
            FBXNode(
                "Video",
                props=[("L", vid_id), ("S", fbx_pack_name(fname, "Video")), ("S", "Clip")],
                children=[
                    FBXNode("Type", [("S", "Clip")], has_block=False),
                    FBXNode("Filename", [("S", fname)], has_block=False),
                    FBXNode("Content", [("R", blob)], has_block=False),
                ],
                has_block=True,
            )
        )
        objects.children.append(
            FBXNode(
                "Texture",
                props=[("L", tex_id), ("S", fbx_pack_name(fname, "Texture")), ("S", "")],
                children=[
                    FBXNode("Type", [("S", "TextureVideoClip")], has_block=False),
                    FBXNode("Version", [("I", 202)], has_block=False),
                    FBXNode("FileName", [("S", fname)], has_block=False),
                ],
                has_block=True,
            )
        )
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", vid_id), ("L", tex_id)], has_block=False))
        gltf_tex_to_fbx[t_idx] = tex_id

    for m_idx, mat in enumerate(tgt_doc.json_doc.get("materials", [])):
        fbx_mid = ids.next()
        counts["Material"] += 1
        pbr = mat.get("pbrMetallicRoughness", {})
        bc = pbr.get("baseColorFactor", [0.72, 0.76, 0.82, 1.0])
        p70 = FBXNode(
            "Properties70",
            children=[
                _p70_vec3("DiffuseColor", "Color", "", bc[:3]),
                _p70_num("Opacity", "double", "Number", "D", float(bc[3]) if len(bc) > 3 else 1.0),
            ],
            has_block=True,
        )
        objects.children.append(
            FBXNode(
                "Material",
                props=[("L", fbx_mid), ("S", fbx_pack_name(str(mat.get("name") or f"Mat_{m_idx}"), "Material")), ("S", "")],
                children=[FBXNode("Version", [("I", 102)], has_block=False), p70],
                has_block=True,
            )
        )
        base_tex = pbr.get("baseColorTexture", {})
        if "index" in base_tex and int(base_tex["index"]) in gltf_tex_to_fbx:
            conns.children.append(
                FBXNode("C", [("S", "OP"), ("L", gltf_tex_to_fbx[int(base_tex["index"])]), ("L", fbx_mid), ("S", "DiffuseColor")], has_block=False)
            )
        gltf_mat_to_fbx[m_idx] = fbx_mid

    # 4. Emit Geometry + Skin/Clusters for Mesh Nodes
    meshes_json = tgt_doc.json_doc.get("meshes", [])
    skins_json = tgt_doc.json_doc.get("skins", [])
    pose_nodes: list[tuple[int, np.ndarray]] = [(glb_to_model_id[i], world_cm[i]) for i in range(tgt_graph.node_count)]

    for n_idx, nd in enumerate(nodes_raw):
        if "mesh" not in nd:
            continue
        m_def = meshes_json[int(nd["mesh"])]
        mesh_mid = glb_to_model_id[n_idx]

        all_pos: list[np.ndarray] = []
        all_nrm: list[np.ndarray] = []
        all_uv: list[np.ndarray] = []
        all_pvi: list[int] = []
        all_poly_mats: list[int] = []
        all_joints: list[np.ndarray] = []
        all_weights: list[np.ndarray] = []
        mesh_mat_ids: list[int] = []
        v_base = 0

        for prim in m_def.get("primitives", []):
            attrs = prim.get("attributes", {})
            if "POSITION" not in attrs:
                continue
            pos = decode_accessor(tgt_doc, int(attrs["POSITION"]), as_float=True) * fbx_scale
            n_v = len(pos)
            all_pos.append(pos)

            if "NORMAL" in attrs:
                nrm = decode_accessor(tgt_doc, int(attrs["NORMAL"]), as_float=True)
            else:
                nrm = np.broadcast_to(np.array([0.0, 1.0, 0.0]), (n_v, 3)).copy()
            all_nrm.append(nrm)

            if "TEXCOORD_0" in attrs:
                uv = decode_accessor(tgt_doc, int(attrs["TEXCOORD_0"]), as_float=True).copy()
                uv[:, 1] = 1.0 - uv[:, 1]
            else:
                uv = np.zeros((n_v, 2), dtype=np.float64)
            all_uv.append(uv)

            if "JOINTS_0" in attrs and "WEIGHTS_0" in attrs:
                all_joints.append(decode_accessor(tgt_doc, int(attrs["JOINTS_0"])).astype(np.int64))
                all_weights.append(decode_accessor(tgt_doc, int(attrs["WEIGHTS_0"]), as_float=True))
            else:
                all_joints.append(np.zeros((n_v, 4), dtype=np.int64))
                all_weights.append(np.zeros((n_v, 4), dtype=np.float64))

            if "indices" in prim:
                idxs = decode_accessor(tgt_doc, int(prim["indices"])).astype(np.int64).reshape(-1)
            else:
                idxs = np.arange(n_v, dtype=np.int64)

            g_mat = int(prim.get("material", -1))
            local_m = 0
            if g_mat in gltf_mat_to_fbx:
                fbx_mat_id = gltf_mat_to_fbx[g_mat]
                if fbx_mat_id not in mesh_mat_ids:
                    mesh_mat_ids.append(fbx_mat_id)
                local_m = mesh_mat_ids.index(fbx_mat_id)

            n_tris = len(idxs) // 3
            for t_i in range(n_tris):
                a = int(idxs[t_i * 3]) + v_base
                b = int(idxs[t_i * 3 + 1]) + v_base
                c = int(idxs[t_i * 3 + 2]) + v_base
                all_pvi.extend([a, b, ~c])
                all_poly_mats.append(local_m)

            v_base += n_v

        if not all_pos or not all_pvi:
            continue

        for fbx_mat_id in mesh_mat_ids:
            conns.children.append(FBXNode("C", [("S", "OO"), ("L", fbx_mat_id), ("L", mesh_mid)], has_block=False))

        flat_pos = np.concatenate(all_pos, axis=0).reshape(-1).astype(np.float64)
        flat_pvi = np.asarray(all_pvi, dtype=np.int32)
        flat_nrm = np.concatenate(all_nrm, axis=0).reshape(-1).astype(np.float64)
        flat_uv = np.concatenate(all_uv, axis=0).reshape(-1).astype(np.float64)

        geo_id = ids.next()
        counts["Geometry"] += 1
        geo_children: list[FBXNode] = [
            FBXNode("GeometryVersion", [("I", 124)], has_block=False),
            FBXNode("Vertices", [("d", flat_pos)], has_block=False),
            FBXNode("PolygonVertexIndex", [("i", flat_pvi)], has_block=False),
            FBXNode(
                "LayerElementNormal",
                props=[("I", 0)],
                children=[
                    FBXNode("Version", [("I", 102)], has_block=False),
                    FBXNode("MappingInformationType", [("S", "ByVertice")], has_block=False),
                    FBXNode("ReferenceInformationType", [("S", "Direct")], has_block=False),
                    FBXNode("Normals", [("d", flat_nrm)], has_block=False),
                ],
                has_block=True,
            ),
            FBXNode(
                "LayerElementUV",
                props=[("I", 0)],
                children=[
                    FBXNode("Version", [("I", 101)], has_block=False),
                    FBXNode("MappingInformationType", [("S", "ByVertice")], has_block=False),
                    FBXNode("ReferenceInformationType", [("S", "Direct")], has_block=False),
                    FBXNode("UV", [("d", flat_uv)], has_block=False),
                ],
                has_block=True,
            ),
            FBXNode(
                "LayerElementMaterial",
                props=[("I", 0)],
                children=[
                    FBXNode("Version", [("I", 101)], has_block=False),
                    FBXNode("MappingInformationType", [("S", "ByPolygon" if mesh_mat_ids else "AllSame")], has_block=False),
                    FBXNode("ReferenceInformationType", [("S", "IndexToDirect")], has_block=False),
                    FBXNode(
                        "Materials",
                        [("i", np.asarray(all_poly_mats if mesh_mat_ids else [0], dtype=np.int32))],
                        has_block=False,
                    ),
                ],
                has_block=True,
            ),
            FBXNode(
                "Layer",
                props=[("I", 0)],
                children=[
                    FBXNode("Version", [("I", 100)], has_block=False),
                    FBXNode("LayerElement", children=[FBXNode("Type", [("S", "LayerElementNormal")], has_block=False), FBXNode("TypedIndex", [("I", 0)], has_block=False)], has_block=True),
                    FBXNode("LayerElement", children=[FBXNode("Type", [("S", "LayerElementUV")], has_block=False), FBXNode("TypedIndex", [("I", 0)], has_block=False)], has_block=True),
                    FBXNode("LayerElement", children=[FBXNode("Type", [("S", "LayerElementMaterial")], has_block=False), FBXNode("TypedIndex", [("I", 0)], has_block=False)], has_block=True),
                ],
                has_block=True,
            ),
        ]
        objects.children.append(
            FBXNode(
                "Geometry",
                props=[("L", geo_id), ("S", fbx_pack_name(str(m_def.get("name") or "Mesh"), "Geometry")), ("S", "Mesh")],
                children=geo_children,
                has_block=True,
            )
        )
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", geo_id), ("L", mesh_mid)], has_block=False))

        if "skin" in nd:
            sk = skins_json[int(nd["skin"])]
            sk_joints = [int(j) for j in sk.get("joints", [])]
            if "inverseBindMatrices" in sk:
                ibms = decode_accessor(tgt_doc, int(sk["inverseBindMatrices"]), as_float=True)
            else:
                ibms = np.broadcast_to(np.eye(4, dtype=np.float64), (len(sk_joints), 4, 4)).copy()

            skin_id = ids.next()
            counts["Deformer"] += 1
            objects.children.append(
                FBXNode(
                    "Deformer",
                    props=[("L", skin_id), ("S", fbx_pack_name("Skin", "Deformer")), ("S", "Skin")],
                    children=[FBXNode("Version", [("I", 101)], has_block=False), FBXNode("Link_DeformAcuracy", [("D", 50.0)], has_block=False)],
                    has_block=True,
                )
            )
            conns.children.append(FBXNode("C", [("S", "OO"), ("L", skin_id), ("L", geo_id)], has_block=False))

            j_arr = np.concatenate(all_joints, axis=0)
            w_arr = np.concatenate(all_weights, axis=0)

            for s_pos, j_node in enumerate(sk_joints):
                # Reconstruct exact TransformLink from mesh world * inv(IBM) in FBX cm
                ibm_cm = ibms[s_pos].copy()
                ibm_cm[:3, 3] *= fbx_scale
                transform_m = world_cm[n_idx].copy()
                try:
                    tlink_m = transform_m @ np.linalg.inv(ibm_cm)
                except np.linalg.LinAlgError:
                    tlink_m = world_cm[j_node].copy()

                # Gather vertex weights referencing this joint slot s_pos
                mask = j_arr == s_pos
                rows, cols = np.nonzero(mask)
                keep_w = w_arr[rows, cols] > 1e-6
                v_idxs = rows[keep_w].astype(np.int32)
                v_wts = w_arr[rows[keep_w], cols[keep_w]].astype(np.float64)

                cl_id = ids.next()
                counts["Deformer"] += 1
                cl_children: list[FBXNode] = [FBXNode("Version", [("I", 100)], has_block=False)]
                if len(v_idxs) > 0:
                    cl_children.append(FBXNode("Indexes", [("i", v_idxs)], has_block=False))
                    cl_children.append(FBXNode("Weights", [("d", v_wts)], has_block=False))
                cl_children.append(FBXNode("Transform", [("d", transform_m.T.reshape(-1))], has_block=False))
                cl_children.append(FBXNode("TransformLink", [("d", tlink_m.T.reshape(-1))], has_block=False))

                objects.children.append(
                    FBXNode(
                        "Deformer",
                        props=[("L", cl_id), ("S", fbx_pack_name(tgt_graph.node_names[j_node], "SubDeformer")), ("S", "Cluster")],
                        children=cl_children,
                        has_block=True,
                    )
                )
                conns.children.append(FBXNode("C", [("S", "OO"), ("L", cl_id), ("L", skin_id)], has_block=False))
                conns.children.append(FBXNode("C", [("S", "OO"), ("L", glb_to_model_id[j_node]), ("L", cl_id)], has_block=False))

    # 5. BindPose (required by UE5 / Blender for strict skin validation)
    pose_id = ids.next()
    counts["Pose"] += 1
    pose_children: list[FBXNode] = [
        FBXNode("Type", [("S", "BindPose")], has_block=False),
        FBXNode("Version", [("I", 100)], has_block=False),
        FBXNode("NbPoseNodes", [("I", len(pose_nodes))], has_block=False),
    ]
    for p_mid, p_mat in pose_nodes:
        pose_children.append(
            FBXNode(
                "PoseNode",
                children=[
                    FBXNode("Node", [("L", p_mid)], has_block=False),
                    FBXNode("Matrix", [("d", p_mat.T.reshape(-1))], has_block=False),
                ],
                has_block=True,
            )
        )
    objects.children.append(
        FBXNode("Pose", props=[("L", pose_id), ("S", fbx_pack_name("BindPose", "Pose")), ("S", "BindPose")], children=pose_children, has_block=True)
    )

    # 6. Animation Tracks -> Euler XYZ degrees + KTime
    model_trans: dict[int | str, tuple[np.ndarray, np.ndarray]] = {}
    model_rot: dict[int | str, tuple[np.ndarray, np.ndarray]] = {}
    max_t = float(times[-1]) if len(times) > 0 else 0.0

    for n_idx, raw_t in trans_tracks.items():
        if n_idx not in glb_to_model_id:
            continue
        ch_t, ch_v = raw_t if isinstance(raw_t, tuple) else (times, raw_t)
        if len(ch_t) > 0:
            max_t = max(max_t, float(ch_t[-1]))
        model_trans[glb_to_model_id[n_idx]] = (ch_t, np.asarray(ch_v, dtype=np.float64) * fbx_scale)

    for n_idx, raw_r in rot_tracks.items():
        if n_idx not in glb_to_model_id:
            continue
        ch_t, ch_q = raw_r if isinstance(raw_r, tuple) else (times, raw_r)
        if len(ch_t) > 0:
            max_t = max(max_t, float(ch_t[-1]))
        eul_deg = quat_to_euler_deg(ch_q, order=0, unwrap=True)
        model_rot[glb_to_model_id[n_idx]] = (ch_t, eul_deg)

    anim_counts = _add_anim_channel_tracks(
        ids,
        objects,
        conns,
        anim_name=animation_name,
        duration_sec=max_t,
        model_rot_tracks=model_rot,
        model_trans_tracks=model_trans,
    )
    counts.update(anim_counts)

    stop_ktime = max(1, int(round(max_t * FBX_KTIME_PER_SEC)))
    root_nodes: list[FBXNode] = [
        _make_fbx_header(version=7400),
        _make_global_settings(stop_ktime, unit_scale_factor=1.0),
        _make_documents(),
        FBXNode("References", has_block=True),
        FBXNode("Definitions", has_block=True),
        objects,
        conns,
        _make_takes(animation_name, stop_ktime),
    ]
    _update_definitions_counts(root_nodes, counts)
    return pack_fbx_bin(root_nodes, version=7400)
