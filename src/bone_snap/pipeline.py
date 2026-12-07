"""End-to-end Stage 3 retargeting pipeline orchestrating scan -> map -> align -> IK -> pack."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from .chains import extract_slot_maps
from .codec import GLBDocument
from .compress import compress_tracks
from .fbx_bin import is_fbx_bytes
from .fbx_reader import FBXSourceBundle, inspect_fbx_bytes
from .fbx_writer import pack_glb_as_fbx, pack_retargeted_fbx_passthrough
from .ik import FootIKMetrics, apply_foot_lock_ik
from .mapper import apply_user_mapping_overrides, compute_mapping_plan, enforce_confidence_gate
from .math3d import decompose_mat4
from .retarget_core import (
    build_sample_times,
    compute_clean_bind_local_mats,
    evaluate_scene_world_matrices,
    pack_retargeted_glb,
    select_animation_clip,
    solve_world_kinematics,
)
from .skeleton import SceneGraphData, compute_mapped_leg_length, inspect_glb_bytes
from .types import (
    AnimationClip,
    ConversionTelemetry,
    DiagnosticMessage,
    MappingPlan,
    RetargetConfig,
    RetargetReport,
    RetargetResult,
    SceneInspection,
)

ProgressCallback = Callable[[str, dict[str, Any]], None]


@dataclass
class ParsedAsset:
    """Cached parsed .glb or .fbx scene bundle used by API and stateful worker bridge."""

    doc: GLBDocument
    graph: SceneGraphData
    clips: list[AnimationClip]
    inspection: SceneInspection
    source_format: str = "glb"
    fbx_bundle: FBXSourceBundle | None = None
    preview_glb_bytes: bytes | None = None


def parse_asset_bytes(raw: bytes) -> ParsedAsset:
    """Parse raw .glb or .fbx bytes into a reusable ``ParsedAsset``."""
    if is_fbx_bytes(raw):
        doc, graph, clips, inspection, bundle, preview_glb = inspect_fbx_bytes(raw)
        return ParsedAsset(
            doc=doc,
            graph=graph,
            clips=clips,
            inspection=inspection,
            source_format="fbx",
            fbx_bundle=bundle,
            preview_glb_bytes=preview_glb,
        )
    doc, graph, clips, inspection = inspect_glb_bytes(raw)
    return ParsedAsset(doc=doc, graph=graph, clips=clips, inspection=inspection, source_format="glb")


def run_retarget_pipeline(
    src_asset: ParsedAsset,
    tgt_asset: ParsedAsset,
    *,
    mapping: MappingPlan | dict[str, str] | None = None,
    config: RetargetConfig | None = None,
    progress_cb: ProgressCallback | None = None,
) -> RetargetResult:
    """Run the full bone-snap pipeline on parsed Source and Target assets."""
    cfg = config or RetargetConfig()
    stage_timings: dict[str, float] = {}

    def _emit(stage: str, payload: dict[str, Any]) -> None:
        if progress_cb is not None:
            progress_cb(stage, payload)

    # 1. Scan stage
    t0 = time.perf_counter()
    src_clip = select_animation_clip(src_asset.clips, cfg)
    src_skel = src_asset.inspection.skeleton
    tgt_skel = tgt_asset.inspection.skeleton
    stage_timings["scan"] = round((time.perf_counter() - t0) * 1000.0, 2)
    _emit(
        "scan",
        {
            "sourceJoints": len(src_skel.joints),
            "targetJoints": len(tgt_skel.joints),
            "clipName": src_clip.name,
            "duration": round(src_clip.duration, 3),
        },
    )

    # 2. Map stage
    t1 = time.perf_counter()
    base_plan = compute_mapping_plan(src_asset.doc, src_skel, tgt_asset.doc, tgt_skel, cfg)
    plan = apply_user_mapping_overrides(base_plan, mapping, src_skel, tgt_skel)
    enforce_confidence_gate(plan, src_skel, tgt_skel, cfg)
    _, tgt_slot_to_node, src_slot_to_node = extract_slot_maps(plan)
    correspondence_links = [
        {
            "targetNode": e.target_node_index,
            "targetName": e.target_name,
            "sourceNode": e.source_node_index,
            "sourceName": e.source_name,
            "slot": e.canonical_slot.value if e.canonical_slot else None,
            "confidence": round(float(e.confidence), 4),
        }
        for e in plan.entries
        if e.source_node_index is not None
    ]
    stage_timings["map"] = round((time.perf_counter() - t1) * 1000.0, 2)
    _emit(
        "map",
        {
            "confidence": round(float(plan.overall_confidence), 4),
            "mappedCount": len(correspondence_links),
            "targetJoints": len(tgt_skel.joints),
            "links": correspondence_links,
        },
    )

    # 3. Align & World-Space + N-to-M + Twist solve stage
    t2 = time.perf_counter()
    times, rot_tracks, trans_tracks, tgt_world, rest_deltas_deg, _ = solve_world_kinematics(
        src_graph=src_asset.graph,
        src_skel=src_skel,
        src_clip=src_clip,
        tgt_graph=tgt_asset.graph,
        tgt_skel=tgt_skel,
        node_mapping=None,
        config=cfg,
        mapping_plan=plan,
    )
    stage_timings["align"] = round((time.perf_counter() - t2) * 1000.0, 2)
    _emit("align", {"restPoseDeltasDeg": rest_deltas_deg})

    # 4. Foot-Contact Analytical 2-Bone IK stage
    t3 = time.perf_counter()
    ik_metrics = FootIKMetrics(0.0, 0.0, 0.0, {"left": [False] * len(times), "right": [False] * len(times)})
    if cfg.ik_foot_lock:
        src_world, _, _, _ = evaluate_scene_world_matrices(src_asset.graph, src_skel, src_clip, times)
        dirty_locals: dict[int, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}
        if cfg.bake_dirty_rest_poses and tgt_skel.ibm_mismatch_max_deg > 1e-3:
            clean_mats = compute_clean_bind_local_mats(tgt_asset.graph, tgt_skel)
            for j in tgt_skel.joints:
                if j.ibm_present and j.rest_divergence_deg > 1e-3:
                    t_c, q_c, s_c, _ = decompose_mat4(clean_mats[j.node_index])
                    dirty_locals[j.node_index] = (t_c, q_c, s_c)

        ik_metrics = apply_foot_lock_ik(
            times=times,
            rot_tracks=rot_tracks,
            trans_tracks=trans_tracks,
            tgt_world=tgt_world,
            tgt_graph=tgt_asset.graph,
            tgt_skel=tgt_skel,
            tgt_slot_to_node=tgt_slot_to_node,
            src_world=src_world,
            src_skel=src_skel,
            src_slot_to_node=src_slot_to_node,
            config=cfg,
            dirty_rest_locals=dirty_locals,
        )
    stage_timings["ik"] = round((time.perf_counter() - t3) * 1000.0, 2)
    _emit(
        "ik",
        {
            "footSlideBeforeCmS": round(ik_metrics.foot_slide_before_cm_s, 2),
            "footSlideAfterCmS": round(ik_metrics.foot_slide_after_cm_s, 2),
            "footContactFrames": ik_metrics.foot_contact_frames,
        },
    )

    # 5. Error-Bounded Curve Compression, Scale Normalization & Lossless Pack stage
    t4 = time.perf_counter()
    req_fmt = str(getattr(cfg, "output_format", "auto") or "auto").lower()
    if req_fmt == "auto":
        out_fmt = tgt_asset.source_format if tgt_asset.source_format in ("glb", "fbx") else "glb"
    elif req_fmt in ("glb", "fbx"):
        out_fmt = req_fmt
    else:
        raise ValueError(f"Unsupported output_format {cfg.output_format!r}; expected 'auto', 'glb', or 'fbx'.")

    scale_mul = 1.0
    if getattr(cfg, "normalize_scale", True) and (
        tgt_skel.height_m > 3.0 or 0.0 < tgt_skel.height_m < 0.5
    ):
        scale_mul = 1.75 / tgt_skel.height_m

    vec_tol_scale = max(1.0, tgt_skel.height_m / 1.75) if tgt_skel.height_m > 0.0 else 1.0
    if cfg.compress_tolerance > 0.0:
        dec_rots, dec_trans, kf_before, kf_after = compress_tracks(
            times,
            rot_tracks,
            trans_tracks,
            tol=cfg.compress_tolerance,
            vec_tol_scale=vec_tol_scale,
        )
        packed_rots: dict[int, Any] = dec_rots
        packed_trans: dict[int, Any] = dec_trans
    else:
        kf_before = (len(rot_tracks) + len(trans_tracks)) * len(times)
        kf_after = kf_before
        packed_rots = rot_tracks
        packed_trans = trans_tracks

    preview_glb: bytes | None = None
    if out_fmt == "fbx":
        if tgt_asset.source_format == "fbx" and tgt_asset.fbx_bundle is not None:
            out_bytes = pack_retargeted_fbx_passthrough(
                tgt_asset.fbx_bundle,
                times,
                packed_rots,
                packed_trans,
                animation_name=src_clip.name,
                scale_multiplier=scale_mul,
            )
        else:
            out_bytes = pack_glb_as_fbx(
                tgt_asset.doc,
                tgt_asset.graph,
                times,
                packed_rots,
                packed_trans,
                animation_name=src_clip.name,
                scale_multiplier=scale_mul,
            )
        preview_glb = pack_retargeted_glb(
            tgt_asset.doc,
            tgt_asset.graph,
            times,
            packed_rots,
            packed_trans,
            animation_name=src_clip.name,
            replace_animations=cfg.replace_animations,
            export_scale=scale_mul,
        )
    else:
        out_bytes = pack_retargeted_glb(
            tgt_asset.doc,
            tgt_asset.graph,
            times,
            packed_rots,
            packed_trans,
            animation_name=src_clip.name,
            replace_animations=cfg.replace_animations,
            export_scale=scale_mul,
        )

    stage_timings["pack"] = round((time.perf_counter() - t4) * 1000.0, 2)
    _emit(
        "pack",
        {
            "outputBytes": len(out_bytes),
            "outputFormat": out_fmt,
            "keyframesBefore": kf_before,
            "keyframesAfter": kf_after,
        },
    )

    # Collect structured diagnostics
    diags: list[DiagnosticMessage] = []
    for msg in src_asset.inspection.diagnostics:
        diags.append(DiagnosticMessage("info", "SOURCE_RIG", msg))
    for msg in tgt_asset.inspection.diagnostics:
        diags.append(DiagnosticMessage("info", "TARGET_RIG", msg))
    for reason in plan.review_reasons:
        diags.append(DiagnosticMessage("warning", "MAPPING_REVIEW", reason))

    max_align = max(rest_deltas_deg.values(), default=0.0)
    src_leg_len = compute_mapped_leg_length(src_skel, src_slot_to_node)
    tgt_leg_len = compute_mapped_leg_length(tgt_skel, tgt_slot_to_node)
    leg_ratio = (tgt_leg_len / src_leg_len) if src_leg_len > 1e-4 else 1.0

    report = RetargetReport(
        overall_confidence=plan.overall_confidence,
        mapped_bone_count=len(correspondence_links),
        source_bone_count=len(src_skel.joints),
        target_bone_count=len(tgt_skel.joints),
        source_armature_scale=src_skel.armature_scale,
        target_armature_scale=tgt_skel.armature_scale,
        leg_scale_ratio=leg_ratio,
        max_rest_alignment_deg=max_align,
        foot_slide_before_cm_s=ik_metrics.foot_slide_before_cm_s,
        foot_slide_after_cm_s=ik_metrics.foot_slide_after_cm_s,
        ik_saturation_pct=ik_metrics.ik_saturation_pct,
        keyframe_count_before=kf_before,
        keyframe_count_after=kf_after,
        diagnostics=diags,
    )
    telemetry = ConversionTelemetry(
        stage_timings_ms=stage_timings,
        correspondence_links=correspondence_links,
        rest_pose_deltas_deg=rest_deltas_deg,
        foot_contact_frames=ik_metrics.foot_contact_frames,
    )
    return RetargetResult(
        output_bytes=out_bytes,
        mapping=plan,
        report=report,
        telemetry=telemetry,
        output_format=out_fmt,
        preview_glb_bytes=preview_glb,
    )
