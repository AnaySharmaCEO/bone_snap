"""V1.2 verification suite: Cleanroom Binary/ASCII FBX codec, 4-quadrant E2E, Three.js FBXLoader oracle, and SCALE-A 150m normalization."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import bone_snap  # noqa: E402
from adversarial_glb import RigVariantSpec, build_default_adversarial_corpus, generate_adversarial_glb  # noqa: E402
from bone_snap.bridge import WorkerBridge  # noqa: E402
from bone_snap.cli import main as cli_main  # noqa: E402
from bone_snap.errors import FBXFormatError  # noqa: E402
from bone_snap.fbx_bin import FBXNode, pack_fbx_bin, parse_fbx  # noqa: E402
from bone_snap.fbx_reader import inspect_fbx_bytes  # noqa: E402
from bone_snap.fbx_writer import pack_glb_as_fbx  # noqa: E402
from bone_snap.math3d import euler_deg_to_mat3, euler_deg_to_quat, mat3_to_euler_deg, quat_to_mat3  # noqa: E402
from bone_snap.pipeline import parse_asset_bytes  # noqa: E402
from bone_snap.retarget_core import build_sample_times, evaluate_scene_world_matrices  # noqa: E402
from bone_snap.types import RetargetConfig  # noqa: E402
from test_stage3_ik_and_e2e import _run_validator  # noqa: E402


def _glb_to_fbx_bytes(glb_bytes: bytes, *, scale_multiplier: float = 1.0) -> bytes:
    asset = parse_asset_bytes(glb_bytes)
    if asset.clips:
        clip = asset.clips[0]
        times = build_sample_times(clip, target_fps=24.0)
        _, local_t, local_q, _ = evaluate_scene_world_matrices(
            asset.graph, asset.inspection.skeleton, clip, times
        )
        rot_tracks = {
            j.node_index: local_q[:, j.node_index, :]
            for j in asset.inspection.skeleton.joints
        }
        r_idx = asset.inspection.skeleton.root_joint_index
        trans_tracks = {r_idx: local_t[:, r_idx, :]}
        anim_name = clip.name or "Walk"
    else:
        times = np.array([0.0], dtype=np.float64)
        rot_tracks = {}
        trans_tracks = {}
        anim_name = "RestPose"
    return pack_glb_as_fbx(
        asset.doc,
        asset.graph,
        times,
        rot_tracks,
        trans_tracks,
        animation_name=anim_name,
        scale_multiplier=scale_multiplier,
    )


def _scale_glb_world(glb_bytes: bytes, factor: float) -> bytes:
    """Wrap scene roots of a valid .glb inside a scaled transform node (producing e.g. 163m giant or 0.16m tiny)."""
    from bone_snap.codec import pack_glb, parse_glb

    doc = parse_glb(glb_bytes)
    scene_idx = int(doc.json_doc.get("scene", 0))
    scene = doc.json_doc["scenes"][scene_idx]
    old_roots = list(scene.get("nodes", []))
    nodes = list(doc.json_doc.get("nodes", []))
    wrap_idx = len(nodes)
    nodes.append(
        {
            "name": "RootWorldScale",
            "scale": [float(factor), float(factor), float(factor)],
            "children": old_roots,
        }
    )
    doc.json_doc["nodes"] = nodes
    scene["nodes"] = [wrap_idx]
    return pack_glb(doc)


def _pack_minimal_7500_fbx(node_name: str = "GlobalSettings") -> bytes:
    """Build a minimal 64-bit-offset Binary FBX 7.5 buffer to exercise the 64-bit reader path."""
    hdr = b"Kaydara FBX Binary  \x00\x1a\x00" + struct.pack("<I", 7500)
    rec = bytearray()
    name_b = node_name.encode("utf-8")
    # GlobalSettings (empty block) at offset 27, end_offset = 27 + 25 + len(name) + 25 (nested sentinel)
    start = len(hdr)
    sentinel_len = 25
    rec_hdr_len = 25
    end_off = start + rec_hdr_len + len(name_b) + sentinel_len
    rec.extend(struct.pack("<QQQ", end_off, 0, 0))
    rec.append(len(name_b))
    rec.extend(name_b)
    rec.extend(b"\x00" * sentinel_len)
    rec.extend(b"\x00" * sentinel_len)  # top-level sentinel
    return hdr + bytes(rec)


def _run_threejs_fbx_loader_check(fbx_map: dict[str, bytes]) -> dict[str, dict[str, int]]:
    node_bin = shutil.which("node")
    three_loader = ROOT / "frontend" / "node_modules" / "three" / "examples" / "jsm" / "loaders" / "FBXLoader.js"
    if node_bin is None or not three_loader.exists():
        raise unittest.SkipTest("Node.js or Three.js FBXLoader not available.")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        file_args: list[str] = []
        for label, raw in fbx_map.items():
            fpath = tmp_path / f"{label}.fbx"
            fpath.write_bytes(raw)
            file_args.append(f"{label}={fpath}")

        script_path = tmp_path / "verify_fbx.mjs"
        loader_uri = three_loader.as_uri()
        three_core_uri = (ROOT / "frontend" / "node_modules" / "three" / "build" / "three.module.js").as_uri()
        script_path.write_text(
            f"""
