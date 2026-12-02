"""Stage 3B verification tests: Hungarian solver, VRM fast-path, unnamed/prop rigs, and confidence gate."""

from __future__ import annotations

import itertools
import json
import struct
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))

import bone_snap  # noqa: E402
from adversarial_glb import (  # noqa: E402
    CT_FLOAT,
    CT_UNSIGNED_BYTE,
    CT_UNSIGNED_SHORT,
    TARGET_ARRAY_BUFFER,
    TARGET_ELEMENT_ARRAY_BUFFER,
    _GLBBuilder,
    _make_box_segment,
    build_default_adversarial_corpus,
)
from bone_snap.codec import parse_glb, pack_glb  # noqa: E402
from bone_snap.errors import LowConfidenceMappingError  # noqa: E402
from bone_snap.mapper import (  # noqa: E402
    apply_user_mapping_overrides,
    compute_mapping_plan,
    enforce_confidence_gate,
    linear_sum_assignment,
)
from bone_snap.skeleton import inspect_glb_bytes  # noqa: E402
from bone_snap.types import CanonicalBone, REQUIRED_CORE_SLOTS, RetargetConfig  # noqa: E402


def _build_extra_root_and_props_glb() -> bytes:
    """Build valid humanoid .glb with outer Root at origin, Cape, Ponytail, and Sword prop."""
    joints: list[tuple[str, int | None, np.ndarray]] = [
        ("RigRoot", None, np.array([0.0, 0.0, 0.0])),        # 0: outer Root at floor
        ("J_Pelvis", 0, np.array([0.0, 0.95, 0.0])),         # 1: true Hips
        ("J_SpineA", 1, np.array([0.0, 1.12, 0.0])),         # 2
        ("J_Chest", 2, np.array([0.0, 1.38, 0.0])),          # 3
        ("J_Neck", 3, np.array([0.0, 1.50, 0.0])),           # 4
        ("J_Head", 4, np.array([0.0, 1.64, 0.0])),           # 5
        ("Ponytail_1", 5, np.array([0.0, 1.58, -0.14])),     # 6: prop off head
        ("Ponytail_2", 6, np.array([0.0, 1.40, -0.20])),     # 7
        ("Cape_1", 3, np.array([0.0, 1.32, -0.15])),         # 8: prop off chest
        ("Cape_2", 8, np.array([0.0, 0.95, -0.22])),         # 9
        ("J_L_Arm", 3, np.array([0.18, 1.43, 0.0])),         # 10
        ("J_L_Fore", 10, np.array([0.46, 1.43, 0.0])),       # 11
        ("J_L_Hand", 11, np.array([0.71, 1.43, 0.0])),       # 12
        ("J_R_Arm", 3, np.array([-0.18, 1.43, 0.0])),        # 13
        ("J_R_Fore", 13, np.array([-0.46, 1.43, 0.0])),      # 14
        ("J_R_Hand", 14, np.array([-0.71, 1.43, 0.0])),      # 15
        ("Sword_Prop", 15, np.array([-0.71, 1.43, 0.65])),   # 16: asymmetric prop off right hand
        ("J_L_Thigh", 1, np.array([0.10, 0.92, 0.0])),       # 17
        ("J_L_Shin", 17, np.array([0.10, 0.50, 0.0])),       # 18
        ("J_L_Foot", 18, np.array([0.10, 0.08, 0.0])),       # 19
        ("J_L_Toe", 19, np.array([0.10, 0.01, 0.12])),       # 20
        ("J_R_Thigh", 1, np.array([-0.10, 0.92, 0.0])),      # 21
        ("J_R_Shin", 21, np.array([-0.10, 0.50, 0.0])),      # 22
        ("J_R_Foot", 22, np.array([-0.10, 0.08, 0.0])),      # 23
        ("J_R_Toe", 23, np.array([-0.10, 0.01, 0.12])),      # 24
    ]
    return _pack_simple_rig(joints, "ExtraRootAndProps")


def _build_non_humanoid_spider_glb() -> bytes:
    """Build a valid 6-legged radial creature .glb that must fail humanoid auto-mapping."""
    joints: list[tuple[str, int | None, np.ndarray]] = [("Core", None, np.array([0.0, 0.35, 0.0]))]
    for k in range(6):
        ang = 2.0 * np.pi * k / 6.0
        dx, dz = np.cos(ang), np.sin(ang)
        base_idx = len(joints)
        joints.append((f"Leg_{k}_A", 0, np.array([0.25 * dx, 0.35, 0.25 * dz])))
        joints.append((f"Leg_{k}_B", base_idx, np.array([0.55 * dx, 0.45, 0.55 * dz])))
        joints.append((f"Leg_{k}_C", base_idx + 1, np.array([0.75 * dx, 0.02, 0.75 * dz])))
    return _pack_simple_rig(joints, "SpiderCreature")


