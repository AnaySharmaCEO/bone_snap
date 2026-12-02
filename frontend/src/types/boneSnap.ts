export type SolverStageId = "scan" | "map" | "align" | "ik" | "pack";

export type RootMotionMode = "in_place" | "preserve" | "bake_to_root" | "none";

export interface JointDot {
  nodeIndex: number;
  name: string;
  parentIndex: number | null;
  mirrorNodeIndex: number | null;
  canonicalPos: [number, number, number];
  worldPos: [number, number, number];
}

export interface AnimationClipMeta {
  index: number;
  name: string;
  duration: number;
  channelCount: number;
}

export interface SceneInspection {
  jointCount: number;
  rootJointIndex: number;
  skinCount: number;
  isSkinless: boolean;
  armatureScale: number;
  hasNonUniformScale: boolean;
  hasNegativeScale: boolean;
  upAxis: string;
  forwardAxis: string;
  heightM: number;
  legLengthM: number;
  ibmMismatchMaxDeg: number;
  animations: AnimationClipMeta[];
  nodeCount: number;
  meshCount: number;
  hasDraco: boolean;
  canonicalMatrix: number[];
  diagnostics: string[];
  joints: JointDot[];
}

export interface MappingCandidate {
  sourceNodeIndex: number;
  sourceName: string;
  score: number;
}

export interface BoneMappingEntry {
  targetNodeIndex: number;
  targetName: string;
  sourceNodeIndex: number | null;
  sourceName: string | null;
  canonicalSlot: string | null;
  confidence: number;
  strategy: string;
  rationale: string;
  candidates: MappingCandidate[];
}

export interface MappingPlan {
  entries: BoneMappingEntry[];
  unmappedTargetNodes: string[];
  unmappedSourceNodes: string[];
  overallConfidence: number;
  requiresManualReview: boolean;
  reviewReasons: string[];
}

export interface RetargetDiagnostic {
  severity: "info" | "warning" | "error";
  code: string;
  message: string;
}

export interface RetargetReport {
  overallConfidence: number;
  mappedBoneCount: number;
  sourceBoneCount: number;
  targetBoneCount: number;
  sourceArmatureScale: number;
  targetArmatureScale: number;
  legScaleRatio: number;
  maxRestAlignmentDeg: number;
  footSlideBeforeCmS: number;
  footSlideAfterCmS: number;
  ikSaturationPct: number;
  keyframeCountBefore: number;
  keyframeCountAfter: number;
  diagnostics: RetargetDiagnostic[];
}

export interface CorrespondenceLink {
  targetNode: number;
  targetName: string;
  sourceNode: number;
  sourceName: string;
  slot: string | null;
  confidence: number;
}

export interface ConversionTelemetry {
  stageTimingsMs: Record<string, number>;
  correspondenceLinks: CorrespondenceLink[];
  restPoseDeltasDeg: Record<string, number>;
  footContactFrames: Record<string, boolean[]>;
}

export interface RetargetConfigInput {
  ik_foot_lock: boolean;
  root_motion_mode: RootMotionMode;
  rest_pose_align: boolean;
  clavicle_carryover: number;
  twist_distribution: number;
  compress_tolerance: number;
  allow_low_confidence: boolean;
  animation_index: number;
}

export interface LoadPairSuccess {
  ok: true;
  pairId: string;
  sourceInspection: SceneInspection;
  targetInspection: SceneInspection;
  mapping: MappingPlan;
}

export interface RetargetSuccess {
  ok: true;
  pairId: string;
  outputBuffer: ArrayBuffer;
  mapping: MappingPlan;
  report: RetargetReport;
  telemetry: ConversionTelemetry;
  pythonCode: string;
}

export interface LowConfidenceFailure {
  ok: false;
  reason: "low_confidence";
  code: string;
  message: string;
  mapping: MappingPlan;
  report: RetargetReport;
  diagnostics: string[];
}

export interface EngineErrorFailure {
  ok: false;
  reason?: string;
  code: string;
  message: string;
  diagnostics: string[];
}

export type LoadPairResponse = LoadPairSuccess | EngineErrorFailure;
export type RetargetResponse = RetargetSuccess | LowConfidenceFailure | EngineErrorFailure;

export interface RuntimeStatus {
  backend: "pyodide" | "local-server";
  ready: boolean;
  detail: string;
  warmupMs?: number;
}
