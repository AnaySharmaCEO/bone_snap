"""Command-line interface for bone-snap."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from .api import inspect_glb, launch_ui, retarget
from .errors import BoneSnapError
from .types import RetargetConfig


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bone-snap",
        description="Pure-CS skeletal animation retargeting across .glb and .fbx models.",
    )
    sub = parser.add_subparsers(dest="command")

    # retarget subcommand
    p_ret = sub.add_parser("retarget", help="Retarget animation across .glb and .fbx files.")
    p_ret.add_argument("source", help="Path to source animated .glb or .fbx file.")
    p_ret.add_argument("target", help="Path to target character .glb or .fbx file.")
    p_ret.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output path (defaults to <target>_snapped.<ext>).",
    )
    p_ret.add_argument(
        "--format",
        choices=["auto", "glb", "fbx"],
        default="auto",
        help="Output format (default: auto matches output extension or target format).",
    )
    p_ret.add_argument(
        "--no-normalize-scale",
        action="store_true",
        help="Disable automatic height normalization for <0.5m or >3.0m rigs.",
    )
    p_ret.add_argument(
        "--root-motion",
        choices=["in_place", "preserve", "bake_to_root", "none"],
        default="in_place",
        help="Root motion handling mode (default: in_place).",
    )
    p_ret.add_argument("--no-ik", action="store_true", help="Disable stance foot-lock 2-bone IK.")
    p_ret.add_argument("--no-align", action="store_true", help="Disable canonical rest-pose alignment.")
    p_ret.add_argument("--clavicle", type=float, default=0.25, help="Clavicle carryover [0..1].")
    p_ret.add_argument("--twist", type=float, default=0.5, help="Twist distribution [0..1].")
    p_ret.add_argument(
        "--compress-tol",
        type=float,
        default=0.002,
        help="RDP keyframe compression tolerance (default: 0.002).",
    )
    p_ret.add_argument("--clip", type=int, default=0, help="Animation clip index (default: 0).")
    p_ret.add_argument(
        "--allow-low-confidence",
        action="store_true",
        help="Proceed best-effort even if mapping confidence falls below threshold.",
    )
    p_ret.add_argument("--json", action="store_true", help="Print structured JSON report.")

    # inspect subcommand
    p_ins = sub.add_parser("inspect", help="Inspect rig structure and diagnostics of a .glb or .fbx file.")
    p_ins.add_argument("glb", help="Path to .glb or .fbx file.")
    p_ins.add_argument("--json", action="store_true", help="Print structured JSON inspection.")

    # studio subcommand
    p_stu = sub.add_parser("studio", help="Launch the interactive local 3D browser studio.")
    p_stu.add_argument("source", nargs="?", default=None, help="Optional initial source .glb or .fbx.")
    p_stu.add_argument("target", nargs="?", default=None, help="Optional initial target .glb or .fbx.")
    p_stu.add_argument("--port", type=int, default=8765, help="HTTP port (default: 8765).")
    p_stu.add_argument("--no-browser", action="store_true", help="Do not auto-open browser tab.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0

    try:
        if args.command == "inspect":
            info = inspect_glb(args.glb)
            if args.json:
                print(json.dumps(info.to_dict(), indent=2))
            else:
                sk = info.skeleton
                print(f"File: {args.glb}")
                print(
                    f"Joints: {len(sk.joints)} (root={sk.root_joint_index}) · "
                    f"Height: {sk.height_m:.2f}m · "
                    f"Leg: {sk.leg_length_m:.2f}m · Scale: {sk.armature_scale:.3f}"
                )
                print(
                    f"Axes: up={sk.up_axis}, forward={sk.forward_axis} · "
                    f"Clips: {len(info.animations)}"
                )
                for msg in info.diagnostics:
                    print(f"  - {msg}")
            return 0

        if args.command == "retarget":
            resolved_fmt = args.format
            if resolved_fmt == "auto" and args.output:
                ext = Path(args.output).suffix.lower()
                if ext == ".fbx":
                    resolved_fmt = "fbx"
                elif ext == ".glb":
                    resolved_fmt = "glb"
            cfg = RetargetConfig(
                ik_foot_lock=not args.no_ik,
                preserve_root_motion=args.root_motion != "in_place",
                root_motion_mode=args.root_motion,
                rest_pose_align=not args.no_align,
                clavicle_carryover=args.clavicle,
                twist_distribution=args.twist,
                compress_tolerance=args.compress_tol,
                animation_index=args.clip,
                allow_low_confidence=args.allow_low_confidence,
                output_format=resolved_fmt,
                normalize_scale=not args.no_normalize_scale,
            )
            res = retarget(
                args.source,
                args.target,
                output=None,
                config=cfg,
            )
            out_path = (
                Path(args.output)
                if args.output
                else Path(args.target).with_name(f"{Path(args.target).stem}_snapped.{res.output_format}")
            )
            res.save(out_path)
            if args.json:
                print(json.dumps(res.report.to_dict(), indent=2))
            else:
                r = res.report
                print(f"Wrote {out_path} ({len(res.output_bytes):,} bytes)")
                print(
                    f"Confidence: {r.overall_confidence * 100:.0f}% · "
                    f"Mapped: {r.mapped_bone_count}/{r.target_bone_count} · "
                    f"Rest Δ max: {r.max_rest_alignment_deg:.1f}°"
                )
                print(
                    f"Foot slide: {r.foot_slide_before_cm_s:.1f} -> "
                    f"{r.foot_slide_after_cm_s:.1f} cm/s · "
                    f"Keyframes: {r.keyframe_count_before} -> {r.keyframe_count_after}"
                )
            return 0

        if args.command == "studio":
            launch_ui(
                source=args.source,
                target=args.target,
                port=args.port,
                open_browser=not args.no_browser,
            )
            return 0

    except (BoneSnapError, FileNotFoundError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
