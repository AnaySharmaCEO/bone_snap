"""Typed data models, canonical humanoid taxonomy, and serialization contracts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

import numpy as np


class CanonicalBone(str, Enum):
    """Canonical v1 bipedal humanoid joint taxonomy."""

    # Core torso & head
    HIPS = "hips"
    SPINE = "spine"
    SPINE_1 = "spine_1"
    SPINE_2 = "spine_2"
    CHEST = "chest"
    UPPER_CHEST = "upper_chest"
    NECK = "neck"
    HEAD = "head"

    # Left arm
    LEFT_CLAVICLE = "left_clavicle"
    LEFT_UPPER_ARM = "left_upper_arm"
    LEFT_UPPER_ARM_TWIST = "left_upper_arm_twist"
    LEFT_FOREARM = "left_forearm"
    LEFT_FOREARM_TWIST = "left_forearm_twist"
    LEFT_HAND = "left_hand"

    # Right arm
    RIGHT_CLAVICLE = "right_clavicle"
    RIGHT_UPPER_ARM = "right_upper_arm"
    RIGHT_UPPER_ARM_TWIST = "right_upper_arm_twist"
    RIGHT_FOREARM = "right_forearm"
    RIGHT_FOREARM_TWIST = "right_forearm_twist"
    RIGHT_HAND = "right_hand"

    # Left leg
    LEFT_THIGH = "left_thigh"
    LEFT_THIGH_TWIST = "left_thigh_twist"
    LEFT_SHIN = "left_shin"
    LEFT_SHIN_TWIST = "left_shin_twist"
    LEFT_FOOT = "left_foot"
    LEFT_TOES = "left_toes"

    # Right leg
    RIGHT_THIGH = "right_thigh"
    RIGHT_THIGH_TWIST = "right_thigh_twist"
    RIGHT_SHIN = "right_shin"
    RIGHT_SHIN_TWIST = "right_shin_twist"
    RIGHT_FOOT = "right_foot"
    RIGHT_TOES = "right_toes"

    # Left fingers
    LEFT_THUMB_1 = "left_thumb_1"
    LEFT_THUMB_2 = "left_thumb_2"
    LEFT_THUMB_3 = "left_thumb_3"
    LEFT_INDEX_1 = "left_index_1"
    LEFT_INDEX_2 = "left_index_2"
    LEFT_INDEX_3 = "left_index_3"
    LEFT_MIDDLE_1 = "left_middle_1"
    LEFT_MIDDLE_2 = "left_middle_2"
    LEFT_MIDDLE_3 = "left_middle_3"
    LEFT_RING_1 = "left_ring_1"
    LEFT_RING_2 = "left_ring_2"
    LEFT_RING_3 = "left_ring_3"
    LEFT_PINKY_1 = "left_pinky_1"
    LEFT_PINKY_2 = "left_pinky_2"
    LEFT_PINKY_3 = "left_pinky_3"

    # Right fingers
    RIGHT_THUMB_1 = "right_thumb_1"
    RIGHT_THUMB_2 = "right_thumb_2"
    RIGHT_THUMB_3 = "right_thumb_3"
    RIGHT_INDEX_1 = "right_index_1"
    RIGHT_INDEX_2 = "right_index_2"
    RIGHT_INDEX_3 = "right_index_3"
    RIGHT_MIDDLE_1 = "right_middle_1"
    RIGHT_MIDDLE_2 = "right_middle_2"
    RIGHT_MIDDLE_3 = "right_middle_3"
    RIGHT_RING_1 = "right_ring_1"
    RIGHT_RING_2 = "right_ring_2"
    RIGHT_RING_3 = "right_ring_3"
    RIGHT_PINKY_1 = "right_pinky_1"
    RIGHT_PINKY_2 = "right_pinky_2"
    RIGHT_PINKY_3 = "right_pinky_3"


REQUIRED_CORE_SLOTS: frozenset[CanonicalBone] = frozenset(
    {
        CanonicalBone.HIPS,
        CanonicalBone.SPINE,
        CanonicalBone.HEAD,
        CanonicalBone.LEFT_UPPER_ARM,
        CanonicalBone.LEFT_FOREARM,
        CanonicalBone.LEFT_HAND,
        CanonicalBone.RIGHT_UPPER_ARM,
        CanonicalBone.RIGHT_FOREARM,
        CanonicalBone.RIGHT_HAND,
        CanonicalBone.LEFT_THIGH,
        CanonicalBone.LEFT_SHIN,
        CanonicalBone.LEFT_FOOT,
        CanonicalBone.RIGHT_THIGH,
        CanonicalBone.RIGHT_SHIN,
        CanonicalBone.RIGHT_FOOT,
    }
)


def _build_symmetry_pairs() -> dict[CanonicalBone, CanonicalBone]:
    pairs: dict[CanonicalBone, CanonicalBone] = {}
    by_value = {b.value: b for b in CanonicalBone}
    for bone in CanonicalBone:
        if bone.value.startswith("left_"):
            mirror = by_value.get("right_" + bone.value[len("left_") :])
            if mirror is not None:
                pairs[bone] = mirror
                pairs[mirror] = bone
    return pairs


SYMMETRY_MIRROR_PAIRS: dict[CanonicalBone, CanonicalBone] = _build_symmetry_pairs()


@dataclass
class TransformTRS:
    """Decomposed node transform in glTF T * R * S convention."""

    translation: np.ndarray  # shape (3,), float64
    rotation: np.ndarray  # shape (4,) [x, y, z, w], float64
    scale: np.ndarray  # shape (3,), float64

    @classmethod
    def identity(cls) -> TransformTRS:
        """Create an identity TRS transform."""
        return cls(
            translation=np.zeros(3, dtype=np.float64),
            rotation=np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64),
            scale=np.ones(3, dtype=np.float64),
        )


@dataclass
class JointNode:
    """Single joint node extracted from a glTF scene graph."""

    node_index: int
    name: str
    parent_index: int | None
    children_indices: list[int]
    local_trs: TransformTRS
    world_matrix: np.ndarray  # shape (4, 4), float64
    bind_world_matrix: np.ndarray  # shape (4, 4), float64
    ibm_present: bool = False
    rest_divergence_deg: float = 0.0
    canonical_pos: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=np.float64))
    mirror_node_index: int | None = None

    def to_ui_dot(self) -> dict[str, Any]:
        """Serialize joint into compact node metadata for the 3D mapping modal."""
        return {
            "nodeIndex": self.node_index,
            "name": self.name,
            "parentIndex": self.parent_index,
            "mirrorNodeIndex": self.mirror_node_index,
            "canonicalPos": [float(v) for v in self.canonical_pos],
            "worldPos": [float(v) for v in self.bind_world_matrix[:3, 3]],
        }


@dataclass
class Skeleton:
    """Normalized skeletal hierarchy with reconstructed metric bind matrices."""

    joints: list[JointNode]
    root_joint_index: int
    skin_index: int | None
    mesh_node_index: int | None
    mesh_world_matrix: np.ndarray
    armature_scale: float
    has_non_uniform_scale: bool
    up_axis: str
    forward_axis: str
    height_m: float
    leg_length_m: float
    ibm_mismatch_max_deg: float
    skin_indices: list[int] = field(default_factory=list)
    mesh_node_indices: list[int] = field(default_factory=list)
    canonical_frame_rotation: np.ndarray = field(
        default_factory=lambda: np.eye(3, dtype=np.float64)
    )
    canonical_matrix: list[float] = field(
        default_factory=lambda: [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]
    )
    is_skinless: bool = False
    has_negative_scale: bool = False
    joint_by_node: dict[int, JointNode] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if not self.joint_by_node:
            self.joint_by_node = {j.node_index: j for j in self.joints}
        if not self.skin_indices and self.skin_index is not None:
            self.skin_indices = [self.skin_index]
        if not self.mesh_node_indices and self.mesh_node_index is not None:
            self.mesh_node_indices = [self.mesh_node_index]


@dataclass
class AnimationSamplerData:
    """Decoded glTF animation sampler arrays."""

    timestamps: np.ndarray  # shape (K,), float64
    values: np.ndarray  # shape (K, C) or (K, 3, C) for CUBICSPLINE, float64
    interpolation: str  # "LINEAR" | "STEP" | "CUBICSPLINE"


@dataclass
class AnimationChannelData:
    """Single targeted joint transform track inside an AnimationClip."""

    target_node: int
    path: str  # "translation" | "rotation" | "scale"
    sampler: AnimationSamplerData


@dataclass
class AnimationClip:
    """Decoded skeletal animation clip."""

    name: str
    duration: float
    channels: list[AnimationChannelData]


@dataclass
class SceneInspection:
    """Pre-flight inspection summary for a single .glb or .fbx file."""

    skeleton: Skeleton
    animations: list[dict[str, Any]]
    node_count: int
    mesh_count: int
    has_draco: bool
    diagnostics: list[str]
    source_format: str = "glb"

    def to_dict(self) -> dict[str, Any]:
        """Convert inspection metadata to JSON-friendly dictionary."""
        h = float(self.skeleton.height_m)
        scale_warn = (h > 3.0) or (0.0 < h < 0.5)
        return {
            "sourceFormat": self.source_format,
            "jointCount": len(self.skeleton.joints),
            "rootJointIndex": self.skeleton.root_joint_index,
            "skinCount": len(self.skeleton.skin_indices),
            "isSkinless": self.skeleton.is_skinless,
            "armatureScale": float(self.skeleton.armature_scale),
            "hasNonUniformScale": self.skeleton.has_non_uniform_scale,
            "hasNegativeScale": self.skeleton.has_negative_scale,
            "upAxis": self.skeleton.up_axis,
            "forwardAxis": self.skeleton.forward_axis,
            "heightM": h,
            "scaleWarning": scale_warn,
            "legLengthM": float(self.skeleton.leg_length_m),
            "ibmMismatchMaxDeg": float(self.skeleton.ibm_mismatch_max_deg),
            "animations": self.animations,
            "nodeCount": self.node_count,
            "meshCount": self.mesh_count,
            "hasDraco": self.has_draco,
            "canonicalMatrix": list(self.skeleton.canonical_matrix),
            "diagnostics": list(self.diagnostics),
            "joints": [j.to_ui_dot() for j in self.skeleton.joints],
        }


@dataclass
class MappingCandidate:
    """Ranked source-joint candidate for UI dropdown suggestions."""

    source_node_index: int
    source_name: str
    score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "sourceNodeIndex": self.source_node_index,
            "sourceName": self.source_name,
            "score": round(float(self.score), 4),
        }


@dataclass
class BoneMappingEntry:
    """Resolved or suggested mapping from one target bone to a source bone."""

    target_node_index: int
    target_name: str
    source_node_index: int | None
    source_name: str | None
    canonical_slot: CanonicalBone | None
    confidence: float
    strategy: str  # "lexical" | "topology" | "geometry" | "manual" | "unmapped"
    rationale: str
    candidates: list[MappingCandidate] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "targetNodeIndex": self.target_node_index,
            "targetName": self.target_name,
            "sourceNodeIndex": self.source_node_index,
            "sourceName": self.source_name,
            "canonicalSlot": self.canonical_slot.value if self.canonical_slot else None,
            "confidence": round(float(self.confidence), 4),
            "strategy": self.strategy,
            "rationale": self.rationale,
            "candidates": [c.to_dict() for c in self.candidates],
        }


@dataclass
class MappingPlan:
    """Full correspondence plan between a source rig and a target rig."""

    entries: list[BoneMappingEntry]
    unmapped_target_nodes: list[str]
    unmapped_source_nodes: list[str]
    overall_confidence: float
    requires_manual_review: bool
    review_reasons: list[str] = field(default_factory=list)
    source_name_to_node: dict[str, int] = field(default_factory=dict, repr=False)
    source_slot_to_node: dict[CanonicalBone, int] = field(default_factory=dict, repr=False)
    target_slot_to_node: dict[CanonicalBone, int] = field(default_factory=dict, repr=False)
    source_slots: dict[CanonicalBone, int] = field(default_factory=dict, repr=False)
    target_slots: dict[CanonicalBone, int] = field(default_factory=dict, repr=False)

    def override(self, target_bone: str | int, source_bone: str | int | None) -> MappingPlan:
        """Apply a manual override from target bone (name or node index) to source bone."""
        entry = self._find_target_entry(target_bone)
        if source_bone is None:
            entry.source_node_index = None
            entry.source_name = None
            entry.strategy = "manual"
            entry.confidence = 1.0
            entry.rationale = "Cleared manually"
            self._refresh_unmapped_lists()
            return self

        if isinstance(source_bone, int):
            matched_cand = next(
                (c for c in entry.candidates if c.source_node_index == source_bone),
                None,
            )
            by_idx = {idx: name for name, idx in self.source_name_to_node.items()}
            if self.source_name_to_node and source_bone not in by_idx:
                raise KeyError(f"Source node index not found in MappingPlan: {source_bone!r}")
            entry.source_node_index = source_bone
            entry.source_name = (
                by_idx[source_bone]
                if source_bone in by_idx
                else (matched_cand.source_name if matched_cand else f"node_{source_bone}")
            )
        else:
            if self.source_name_to_node and source_bone not in self.source_name_to_node:
                raise KeyError(f"Source bone not found in MappingPlan: {source_bone!r}")
            matched_cand = next(
                (c for c in entry.candidates if c.source_name == source_bone),
                None,
            )
            entry.source_node_index = (
                self.source_name_to_node[source_bone]
                if source_bone in self.source_name_to_node
                else (matched_cand.source_node_index if matched_cand else None)
            )
            entry.source_name = source_bone

        entry.strategy = "manual"
        entry.confidence = 1.0
        entry.rationale = "Overridden manually"
        self._refresh_unmapped_lists()
        return self

    def _refresh_unmapped_lists(self) -> None:
        self.unmapped_target_nodes = [e.target_name for e in self.entries if e.source_name is None]
        if self.source_name_to_node:
            mapped_sources = {e.source_name for e in self.entries if e.source_name is not None}
            self.unmapped_source_nodes = [
                name for name in self.source_name_to_node if name not in mapped_sources
            ]
        core_confs = [
            e.confidence
            for e in self.entries
            if e.canonical_slot in REQUIRED_CORE_SLOTS and e.source_name is not None
        ]
        if core_confs:
            self.overall_confidence = float(sum(core_confs) / len(REQUIRED_CORE_SLOTS))
            mapped_core_slots = {
                e.canonical_slot
                for e in self.entries
                if e.canonical_slot in REQUIRED_CORE_SLOTS and e.source_name is not None
            }
            if len(mapped_core_slots) == len(REQUIRED_CORE_SLOTS) and min(core_confs) >= 0.5:
                self.requires_manual_review = False
                self.review_reasons = []

    def _find_target_entry(self, target_bone: str | int) -> BoneMappingEntry:
        for entry in self.entries:
            if isinstance(target_bone, int) and entry.target_node_index == target_bone:
                return entry
            if isinstance(target_bone, str) and entry.target_name == target_bone:
                return entry
        raise KeyError(f"Target bone not found in MappingPlan: {target_bone!r}")

    def as_name_map(self) -> dict[str, str]:
        """Return target_name -> source_name dictionary of active links."""
        return {
            e.target_name: e.source_name
            for e in self.entries
            if e.source_name is not None
        }

    def to_dict(self) -> dict[str, Any]:
        return {
            "entries": [e.to_dict() for e in self.entries],
            "unmappedTargetNodes": list(self.unmapped_target_nodes),
            "unmappedSourceNodes": list(self.unmapped_source_nodes),
            "overallConfidence": round(float(self.overall_confidence), 4),
            "requiresManualReview": self.requires_manual_review,
            "reviewReasons": list(self.review_reasons),
        }

    def to_python_code(
        self,
        source_path: str = "source.glb",
        target_path: str = "target.glb",
        output_path: str = "output.glb",
        config: RetargetConfig | None = None,
    ) -> str:
        """Generate reproducible Python snippet matching the active UI configuration."""
        cfg = config or RetargetConfig()
        overrides = self.as_name_map() if any(e.strategy == "manual" for e in self.entries) else None
        lines = [
            "import bone_snap",
            "",
            "result = bone_snap.retarget(",
            f"    source={source_path!r},",
            f"    target={target_path!r},",
            f"    output={output_path!r},",
        ]
        if overrides:
            lines.append(f"    mapping={overrides!r},")
        lines.extend(
            [
                f"    ik_foot_lock={cfg.ik_foot_lock!r},",
                f"    preserve_root_motion={cfg.preserve_root_motion!r},",
                f"    root_motion_mode={cfg.root_motion_mode!r},",
                f"    rest_pose_align={cfg.rest_pose_align!r},",
                f"    compress_tolerance={cfg.compress_tolerance!r},",
                f"    output_format={cfg.output_format!r},",
                f"    normalize_scale={cfg.normalize_scale!r},",
                ")",
                "print(result.report.summary())",
            ]
        )
        return "\n".join(lines)


VALID_ROOT_MOTION_MODES = frozenset({"preserve", "in_place", "bake_to_root", "none"})
VALID_OUTPUT_FORMATS = frozenset({"auto", "glb", "fbx"})


@dataclass
class RetargetConfig:
    """Solver configuration options for animation retargeting."""

    ik_foot_lock: bool = True
    preserve_root_motion: bool = True
    root_motion_mode: str = "preserve"  # "preserve" | "in_place" | "bake_to_root" | "none"
    rest_pose_align: bool = True
    clavicle_carryover: float = 0.4
    twist_distribution: float = 0.5
    compress_tolerance: float = 1e-4
    confidence_threshold: float = 0.55
    allow_low_confidence: bool = False
    replace_animations: bool = True
    bake_dirty_rest_poses: bool = True
    normalize_scale: bool = True
    output_format: str = "auto"  # "auto" | "glb" | "fbx"
    animation_index: int = 0
    animation_name: str | None = None
    target_fps: float | None = None

    def __post_init__(self) -> None:
        if not self.preserve_root_motion and self.root_motion_mode == "preserve":
            self.root_motion_mode = "in_place"
        if self.root_motion_mode not in VALID_ROOT_MOTION_MODES:
            raise ValueError(
                f"Invalid root_motion_mode {self.root_motion_mode!r}; "
                f"expected one of {sorted(VALID_ROOT_MOTION_MODES)}"
            )
        self.output_format = str(self.output_format).lower()
        if self.output_format not in VALID_OUTPUT_FORMATS:
            raise ValueError(
                f"Invalid output_format {self.output_format!r}; "
                f"expected one of {sorted(VALID_OUTPUT_FORMATS)}"
            )
        if self.target_fps is not None and self.target_fps <= 0:
            raise ValueError("target_fps must be > 0")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DiagnosticMessage:
    """Structured diagnostic emitted during codec/mapping/solver stages."""

    severity: str  # "info" | "warning" | "error"
    code: str
    message: str


@dataclass
class ConversionTelemetry:
    """Real intermediate telemetry powering the 4-stage UI conversion replay."""

    stage_timings_ms: dict[str, float] = field(default_factory=dict)
    correspondence_links: list[dict[str, Any]] = field(default_factory=list)
    rest_pose_deltas_deg: dict[str, float] = field(default_factory=dict)
    foot_contact_frames: dict[str, list[bool]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stageTimingsMs": self.stage_timings_ms,
            "correspondenceLinks": self.correspondence_links,
            "restPoseDeltasDeg": self.rest_pose_deltas_deg,
            "footContactFrames": self.foot_contact_frames,
        }


@dataclass
class RetargetReport:
    """Quantitative and diagnostic summary of a retargeting run."""

    overall_confidence: float
    mapped_bone_count: int
    source_bone_count: int
    target_bone_count: int
    source_armature_scale: float
    target_armature_scale: float
    leg_scale_ratio: float
    max_rest_alignment_deg: float
    foot_slide_before_cm_s: float
    foot_slide_after_cm_s: float
    ik_saturation_pct: float
    keyframe_count_before: int
    keyframe_count_after: int
    diagnostics: list[DiagnosticMessage] = field(default_factory=list)

    def summary(self) -> str:
        """Render a concise human-readable diagnostic summary."""
        slide_reduction = 0.0
        if self.foot_slide_before_cm_s > 1e-6:
            slide_reduction = max(
                0.0,
                (1.0 - self.foot_slide_after_cm_s / self.foot_slide_before_cm_s) * 100.0,
            )
        lines = [
            f"bone-snap RetargetReport | confidence={self.overall_confidence:.0%} "
            f"({self.mapped_bone_count}/{self.target_bone_count} target joints mapped)",
            f"  Scale: src_armature={self.source_armature_scale:g}, "
            f"tgt_armature={self.target_armature_scale:g}, leg_ratio={self.leg_scale_ratio:.2f}x",
            f"  Pose alignment: max_delta={self.max_rest_alignment_deg:.1f} deg | "
            f"IK saturation={self.ik_saturation_pct:.1f}%",
            f"  Foot sliding: {self.foot_slide_before_cm_s:.1f} -> {self.foot_slide_after_cm_s:.1f} cm/s "
            f"({slide_reduction:.0f}% reduction)",
            f"  Keyframes: {self.keyframe_count_before} -> {self.keyframe_count_after}",
        ]
        for diag in self.diagnostics:
            lines.append(f"  [{diag.severity.upper()}] {diag.code}: {diag.message}")
        return "\n".join(lines)

    def to_dict(self) -> dict[str, Any]:
        return {
            "overallConfidence": round(float(self.overall_confidence), 4),
            "mappedBoneCount": self.mapped_bone_count,
            "sourceBoneCount": self.source_bone_count,
            "targetBoneCount": self.target_bone_count,
            "sourceArmatureScale": float(self.source_armature_scale),
            "targetArmatureScale": float(self.target_armature_scale),
            "legScaleRatio": float(self.leg_scale_ratio),
            "maxRestAlignmentDeg": round(float(self.max_rest_alignment_deg), 2),
            "footSlideBeforeCmS": round(float(self.foot_slide_before_cm_s), 2),
            "footSlideAfterCmS": round(float(self.foot_slide_after_cm_s), 2),
            "ikSaturationPct": round(float(self.ik_saturation_pct), 2),
            "keyframeCountBefore": self.keyframe_count_before,
            "keyframeCountAfter": self.keyframe_count_after,
            "diagnostics": [asdict(d) for d in self.diagnostics],
        }


@dataclass
class RetargetResult:
    """Complete output artifact from a bone-snap retarget call."""

    output_bytes: bytes
    mapping: MappingPlan
    report: RetargetReport
    telemetry: ConversionTelemetry
    output_format: str = "glb"
    preview_glb_bytes: bytes | None = None

    def save(self, output_path: str | Path) -> Path:
        """Write retargeted binary (.glb or .fbx) to disk."""
        dest = Path(output_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(self.output_bytes)
        return dest
