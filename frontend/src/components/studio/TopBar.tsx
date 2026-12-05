import { SlidersHorizontal } from "lucide-react";
import type { StudioStatus } from "../../hooks/conversionState";

interface TopBarProps {
  studioStatus: StudioStatus;
  statusDetail: string;
  canOpenMapper: boolean;
  attentionCount: number;
  isConverting: boolean;
  onNavigateHome: () => void;
  onOpenMapper: () => void;
}

export function TopBar({
  studioStatus,
  statusDetail,
  canOpenMapper,
  attentionCount,
  isConverting,
  onNavigateHome,
  onOpenMapper,
}: TopBarProps) {
  let dotClass = "bg-[#5EEAD4]";
  let statusText = "Ready";
  let textClass = "text-[#EDEFF4]";

  if (studioStatus === "converting") {
    dotClass = "bg-[#5EEAD4] animate-pulse motion-reduce:animate-none";
    statusText = "Converting";
  } else if (studioStatus === "error") {
    dotClass = "bg-[#FF8A8A]";
    statusText = "Error";
    textClass = "text-[#FF8A8A]";
  } else if (studioStatus === "loading-engine") {
    dotClass = "bg-[#8791A3]";
    statusText = "Loading Python…";
    textClass = "text-[#98A2B3]";
  }

  return (
    <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#1B2030] bg-[#0D1016] px-4">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onNavigateHome}
          className="flex items-center gap-2 rounded-lg text-left transition-opacity hover:opacity-85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4]"
          aria-label="bone-snap home"
        >
          <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            aria-hidden="true"
            className="shrink-0"
          >
            <line
              x1="6"
              y1="6"
              x2="18"
              y2="18"
              stroke="#5EEAD4"
              strokeWidth="2.4"
              strokeLinecap="round"
            />
            <circle cx="6" cy="6" r="3" fill="#FFB454" />
            <circle cx="18" cy="18" r="3" fill="#5EEAD4" />
          </svg>
          <span className="font-display text-sm font-semibold tracking-tight text-[#EDEFF4]">
            bone-snap
          </span>
        </button>

        <span className="hidden text-xs text-[#98A2B3] sm:inline-block">
          Automatic 3D Motion Retargeter
        </span>
      </div>

      <div className="flex items-center gap-2.5">
        {/* Live Status Pill */}
        <div
          className="flex items-center gap-2 rounded-full border border-[#232938] bg-[#11141B] px-3 py-1"
          title={statusDetail}
        >
          <span className={`h-2 w-2 rounded-full ${dotClass}`} />
          <span className={`text-xs font-medium ${textClass}`}>{statusText}</span>
        </div>

        {/* Manual Bone Mapper Trigger */}
        <button
          type="button"
          disabled={!canOpenMapper || isConverting}
          onClick={onOpenMapper}
          title={isConverting ? "Available when conversion finishes" : undefined}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#2A3140] bg-[#11141B] px-3 py-1.5 text-xs font-medium text-[#EDEFF4] transition-colors hover:border-[#3A4356] hover:bg-[#191D29] disabled:cursor-not-allowed disabled:opacity-40 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4]"
        >
          <SlidersHorizontal className="h-3.5 w-3.5 text-[#5EEAD4]" />
          <span>Map bones</span>
          {attentionCount > 0 && canOpenMapper && (
            <span className="rounded-full bg-[#FFB454]/20 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#FFB454]">
              {attentionCount}
            </span>
          )}
        </button>
      </div>
    </header>
  );
}
