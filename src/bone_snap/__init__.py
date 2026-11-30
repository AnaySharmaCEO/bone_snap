"""bone-snap: Pure-CS skeletal animation retargeting across .glb (glTF 2.0) models."""

from .api import inspect_glb, inspect_mapping, launch_ui, retarget, retarget_bytes
from .errors import (
    BoneSnapError,
    GLBFormatError,
    LowConfidenceMappingError,
    NoAnimationError,
    NoSkeletonError,
)
from .types import (
    AnimationChannelData,
    AnimationClip,
    AnimationSamplerData,
    BoneMappingEntry,
    CanonicalBone,
    ConversionTelemetry,
    DiagnosticMessage,
    JointNode,
    MappingCandidate,
    MappingPlan,
    REQUIRED_CORE_SLOTS,
    RetargetConfig,
    RetargetReport,
    RetargetResult,
    SYMMETRY_MIRROR_PAIRS,
    SceneInspection,
    Skeleton,
    TransformTRS,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "AnimationChannelData",
    "AnimationClip",
    "AnimationSamplerData",
    "BoneMappingEntry",
    "BoneSnapError",
    "CanonicalBone",
    "ConversionTelemetry",
    "DiagnosticMessage",
    "GLBFormatError",
    "JointNode",
    "LowConfidenceMappingError",
    "MappingCandidate",
    "MappingPlan",
    "NoAnimationError",
    "NoSkeletonError",
    "REQUIRED_CORE_SLOTS",
    "RetargetConfig",
    "RetargetReport",
    "RetargetResult",
    "SYMMETRY_MIRROR_PAIRS",
    "SceneInspection",
    "Skeleton",
    "TransformTRS",
    "inspect_glb",
    "inspect_mapping",
    "launch_ui",
    "retarget",
    "retarget_bytes",
]