import fs from 'node:fs';
import * as THREE from '{three_core_uri}';
import {{ FBXLoader }} from '{loader_uri}';

if (typeof globalThis.window === 'undefined') globalThis.window = globalThis;
const loader = new FBXLoader();
const out = {{}};
for (const entry of process.argv.slice(2)) {{
  const eq = entry.indexOf('=');
  const label = entry.slice(0, eq);
  const filePath = entry.slice(eq + 1);
  const buf = fs.readFileSync(filePath);
  const ab = buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  const group = loader.parse(ab, '');
  let meshCount = 0;
  let boneCount = 0;
  group.traverse((obj) => {{
    if (obj.isMesh) meshCount += 1;
    if (obj.isBone) boneCount += 1;
  }});
  const animCount = group.animations?.length ?? 0;
  const trackCount = animCount > 0 ? (group.animations[0].tracks?.length ?? 0) : 0;
  out[label] = {{
    children: group.children.length,
    meshes: meshCount,
    bones: boneCount,
    animations: animCount,
    tracks: trackCount,
  }};
}}
console.log(JSON.stringify(out));
""",
            encoding="utf-8",
        )
        proc = subprocess.run([node_bin, str(script_path), *file_args], capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"Three.js FBXLoader failed: {proc.stderr}\n{proc.stdout}"
        return json.loads(proc.stdout.strip().splitlines()[-1])


def _make_minimal_png_2x2() -> bytes:
    """Valid 2x2 RGBA PNG without Pillow."""
    import zlib

    def _chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 0)
    raw = b"\x00" + (b"\xff\x80\x20\xff" * 2) + b"\x00" + (b"\x20\x80\xff\xff" * 2)
    idat = zlib.compress(raw)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _make_custom_fbx_bytes(
    *,
    version: int = 7400,
    unit_scale_factor: float = 1.0,
    rotation_order: int = 1,
    pre_rot: list[float] | None = None,
    post_rot: list[float] | None = None,
    skinless: bool = False,
    with_video_texture: bool = False,
) -> bytes:
    """Build a standalone Binary FBX (7400 or 7500) testing Pre/PostRotation, RotationOrder, UnitScale, and Textures."""
    pre = pre_rot or [0.0, 0.0, 0.0]
    post = post_rot or [0.0, 0.0, 0.0]

    def _p70_node(entries: list[tuple[str, str, str, str, list[tuple[str, object]]]]) -> FBXNode:
        p = FBXNode("Properties70", has_block=True)
        for name, t, st, fl, vals in entries:
            p.children.append(FBXNode("P", [("S", name), ("S", t), ("S", st), ("S", fl), *vals]))
        return p

    gs = FBXNode("GlobalSettings", has_block=True)
    gs.children.append(FBXNode("Version", [("I", 1000)]))
    gs.children.append(
        _p70_node(
            [
                ("UpAxis", "int", "Integer", "", [("I", 1)]),
                ("UpAxisSign", "int", "Integer", "", [("I", 1)]),
                ("FrontAxis", "int", "Integer", "", [("I", 2)]),
                ("FrontAxisSign", "int", "Integer", "", [("I", 1)]),
                ("CoordAxis", "int", "Integer", "", [("I", 0)]),
                ("CoordAxisSign", "int", "Integer", "", [("I", 1)]),
                ("UnitScaleFactor", "double", "Number", "", [("D", float(unit_scale_factor))]),
                ("TimeSpanStart", "KTime", "Time", "", [("L", 0)]),
                ("TimeSpanStop", "KTime", "Time", "", [("L", 46186158000)]),
            ]
        )
    )

    objs = FBXNode("Objects", has_block=True)
    conns = FBXNode("Connections", has_block=True)

    u = 1.0 / unit_scale_factor  # 100cm if unit_scale_factor==1, 1m if ==100

    def _add_joint(jid: int, name: str, t_m: list[float], r_ord: int = 0, pr: list[float] | None = None, po: list[float] | None = None) -> None:
        m = FBXNode("Model", [("L", jid), ("S", f"{name}\x00\x01Model"), ("S", "LimbNode")], has_block=True)
        props = [
            ("Lcl Translation", "Lcl Translation", "", "A", [("D", t_m[0] * 100.0 * u), ("D", t_m[1] * 100.0 * u), ("D", t_m[2] * 100.0 * u)]),
            ("RotationOrder", "enum", "", "", [("I", r_ord)]),
        ]
        if pr is not None:
            props.append(("PreRotation", "Vector3D", "Vector", "", [("D", pr[0]), ("D", pr[1]), ("D", pr[2])]))
        if po is not None:
            props.append(("PostRotation", "Vector3D", "Vector", "", [("D", po[0]), ("D", po[1]), ("D", po[2])]))
        m.children.append(_p70_node(props))
        objs.children.append(m)

    # Humanoid skeleton in centimeters * u (keep Hips upright, put Pre/PostRotation on arms)
    _add_joint(10, "Hips", [0.0, 0.90, 0.0], r_ord=0)
    _add_joint(11, "Spine", [0.0, 0.14, 0.0])
    _add_joint(12, "Spine1", [0.0, 0.14, 0.0])
    _add_joint(13, "Neck", [0.0, 0.15, 0.0])
    _add_joint(14, "Head", [0.0, 0.12, 0.0])
    _add_joint(15, "LeftShoulder", [0.05, 0.12, 0.0])
    _add_joint(16, "LeftArm", [0.12, 0.0, 0.0], r_ord=rotation_order, pr=pre, po=post)
    _add_joint(17, "LeftForeArm", [0.26, 0.0, 0.0])
    _add_joint(18, "LeftHand", [0.24, 0.0, 0.0])
    _add_joint(19, "RightShoulder", [-0.05, 0.12, 0.0])
    _add_joint(20, "RightArm", [-0.12, 0.0, 0.0], r_ord=rotation_order, pr=pre, po=post)
    _add_joint(21, "RightForeArm", [-0.26, 0.0, 0.0])
    _add_joint(22, "RightHand", [-0.24, 0.0, 0.0])
    _add_joint(23, "LeftUpLeg", [0.10, -0.04, 0.0])
    _add_joint(24, "LeftLeg", [0.0, -0.42, 0.0])
    _add_joint(25, "LeftFoot", [0.0, -0.40, 0.0])
    _add_joint(26, "RightUpLeg", [-0.10, -0.04, 0.0])
    _add_joint(27, "RightLeg", [0.0, -0.42, 0.0])
    _add_joint(28, "RightFoot", [0.0, -0.40, 0.0])

    parent_links = [
        (10, 0),
        (11, 10), (12, 11), (13, 12), (14, 13),
        (15, 12), (16, 15), (17, 16), (18, 17),
        (19, 12), (20, 19), (21, 20), (22, 21),
        (23, 10), (24, 23), (25, 24),
        (26, 10), (27, 26), (28, 27),
    ]
    for cid, pid in parent_links:
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", cid), ("L", pid)]))

    if not skinless:
        mesh_id, geo_id, skin_id, cl_id, mat_id = 100, 101, 102, 103, 104
        mesh_m = FBXNode("Model", [("L", mesh_id), ("S", "BodyMesh\x00\x01Model"), ("S", "Mesh")], has_block=True)
        objs.children.append(mesh_m)
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", mesh_id), ("L", 0)]))

        geo = FBXNode("Geometry", [("L", geo_id), ("S", "BodyGeo\x00\x01Geometry"), ("S", "Mesh")], has_block=True)
        verts = np.array(
            [
                -10 * u, 0.0, 0.0,
                10 * u, 0.0, 0.0,
                0.0, 170 * u, 0.0,
                0.0, 90 * u, 10 * u,
            ],
            dtype=np.float64,
        )
        geo.children.append(FBXNode("Vertices", [("d", verts)]))
        geo.children.append(FBXNode("PolygonVertexIndex", [("i", np.array([0, 1, ~2, 0, 2, ~3], dtype=np.int32))]))
        objs.children.append(geo)
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", geo_id), ("L", mesh_id)]))

        skin = FBXNode("Deformer", [("L", skin_id), ("S", "Skin\x00\x01Deformer"), ("S", "Skin")], has_block=True)
        objs.children.append(skin)
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", skin_id), ("L", geo_id)]))

        cl = FBXNode("Deformer", [("L", cl_id), ("S", "HipsCluster\x00\x01SubDeformer"), ("S", "Cluster")], has_block=True)
        cl.children.append(FBXNode("Indexes", [("i", np.array([0, 1, 2, 3], dtype=np.int32))]))
        cl.children.append(FBXNode("Weights", [("d", np.array([1.0, 1.0, 1.0, 1.0], dtype=np.float64))]))
        tl = np.eye(4, dtype=np.float64)
        tl[:3, 3] = np.array([0.0, 90.0 * u, 0.0])
        cl.children.append(FBXNode("Transform", [("d", np.eye(4, dtype=np.float64).reshape(-1))]))
        cl.children.append(FBXNode("TransformLink", [("d", tl.T.reshape(-1))]))
        objs.children.append(cl)
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", cl_id), ("L", skin_id)]))
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", 10), ("L", cl_id)]))

        mat = FBXNode("Material", [("L", mat_id), ("S", "SuitMat\x00\x01Material"), ("S", "")], has_block=True)
        mat.children.append(_p70_node([("DiffuseColor", "Color", "", "A", [("D", 0.35), ("D", 0.65), ("D", 0.90)])]))
        objs.children.append(mat)
        conns.children.append(FBXNode("C", [("S", "OO"), ("L", mat_id), ("L", mesh_id)]))

        if with_video_texture:
            tex_id, vid_id = 105, 106
            png_bytes = _make_minimal_png_2x2()
            vid = FBXNode("Video", [("L", vid_id), ("S", "AlbedoVid\x00\x01Video"), ("S", "Clip")], has_block=True)
            vid.children.append(FBXNode("Content", [("R", png_bytes)]))
            objs.children.append(vid)
            tex = FBXNode("Texture", [("L", tex_id), ("S", "AlbedoTex\x00\x01Texture"), ("S", "")], has_block=True)
            objs.children.append(tex)
            conns.children.append(FBXNode("C", [("S", "OO"), ("L", vid_id), ("L", tex_id)]))
            conns.children.append(FBXNode("C", [("S", "OP"), ("L", tex_id), ("L", mat_id), ("S", "DiffuseColor")]))

    # Simple 5-frame AnimationStack
    st_id, ly_id, cn_id, cu_id = 200, 201, 202, 203
    objs.children.append(FBXNode("AnimationStack", [("L", st_id), ("S", "Walk\x00\x01AnimStack"), ("S", "")], has_block=True))
    objs.children.append(FBXNode("AnimationLayer", [("L", ly_id), ("S", "BaseLayer\x00\x01AnimLayer"), ("S", "")], has_block=True))
    conns.children.append(FBXNode("C", [("S", "OO"), ("L", ly_id), ("L", st_id)]))

    cn = FBXNode("AnimationCurveNode", [("L", cn_id), ("S", "R\x00\x01AnimCurveNode"), ("S", "")], has_block=True)
    cn.children.append(
        _p70_node(
            [
                ("d|X", "Number", "", "A", [("D", 0.0)]),
                ("d|Y", "Number", "", "A", [("D", 0.0)]),
                ("d|Z", "Number", "", "A", [("D", 0.0)]),
            ]
        )
    )
    objs.children.append(cn)
    conns.children.append(FBXNode("C", [("S", "OO"), ("L", cn_id), ("L", ly_id)]))
    conns.children.append(FBXNode("C", [("S", "OP"), ("L", cn_id), ("L", 16), ("S", "Lcl Rotation")]))

    kt = np.array([0, 11546539500, 23093079000, 34639618500, 46186158000], dtype=np.int64)
    vals = np.array([0.0, 15.0, 25.0, 15.0, 0.0], dtype=np.float32)
    cu = FBXNode("AnimationCurve", [("L", cu_id), ("S", "\x00\x01AnimCurve"), ("S", "")], has_block=True)
    cu.children.append(FBXNode("KeyTime", [("l", kt)]))
    cu.children.append(FBXNode("KeyValueFloat", [("f", vals)]))
    objs.children.append(cu)
    conns.children.append(FBXNode("C", [("S", "OP"), ("L", cu_id), ("L", cn_id), ("S", "d|Z")]))

    hdr = FBXNode("FBXHeaderExtension", has_block=True)
    hdr.children.append(FBXNode("FBXHeaderVersion", [("I", 1003)]))
    hdr.children.append(FBXNode("FBXVersion", [("I", version)]))
    return pack_fbx_bin([hdr, gs, objs, conns], version=version)


class TestV12FbxAndScale(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = build_default_adversarial_corpus()

    def test_all_6_fbx_rotation_orders_and_euler_unwrap(self) -> None:
        ts = np.linspace(0.0, 2.0, 48)
        raw_eul = np.column_stack(
            [
                220.0 * np.sin(1.7 * ts),
                35.0 * np.cos(1.3 * ts),
                240.0 * np.sin(2.1 * ts + 0.4),
            ]
        )
        for order in range(6):
            mats = euler_deg_to_mat3(raw_eul, order=order)
            quats = euler_deg_to_quat(raw_eul, order=order)
            np.testing.assert_allclose(quat_to_mat3(quats), mats, atol=1e-5)

            recovered = mat3_to_euler_deg(mats, order=order, unwrap=True)
            rebuilt = euler_deg_to_mat3(recovered, order=order)
            np.testing.assert_allclose(rebuilt, mats, atol=1e-5)

            step_deltas = np.max(np.abs(np.diff(recovered, axis=0)), axis=0)
            self.assertLess(float(np.max(step_deltas)), 45.0, msg=f"Discontinuous unwrap in order={order}")

    def test_fbx_bin_7400_and_7500_roundtrip_and_idless_ascii(self) -> None:
        fbx_bytes = _make_custom_fbx_bytes(version=7400, with_video_texture=True)
        ver, nodes = parse_fbx(fbx_bytes)
        self.assertEqual(ver, 7400)
        self.assertTrue(any(n.name == "Objects" for n in nodes))

        ver_75, nodes_75 = parse_fbx(_pack_minimal_7500_fbx("GlobalSettings"))
        self.assertEqual(ver_75, 7500)
        self.assertEqual(nodes_75[0].name, "GlobalSettings")

        # ID-less ASCII FBX 6.x style Model + Connections without int64 UIDs
        ascii_fbx = b"""
