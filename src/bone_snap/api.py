"""Public Python API entrypoints and browser WASM bridge hooks."""

from __future__ import annotations

from pathlib import Path

from .mapper import inspect_mapping_bytes
from .pipeline import parse_asset_bytes, run_retarget_pipeline
from .skeleton import inspect_glb_bytes
from .types import (
    MappingPlan,
    RetargetConfig,
    RetargetResult,
    SceneInspection,
)


def _read_glb_input(glb: bytes | str | Path) -> bytes:
    if isinstance(glb, (bytes, bytearray, memoryview)):
        return bytes(glb)
    return Path(glb).read_bytes()


def inspect_glb(glb: bytes | str | Path) -> SceneInspection:
    """Inspect a .glb file's skeletal hierarchy, bind pose health, and animations."""
    _, _, _, inspection = inspect_glb_bytes(_read_glb_input(glb))
    return inspection


def inspect_mapping(
    source: bytes | str | Path,
    target: bytes | str | Path,
    config: RetargetConfig | None = None,
) -> MappingPlan:
    """Compute a bone correspondence plan and ranked candidates without baking output."""
    return inspect_mapping_bytes(_read_glb_input(source), _read_glb_input(target), config)


def retarget_bytes(
    source_bytes: bytes,
    target_bytes: bytes,
    *,
    mapping: MappingPlan | dict[str, str] | None = None,
    config: RetargetConfig | None = None,
) -> RetargetResult:
    """Retarget skeletal animation from source GLB bytes onto target GLB bytes."""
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
) -> RetargetResult:
    """Transfer skeletal animation from source .glb onto target .glb.

    Accepts file paths or raw GLB bytes, optionally saves the resulting .glb to
    ``output``, and returns a ``RetargetResult`` with diagnostics and telemetry.
    """
    cfg = config or RetargetConfig(
        ik_foot_lock=ik_foot_lock,
        preserve_root_motion=preserve_root_motion,
        root_motion_mode=root_motion_mode or ("preserve" if preserve_root_motion else "in_place"),
        rest_pose_align=rest_pose_align,
        compress_tolerance=compress_tolerance,
    )
    result = retarget_bytes(
        _read_glb_input(source),
        _read_glb_input(target),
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
    _ = (source, target, port, open_browser)
    raise NotImplementedError("Stage 3D will bundle and serve the static WebGL/Pyodide studio.")
