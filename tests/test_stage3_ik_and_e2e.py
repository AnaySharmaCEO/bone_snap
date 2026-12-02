"""Stage 3C verification tests: 2-bone foot-lock IK, RDP compression, bridge, and full E2E matrix."""

from __future__ import annotations

import json
import shutil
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
from adversarial_glb import build_default_adversarial_corpus  # noqa: E402
from bone_snap.bridge import WorkerBridge  # noqa: E402
from bone_snap.compress import decimate_quat_curve, decimate_vec3_curve  # noqa: E402
from bone_snap.errors import LowConfidenceMappingError  # noqa: E402
from bone_snap.ik import _solve_analytical_two_bone  # noqa: E402
from bone_snap.math3d import quat_angle_deg, quat_from_axis_angle, quat_slerp, sample_channel  # noqa: E402
from bone_snap.retarget_core import build_sample_times, evaluate_scene_world_matrices  # noqa: E402
from bone_snap.skeleton import inspect_glb_bytes  # noqa: E402
from bone_snap.types import AnimationSamplerData, RetargetConfig  # noqa: E402
from test_stage3_mapper import _build_non_humanoid_spider_glb  # noqa: E402


def _run_validator(glbs: dict[str, bytes]) -> None:
    validator_script = ROOT / "tools" / "gltf_validator" / "validate.cjs"
    node_bin = shutil.which("node")
    if not validator_script.exists() or node_bin is None or not (
        ROOT / "tools" / "gltf_validator" / "node_modules" / "gltf-validator"
    ).exists():
        return
    with tempfile.TemporaryDirectory() as tmp:
        paths = []
        for k, raw in glbs.items():
            p = Path(tmp) / f"{k}.glb"
            p.write_bytes(raw)
            paths.append(str(p))
        proc = subprocess.run([node_bin, str(validator_script), *paths], capture_output=True, text=True, check=False)
        assert proc.returncode == 0, f"Khronos validator failed: {proc.stdout}"
        assert json.loads(proc.stdout)["totalErrors"] == 0