def _pack_simple_rig(joints: list[tuple[str, int | None, np.ndarray]], name: str) -> bytes:
    n_j = len(joints)
    children: dict[int, list[int]] = {i: [] for i in range(n_j)}
    for i, (_, p, _) in enumerate(joints):
        if p is not None:
            children[p].append(i)

    all_p, all_n, all_jt, all_wt, all_idx = [], [], [], [], []
    v_off = 0
    for i, (_, _, pos) in enumerate(joints):
        p_end = joints[children[i][0]][2] if children[i] else pos + np.array([0.0, 0.05, 0.0])
        p, n, jt, wt, idx = _make_box_segment(pos, p_end, 0.04, i)
        all_p.append(p)
        all_n.append(n)
        all_jt.append(jt)
        all_wt.append(wt)
        all_idx.append((idx + v_off).astype(np.uint16))
        v_off += p.shape[0]

    builder = _GLBBuilder()
    acc_p = builder.add_accessor(np.vstack(all_p), accessor_type="VEC3", component_type=CT_FLOAT, target=TARGET_ARRAY_BUFFER, include_minmax=True)
    acc_n = builder.add_accessor(np.vstack(all_n), accessor_type="VEC3", component_type=CT_FLOAT, target=TARGET_ARRAY_BUFFER)
    acc_j = builder.add_accessor(np.vstack(all_jt), accessor_type="VEC4", component_type=CT_UNSIGNED_BYTE, target=TARGET_ARRAY_BUFFER)
    acc_w = builder.add_accessor(np.vstack(all_wt), accessor_type="VEC4", component_type=CT_FLOAT, target=TARGET_ARRAY_BUFFER)
    acc_i = builder.add_accessor(np.concatenate(all_idx), accessor_type="SCALAR", component_type=CT_UNSIGNED_SHORT, target=TARGET_ELEMENT_ARRAY_BUFFER)

    ibms = []
    for _, _, pos in joints:
        m = np.eye(4, dtype=np.float32)
        m[:3, 3] = -pos.astype(np.float32)
        ibms.append(m.T)
    acc_ibm = builder.add_accessor(np.array(ibms).reshape(n_j, 16), accessor_type="MAT4", component_type=CT_FLOAT)

    nodes: list[dict] = [{"name": f"{name}Mesh", "mesh": 0, "skin": 0}]
    for i, (jname, p, pos) in enumerate(joints):
        t_loc = pos if p is None else (pos - joints[p][2])
        nd: dict = {"name": jname, "translation": [float(v) for v in t_loc]}
        if children[i]:
            nd["children"] = [c + 1 for c in children[i]]
        nodes.append(nd)

    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0, 1]}],
        "nodes": nodes,
        "meshes": [{"primitives": [{"attributes": {"POSITION": acc_p, "NORMAL": acc_n, "JOINTS_0": acc_j, "WEIGHTS_0": acc_w}, "indices": acc_i}]}],
        "skins": [{"skeleton": 1, "inverseBindMatrices": acc_ibm, "joints": [1 + i for i in range(n_j)]}],
    }
    return builder.pack_glb(doc)


