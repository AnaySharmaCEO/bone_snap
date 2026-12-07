import { AlertTriangle, X } from "lucide-react";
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
      <div className="w-full max-w-md rounded-2xl border border-[#2A3140] bg-[#11141B] p-5 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-[#FF8A8A]/30 bg-[#FF8A8A]/10 text-[#FF8A8A]">
              <AlertTriangle className="h-4.5 w-4.5" />
            </div>
            <div>
              <h2
                id="low-conf-title"
                className="font-display text-base font-semibold text-[#EDEFF4]"
              >
                We couldn&apos;t safely match this rig
              </h2>
              <p className="mt-0.5 font-mono text-[11px] text-[#8791A3]">
                Automatic confidence: {pct}%
              </p>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close prompt"
            onClick={onDismiss}
            className="rounded-lg p-1.5 text-[#8791A3] hover:bg-white/[0.06] hover:text-[#EDEFF4]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="mt-3.5 text-sm leading-relaxed text-[#98A2B3]">
          This skeleton looks unusual or uses unfamiliar joint names, so automatic matching is
          unsure about several bones. Map them by hand or preview a best-effort result.
        </p>

        {reasons.length > 0 && (
          <ul className="mt-3 space-y-1 rounded-lg border border-[#1B2030] bg-[#0D1016] px-3 py-2 text-xs text-[#98A2B3]">
            {reasons.slice(0, 3).map((r, i) => (
              <li key={i} className="truncate" title={r}>
                • {r}
              </li>
            ))}
          </ul>
        )}

        <div className="mt-5 flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={onMapManually}
            className="inline-flex min-h-[40px] items-center justify-center rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#04201C] hover:bg-[#7DF3E0]"
          >
            Open 3D Bone Mapper
          </button>
          <button
            type="button"
            onClick={onContinueAnyway}
            className="inline-flex min-h-[40px] items-center justify-center rounded-xl border border-[#2A3140] bg-transparent px-4 py-2 text-xs font-medium text-[#EDEFF4] hover:border-[#4A5368]"
          >
            Preview best-effort
          </button>
        </div>
      </div>
    </div>
  );
}
