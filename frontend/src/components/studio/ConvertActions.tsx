import { Download, Loader2, Sparkles } from "lucide-react";
import type { SolverStageId } from "../../types/boneSnap";

interface ConvertActionsProps {
  canConvert: boolean;
  solving: boolean;
  runtimeReady: boolean;
  hasResult: boolean;
  outputExt: "glb" | "fbx";
  currentStage: SolverStageId | null;
  completedStages: Set<SolverStageId>;
  showCancel: boolean;
  onConvert: () => void;
  onDownload: () => void;
  onCancel: () => void;
}

export function ConvertActions({
  canConvert,
  solving,
  runtimeReady,
  hasResult,
  outputExt,
  currentStage,
  completedStages,
  showCancel,
  onConvert,
  onDownload,
  onCancel,
}: ConvertActionsProps) {
  const step1Done = completedStages.has("map");
  const step2Done = completedStages.has("ik");
  const step3Done = completedStages.has("pack");

  const activePhase =
    currentStage === "pack"
      ? "3. Exporting"
      : currentStage === "align" || currentStage === "ik"
        ? "2. Solving"
        : "1. Analyzing";

  return (
    <div className="shrink-0 space-y-2 border-t border-white/[0.08] bg-[#13161F] p-3">
      {solving && (
        <div className="space-y-1.5 rounded-lg border border-white/[0.08] bg-[#191D29] px-2.5 py-2">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-mono text-[#5EEAD4]">{activePhase}</span>
            {showCancel && (
              <button
                type="button"
                onClick={onCancel}
                className="font-medium text-[#9CA3AF] underline hover:text-[#F4F5F7]"
              >
                Cancel
              </button>
            )}
          </div>
          <div className="grid grid-cols-3 gap-1">
            <div
              className={`h-1 rounded-full ${
                step1Done
                  ? "bg-[#34D399]"
                  : "animate-pulse bg-[#5EEAD4]"
              }`}
            />
            <div
              className={`h-1 rounded-full ${
                step2Done
                  ? "bg-[#34D399]"
                  : step1Done
                    ? "animate-pulse bg-[#5EEAD4]"
                    : "bg-white/[0.1]"
              }`}
            />
            <div
              className={`h-1 rounded-full ${
                step3Done
                  ? "bg-[#34D399]"
                  : step2Done
                    ? "animate-pulse bg-[#5EEAD4]"
                    : "bg-white/[0.1]"
              }`}
            />
          </div>
        </div>
      )}

      <button
        type="button"
        disabled={!canConvert || !runtimeReady || solving}
        onClick={onConvert}
        className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#5EEAD4] py-2.5 text-sm font-semibold text-[#0A0C11] transition-colors hover:bg-[#99F6E4] disabled:cursor-not-allowed disabled:opacity-45"
      >
        {solving ? (
          <>
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Converting…</span>
          </>
        ) : (
          <>
            <Sparkles className="h-4 w-4" />
            <span>Convert</span>
          </>
        )}
      </button>

      <button
        type="button"
        disabled={!hasResult}
        onClick={onDownload}
        className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/[0.14] bg-[#191D29] py-2 text-xs font-semibold text-[#F4F5F7] transition-colors hover:border-[#5EEAD4]/40 hover:bg-white/[0.06] disabled:cursor-not-allowed disabled:opacity-40"
      >
        <Download className="h-3.5 w-3.5 text-[#5EEAD4]" />
        <span>Download .{outputExt.toUpperCase()}</span>
      </button>
    </div>
  );
}