class TestStage3AutoMapper(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.corpus = build_default_adversarial_corpus()

    def test_pure_numpy_hungarian_matches_exact_bruteforce(self) -> None:
        rng = np.random.default_rng(123)
        for shape in ((5, 5), (4, 7), (6, 4), (7, 7)):
            for _ in range(10):
                cost = rng.uniform(0.0, 100.0, size=shape)
                r_ind, c_ind = linear_sum_assignment(cost)
                got_cost = float(cost[r_ind, c_ind].sum())
                self.assertEqual(len(r_ind), min(shape))
                self.assertEqual(len(set(r_ind.tolist())), min(shape))
                self.assertEqual(len(set(c_ind.tolist())), min(shape))

                # Brute-force optimal cost check
                k = min(shape)
                if shape[0] <= shape[1]:
                    best = min(
                        sum(float(cost[i, perm[i]]) for i in range(k))
                        for perm in itertools.permutations(range(shape[1]), k)
                    )
                else:
                    best = min(
                        sum(float(cost[perm[j], j]) for j in range(k))
                        for perm in itertools.permutations(range(shape[0]), k)
                    )
                self.assertAlmostEqual(got_cost, best, places=8)

    def test_cross_rig_mapping_including_unnamed_zup_and_neg_z(self) -> None:
        pairs = [
            ("clean_tpose_walk", "apose_45_short_chibi"),
            ("clean_tpose_walk", "unnamed_zup_cursed"),
            ("skinless_anim_only", "unnamed_zup_cursed"),
            ("armature_001_scale", "matrix_nodes_only"),
            ("neg_z_facing", "mirrored_negative_scale"),
            ("scrambled_local_axes", "multi_skin_accessor_offset"),
        ]
        for src_name, tgt_name in pairs:
            with self.subTest(src=src_name, tgt=tgt_name):
                plan = bone_snap.inspect_mapping(self.corpus[src_name], self.corpus[tgt_name])
                self.assertFalse(plan.requires_manual_review, f"{src_name}->{tgt_name}: {plan.review_reasons}")
                self.assertGreaterEqual(plan.overall_confidence, 0.78)
                mapped_slots = {
                    e.canonical_slot: e for e in plan.entries if e.source_node_index is not None and e.canonical_slot
                }
                for req in REQUIRED_CORE_SLOTS:
                    self.assertIn(req, mapped_slots, f"Missing {req.value} in {src_name}->{tgt_name}")

        # Specifically verify unnamed_zup_cursed maps Bone.001..Bone.020 accurately despite zero names
        plan_u = bone_snap.inspect_mapping(self.corpus["clean_tpose_walk"], self.corpus["unnamed_zup_cursed"])
        u_map = plan_u.as_name_map()
        self.assertEqual(u_map["Bone.001"], "mixamorig:Hips")
        self.assertEqual(u_map["Bone.004"], "mixamorig:Head")
        self.assertEqual(u_map["Bone.005"], "mixamorig:LeftArm")
        self.assertEqual(u_map["Bone.006"], "mixamorig:LeftForeArm")
        self.assertEqual(u_map["Bone.008"], "mixamorig:LeftHand")
        self.assertEqual(u_map["Bone.016"], "mixamorig:RightHand")
        self.assertEqual(u_map["Bone.017"], "mixamorig:RightUpLeg")
        self.assertEqual(u_map["Bone.019"], "mixamorig:RightFoot")
        twist_entry = next(e for e in plan_u.entries if e.target_name == "Bone.007")
        self.assertEqual(twist_entry.canonical_slot, CanonicalBone.LEFT_FOREARM_TWIST)

    def test_extra_root_and_props_do_not_hijack_humanoid_mapping(self) -> None:
        prop_glb = _build_extra_root_and_props_glb()
        plan = bone_snap.inspect_mapping(self.corpus["clean_tpose_walk"], prop_glb)
        self.assertFalse(plan.requires_manual_review, f"Prop rig failed: {plan.review_reasons}")
        m = plan.as_name_map()
        self.assertEqual(m["J_Pelvis"], "mixamorig:Hips")
        self.assertEqual(m["J_Head"], "mixamorig:Head")
        self.assertEqual(m["J_R_Hand"], "mixamorig:RightHand")
        # Outer root & secondary props must stay unmapped!
        for prop_name in ("RigRoot", "Ponytail_1", "Ponytail_2", "Cape_1", "Cape_2", "Sword_Prop"):
            self.assertNotIn(prop_name, m)

    def test_vrm_humanoid_metadata_fast_path(self) -> None:
        # Obfuscate all joint names on clean rig, attach VRMC_vrm table -> must still map 100%
        doc = parse_glb(self.corpus["clean_tpose_walk"])
        skin_joints = doc.json_doc["skins"][0]["joints"]
        # Match _build_joint_spec_tree order of clean_tpose_walk (22 joints)
        vrm_keys = [
            "hips", "spine", "chest", "upperChest", "neck", "head",
            "leftShoulder", "leftUpperArm", "leftLowerArm", "leftHand",
            "leftUpperLeg", "leftLowerLeg", "leftFoot", "leftToes",
            "rightShoulder", "rightUpperArm", "rightLowerArm", "rightHand",
            "rightUpperLeg", "rightLowerLeg", "rightFoot", "rightToes",
        ]
        human_bones = {k: {"node": node_idx} for k, node_idx in zip(vrm_keys, skin_joints)}
        for idx in skin_joints:
            doc.json_doc["nodes"][idx]["name"] = f"Obfuscated_{idx}"
        doc.json_doc.setdefault("extensions", {})["VRMC_vrm"] = {
            "specVersion": "1.0",
            "humanoid": {"humanBones": human_bones},
        }
        vrm_bytes = pack_glb(doc)
        plan = bone_snap.inspect_mapping(self.corpus["apose_45_short_chibi"], vrm_bytes)
        self.assertFalse(plan.requires_manual_review)
        self.assertGreaterEqual(plan.overall_confidence, 0.85)

    def test_non_humanoid_rig_triggers_low_confidence_gate_and_manual_override(self) -> None:
        spider_glb = _build_non_humanoid_spider_glb()
        s_doc, _, _, s_insp = inspect_glb_bytes(self.corpus["clean_tpose_walk"])
        t_doc, _, _, t_insp = inspect_glb_bytes(spider_glb)
        plan = compute_mapping_plan(s_doc, s_insp.skeleton, t_doc, t_insp.skeleton, RetargetConfig())
        self.assertTrue(plan.requires_manual_review)
        self.assertGreater(len(plan.review_reasons), 0)
        with self.assertRaises(LowConfidenceMappingError) as ctx:
            enforce_confidence_gate(plan, s_insp.skeleton, t_insp.skeleton, RetargetConfig())
        self.assertGreater(len(ctx.exception.mapping.entries), 0)

        # Manual override resolves full node index cleanly even outside Top-5 candidates
        overridden = apply_user_mapping_overrides(
            plan,
            {"Core": "mixamorig:Hips"},
            s_insp.skeleton,
            t_insp.skeleton,
        )
        core_entry = next(e for e in overridden.entries if e.target_name == "Core")
        self.assertEqual(core_entry.source_name, "mixamorig:Hips")
        self.assertEqual(core_entry.source_node_index, s_insp.skeleton.root_joint_index)


if __name__ == "__main__":
    unittest.main(verbosity=2)
