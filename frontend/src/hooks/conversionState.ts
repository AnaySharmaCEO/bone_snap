import type { SolverStageId } from "../types/boneSnap";

export type StudioStatus =
  | "idle"
  | "loading-engine"
  | "ready"
  | "converting"
  | "done"
  | "error";

export type ConversionStep = "scanning" | "matching" | "baking";

export interface ConversionProgressState {
  step: ConversionStep;
  matched?: number;
  total?: number;
}

export interface ConversionErrorState {
  code: string;
  title: string;
  message: string;
  showMapper: boolean;
}

export interface ConversionStepCopy {
  stepIndex: 1 | 2 | 3;
  stepLabel: string;
  headline: string;
  subtitle: string;
}

export const CONVERT_MIN_DISPLAY_MS = 600;

export function mapSolverStageToProgress(
  stage: SolverStageId,
  payload?: Record<string, unknown>,
  fallbackTargetJoints?: number | null
): ConversionProgressState {
  if (stage === "scan") {
    return { step: "scanning" };
  }
  if (stage === "map") {
    const rawMatched = payload?.mappedCount;
    const rawTotal = payload?.targetJoints ?? fallbackTargetJoints;
    const matched = typeof rawMatched === "number" && Number.isFinite(rawMatched) ? rawMatched : undefined;
    const total = typeof rawTotal === "number" && Number.isFinite(rawTotal) && rawTotal > 0 ? rawTotal : undefined;
    if (matched !== undefined && total !== undefined) {
      return { step: "matching", matched, total };
    }
    return { step: "matching" };
  }
  return { step: "baking" };
}

export function getConversionStepCopy(
  state: ConversionProgressState,
  footLockIk: boolean
): ConversionStepCopy {
  if (state.step === "scanning") {
    return {
      stepIndex: 1,
      stepLabel: "STEP 1 OF 3",
      headline: "Scanning skeletons",
      subtitle: "Reading bones, proportions, and animation clips from both files.",
    };
  }
  if (state.step === "matching") {
    const hasCounts =
      typeof state.matched === "number" &&
      typeof state.total === "number" &&
      state.total > 0;
    return {
      stepIndex: 2,
      stepLabel: "STEP 2 OF 3",
      headline: "Matching bones",
      subtitle: hasCounts
        ? `Linking ${state.matched} of ${state.total} bones between the motion and your character.`
        : "Linking the bones between the motion and your character.",
    };
  }
  return {
    stepIndex: 3,
    stepLabel: "STEP 3 OF 3",
    headline: "Baking animation",
    subtitle: footLockIk
      ? "Applying foot-lock IK and writing keyframes to your character."
      : "Writing retargeted keyframes to your character.",
  };
}

export function mapConversionErrorState(
  code: string,
  rawMsg: string,
  hasPair: boolean
): ConversionErrorState {
  const lower = rawMsg.toLowerCase();
  if (code === "NO_SKELETON" || lower.includes("no skin")) {
    return {
      code,
      title: "No skeleton found",
      message: "No skeleton or bones detected in this model.",
      showMapper: false,
    };
  }
  if (code === "NO_ANIMATION" || lower.includes("no animation")) {
    return {
      code,
      title: "No animation track",
      message: "No animation keyframes found in the source file.",
      showMapper: false,
    };
  }
  if (lower.includes("draco") || lower.includes("khr_draco")) {
    return {
      code,
      title: "Can't read this file",
      message:
        "Draco-compressed .glb files aren't supported. Re-export without Draco compression, or drop an .fbx instead.",
      showMapper: false,
    };
  }
  if (code === "FBX_FORMAT_ERROR" || code === "GLB_FORMAT_ERROR") {
    return {
      code,
      title: "Can't read this file",
      message:
        "This file isn't a supported .glb or Binary/ASCII FBX 2014+ container.",
      showMapper: false,
    };
  }
  if (code === "LOW_CONFIDENCE" || lower.includes("bone") || lower.includes("map")) {
    return {
      code,
      title: "Could not finish conversion",
      message:
        rawMsg ||
        "Automatic bone matching hit an ambiguity between these two skeletons.",
      showMapper: hasPair,
    };
  }
  return {
    code,
    title: "Conversion failed",
    message: rawMsg || "An unexpected error occurred while baking this animation.",
    showMapper: hasPair,
  };
}

export function computeRemainingFloorMs(
  startedAtMs: number,
  finishedAtMs: number,
  minDisplayMs = CONVERT_MIN_DISPLAY_MS
): number {
  const elapsed = Math.max(0, finishedAtMs - startedAtMs);
  return Math.max(0, minDisplayMs - elapsed);
}

export interface DerivedStatusInput {
  solving: boolean;
  runtimeReady: boolean;
  runtimeDetail: string;
  hasConversionError: boolean;
  hasResult: boolean;
  hasPair: boolean;
}

export function deriveStudioStatus(input: DerivedStatusInput): StudioStatus {
  if (input.solving) return "converting";
  if (input.hasConversionError) return "error";
  if (!input.runtimeReady) {
    if (input.runtimeDetail.toLowerCase().includes("failed")) {
      return "error";
    }
    return "loading-engine";
  }
  if (input.hasResult) return "done";
  if (input.hasPair) return "ready";
  return "idle";
}
