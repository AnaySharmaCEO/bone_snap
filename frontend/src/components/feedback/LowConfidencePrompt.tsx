import { AlertTriangle, GitBranch, X } from "lucide-react";
import type { MappingPlan } from "../../types/boneSnap";

interface LowConfidencePromptProps {
  open: boolean;
  confidence: number;
  plan: MappingPlan | null;
  onMapManually: () => void;
  onContinueAnyway: () => void;
  onDismiss: () => void;
}

export function LowConfidencePrompt({
  open,
  confidence,
  plan,
  onMapManually,
  onContinueAnyway,
  onDismiss,
}: LowConfidencePromptProps) {
  if (!open) return null;
  const pct = Math.round(confidence * 100);
  const reasons = plan?.reviewReasons ?? [];

  return (
    <div
      className="fixed inset-0 z-[50] flex items-center justify-center bg-black/65 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="low-conf-title"
    >
      <div className="w-full max-w-md rounded-2xl border border-[#FBBF24]/35 bg-[#191D29] p-5 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#FBBF24]/15 text-[#FBBF24]">
              <AlertTriangle className="h-5 w-5" />
            </div>
            <div>
              <h2
                id="low-conf-title"
                className="font-display text-base font-semibold text-[#F4F5F7]"
              >
                Low Automatic Bone Match ({pct}%)
              </h2>
              <p className="text-xs text-[#9CA3AF]">
                Strict safety threshold paused conversion
              </p>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close low confidence prompt"
            onClick={onDismiss}
            className="rounded-lg p-1.5 text-[#6B7280] hover:bg-white/[0.06] hover:text-[#F4F5F7]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="mt-3.5 text-sm leading-relaxed text-[#9CA3AF]">
          Only <span className="font-mono font-semibold tabular-nums text-[#FBBF24]">{pct}%</span>{" "}
          of bones could be matched automatically. You can review the correspondence in 3D or
          continue best-effort.
        </p>

        {reasons.length > 0 && (
          <ul className="mt-3 space-y-1 rounded-lg border border-white/[0.08] bg-[#13161F] px-3 py-2 text-xs text-[#9CA3AF]">
            {reasons.slice(0, 3).map((r, i) => (
              <li key={i} className="truncate" title={r}>
                • {r}
              </li>
            ))}
          </ul>
        )}

        <div className="mt-5 flex flex-wrap items-center justify-end gap-2">
          <button
            type="button"
            onClick={onContinueAnyway}
            className="rounded-lg border border-white/[0.12] bg-white/[0.04] px-3.5 py-2 text-xs font-medium text-[#F4F5F7] hover:bg-white/[0.08]"
          >
            Continue Anyway
          </button>
          <button
            type="button"
            onClick={onMapManually}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0A0C11] hover:bg-[#99F6E4]"
          >
            <GitBranch className="h-3.5 w-3.5" />
            Map Bones Manually
          </button>
        </div>
      </div>
    </div>
  );
}
