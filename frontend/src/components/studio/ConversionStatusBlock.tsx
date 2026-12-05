import type { RefObject } from "react";
import type { ConversionProgressState } from "../../hooks/conversionState";

interface ConversionStatusBlockProps {
  conversionState: ConversionProgressState;
  cancelBtnRef: RefObject<HTMLButtonElement | null>;
  onCancel: () => void;
}

export function ConversionStatusBlock({
  conversionState,
  cancelBtnRef,
  onCancel,
}: ConversionStatusBlockProps) {
  const step = conversionState.step;
  const stepIdx = step === "scanning" ? 1 : step === "matching" ? 2 : 3;

  return (
    <div
      className="rounded-xl border border-[#5EEAD4]/55 bg-[#11141B] p-3 shadow-lg"
      role="region"
      aria-label="Conversion progress"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-[#232938] border-t-[#5EEAD4] motion-reduce:animate-none"
          />
          <span className="text-xs font-semibold text-[#5EEAD4]">
            Converting…
          </span>
        </div>

        <button
          ref={cancelBtnRef}
          type="button"
          onClick={onCancel}
          className="rounded px-1.5 py-0.5 text-xs font-medium text-[#98A2B3] transition-colors hover:text-[#EDEFF4] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4]"
        >
          Cancel
        </button>
      </div>

      {/* 3-segment progress bar */}
      <div className="mt-2.5 grid grid-cols-3 gap-1.5" aria-hidden="true">
        <div className="h-1 rounded-full bg-[#5EEAD4]" />
        <div
          className={`h-1 rounded-full transition-colors ${
            stepIdx >= 2 ? "bg-[#5EEAD4]" : "bg-[#1B2030]"
          }`}
        />
        <div
          className={`h-1 rounded-full transition-colors ${
            stepIdx >= 3 ? "bg-[#5EEAD4]" : "bg-[#1B2030]"
          }`}
        />
      </div>

      <div className="mt-2 flex items-center justify-between font-mono text-[11px]">
        <span className={stepIdx === 1 ? "font-semibold text-[#5EEAD4]" : "text-[#98A2B3]"}>
          {stepIdx > 1 ? "Scanning ✓" : "Scanning"}
        </span>
        <span
          className={
            stepIdx === 2
              ? "font-semibold text-[#5EEAD4]"
              : stepIdx > 2
                ? "text-[#98A2B3]"
                : "text-[#8791A3]"
          }
        >
          {stepIdx > 2 ? "Matching ✓" : "Matching"}
        </span>
        <span className={stepIdx === 3 ? "font-semibold text-[#5EEAD4]" : "text-[#8791A3]"}>
          Baking
        </span>
      </div>
    </div>
  );
}
