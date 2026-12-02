"""Stage 1 verification tests: API contracts, JSON serialization, and adversarial GLB spec checks."""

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
from adversarial_glb import (  # noqa: E402
    CHUNK_BIN,
    CHUNK_JSON,
    GLB_MAGIC,
    GLB_VERSION,
    _trs_matrix,
    build_default_adversarial_corpus,
)


def _compute_world_matrices(nodes: list[dict], roots: list[int]) -> list[np.ndarray]:
    world = [np.eye(4, dtype=np.float64) for _ in nodes]

    def dfs(idx: int, parent_m: np.ndarray) -> None:
        node = nodes[idx]
        if "matrix" in node:
            local = np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
        else:
            t = np.array(node.get("translation", [0.0, 0.0, 0.0]), dtype=np.float64)
            r = np.array(node.get("rotation", [0.0, 0.0, 0.0, 1.0]), dtype=np.float64)
            s = np.array(node.get("scale", [1.0, 1.0, 1.0]), dtype=np.float64)
            local = _trs_matrix(t=t, q=r, s=s)
        world[idx] = parent_m @ local
        for child in node.get("children", []):
            dfs(child, world[idx])

    for root in roots:
        dfs(root, np.eye(4, dtype=np.float64))
    return world


def _unpack_glb_raw(raw: bytes) -> tuple[dict, bytes]:
    """Strictly parse and validate binary GLB 2.0 header and chunk layout."""
    if len(raw) < 20 or len(raw) % 4 != 0:
        raise AssertionError(f"Invalid GLB total size {len(raw)}")
    magic, version, total_len = struct.unpack_from("<III", raw, 0)
    assert magic == GLB_MAGIC, f"Bad GLB magic: {hex(magic)}"
    assert version == GLB_VERSION, f"Bad GLB version: {version}"
    assert total_len == len(raw), f"Header length {total_len} != actual {len(raw)}"

    json_len, json_type = struct.unpack_from("<II", raw, 12)
    assert json_type == CHUNK_JSON
    assert json_len % 4 == 0
    json_bytes = raw[20 : 20 + json_len]
    doc = json.loads(json_bytes.decode("utf-8").rstrip(" "))

    bin_offset = 20 + json_len
    bin_bytes = b""
    if bin_offset < len(raw):
        bin_len, bin_type = struct.unpack_from("<II", raw, bin_offset)
        assert bin_type == CHUNK_BIN
        assert bin_len % 4 == 0
        assert bin_offset + 8 + bin_len == len(raw)
        bin_bytes = raw[bin_offset + 8 :]
    return doc, bin_bytes


class TestStage1Contracts(unittest.TestCase):
    def test_public_exports_and_symmetry_pairs(self) -> None:
        self.assertEqual(bone_snap.__version__, "0.1.0")
        for slot in bone_snap.REQUIRED_CORE_SLOTS:
            self.assertIsInstance(slot, bone_snap.CanonicalBone)
        self.assertEqual(
            bone_snap.SYMMETRY_MIRROR_PAIRS[bone_snap.CanonicalBone.LEFT_UPPER_ARM],
            bone_snap.CanonicalBone.RIGHT_UPPER_ARM,
        )

    def test_mapping_plan_override_and_python_export(self) -> None:
        plan = bone_snap.MappingPlan(
            entries=[
                bone_snap.BoneMappingEntry(
                    target_node_index=2,
                    target_name="Bone.001",
                    source_node_index=None,
                    source_name=None,
                    canonical_slot=bone_snap.CanonicalBone.HIPS,
                    confidence=0.35,
                    strategy="unmapped",
                    rationale="No lexical match",
                    candidates=[bone_snap.MappingCandidate(1, "mixamorig:Hips", 0.89)],
                )
            ],
            unmapped_target_nodes=["Bone.001"],
            unmapped_source_nodes=["mixamorig:Hips", "mixamorig:Spine"],
            overall_confidence=0.35,
            requires_manual_review=True,
            review_reasons=["Low confidence"],
            source_name_to_node={"mixamorig:Hips": 1, "mixamorig:Spine": 2},
        )
        plan.override("Bone.001", "mixamorig:Spine")
        self.assertEqual(plan.entries[0].source_node_index, 2)
        plan.override("Bone.001", "mixamorig:Hips")
        self.assertEqual(plan.entries[0].source_node_index, 1)
        self.assertEqual(plan.entries[0].strategy, "manual")
        self.assertEqual(plan.unmapped_target_nodes, [])
        self.assertEqual(plan.unmapped_source_nodes, ["mixamorig:Spine"])
        payload = json.dumps(plan.to_dict())
        self.assertIn("mixamorig:Hips", payload)
        code = plan.to_python_code()
        self.assertIn("bone_snap.retarget(", code)
        self.assertIn("'Bone.001': 'mixamorig:Hips'", code)

    def test_report_summary_and_json_roundtrip(self) -> None:
        report = bone_snap.RetargetReport(
            overall_confidence=0.94,
            mapped_bone_count=20,
            source_bone_count=22,
            target_bone_count=20,
            source_armature_scale=0.01,
            target_armature_scale=1.0,
            leg_scale_ratio=0.55,
            max_rest_alignment_deg=45.0,
            foot_slide_before_cm_s=18.2,
            foot_slide_after_cm_s=1.4,
            ik_saturation_pct=6.5,
            keyframe_count_before=480,
            keyframe_count_after=112,
            diagnostics=[
                bone_snap.DiagnosticMessage("info", "ARMATURE_SCALE", "Normalized 0.01 wrapper")
            ],
        )
        summary = report.summary()
        self.assertIn("92% reduction", summary)
        serialized = json.dumps(report.to_dict())
        self.assertIn("ARMATURE_SCALE", serialized)


