"""Public Python API entrypoints and browser WASM bridge hooks."""

from __future__ import annotations

from pathlib import Path

from .mapper import compute_mapping_plan
from .pipeline import parse_asset_bytes, run_retarget_pipeline
from .types import (
    MappingPlan,
    RetargetConfig,
    RetargetResult,
    SceneInspection,
)


def _read_rig_input(rig: bytes | str | Path) -> bytes:
    if isinstance(rig, (bytes, bytearray, memoryview)):
        return bytes(rig)
    return Path(rig).read_bytes()


def inspect_glb(glb: bytes | str | Path) -> SceneInspection:
    """Inspect a .glb or .fbx file's skeletal hierarchy, bind pose health, and animations."""
    return parse_asset_bytes(_read_rig_input(glb)).inspection


inspect_rig = inspect_glb


def inspect_mapping(
    source: bytes | str | Path,
    target: bytes | str | Path,
    config: RetargetConfig | None = None,
) -> MappingPlan:
    """Compute a bone correspondence plan and ranked candidates without baking output."""
    src_asset = parse_asset_bytes(_read_rig_input(source))
    tgt_asset = parse_asset_bytes(_read_rig_input(target))
    return compute_mapping_plan(
        src_asset.doc,
        src_asset.inspection.skeleton,
        tgt_asset.doc,
        tgt_asset.inspection.skeleton,
        config,
    )


def retarget_bytes(
    source_bytes: bytes,
    target_bytes: bytes,
    *,
    mapping: MappingPlan | dict[str, str] | None = None,
    config: RetargetConfig | None = None,
) -> RetargetResult:
    """Retarget skeletal animation from source .glb/.fbx bytes onto target .glb/.fbx bytes."""
    src_asset = parse_asset_bytes(bytes(source_bytes))
    tgt_asset = parse_asset_bytes(bytes(target_bytes))
    return run_retarget_pipeline(src_asset, tgt_asset, mapping=mapping, config=config)


def retarget(
    source: str | Path | bytes,
    target: str | Path | bytes,
    output: str | Path | None = None,
    *,
    mapping: MappingPlan | dict[str, str] | None = None,
    config: RetargetConfig | None = None,
    ik_foot_lock: bool = True,
    preserve_root_motion: bool = True,
    root_motion_mode: str | None = None,
    rest_pose_align: bool = True,
    compress_tolerance: float = 1e-4,
    output_format: str = "auto",
    normalize_scale: bool = True,
) -> RetargetResult:
    """Transfer skeletal animation across .glb and .fbx files.

    Accepts file paths or raw bytes, optionally saves the resulting .glb/.fbx to
    ``output``, and returns a ``RetargetResult`` with diagnostics and telemetry.
    """
    resolved_fmt = output_format
    if resolved_fmt == "auto" and output is not None:
        ext = Path(output).suffix.lower()
        if ext == ".fbx":
            resolved_fmt = "fbx"
        elif ext == ".glb":
            resolved_fmt = "glb"
    cfg = config or RetargetConfig(
        ik_foot_lock=ik_foot_lock,
        preserve_root_motion=preserve_root_motion,
        root_motion_mode=root_motion_mode or ("preserve" if preserve_root_motion else "in_place"),
        rest_pose_align=rest_pose_align,
        compress_tolerance=compress_tolerance,
        output_format=resolved_fmt,
        normalize_scale=normalize_scale,
    )
    result = retarget_bytes(
        _read_rig_input(source),
        _read_rig_input(target),
        mapping=mapping,
        config=cfg,
    )
    if output is not None:
        result.save(output)
    return result


def launch_ui(
    source: str | Path | None = None,
    target: str | Path | None = None,
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    """Launch the local bone-snap browser 3D studio."""
    from .server import serve_studio

    serve_studio(source=source, target=target, port=port, open_browser=open_browser)
