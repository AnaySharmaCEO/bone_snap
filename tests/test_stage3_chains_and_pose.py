"""Stage 3A verification tests: A/T-pose alignment, N-to-M spine chains, clavicle, and twist roll."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

from adversarial_glb import RigVariantSpec, build_default_adversarial_corpus, generate_adversarial_glb  # noqa: E402
from bone_snap.codec import CT_FLOAT, append_buffer_accessor, pack_glb, parse_glb  # noqa: E402
from bone_snap.mapper import compute_mapping_plan  # noqa: E402
from bone_snap.math3d import mat3_to_quat, polar_pure_rotation, quat_angle_deg, quat_from_axis_angle, quat_mul  # noqa: E402
from bone_snap.retarget_core import (  # noqa: E402
    build_sample_times,
    evaluate_scene_world_matrices,
    pack_retargeted_glb,
    select_animation_clip,
    solve_world_kinematics,
)
from bone_snap.skeleton import inspect_glb_bytes  # noqa: E402
from bone_snap.types import CanonicalBone, RetargetConfig  # noqa: E402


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


def _overwrite_single_pose_clip(
    base_glb: bytes,
    joint_rot_deltas_deg: dict[str, tuple[np.ndarray, float]],
) -> bytes:
    """Replace animation with a 2-frame pose test applying local/world rotation deltas."""
    doc, graph, _, insp = inspect_glb_bytes(base_glb)
    out = doc.clone()
    times = np.array([0.0, 1.0], dtype=np.float32)
    acc_t = append_buffer_accessor(out, times, accessor_type="SCALAR", component_type=CT_FLOAT, include_minmax=True)
    samplers = []
    channels = []
    for j in insp.skeleton.joints:
        q_bind = j.local_trs.rotation
        if j.name in joint_rot_deltas_deg:
            axis, deg = joint_rot_deltas_deg[j.name]
            q_delta = quat_from_axis_angle(axis, np.deg2rad(deg))
            q_end = quat_mul(q_delta, q_bind)
        else:
            q_end = q_bind
        arr = np.stack([q_bind, q_end]).astype(np.float32)
        acc_r = append_buffer_accessor(out, arr, accessor_type="VEC4", component_type=CT_FLOAT)
        samplers.append({"input": acc_t, "interpolation": "LINEAR", "output": acc_r})
        channels.append({"sampler": len(samplers) - 1, "target": {"node": j.node_index, "path": "rotation"}})
    out.json_doc["animations"] = [{"name": "PoseTest", "samplers": samplers, "channels": channels}]
    _ = graph
    return pack_glb(out)


class TestStage3ChainsAndPose(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = build_default_adversarial_corpus()

    def test_tpose_to_45_apose_aligns_arms_and_hands_cleanly(self) -> None:
        s_doc, s_graph, s_clips, s_insp = inspect_glb_bytes(self.corpus["clean_tpose_walk"])
        t_doc, t_graph, _, t_insp = inspect_glb_bytes(self.corpus["apose_45_short_chibi"])
        s_clip = select_animation_clip(s_clips, RetargetConfig())

        # Overwrite source clip with a pure static T-pose (0 delta at t=0) to isolate bind alignment
        tpose_src_bytes = _overwrite_single_pose_clip(self.corpus["clean_tpose_walk"], {})
        s_doc, s_graph, s_clips, s_insp = inspect_glb_bytes(tpose_src_bytes)
        s_clip = s_clips[0]

        plan = compute_mapping_plan(s_doc, s_insp.skeleton, t_doc, t_insp.skeleton, RetargetConfig())
        times, rots, trans, _, deltas_deg, slot_map = solve_world_kinematics(
            s_graph,
            s_insp.skeleton,
            s_clip,
            t_graph,
            t_insp.skeleton,
            None,
            RetargetConfig(rest_pose_align=True),
            mapping_plan=plan,
        )
        # Verify ~45 deg rest pose alignment reported on arms
        self.assertGreater(deltas_deg.get("upper_arm.L", 0.0), 40.0)
        self.assertGreater(deltas_deg.get("forearm.R", 0.0), 40.0)

        out_bytes = pack_retargeted_glb(t_doc, t_graph, times, rots, trans)
        _, og, oc, oi = inspect_glb_bytes(out_bytes)
        w_out, _, _, _ = evaluate_scene_world_matrices(og, oi.skeleton, oc[0], times)

        # In T-pose, upper_arm.L -> forearm.L -> hand.L must be horizontal (same Y!) and hand orientation aligned
        ua_l = slot_map[CanonicalBone.LEFT_UPPER_ARM]
        fa_l = slot_map[CanonicalBone.LEFT_FOREARM]
        ha_l = slot_map[CanonicalBone.LEFT_HAND]
        y_ua = float(w_out[0, ua_l, 1, 3])
        y_fa = float(w_out[0, fa_l, 1, 3])
        y_ha = float(w_out[0, ha_l, 1, 3])
        self.assertAlmostEqual(y_fa, y_ua, places=3)
        self.assertAlmostEqual(y_ha, y_ua, places=3)

        # Hand rotation must match forearm rotation (not bent 45 deg backward at wrist!)
        q_fa = mat3_to_quat(polar_pure_rotation(w_out[0, fa_l, :3, :3]))
        q_ha = mat3_to_quat(polar_pure_rotation(w_out[0, ha_l, :3, :3]))
        self.assertLess(float(quat_angle_deg(q_fa, q_ha)), 1e-3)

        # Contrast with rest_pose_align=False: arm remains drooping 45 deg down
        times_no, rots_no, trans_no, _, _, _ = solve_world_kinematics(
            s_graph,
            s_insp.skeleton,
            s_clip,
            t_graph,
            t_insp.skeleton,
            None,
            RetargetConfig(rest_pose_align=False),
            mapping_plan=plan,
        )
        out_no = pack_retargeted_glb(t_doc, t_graph, times_no, rots_no, trans_no)
        _, og_no, oc_no, oi_no = inspect_glb_bytes(out_no)
        w_no, _, _, _ = evaluate_scene_world_matrices(og_no, oi_no.skeleton, oc_no[0], times_no)
        self.assertGreater(float(w_no[0, ua_l, 1, 3]) - float(w_no[0, ha_l, 1, 3]), 0.30)

        _run_validator({"tpose_to_apose": out_bytes})

    def test_ntom_spine_redistribution_3_to_1_and_1_to_3(self) -> None:
        # 1. Source 3-bone spine each pitching +15 deg around +X -> total +45 deg torso curl
        src_3_bytes = _overwrite_single_pose_clip(
            self.corpus["clean_tpose_walk"],
            {
                "mixamorig:Spine": (np.array([1.0, 0.0, 0.0]), 15.0),
                "mixamorig:Spine1": (np.array([1.0, 0.0, 0.0]), 15.0),
                "mixamorig:Spine2": (np.array([1.0, 0.0, 0.0]), 15.0),
            },
        )
        s_doc, s_graph, s_clips, s_insp = inspect_glb_bytes(src_3_bytes)

        # Target 1-bone spine (unnamed_zup_cursed) -> Bone.002 must absorb full 45 deg curl!
        t1_doc, t1_graph, _, t1_insp = inspect_glb_bytes(self.corpus["unnamed_zup_cursed"])
        plan_3to1 = compute_mapping_plan(s_doc, s_insp.skeleton, t1_doc, t1_insp.skeleton, RetargetConfig())
        times, rots, trans, _, _, slot1 = solve_world_kinematics(
            s_graph, s_insp.skeleton, s_clips[0], t1_graph, t1_insp.skeleton, None, RetargetConfig(), mapping_plan=plan_3to1
        )
        out_3to1 = pack_retargeted_glb(t1_doc, t1_graph, times, rots, trans)
        _, og1, oc1, oi1 = inspect_glb_bytes(out_3to1)
        w1, _, _, _ = evaluate_scene_world_matrices(og1, oi1.skeleton, oc1[0], times)
        spine_1_node = slot1[CanonicalBone.SPINE]
        q_s0 = mat3_to_quat(polar_pure_rotation(w1[0, spine_1_node, :3, :3]))
        q_s1 = mat3_to_quat(polar_pure_rotation(w1[1, spine_1_node, :3, :3]))
        self.assertAlmostEqual(float(quat_angle_deg(q_s0, q_s1)), 45.0, places=2)

        # Target 2-bone spine (apose_45_short_chibi) -> spine_01 ~22.5 deg, spine_02 total ~45 deg!
        t2_doc, t2_graph, _, t2_insp = inspect_glb_bytes(self.corpus["apose_45_short_chibi"])
        plan_3to2 = compute_mapping_plan(s_doc, s_insp.skeleton, t2_doc, t2_insp.skeleton, RetargetConfig())
        times2, rots2, trans2, _, _, slot2 = solve_world_kinematics(
            s_graph, s_insp.skeleton, s_clips[0], t2_graph, t2_insp.skeleton, None, RetargetConfig(), mapping_plan=plan_3to2
        )
        out_3to2 = pack_retargeted_glb(t2_doc, t2_graph, times2, rots2, trans2)
        _, og2, oc2, oi2 = inspect_glb_bytes(out_3to2)
        w2, _, _, _ = evaluate_scene_world_matrices(og2, oi2.skeleton, oc2[0], times2)
        sp_a, sp_b = slot2[CanonicalBone.SPINE], slot2[CanonicalBone.SPINE_1]
        self.assertAlmostEqual(
            float(quat_angle_deg(mat3_to_quat(polar_pure_rotation(w2[0, sp_a, :3, :3])), mat3_to_quat(polar_pure_rotation(w2[1, sp_a, :3, :3])))),
            22.5,
            places=2,
        )
        self.assertAlmostEqual(
            float(quat_angle_deg(mat3_to_quat(polar_pure_rotation(w2[0, sp_b, :3, :3])), mat3_to_quat(polar_pure_rotation(w2[1, sp_b, :3, :3])))),
            45.0,
            places=2,
        )

        # 2. Reverse 1-bone Source (+30 deg) -> 3-bone Target (each spine bone gets 10 deg -> 10, 20, 30)
        src_1_bytes = _overwrite_single_pose_clip(
            self.corpus["unnamed_zup_cursed"],
            {"Bone.002": (np.array([1.0, 0.0, 0.0]), 30.0)},
        )
        s1_doc, s1_graph, s1_clips, s1_insp = inspect_glb_bytes(src_1_bytes)
        t3_doc, t3_graph, _, t3_insp = inspect_glb_bytes(self.corpus["clean_tpose_walk"])
        plan_1to3 = compute_mapping_plan(s1_doc, s1_insp.skeleton, t3_doc, t3_insp.skeleton, RetargetConfig())
        times3, rots3, trans3, _, _, slot3 = solve_world_kinematics(
            s1_graph, s1_insp.skeleton, s1_clips[0], t3_graph, t3_insp.skeleton, None, RetargetConfig(), mapping_plan=plan_1to3
        )
        out_1to3 = pack_retargeted_glb(t3_doc, t3_graph, times3, rots3, trans3)
        _, og3, oc3, oi3 = inspect_glb_bytes(out_1to3)
        w3, _, _, _ = evaluate_scene_world_matrices(og3, oi3.skeleton, oc3[0], times3)
        for expected_deg, slot_b in ((10.0, CanonicalBone.SPINE), (20.0, CanonicalBone.SPINE_1), (30.0, CanonicalBone.SPINE_2)):
            n_i = slot3[slot_b]
            got_deg = float(quat_angle_deg(mat3_to_quat(polar_pure_rotation(w3[0, n_i, :3, :3])), mat3_to_quat(polar_pure_rotation(w3[1, n_i, :3, :3]))))
            self.assertAlmostEqual(got_deg, expected_deg, places=2)

        _run_validator({"spine_3to1": out_3to1, "spine_3to2": out_3to2, "spine_1to3": out_1to3})

    def test_inline_forearm_twist_distributes_roll_without_corrupting_hand(self) -> None:
        # Source pronates LeftHand +90 deg around +X (arm bone axis); Target has inline Bone.007 forearm_twist
        src_twist_bytes = _overwrite_single_pose_clip(
            self.corpus["clean_tpose_walk"],
            {"mixamorig:LeftHand": (np.array([1.0, 0.0, 0.0]), 90.0)},
        )
        s_doc, s_graph, s_clips, s_insp = inspect_glb_bytes(src_twist_bytes)
        t_doc, t_graph, _, t_insp = inspect_glb_bytes(self.corpus["unnamed_zup_cursed"])
        plan = compute_mapping_plan(s_doc, s_insp.skeleton, t_doc, t_insp.skeleton, RetargetConfig())

        times, rots, trans, _, _, slot_t = solve_world_kinematics(
            s_graph,
            s_insp.skeleton,
            s_clips[0],
            t_graph,
            t_insp.skeleton,
            None,
            RetargetConfig(twist_distribution=0.5),
            mapping_plan=plan,
        )
        out_bytes = pack_retargeted_glb(t_doc, t_graph, times, rots, trans)
        _, og, oc, oi = inspect_glb_bytes(out_bytes)
        w, _, _, _ = evaluate_scene_world_matrices(og, oi.skeleton, oc[0], times)

        tw_node = slot_t[CanonicalBone.LEFT_FOREARM_TWIST]
        ha_node = slot_t[CanonicalBone.LEFT_HAND]
        tw_deg = float(quat_angle_deg(mat3_to_quat(polar_pure_rotation(w[0, tw_node, :3, :3])), mat3_to_quat(polar_pure_rotation(w[1, tw_node, :3, :3]))))
        ha_deg = float(quat_angle_deg(mat3_to_quat(polar_pure_rotation(w[0, ha_node, :3, :3])), mat3_to_quat(polar_pure_rotation(w[1, ha_node, :3, :3]))))
        self.assertAlmostEqual(tw_deg, 45.0, places=2)
        self.assertAlmostEqual(ha_deg, 90.0, places=2)
        _run_validator({"inline_twist": out_bytes})

    def test_identity_retarget_with_mapping_plan_on_twist_rig_preserves_invariance(self) -> None:
        raw = self.corpus["unnamed_zup_cursed"]
        doc, graph, clips, insp = inspect_glb_bytes(raw)
        clip = select_animation_clip(clips, RetargetConfig())
        times = build_sample_times(clip)
        expected_world, _, _, _ = evaluate_scene_world_matrices(graph, insp.skeleton, clip, times)

        plan = compute_mapping_plan(doc, insp.skeleton, doc, insp.skeleton, RetargetConfig())
        out_t, rots, trans, _, _, _ = solve_world_kinematics(
            graph, insp.skeleton, clip, graph, insp.skeleton, None, RetargetConfig(), mapping_plan=plan
        )
        out_bytes = pack_retargeted_glb(doc, graph, out_t, rots, trans)
        _, og, oc, oi = inspect_glb_bytes(out_bytes)
        actual_world, _, _, _ = evaluate_scene_world_matrices(og, oi.skeleton, oc[0], times)
        j_idx = [j.node_index for j in insp.skeleton.joints]
        err = float(np.max(np.abs(actual_world[:, j_idx] - expected_world[:, j_idx])))
        self.assertLess(err, 1e-5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
