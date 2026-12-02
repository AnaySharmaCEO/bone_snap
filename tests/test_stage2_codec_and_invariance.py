"""Stage 2 verification suite: GLB codec, math proofs, invariance gates, and Khronos validator."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import bone_snap  # noqa: E402
from adversarial_glb import RigVariantSpec, build_default_adversarial_corpus, generate_adversarial_glb  # noqa: E402
from bone_snap.codec import (  # noqa: E402
    CHUNK_JSON,
    CT_BYTE,
    CT_SHORT,
    CT_UNSIGNED_BYTE,
    CT_UNSIGNED_SHORT,
    GLB_MAGIC,
    GLB_VERSION,
    decode_accessor,
    pack_glb,
    parse_glb,
)
from bone_snap.errors import GLBFormatError, NoAnimationError, NoSkeletonError  # noqa: E402
from bone_snap.math3d import (  # noqa: E402
    decompose_mat4,
    mat3_to_quat,
    polar_pure_rotation,
    quat_angle_deg,
    quat_from_axis_angle,
    quat_mul,
    quat_rotate_vec,
    quat_shortest_arc,
    quat_slerp,
    quat_to_mat3,
    sample_channel,
    swing_twist_decompose,
    trs_to_mat4,
)
from bone_snap.retarget_core import (  # noqa: E402
    build_sample_times,
    evaluate_scene_world_matrices,
    pack_retargeted_glb,
    select_animation_clip,
    solve_world_retarget,
)
from bone_snap.skeleton import inspect_glb_bytes  # noqa: E402
from bone_snap.types import AnimationSamplerData, RetargetConfig  # noqa: E402


def _run_khronos_validator(glbs: dict[str, bytes]) -> None:
    validator_script = ROOT / "tools" / "gltf_validator" / "validate.cjs"
    node_bin = shutil.which("node")
    if not validator_script.exists() or node_bin is None or not (
        ROOT / "tools" / "gltf_validator" / "node_modules" / "gltf-validator"
    ).exists():
        return
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for name, raw in glbs.items():
            p = Path(tmp) / f"{name}.glb"
            p.write_bytes(raw)
            paths.append(str(p))
        proc = subprocess.run(
            [node_bin, str(validator_script), *paths],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Khronos gltf-validator errors: {proc.stdout}"
        report = json.loads(proc.stdout)
        assert report["totalErrors"] == 0, f"Validator reported errors: {report}"


class TestStage2CodecAndMath(unittest.TestCase):
    def test_malformed_glb_errors(self) -> None:
        with self.assertRaises(GLBFormatError):
            parse_glb(b"too_short")
        with self.assertRaises(GLBFormatError):
            parse_glb(struct.pack("<IIII", 0xDEADBEEF, 2, 20, 0) + b"1234")
        bad_ver = struct.pack("<IIIII", GLB_MAGIC, 1, 24, 4, CHUNK_JSON) + b"{}  "
        with self.assertRaises(GLBFormatError):
            parse_glb(bad_ver)

        # External relative buffer URI must raise GLBFormatError
        ext_json = json.dumps({"asset": {"version": "2.0"}, "buffers": [{"uri": "model.bin", "byteLength": 16}]}).encode("utf-8")
        ext_json += b" " * ((4 - len(ext_json) % 4) % 4)
        ext_glb = struct.pack("<III", GLB_MAGIC, GLB_VERSION, 20 + len(ext_json)) + struct.pack("<II", len(ext_json), CHUNK_JSON) + ext_json
        with self.assertRaises(GLBFormatError):
            parse_glb(ext_glb)

    def test_normalized_integer_decoding_and_data_uri(self) -> None:
        raw_bytes = np.array([-128, -127, 0, 127], dtype=np.int8).tobytes()
        raw_bytes += np.array([0, 255, 128, 255], dtype=np.uint8).tobytes()
        raw_bytes += np.array([-32768, -32767, 0, 32767], dtype=np.int16).tobytes()
        raw_bytes += np.array([0, 65535, 32768, 65535], dtype=np.uint16).tobytes()
        import base64

        uri = "data:application/octet-stream;base64," + base64.b64encode(raw_bytes).decode("ascii")
        doc_json = {
            "asset": {"version": "2.0"},
            "buffers": [{"uri": uri, "byteLength": len(raw_bytes)}],
            "bufferViews": [
                {"buffer": 0, "byteOffset": 0, "byteLength": 4},
                {"buffer": 0, "byteOffset": 4, "byteLength": 4},
                {"buffer": 0, "byteOffset": 8, "byteLength": 8},
                {"buffer": 0, "byteOffset": 16, "byteLength": 8},
            ],
            "accessors": [
                {"bufferView": 0, "componentType": CT_BYTE, "count": 4, "type": "SCALAR", "normalized": True},
                {"bufferView": 1, "componentType": CT_UNSIGNED_BYTE, "count": 4, "type": "SCALAR", "normalized": True},
                {"bufferView": 2, "componentType": CT_SHORT, "count": 4, "type": "SCALAR", "normalized": True},
                {"bufferView": 3, "componentType": CT_UNSIGNED_SHORT, "count": 4, "type": "SCALAR", "normalized": True},
            ],
        }
        j_bytes = json.dumps(doc_json).encode("utf-8")
        j_bytes += b" " * ((4 - len(j_bytes) % 4) % 4)
        glb = struct.pack("<III", GLB_MAGIC, GLB_VERSION, 20 + len(j_bytes)) + struct.pack("<II", len(j_bytes), CHUNK_JSON) + j_bytes
        parsed = parse_glb(glb)
        np.testing.assert_allclose(decode_accessor(parsed, 0), [-1.0, -1.0, 0.0, 1.0], atol=1e-7)
        np.testing.assert_allclose(decode_accessor(parsed, 1), [0.0, 1.0, 128.0 / 255.0, 1.0], atol=1e-7)
        np.testing.assert_allclose(decode_accessor(parsed, 2), [-1.0, -1.0, 0.0, 1.0], atol=1e-7)
        np.testing.assert_allclose(decode_accessor(parsed, 3), [0.0, 1.0, 32768.0 / 65535.0, 1.0], atol=1e-7)

    def test_quaternion_swing_twist_and_matrix_decomposition(self) -> None:
        rng = np.random.default_rng(7)
        for _ in range(25):
            ax = rng.normal(size=3)
            q = quat_from_axis_angle(ax, float(rng.uniform(-np.pi, np.pi)))
            m3 = quat_to_mat3(q)
            q_rec = mat3_to_quat(m3)
            self.assertLess(float(quat_angle_deg(q, q_rec)), 1e-5)

            # Swing * twist == q and twist axis matches reference
            twist_axis = rng.normal(size=3)
            q_swing, q_twist = swing_twist_decompose(q, twist_axis)
            rebuilt = quat_mul(q_swing, q_twist)
            self.assertAlmostEqual(abs(float(np.dot(rebuilt, q))), 1.0, places=12)
            self.assertLess(float(quat_angle_deg(rebuilt, q)), 1e-5)

            # Shortest arc handles general and antiparallel 180-deg vectors
            v0 = rng.normal(size=3)
            v1 = rng.normal(size=3)
            v0 /= np.linalg.norm(v0)
            v1 /= np.linalg.norm(v1)
            q_arc = quat_shortest_arc(v0, v1)
            np.testing.assert_allclose(quat_rotate_vec(q_arc, v0), v1, atol=1e-9)
            q_180 = quat_shortest_arc(v0, -v0)
            np.testing.assert_allclose(quat_rotate_vec(q_180, v0), -v0, atol=1e-9)

        # Negative scale matrix decomposition + polar rotation det == +1
        mat_neg = trs_to_mat4(
            t=np.array([1.2, -0.5, 0.3]),
            q=quat_from_axis_angle(np.array([0.0, 1.0, 0.0]), 0.8),
            s=np.array([-2.0, 2.0, 2.0]),
        )
        t_d, q_d, s_d, has_neg = decompose_mat4(mat_neg)
        self.assertTrue(has_neg)
        np.testing.assert_allclose(t_d, [1.2, -0.5, 0.3], atol=1e-9)
        self.assertLess(s_d[0], 0.0)
        self.assertGreater(np.linalg.det(polar_pure_rotation(mat_neg[:3, :3])), 0.999999)
        _ = q_d

    def test_cubicspline_and_step_sampling_with_antipodal_flips(self) -> None:
        ts = np.array([0.0, 0.5, 1.0], dtype=np.float64)
        q0 = quat_from_axis_angle(np.array([0.0, 1.0, 0.0]), 0.0)
        q1 = quat_from_axis_angle(np.array([0.0, 1.0, 0.0]), 1.2)
        q2 = quat_from_axis_angle(np.array([0.0, 1.0, 0.0]), 2.4)
        vals = np.zeros((3, 3, 4), dtype=np.float64)
        vals[:, 1, :] = np.stack([q0, -q1, q2])  # Inject antipodal flip on middle keyframe
        sampler = AnimationSamplerData(timestamps=ts, values=vals, interpolation="CUBICSPLINE")
        out = sample_channel(sampler, np.array([0.0, 0.25, 0.5, 0.75, 1.0]), "rotation")
        self.assertEqual(out.shape, (5, 4))
        np.testing.assert_allclose(np.linalg.norm(out, axis=-1), 1.0, atol=1e-10)
        self.assertLess(float(quat_angle_deg(out[2], q1)), 1e-8)

        # SLERP matches midpoint angle
        mid = quat_slerp(q0, -q2, 0.5)
        self.assertLess(float(quat_angle_deg(mid, q1)), 1e-8)


class TestStage2InvarianceGates(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = build_default_adversarial_corpus()

    def test_inspect_glb_all_13_adversarial_rigs(self) -> None:
        for name, raw in self.corpus.items():
            with self.subTest(rig=name):
                insp = bone_snap.inspect_glb(raw)
                d = insp.to_dict()
                self.assertGreaterEqual(d["jointCount"], 19)
                if name == "skinless_anim_only":
                    self.assertTrue(insp.skeleton.is_skinless)
                if name == "multi_skin_accessor_offset":
                    self.assertEqual(len(insp.skeleton.skin_indices), 2)
                if name == "armature_001_scale":
                    self.assertAlmostEqual(insp.skeleton.armature_scale, 0.01, places=5)
                if name == "mirrored_negative_scale":
                    self.assertTrue(insp.skeleton.has_negative_scale)
                if name == "neg_z_facing":
                    self.assertEqual(insp.skeleton.forward_axis, "-Z")
                if name == "dirty_node_vs_ibm":
                    self.assertGreater(insp.skeleton.ibm_mismatch_max_deg, 25.0)

        # Static mesh without skin or animations raises NoSkeletonError
        empty_doc = {
            "asset": {"version": "2.0"},
            "scenes": [{"nodes": [0]}],
            "nodes": [{"name": "Cube"}],
        }
        j_b = json.dumps(empty_doc).encode("utf-8")
        j_b += b" " * ((4 - len(j_b) % 4) % 4)
        empty_glb = struct.pack("<III", GLB_MAGIC, GLB_VERSION, 20 + len(j_b)) + struct.pack("<II", len(j_b), CHUNK_JSON) + j_b
        with self.assertRaises(NoSkeletonError):
            bone_snap.inspect_glb(empty_glb)

    def test_gate1_roundtrip_and_lossless_passthrough(self) -> None:
        # Check Draco extension & custom asset extras + original mesh bufferView byteOffsets survive untouched
        base_doc = parse_glb(self.corpus["clean_tpose_walk"])
        base_doc.json_doc.setdefault("extensionsUsed", []).append("KHR_draco_mesh_compression")
        base_doc.json_doc.setdefault("asset", {})["extras"] = {"author": "studio"}
        orig_mesh_bv_offsets = [bv.get("byteOffset", 0) for bv in base_doc.json_doc["bufferViews"][:5]]
        repacked = pack_glb(base_doc)

        doc, graph, clips, insp = inspect_glb_bytes(repacked)
        clip = select_animation_clip(clips, RetargetConfig())
        mapping = {j.node_index: j.node_index for j in insp.skeleton.joints}
        times, rots, trans = solve_world_retarget(
            graph, insp.skeleton, clip, graph, insp.skeleton, mapping, RetargetConfig()
        )
        out_bytes = pack_retargeted_glb(doc, graph, times, rots, trans)
        out_doc = parse_glb(out_bytes)
        self.assertIn("KHR_draco_mesh_compression", out_doc.json_doc["extensionsUsed"])
        self.assertEqual(out_doc.json_doc["asset"]["extras"], {"author": "studio"})
        self.assertEqual(
            [bv.get("byteOffset", 0) for bv in out_doc.json_doc["bufferViews"][:5]],
            orig_mesh_bv_offsets,
        )
        _run_khronos_validator({"roundtrip_retarget": out_bytes})

    def test_gate2_identity_retarget_invariance_across_all_animated_rigs(self) -> None:
        animated_rigs = [
            "clean_tpose_walk",
            "armature_001_scale",
            "scrambled_local_axes",
            "cubicspline_antipodal",
            "quantized_short_stride_sparse",
            "unnamed_zup_cursed",
            "skinless_anim_only",
            "multi_skin_accessor_offset",
            "neg_z_facing",
            "mirrored_negative_scale",
        ]
        validated_outputs: dict[str, bytes] = {}
        for name in animated_rigs:
            with self.subTest(rig=name):
                raw = self.corpus[name]
                doc, graph, clips, insp = inspect_glb_bytes(raw)
                clip = select_animation_clip(clips, RetargetConfig())
                times = build_sample_times(clip)
                expected_world, _, _, _ = evaluate_scene_world_matrices(graph, insp.skeleton, clip, times)

                mapping = {j.node_index: j.node_index for j in insp.skeleton.joints}
                t0 = time.perf_counter()
                out_times, rots, trans = solve_world_retarget(
                    graph, insp.skeleton, clip, graph, insp.skeleton, mapping, RetargetConfig()
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                self.assertLess(elapsed_ms, 150.0, f"{name} took {elapsed_ms:.1f} ms")

                out_bytes = pack_retargeted_glb(doc, graph, out_times, rots, trans)
                validated_outputs[f"id_{name}"] = out_bytes

                _, out_graph, out_clips, out_insp = inspect_glb_bytes(out_bytes)
                actual_world, _, _, _ = evaluate_scene_world_matrices(
                    out_graph, out_insp.skeleton, out_clips[0], times
                )

                joint_indices = [j.node_index for j in insp.skeleton.joints]
                err = float(np.max(np.abs(actual_world[:, joint_indices] - expected_world[:, joint_indices])))
                self.assertLess(err, 1e-5, f"{name} identity max world matrix error {err}")

        _run_khronos_validator(validated_outputs)

    def test_gate3_local_axis_permutation_invariance(self) -> None:
        # Transfer motion from clean_tpose_walk -> scrambled_local_axes (random SO(3) per joint)
        # Note: clean (mixamo) and scrambled (vrm) have identical 22-joint order from _build_joint_spec_tree
        _, s_graph, s_clips, s_insp = inspect_glb_bytes(self.corpus["clean_tpose_walk"])
        t_doc, t_graph, _, t_insp = inspect_glb_bytes(self.corpus["scrambled_local_axes"])

        s_clip = select_animation_clip(s_clips, RetargetConfig())
        times = build_sample_times(s_clip)
        expected_world, _, _, _ = evaluate_scene_world_matrices(s_graph, s_insp.skeleton, s_clip, times)

        mapping = {
            t_j.node_index: s_j.node_index
            for s_j, t_j in zip(s_insp.skeleton.joints, t_insp.skeleton.joints)
        }
        out_t, rots, trans = solve_world_retarget(
            s_graph, s_insp.skeleton, s_clip, t_graph, t_insp.skeleton, mapping, RetargetConfig()
        )
        out_bytes = pack_retargeted_glb(t_doc, t_graph, out_t, rots, trans)
        _, out_graph, out_clips, out_insp = inspect_glb_bytes(out_bytes)
        actual_world, _, _, _ = evaluate_scene_world_matrices(
            out_graph, out_insp.skeleton, out_clips[0], times
        )

        # World joint positions must remain identical despite random local SO(3) joint frames
        s_nodes = [j.node_index for j in s_insp.skeleton.joints]
        t_nodes = [j.node_index for j in out_insp.skeleton.joints]
        pos_err = float(
            np.max(np.abs(actual_world[:, t_nodes, :3, 3] - expected_world[:, s_nodes, :3, 3]))
        )
        self.assertLess(pos_err, 1e-5, f"SO(3) axis-permutation position error {pos_err}")
        _run_khronos_validator({"axis_perm": out_bytes})

    def test_gate4_scale_mirror_matrix_and_facing_invariance(self) -> None:
        _, s_graph, s_clips, s_insp = inspect_glb_bytes(self.corpus["clean_tpose_walk"])
        s_clip = select_animation_clip(s_clips, RetargetConfig())
        times = build_sample_times(s_clip)
        expected_world, _, _, _ = evaluate_scene_world_matrices(s_graph, s_insp.skeleton, s_clip, times)
        s_nodes = [j.node_index for j in s_insp.skeleton.joints]

        validated: dict[str, bytes] = {}
        # 1. 0.01 Armature scale & mirrored [-1, 1, 1] & matrix-only nodes preserve world positions
        for tgt_name in ("armature_001_scale", "mirrored_negative_scale", "matrix_nodes_only"):
            with self.subTest(target=tgt_name):
                t_doc, t_graph, _, t_insp = inspect_glb_bytes(self.corpus[tgt_name])
                mapping = {
                    t_j.node_index: s_j.node_index
                    for s_j, t_j in zip(s_insp.skeleton.joints, t_insp.skeleton.joints)
                }
                out_t, rots, trans = solve_world_retarget(
                    s_graph, s_insp.skeleton, s_clip, t_graph, t_insp.skeleton, mapping, RetargetConfig()
                )
                out_bytes = pack_retargeted_glb(t_doc, t_graph, out_t, rots, trans)
                validated[f"clean_to_{tgt_name}"] = out_bytes
                _, out_graph, out_clips, out_insp = inspect_glb_bytes(out_bytes)
                actual_world, _, _, _ = evaluate_scene_world_matrices(
                    out_graph, out_insp.skeleton, out_clips[0], times
                )
                t_nodes = [j.node_index for j in out_insp.skeleton.joints]
                pos_err = float(
                    np.max(np.abs(actual_world[:, t_nodes, :3, 3] - expected_world[:, s_nodes, :3, 3]))
                )
                self.assertLess(pos_err, 1e-4, f"{tgt_name} metric world pos error {pos_err}")

        # 2. +Z source -> -Z facing target must walk forward along -Z (not backward along +Z!)
        z_doc, z_graph, _, z_insp = inspect_glb_bytes(self.corpus["neg_z_facing"])
        z_map = {
            t_j.node_index: s_j.node_index
            for s_j, t_j in zip(s_insp.skeleton.joints, z_insp.skeleton.joints)
        }
        out_t, rots, trans = solve_world_retarget(
            s_graph, s_insp.skeleton, s_clip, z_graph, z_insp.skeleton, z_map, RetargetConfig()
        )
        z_out = pack_retargeted_glb(z_doc, z_graph, out_t, rots, trans)
        validated["clean_to_neg_z"] = z_out
        _, z_out_graph, z_out_clips, z_out_insp = inspect_glb_bytes(z_out)
        z_actual_world, _, _, _ = evaluate_scene_world_matrices(
            z_out_graph, z_out_insp.skeleton, z_out_clips[0], times
        )
        z_nodes = [j.node_index for j in z_out_insp.skeleton.joints]
        # Rotate target world positions by 180 deg around Y (r_tgt_canon) -> matches +Z source world!
        r_c = z_insp.skeleton.canonical_frame_rotation
        z_canon_pos = np.einsum("ij,tnj->tni", r_c, z_actual_world[:, z_nodes, :3, 3])
        canon_err = float(np.max(np.abs(z_canon_pos - expected_world[:, s_nodes, :3, 3])))
        self.assertLess(canon_err, 1e-4, f"-Z facing canonical walk error {canon_err}")

        # 3. Skinless source -> multi-skin target with in_place root motion strips XZ drift
        _, sl_graph, sl_clips, sl_insp = inspect_glb_bytes(self.corpus["skinless_anim_only"])
        ms_doc, ms_graph, _, ms_insp = inspect_glb_bytes(self.corpus["multi_skin_accessor_offset"])
        sl_clip = select_animation_clip(sl_clips, RetargetConfig())
        sl_map = {
            t_j.node_index: s_j.node_index
            for s_j, t_j in zip(sl_insp.skeleton.joints, ms_insp.skeleton.joints)
        }
        in_place_cfg = RetargetConfig(root_motion_mode="in_place")
        out_t, rots, trans = solve_world_retarget(
            sl_graph, sl_insp.skeleton, sl_clip, ms_graph, ms_insp.skeleton, sl_map, in_place_cfg
        )
        ms_out = pack_retargeted_glb(ms_doc, ms_graph, out_t, rots, trans)
        validated["skinless_to_multiskin_inplace"] = ms_out
        _, ms_out_graph, ms_out_clips, ms_out_insp = inspect_glb_bytes(ms_out)
        ms_world, _, _, _ = evaluate_scene_world_matrices(
            ms_out_graph, ms_out_insp.skeleton, ms_out_clips[0], times
        )
        hips_node = ms_out_insp.skeleton.root_joint_index
        # XZ drift must be zero while Y bounce (>0.03) remains intact!
        self.assertLess(float(np.max(np.abs(ms_world[:, hips_node, [0, 2], 3]))), 1e-5)
        self.assertGreater(float(np.ptp(ms_world[:, hips_node, 1, 3])), 0.03)

        _run_khronos_validator(validated)

    def test_no_animation_raises_structured_error(self) -> None:
        _, _, clips, _ = inspect_glb_bytes(self.corpus["apose_45_short_chibi"])
        with self.assertRaises(NoAnimationError):
            select_animation_clip(clips, RetargetConfig())


if __name__ == "__main__":
    unittest.main(verbosity=2)