; FBX 7.0.0 project file
FBXHeaderExtension: {
  FBXHeaderVersion: 1003
  FBXVersion: 7000
}
GlobalSettings: {
  Version: 1000
  Properties70: {
    P: "UnitScaleFactor", "double", "Number", "", 100
  }
}
Objects: {
  Model: "Model::Hips", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0, 0.9, 0 }
  }
  Model: "Model::Spine", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0, 0.2, 0 }
  }
  Model: "Model::Head", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0, 0.4, 0 }
  }
  Model: "Model::LeftUpLeg", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0.1, -0.05, 0 }
  }
  Model: "Model::LeftLeg", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0, -0.42, 0 }
  }
  Model: "Model::LeftFoot", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0, -0.40, 0 }
  }
  Model: "Model::RightUpLeg", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", -0.1, -0.05, 0 }
  }
  Model: "Model::RightLeg", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0, -0.42, 0 }
  }
  Model: "Model::RightFoot", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0, -0.40, 0 }
  }
  Model: "Model::LeftArm", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0.15, 0.25, 0 }
  }
  Model: "Model::LeftHand", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", 0.5, 0, 0 }
  }
  Model: "Model::RightArm", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", -0.15, 0.25, 0 }
  }
  Model: "Model::RightHand", "LimbNode" {
    Properties70: { P: "Lcl Translation", "Lcl Translation", "", "A", -0.5, 0, 0 }
  }
}
Connections: {
  C: "OO", "Model::Spine", "Model::Hips"
  C: "OO", "Model::Head", "Model::Spine"
  C: "OO", "Model::LeftUpLeg", "Model::Hips"
  C: "OO", "Model::LeftLeg", "Model::LeftUpLeg"
  C: "OO", "Model::LeftFoot", "Model::LeftLeg"
  C: "OO", "Model::RightUpLeg", "Model::Hips"
  C: "OO", "Model::RightLeg", "Model::RightUpLeg"
  C: "OO", "Model::RightFoot", "Model::RightLeg"
  C: "OO", "Model::LeftArm", "Model::Spine"
  C: "OO", "Model::LeftHand", "Model::LeftArm"
  C: "OO", "Model::RightArm", "Model::Spine"
  C: "OO", "Model::RightHand", "Model::RightArm"
}
"""
        _, _, _, insp, _, preview_glb = inspect_fbx_bytes(ascii_fbx)
        self.assertEqual(insp.source_format, "fbx")
        self.assertGreater(insp.skeleton.height_m, 1.3)
        self.assertTrue(preview_glb.startswith(b"glTF"))

        with self.assertRaises(FBXFormatError):
            parse_fbx(b"Kaydara FBX Binary  \x00\x1a\x00truncated_garbage")

    def test_fbx_prerotation_unitscale_skinless_and_embedded_texture(self) -> None:
        raw_cm = _make_custom_fbx_bytes(
            unit_scale_factor=1.0,
            rotation_order=2,
            pre_rot=[30.0, -15.0, 20.0],
            post_rot=[-10.0, 5.0, 0.0],
            with_video_texture=True,
        )
        raw_m = _make_custom_fbx_bytes(unit_scale_factor=100.0, skinless=True)

        doc_cm, _, clips_cm, insp_cm, bundle_cm, prev_cm = inspect_fbx_bytes(raw_cm)
        self.assertEqual(insp_cm.source_format, "fbx")
        self.assertAlmostEqual(bundle_cm.unit_scale_m, 0.01, places=5)
        self.assertTrue(1.4 <= insp_cm.skeleton.height_m <= 2.1, f"height_m={insp_cm.skeleton.height_m}")
        self.assertEqual(len(clips_cm), 1)
        self.assertGreaterEqual(len(doc_cm.json_doc.get("images", [])), 1)
        _run_validator({"cm_fbx_preview": prev_cm})

        _, _, clips_m, insp_m, bundle_m, _ = inspect_fbx_bytes(raw_m)
        self.assertAlmostEqual(bundle_m.unit_scale_m, 1.0, places=5)
        self.assertAlmostEqual(insp_m.skeleton.height_m, insp_cm.skeleton.height_m, delta=0.05)
        self.assertEqual(len(clips_m), 1)

    def test_4_quadrant_e2e_matrix_and_threejs_fbxloader(self) -> None:
        src_glb = self.corpus["clean_tpose_walk"]
        tgt_glb = self.corpus["apose_45_short_chibi"]
        src_fbx = _glb_to_fbx_bytes(src_glb)
        tgt_fbx = _glb_to_fbx_bytes(tgt_glb)

        # Q1: GLB -> GLB
        r_gg = bone_snap.retarget_bytes(src_glb, tgt_glb)
        self.assertEqual(r_gg.output_format, "glb")
        self.assertIsNone(r_gg.preview_glb_bytes)

        # Q2: FBX -> FBX (auto selects fbx pass-through)
        r_ff = bone_snap.retarget_bytes(src_fbx, tgt_fbx)
        self.assertEqual(r_ff.output_format, "fbx")
        self.assertIsNotNone(r_ff.preview_glb_bytes)
        self.assertTrue(r_ff.output_bytes.startswith(b"Kaydara FBX Binary"))
        self.assertLess(r_ff.report.foot_slide_after_cm_s, r_ff.report.foot_slide_before_cm_s + 0.5)

        # Q3: GLB -> FBX (cross-format synthesis)
        r_gf = bone_snap.retarget_bytes(
            src_glb, tgt_glb, config=RetargetConfig(output_format="fbx")
        )
        self.assertEqual(r_gf.output_format, "fbx")
        self.assertIsNotNone(r_gf.preview_glb_bytes)
        self.assertTrue(r_gf.output_bytes.startswith(b"Kaydara FBX Binary"))

        # Q4: FBX -> GLB (cross-format glb)
        r_fg = bone_snap.retarget_bytes(
            src_fbx, tgt_glb, config=RetargetConfig(output_format="glb")
        )
        self.assertEqual(r_fg.output_format, "glb")
        self.assertLess(r_fg.report.foot_slide_after_cm_s, r_fg.report.foot_slide_before_cm_s + 0.5)

        _run_validator(
            {
                "q1_gg": r_gg.output_bytes,
                "q2_ff_preview": r_ff.preview_glb_bytes or b"",
                "q3_gf_preview": r_gf.preview_glb_bytes or b"",
                "q4_fg": r_fg.output_bytes,
            }
        )

        # Re-import generated FBX files cleanly in Python and assert animated hierarchy matches
        for label, raw in (("ff", r_ff.output_bytes), ("gf", r_gf.output_bytes)):
            _, _, clips, insp, _, _ = inspect_fbx_bytes(raw)
            self.assertEqual(insp.source_format, "fbx", msg=label)
            self.assertEqual(len(clips), 1, msg=label)
            self.assertGreater(clips[0].duration, 0.5, msg=label)

        # Real Three.js FBXLoader oracle inside Node
        fbx_stats = _run_threejs_fbx_loader_check({"q2_ff": r_ff.output_bytes, "q3_gf": r_gf.output_bytes})
        for key, st in fbx_stats.items():
            self.assertGreater(st["meshes"], 0, msg=f"{key}: no meshes parsed by Three.js FBXLoader")
            self.assertGreater(st["bones"], 10, msg=f"{key}: too few bones parsed by Three.js FBXLoader")
            self.assertEqual(st["animations"], 1, msg=f"{key}: expected 1 animation clip in Three.js")
            self.assertGreater(st["tracks"], 10, msg=f"{key}: too few tracks in Three.js FBXLoader")

    def test_scale_a_150m_giant_and_tiny_rigs_glb_and_fbx(self) -> None:
        src_glb = self.corpus["clean_tpose_walk"]
        base_tgt = generate_adversarial_glb(
            RigVariantSpec(name="base_target", name_style="mixamo", include_walk_animation=False)
        )
        giant_glb = _scale_glb_world(base_tgt, 100.0)
        tiny_glb = _scale_glb_world(base_tgt, 0.1)
        giant_fbx = _glb_to_fbx_bytes(giant_glb)

        insp_giant = bone_snap.inspect_rig(giant_glb)
        self.assertGreater(insp_giant.skeleton.height_m, 100.0)
        self.assertTrue(insp_giant.to_dict()["scaleWarning"])

        insp_tiny = bone_snap.inspect_rig(tiny_glb)
        self.assertLess(insp_tiny.skeleton.height_m, 0.5)
        self.assertTrue(insp_tiny.to_dict()["scaleWarning"])

        # Normalize scale ON -> both GLB and FBX normalized to ~1.75m
        r_norm_glb = bone_snap.retarget_bytes(
            src_glb, giant_glb, config=RetargetConfig(output_format="glb", normalize_scale=True)
        )
        r_norm_fbx = bone_snap.retarget_bytes(
            src_glb, giant_fbx, config=RetargetConfig(output_format="fbx", normalize_scale=True)
        )
        self.assertAlmostEqual(bone_snap.inspect_rig(r_norm_glb.output_bytes).skeleton.height_m, 1.75, delta=0.15)
        self.assertAlmostEqual(bone_snap.inspect_rig(r_norm_fbx.output_bytes).skeleton.height_m, 1.75, delta=0.15)
        _run_validator({"giant_norm_glb": r_norm_glb.output_bytes})

        # Normalize scale OFF -> preserve 150m giant scale cleanly with proportional foot IK
        r_raw_glb = bone_snap.retarget_bytes(
            src_glb, giant_glb, config=RetargetConfig(output_format="glb", normalize_scale=False)
        )
        r_raw_fbx = bone_snap.retarget_bytes(
            src_glb, giant_fbx, config=RetargetConfig(output_format="fbx", normalize_scale=False)
        )
        self.assertGreater(bone_snap.inspect_rig(r_raw_glb.output_bytes).skeleton.height_m, 100.0)
        self.assertGreater(bone_snap.inspect_rig(r_raw_fbx.output_bytes).skeleton.height_m, 100.0)
        _run_validator({"giant_raw_glb": r_raw_glb.output_bytes})

    def test_bridge_and_cli_fbx_roundtrip(self) -> None:
        src_fbx = _glb_to_fbx_bytes(self.corpus["clean_tpose_walk"])
        tgt_glb = self.corpus["apose_45_short_chibi"]

        bridge = WorkerBridge()
        loaded = bridge.load_pair("p_v12", src_fbx, tgt_glb)
        self.assertTrue(loaded["ok"])
        self.assertEqual(loaded["sourceInspection"]["sourceFormat"], "fbx")
        self.assertEqual(loaded["targetInspection"]["sourceFormat"], "glb")
        self.assertIsInstance(loaded["sourcePreviewGlb"], bytes)
        self.assertIsNone(loaded["targetPreviewGlb"])

        ret = bridge.retarget_pair("p_v12", config_dict={"output_format": "fbx", "normalize_scale": True})
        self.assertTrue(ret["ok"])
        self.assertEqual(ret["outputFormat"], "fbx")
        self.assertIsInstance(ret["outputPreviewGlb"], bytes)
        self.assertTrue(ret["outputBytes"].startswith(b"Kaydara FBX Binary"))
        self.assertIn("output_format='fbx'", ret["pythonCode"])

        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            sf = tpath / "src.fbx"
            tf = tpath / "tgt.glb"
            of = tpath / "out.fbx"
            sf.write_bytes(src_fbx)
            tf.write_bytes(tgt_glb)
            rc_ins = cli_main(["inspect", str(sf), "--json"])
            self.assertEqual(rc_ins, 0)
            rc_ret = cli_main(["retarget", str(sf), str(tf), "-o", str(of), "--format", "fbx", "--no-normalize-scale"])
            self.assertEqual(rc_ret, 0)
            self.assertTrue(of.read_bytes().startswith(b"Kaydara FBX Binary"))


if __name__ == "__main__":
    unittest.main()