class TestStage3IKCompressionAndE2E(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = build_default_adversarial_corpus()

    def test_analytical_two_bone_ik_bent_straight_and_saturated(self) -> None:
        h = np.array([0.0, 0.90, 0.0])
        l1, l2 = 0.42, 0.42
        fwd = np.array([0.0, 0.0, 1.0])

        # 1. Collinear completely straight leg -> must NOT NaN and must bend knee forward (+Z)
        k_straight = np.array([0.0, 0.48, 0.0])
        a_straight = np.array([0.0, 0.06, 0.0])
        goal_bent = np.array([0.0, 0.25, 0.0])
        k_ik, a_ik, sat = _solve_analytical_two_bone(h, k_straight, a_straight, goal_bent, l1, l2, fwd)
        self.assertFalse(sat)
        self.assertTrue(np.all(np.isfinite(k_ik)))
        self.assertGreater(k_ik[2], 0.05)  # Knee bends forward (+Z)
        self.assertAlmostEqual(float(np.linalg.norm(k_ik - h)), l1, places=5)
        self.assertAlmostEqual(float(np.linalg.norm(a_ik - k_ik)), l2, places=5)
        np.testing.assert_allclose(a_ik, goal_bent, atol=1e-5)

        # 2. Over-extended unreachable goal -> soft-clamped at 0.995*(l1+l2), saturated=True
        goal_far = np.array([0.0, -0.50, 0.0])
        k_sat, a_sat, sat2 = _solve_analytical_two_bone(h, k_straight, a_straight, goal_far, l1, l2, fwd)
        self.assertTrue(sat2)
        self.assertAlmostEqual(float(np.linalg.norm(a_sat - h)), 0.995 * (l1 + l2), places=5)
        self.assertAlmostEqual(float(np.linalg.norm(k_sat - h)), l1, places=5)

    def test_rdp_curve_compression_bounds_error_and_reduces_keyframes(self) -> None:
        ts = np.linspace(0.0, 1.0, 61)
        # Constant static curve -> collapses to 2 endpoints
        static_q = np.tile(np.array([0.0, 0.0, 0.0, 1.0]), (61, 1))
        dt_s, dq_s = decimate_quat_curve(ts, static_q, tol_rad=1e-4)
        self.assertEqual(len(dt_s), 2)
        self.assertEqual(dq_s.shape, (2, 4))

        # Smooth sinusoidal swing -> pruned cleanly within 1e-4 rad error
        swing_q = np.array([quat_from_axis_angle(np.array([1.0, 0.0, 0.0]), 0.5 * np.sin(2.0 * np.pi * t)) for t in ts])
        dt_d, dq_d = decimate_quat_curve(ts, swing_q, tol_rad=1e-4)
        self.assertLess(len(dt_d), len(ts))
        sampler = AnimationSamplerData(timestamps=dt_d, values=dq_d, interpolation="LINEAR")
        rec_q = sample_channel(sampler, ts, "rotation")
        max_ang_err_rad = float(np.max(np.deg2rad(quat_angle_deg(rec_q, swing_q))))
        self.assertLess(max_ang_err_rad, 1.5e-4)

        # Vec3 compression check
        lin_v = np.column_stack([np.zeros_like(ts), np.ones_like(ts), 0.5 * ts])
        dt_v, dv_v = decimate_vec3_curve(ts, lin_v, tol_m=1e-4)
        self.assertEqual(len(dt_v), 2)
        self.assertEqual(dv_v.shape, (2, 3))

    def test_retarget_chibi_reduces_foot_sliding_and_compresses_keyframes(self) -> None:
        res_ik = bone_snap.retarget(
            self.corpus["clean_tpose_walk"],
            self.corpus["apose_45_short_chibi"],
            ik_foot_lock=True,
            root_motion_mode="preserve",
            compress_tolerance=1e-4,
        )
        rep = res_ik.report
        self.assertGreater(rep.overall_confidence, 0.80)
        self.assertGreater(rep.max_rest_alignment_deg, 40.0)
        self.assertLess(rep.keyframe_count_after, rep.keyframe_count_before)
        # Verify real stance detection & measurable foot-slide reduction!
        self.assertTrue(any(res_ik.telemetry.foot_contact_frames["left"]))
        self.assertTrue(any(res_ik.telemetry.foot_contact_frames["right"]))
        self.assertGreater(rep.foot_slide_before_cm_s, 1.0)
        self.assertLess(rep.foot_slide_after_cm_s, rep.foot_slide_before_cm_s * 0.5)
        self.assertIn("bone-snap RetargetReport", rep.summary())

        # Verify saved file on disk
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "chibi_walk.glb"
            res_saved = bone_snap.retarget(
                self.corpus["clean_tpose_walk"],
                self.corpus["apose_45_short_chibi"],
                output=out_path,
            )
            self.assertTrue(out_path.exists())
            self.assertEqual(out_path.read_bytes(), res_saved.output_bytes)

    def test_full_cross_rig_e2e_matrix_and_khronos_validator(self) -> None:
        pairs = [
            ("clean_tpose_walk", "apose_45_short_chibi", "preserve"),
            ("clean_tpose_walk", "apose_45_short_chibi", "in_place"),
            ("clean_tpose_walk", "unnamed_zup_cursed", "preserve"),
            ("skinless_anim_only", "multi_skin_accessor_offset", "in_place"),
            ("cubicspline_antipodal", "matrix_nodes_only", "preserve"),
            ("neg_z_facing", "mirrored_negative_scale", "preserve"),
            ("armature_001_scale", "dirty_node_vs_ibm", "preserve"),
        ]
        outputs: dict[str, bytes] = {}
        for idx, (src_name, tgt_name, rmode) in enumerate(pairs):
            with self.subTest(src=src_name, tgt=tgt_name, mode=rmode):
                res = bone_snap.retarget_bytes(
                    self.corpus[src_name],
                    self.corpus[tgt_name],
                    config=RetargetConfig(root_motion_mode=rmode),
                )
                self.assertGreater(len(res.output_bytes), 500)
                self.assertGreater(res.report.mapped_bone_count, 15)
                outputs[f"e2e_{idx}_{src_name}_to_{tgt_name}_{rmode}"] = res.output_bytes

        _run_validator(outputs)

    def test_stateful_worker_bridge_p4a_and_low_confidence_payload(self) -> None:
        bridge = WorkerBridge()
        load_res = bridge.load_pair(
            "pair-1",
            self.corpus["clean_tpose_walk"],
            self.corpus["unnamed_zup_cursed"],
        )
        self.assertTrue(load_res["ok"])
        self.assertEqual(load_res["pairId"], "pair-1")
        self.assertIn("joints", load_res["targetInspection"])
        self.assertGreaterEqual(len(load_res["mapping"]["entries"]), 20)

        stages_seen: list[str] = []
        t0 = time.perf_counter()
        ret_res = bridge.retarget_pair(
            "pair-1",
            config_dict={"root_motion_mode": "in_place", "ik_foot_lock": True},
            stage_callback=lambda s, p: stages_seen.append(s),
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertTrue(ret_res["ok"])
        self.assertEqual(stages_seen, ["scan", "map", "align", "ik", "pack"])
        self.assertIn("bone_snap.retarget(", ret_res["pythonCode"])
        self.assertLess(elapsed_ms, 400.0)
        # Ensure JSON metadata (excluding binary outputBytes) serializes cleanly for postMessage
        meta = {k: v for k, v in ret_res.items() if k != "outputBytes"}
        json.dumps(meta)

        # Fast cached override re-run
        override_res = bridge.retarget_pair(
            "pair-1",
            config_dict={"root_motion_mode": "preserve"},
            mapping_overrides={"Bone.001": "mixamorig:Hips"},
        )
        self.assertTrue(override_res["ok"])

        # Non-humanoid target triggers JSON LOW_CONFIDENCE gate cleanly
        spider = _build_non_humanoid_spider_glb()
        fail_res = bridge.retarget_pair("pair-bad", source_bytes=self.corpus["clean_tpose_walk"], target_bytes=spider)
        self.assertFalse(fail_res["ok"])
        self.assertEqual(fail_res["reason"], "low_confidence")
        self.assertEqual(fail_res["code"], "LOW_CONFIDENCE_MAPPING")
        json.dumps(fail_res)

        with self.assertRaises(LowConfidenceMappingError):
            bone_snap.retarget_bytes(self.corpus["clean_tpose_walk"], spider)


if __name__ == "__main__":
    unittest.main(verbosity=2)
