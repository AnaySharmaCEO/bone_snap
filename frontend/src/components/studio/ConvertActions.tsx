import type { RefObject } from "react";
import type { ConversionProgressState } from "../../hooks/conversionState";
import { ConversionStatusBlock } from "./ConversionStatusBlock";

interface ConvertActionsProps {
  canConvert: boolean;
  isConverting: boolean;
  runtimeReady: boolean;
  hasResult: boolean;
  outputExt: "glb" | "fbx";
  conversionState: ConversionProgressState | null;
  cancelBtnRef: RefObject<HTMLButtonElement | null>;
  downloadBtnRef: RefObject<HTMLButtonElement | null>;
  onConvert: () => void;
  onDownload: () => void;
  onCancel: () => void;
}

export function ConvertActions({
  canConvert,
  isConverting,
  runtimeReady,
  hasResult,
  outputExt,
  conversionState,
  cancelBtnRef,
  downloadBtnRef,
  onConvert,
  onDownload,
  onCancel,
}: ConvertActionsProps) {
  return (
    <div className="shrink-0 space-y-2 border-t border-[#1B2030] bg-[#0D1016] p-3">
      {isConverting ? (
        <ConversionStatusBlock
          conversionState={conversionState ?? { step: "scanning" }}
          cancelBtnRef={cancelBtnRef}
          onCancel={onCancel}
        />
      ) : (
        <button
          type="button"
          disabled={!canConvert || !runtimeReady}
          onClick={onConvert}
          className="flex w-full items-center justify-center rounded-xl bg-[#5EEAD4] py-2.5 text-sm font-semibold text-[#0A0C11] transition-colors hover:bg-[#99F6E4] disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4]"
        >
          Convert Animation
        </button>
      )}

      <button
        ref={downloadBtnRef}
        type="button"
        disabled={!hasResult || isConverting}
        onClick={onDownload}
        className="flex w-full items-center justify-center rounded-xl border border-[#232938] bg-[#11141B] py-2 text-xs font-semibold uppercase text-[#EDEFF4] transition-colors hover:border-[#5EEAD4]/50 hover:text-[#5EEAD4] disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4]"
      >
        Download .{outputExt.toUpperCase()}
      </button>
    </div>
  );
}