class TestStage1AdversarialCorpus(unittest.TestCase):
    def test_all_adversarial_glbs_pass_binary_and_schema_invariants(self) -> None:
        corpus = build_default_adversarial_corpus()
        self.assertGreaterEqual(len(corpus), 13)

        for name, glb_bytes in corpus.items():
            with self.subTest(rig=name):
                doc, bin_bytes = _unpack_glb_raw(glb_bytes)
                self.assertEqual(doc["asset"]["version"], "2.0")
                self.assertEqual(len(doc["buffers"]), 1)
                self.assertLessEqual(doc["buffers"][0]["byteLength"], len(bin_bytes))

                # BufferView bounds & 4-byte alignment checks
                for bv in doc["bufferViews"]:
                    offset = bv.get("byteOffset", 0)
                    length = bv["byteLength"]
                    self.assertEqual(offset % 4, 0)
                    self.assertLessEqual(offset + length, len(bin_bytes))

                if name == "skinless_anim_only":
                    self.assertNotIn("skins", doc)
                    self.assertNotIn("meshes", doc)
                    self.assertIn("animations", doc)
                    continue

                # Skin and inverseBindMatrices checks
                self.assertGreaterEqual(len(doc["skins"]), 1)
                skin = doc["skins"][0]
                ibm_acc = doc["accessors"][skin["inverseBindMatrices"]]
                self.assertEqual(ibm_acc["type"], "MAT4")
                self.assertEqual(ibm_acc["count"], len(skin["joints"]))
                ibm_bv = doc["bufferViews"][ibm_acc["bufferView"]]
                ibm_off = ibm_bv.get("byteOffset", 0) + ibm_acc.get("byteOffset", 0)
                raw_ibms = bin_bytes[ibm_off : ibm_off + ibm_acc["count"] * 64]
                mats = np.frombuffer(raw_ibms, dtype=np.float32).reshape(-1, 4, 4).transpose(0, 2, 1)
                dets = np.linalg.det(mats)
                self.assertTrue(np.all(np.abs(dets) > 1e-6), f"{name} has singular IBM")

                # Verify glTF 2.0 skinning identity W_mesh^{-1} * W_joint * IBM == I for clean bind nodes
                roots = doc["scenes"][doc["scene"]]["nodes"]
                world_mats = _compute_world_matrices(doc["nodes"], roots)
                mesh_node = next(i for i, n in enumerate(doc["nodes"]) if "skin" in n)
                w_mesh_inv = np.linalg.inv(world_mats[mesh_node])
                max_skin_err = max(
                    float(np.max(np.abs(w_mesh_inv @ world_mats[j_node] @ mats[k] - np.eye(4))))
                    for k, j_node in enumerate(skin["joints"])
                )
                if name == "dirty_node_vs_ibm":
                    self.assertGreater(max_skin_err, 0.1)
                else:
                    self.assertLess(max_skin_err, 1e-4, f"{name} bind skinning error {max_skin_err}")

                # Vertex attributes & min/max check
                prim = doc["meshes"][0]["primitives"][0]
                pos_acc = doc["accessors"][prim["attributes"]["POSITION"]]
                self.assertIn("min", pos_acc)
                self.assertIn("max", pos_acc)

        # Spot-check specific adversarial properties exist
        doc_001, _ = _unpack_glb_raw(corpus["armature_001_scale"])
        self.assertEqual(doc_001["nodes"][1]["scale"], [0.01, 0.01, 0.01])

        doc_cubic, _ = _unpack_glb_raw(corpus["cubicspline_antipodal"])
        self.assertTrue(
            any(s["interpolation"] == "CUBICSPLINE" for s in doc_cubic["animations"][0]["samplers"])
        )

        doc_sparse, _ = _unpack_glb_raw(corpus["quantized_short_stride_sparse"])
        self.assertTrue(any("sparse" in acc for acc in doc_sparse["accessors"]))
        self.assertTrue(any(acc.get("normalized") for acc in doc_sparse["accessors"]))
        self.assertTrue(any("byteStride" in bv for bv in doc_sparse["bufferViews"]))

        doc_unnamed, _ = _unpack_glb_raw(corpus["unnamed_zup_cursed"])
        joint_names = [doc_unnamed["nodes"][i]["name"] for i in doc_unnamed["skins"][0]["joints"]]
        self.assertTrue(all(n.startswith("Bone.") for n in joint_names))

        doc_multi, _ = _unpack_glb_raw(corpus["multi_skin_accessor_offset"])
        self.assertEqual(len(doc_multi["skins"]), 2)
        self.assertTrue(any(acc.get("byteOffset", 0) > 0 for acc in doc_multi["accessors"]))

        doc_mat, _ = _unpack_glb_raw(corpus["matrix_nodes_only"])
        self.assertTrue(all("matrix" in doc_mat["nodes"][j] for j in doc_mat["skins"][0]["joints"]))

        # Verify metric upright world positions across normal, 0.01-scale, Z-up, scrambled, -Z, and mirrored rigs
        for rig_name in (
            "clean_tpose_walk",
            "armature_001_scale",
            "scrambled_local_axes",
            "unnamed_zup_cursed",
            "neg_z_facing",
            "mirrored_negative_scale",
        ):
            doc_r, _ = _unpack_glb_raw(corpus[rig_name])
            w_mats = _compute_world_matrices(doc_r["nodes"], doc_r["scenes"][0]["nodes"])
            joint_ys = [float(w_mats[j][1, 3]) for j in doc_r["skins"][0]["joints"]]
            self.assertAlmostEqual(min(joint_ys), 0.01, places=3, msg=f"{rig_name} toes height")
            self.assertGreater(max(joint_ys), 1.55, msg=f"{rig_name} head height")
            hips_node = doc_r["skins"][0]["joints"][0]
            np.testing.assert_allclose(w_mats[hips_node][:3, 3], [0.0, 0.95, 0.0], atol=1e-4)

    def test_all_adversarial_glbs_pass_khronos_gltf_validator(self) -> None:
        validator_script = ROOT / "tools" / "gltf_validator" / "validate.cjs"
        node_bin = shutil.which("node")
        if not validator_script.exists() or node_bin is None or not (
            ROOT / "tools" / "gltf_validator" / "node_modules" / "gltf-validator"
        ).exists():
            self.skipTest("Khronos gltf-validator Node tool not installed locally")

        corpus = build_default_adversarial_corpus()
        with tempfile.TemporaryDirectory() as tmp:
            paths: list[str] = []
            for name, raw in corpus.items():
                p = Path(tmp) / f"{name}.glb"
                p.write_bytes(raw)
                paths.append(str(p))
            proc = subprocess.run(
                [node_bin, str(validator_script), *paths],
                capture_output=True,
                text=True,
                check=False,
            )
            report = json.loads(proc.stdout)
            self.assertEqual(proc.returncode, 0, f"Khronos validator failed: {proc.stdout}")
            self.assertEqual(report["totalErrors"], 0, f"Validator errors: {report}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
