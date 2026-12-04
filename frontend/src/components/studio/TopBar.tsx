import { GitBranch, SlidersHorizontal } from "lucide-react";
import type { RuntimeStatus } from "../../types/boneSnap";

interface TopBarProps {
  runtime: RuntimeStatus;
  solving: boolean;
  hasPair: boolean;
  attentionCount: number;
  onNavigateHome: () => void;
  onOpenMapper: () => void;
  onSwitchDebugView: () => void;
}

export function TopBar({
  runtime,
  solving,
  hasPair,
  attentionCount,
  onNavigateHome,
  onOpenMapper,
  onSwitchDebugView,
}: TopBarProps) {
  let statusDot = "bg-[#FBBF24] animate-pulse";
  let statusLabel = "Loading Python…";
  if (runtime.detail.toLowerCase().includes("failed")) {
    statusDot = "bg-[#F87171]";
    statusLabel = "Error";
  } else if (solving) {
    statusDot = "bg-[#5EEAD4] animate-ping";
    statusLabel = "Converting";
  } else if (runtime.ready) {
    statusDot = "bg-[#34D399]";
    statusLabel = "Ready";
  }

  return (
    <header className="z-20 flex h-14 shrink-0 items-center justify-between border-b border-white/[0.08] bg-[#0A0C11] px-4">
      <div className="flex items-center gap-3">
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            onNavigateHome();
          }}
          className="flex items-center gap-2 text-[#F4F5F7]"
        >
          <span className="flex h-7 w-7 items-center justify-center rounded-lg border border-[#5EEAD4]/35 bg-[#5EEAD4]/12 font-display text-xs font-bold text-[#5EEAD4]">
            B
          </span>
          <span className="font-display text-sm font-bold tracking-tight">bone-snap</span>
        </a>
        <span className="hidden rounded-full border border-white/[0.08] bg-[#13161F] px-2.5 py-0.5 text-[11px] text-[#9CA3AF] sm:inline-block">
          Private · Local Python
        </span>
      </div>

      <div className="flex items-center gap-2 sm:gap-2.5">
        <div
          className="flex items-center gap-2 rounded-full border border-white/[0.08] bg-[#13161F] px-2.5 py-1 text-xs"
          title={runtime.detail}
        >
          <span className={`h-2 w-2 rounded-full ${statusDot}`} />
          <span className="font-mono text-[11px] text-[#9CA3AF]">{statusLabel}</span>
        </div>

        <button
          type="button"
          disabled={!hasPair}
          onClick={onOpenMapper}
          className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.12] bg-[#13161F] px-3 py-1.5 text-xs font-medium text-[#F4F5F7] transition-colors hover:border-[#5EEAD4]/40 hover:bg-[#191D29] disabled:cursor-not-allowed disabled:opacity-45"
        >
          <GitBranch className="h-3.5 w-3.5 text-[#5EEAD4]" />
          <span>Map bones</span>
          {attentionCount > 0 && (
            <span className="rounded-full bg-[#FBBF24]/20 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-[#FBBF24]">
              {attentionCount}
            </span>
          )}
        </button>

        <button
          type="button"
          onClick={onSwitchDebugView}
          className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] px-2.5 py-1.5 text-xs text-[#9CA3AF] transition-colors hover:border-white/[0.16] hover:text-[#F4F5F7]"
          title="Switch to engineering debug 3-viewport layout"
        >
          <SlidersHorizontal className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Debug view</span>
        </button>
      </div>
    </header>
  );
}
