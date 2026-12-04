"""Structured error hierarchy for bone-snap."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .types import MappingPlan, RetargetReport


class BoneSnapError(Exception):
    """Base exception for all bone-snap failures."""

    code: str = "BONE_SNAP_ERROR"

    def __init__(self, message: str, diagnostics: list[str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.diagnostics = diagnostics or []

    def to_dict(self) -> dict[str, Any]:
        """Serialize exception into a worker-safe JSON payload."""
        return {
            "code": self.code,
            "message": self.message,
            "diagnostics": list(self.diagnostics),
        }


class GLBFormatError(BoneSnapError):
    """Raised when a .glb container or glTF 2.0 schema violates specification."""

    code = "GLB_FORMAT_ERROR"


class FBXFormatError(BoneSnapError):
    """Raised when an .fbx container or scene graph is unsupported or malformed."""

    code = "FBX_FORMAT_ERROR"


class NoSkeletonError(BoneSnapError):
    """Raised when an input .glb contains no usable skin or joint hierarchy."""

    code = "NO_SKELETON_ERROR"


class NoAnimationError(BoneSnapError):
    """Raised when the source .glb has no skeletal animation channels."""

    code = "NO_ANIMATION_ERROR"


class LowConfidenceMappingError(BoneSnapError):
    """Raised when auto-mapping falls below confidence threshold without overrides.

    Carries the partial ``MappingPlan`` and ``RetargetReport`` so callers or the
    studio UI can immediately open the manual bone mapping modal.
    """

    code = "LOW_CONFIDENCE_MAPPING"

    def __init__(
        self,
        message: str,
        mapping: MappingPlan,
        report: RetargetReport,
        diagnostics: list[str] | None = None,
    ) -> None:
        super().__init__(message, diagnostics=diagnostics)
        self.mapping = mapping
        self.report = report
