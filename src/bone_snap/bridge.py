"""Stateful browser WASM (Pyodide) and local API bridge supporting P4A pair caching."""

from __future__ import annotations

from typing import Any, Callable

from .errors import BoneSnapError, LowConfidenceMappingError
from .mapper import compute_mapping_plan
from .pipeline import ParsedAsset, parse_asset_bytes, run_retarget_pipeline
from .types import RetargetConfig


def _coerce_bytes(payload: bytes | bytearray | memoryview) -> bytes:
    return bytes(payload)


def _config_from_dict(raw: dict[str, Any] | None) -> RetargetConfig:
    if not raw:
        return RetargetConfig()
    allowed = set(RetargetConfig.__dataclass_fields__.keys())
    filtered = {k: v for k, v in raw.items() if k in allowed}
    return RetargetConfig(**filtered)


class WorkerBridge:
    """In-memory session cache for Pyodide Web Worker (`LOAD_PAIR` + fast `RETARGET`)."""

    def __init__(self) -> None:
        self._pairs: dict[str, tuple[ParsedAsset, ParsedAsset]] = {}

    def clear_cache(self) -> None:
        """Evict all cached parsed scenes."""
        self._pairs.clear()

    def load_pair(
        self,
        pair_id: str,
        source_bytes: bytes | bytearray | memoryview,
        target_bytes: bytes | bytearray | memoryview,
        config_dict: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Parse and cache Source + Target GLBs once, returning inspection & mapping JSON."""
        try:
            # Keep only the active pair in worker memory to bound mobile WASM RAM
            self._pairs.clear()
            src_asset = parse_asset_bytes(_coerce_bytes(source_bytes))
            tgt_asset = parse_asset_bytes(_coerce_bytes(target_bytes))
            self._pairs[pair_id] = (src_asset, tgt_asset)
            cfg = _config_from_dict(config_dict)
            plan = compute_mapping_plan(
                src_asset.doc,
                src_asset.inspection.skeleton,
                tgt_asset.doc,
                tgt_asset.inspection.skeleton,
                cfg,
            )
            return {
                "ok": True,
                "pairId": pair_id,
                "sourceInspection": src_asset.inspection.to_dict(),
                "targetInspection": tgt_asset.inspection.to_dict(),
                "mapping": plan.to_dict(),
                "sourcePreviewGlb": src_asset.preview_glb_bytes,
                "targetPreviewGlb": tgt_asset.preview_glb_bytes,
            }
        except BoneSnapError as exc:
            return {"ok": False, **exc.to_dict()}

    def retarget_pair(
        self,
        pair_id: str,
        *,
        source_bytes: bytes | bytearray | memoryview | None = None,
        target_bytes: bytes | bytearray | memoryview | None = None,
        config_dict: dict[str, Any] | None = None,
        mapping_overrides: dict[str, str] | None = None,
        stage_callback: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        """Execute retargeting on cached pair (or load if omitted), returning JSON + outputBytes."""
        try:
            if pair_id not in self._pairs:
                if source_bytes is None or target_bytes is None:
                    return {
                        "ok": False,
                        "code": "PAIR_NOT_LOADED",
                        "message": f"Pair {pair_id!r} not in worker cache; call load_pair first.",
                        "diagnostics": [],
                    }
                load_res = self.load_pair(pair_id, source_bytes, target_bytes, config_dict)
                if not load_res.get("ok"):
                    return load_res

            src_asset, tgt_asset = self._pairs[pair_id]
            cfg = _config_from_dict(config_dict)
            result = run_retarget_pipeline(
                src_asset,
                tgt_asset,
                mapping=mapping_overrides,
                config=cfg,
                progress_cb=stage_callback,
            )
            return {
                "ok": True,
                "pairId": pair_id,
                "outputBytes": result.output_bytes,
                "outputFormat": result.output_format,
                "outputPreviewGlb": result.preview_glb_bytes,
                "mapping": result.mapping.to_dict(),
                "report": result.report.to_dict(),
                "telemetry": result.telemetry.to_dict(),
                "pythonCode": result.mapping.to_python_code(config=cfg),
            }
        except LowConfidenceMappingError as exc:
            return {
                "ok": False,
                "reason": "low_confidence",
                "code": exc.code,
                "message": exc.message,
                "mapping": exc.mapping.to_dict(),
                "report": exc.report.to_dict(),
                "diagnostics": list(exc.diagnostics),
            }
        except BoneSnapError as exc:
            return {"ok": False, **exc.to_dict()}


_DEFAULT_BRIDGE = WorkerBridge()


def load_pair(
    pair_id: str,
    source_bytes: bytes | bytearray | memoryview,
    target_bytes: bytes | bytearray | memoryview,
    config_dict: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Module-level convenience wrapper for ``WorkerBridge.load_pair``."""
    return _DEFAULT_BRIDGE.load_pair(pair_id, source_bytes, target_bytes, config_dict)


def retarget_pair(
    pair_id: str,
    *,
    source_bytes: bytes | bytearray | memoryview | None = None,
    target_bytes: bytes | bytearray | memoryview | None = None,
    config_dict: dict[str, Any] | None = None,
    mapping_overrides: dict[str, str] | None = None,
    stage_callback: Callable[[str, dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Module-level convenience wrapper for ``WorkerBridge.retarget_pair``."""
    return _DEFAULT_BRIDGE.retarget_pair(
        pair_id,
        source_bytes=source_bytes,
        target_bytes=target_bytes,
        config_dict=config_dict,
        mapping_overrides=mapping_overrides,
        stage_callback=stage_callback,
    )


def clear_cache() -> None:
    """Evict default worker cache."""
    _DEFAULT_BRIDGE.clear_cache()
