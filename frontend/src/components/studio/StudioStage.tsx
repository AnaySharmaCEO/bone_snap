import { Bone, Link2, Pause, Play, RotateCcw, Terminal } from "lucide-react";
import type { RefObject } from "react";
import type { PlaybackState } from "../../three/ScissorStageManager";
import type { StudioViewMode } from "../../types/boneSnap";

interface StudioStageProps {
  viewMode: StudioViewMode;
  setViewMode: (m: StudioViewMode) => void;
  hasAnyRig: boolean;
  hasSource: boolean;
  hasTarget: boolean;
  hasResult: boolean;
  showBones: boolean;
  onToggleBones: (next: boolean) => void;
  onResetView: () => void;
  onOpenMetrics: () => void;
  onLoadSamplePair: () => void;
  playback: PlaybackState;
  speed: 0.5 | 1;
  onTogglePlay: () => void;
  onSeek: (timeSec: number) => void;
  onChangeSpeed: (spd: 0.5 | 1) => void;
  sourcePanelRef: RefObject<HTMLDivElement | null>;
  targetPanelRef: RefObject<HTMLDivElement | null>;
  resultPanelRef: RefObject<HTMLDivElement | null>;
}

function fmtSec(s: number): string {
  if (!Number.isFinite(s) || s < 0) return "0.00s";
  return `${s.toFixed(2)}s`;
}

export function StudioStage({
  viewMode,
  setViewMode,
  hasAnyRig,
  hasSource,
  hasTarget,
  hasResult,
  showBones,
  onToggleBones,
  onResetView,
  onOpenMetrics,
  onLoadSamplePair,
  playback,
  speed,
  onTogglePlay,
  onSeek,
  onChangeSpeed,
  sourcePanelRef,
  targetPanelRef,
  resultPanelRef,
}: StudioStageProps) {
  const showSource = viewMode === "source" || viewMode === "compare";
  const showTarget = viewMode === "target";
  const showResult = viewMode === "result" || viewMode === "compare";

  return (
    <main className="relative flex flex-1 flex-col overflow-hidden studio-stage-well">
      {/* Viewport grid supporting Result, Compare (Source | Result), Source, Target */}
      <div className="relative flex h-full w-full flex-1">
        {/* Source scissor host */}
        <div
          className={
            showSource
              ? viewMode === "compare"
                ? "relative h-full w-1/2 border-r border-white/[0.08]"
                : "relative h-full w-full"
              : "pointer-events-none absolute h-0 w-0 overflow-hidden opacity-0"
          }
        >
          <div ref={sourcePanelRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          {showSource && hasSource && (
            <div className="pointer-events-none absolute bottom-16 left-4 flex items-center gap-2 rounded-full border border-white/[0.08] bg-[#0A0C11]/75 px-2.5 py-1 text-[11px] backdrop-blur-md">
              <span className="h-2 w-2 rounded-full bg-[#FFB454]" />
              <span className="text-[#9CA3AF]">Source</span>
            </div>
          )}
        </div>

        {/* Target scissor host */}
        <div
          className={
            showTarget
              ? "relative h-full w-full"
              : "pointer-events-none absolute h-0 w-0 overflow-hidden opacity-0"
          }
        >
          <div ref={targetPanelRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          {showTarget && hasTarget && (
            <div className="pointer-events-none absolute bottom-16 left-4 flex items-center gap-2 rounded-full border border-white/[0.08] bg-[#0A0C11]/75 px-2.5 py-1 text-[11px] backdrop-blur-md">
              <span className="h-2 w-2 rounded-full bg-[#6AA8FF]" />
              <span className="text-[#9CA3AF]">Target Character</span>
            </div>
          )}
        </div>

        {/* Result scissor host */}
        <div
          className={
            showResult
              ? viewMode === "compare"
                ? "relative h-full w-1/2"
                : "relative h-full w-full"
              : "pointer-events-none absolute h-0 w-0 overflow-hidden opacity-0"
          }
        >
          <div ref={resultPanelRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          {showResult && hasResult && viewMode === "compare" && (
            <div className="pointer-events-none absolute bottom-16 left-4 flex items-center gap-2 rounded-full border border-[#5EEAD4]/30 bg-[#0A0C11]/75 px-2.5 py-1 text-[11px] backdrop-blur-md">
              <span className="h-2 w-2 rounded-full bg-[#5EEAD4]" />
              <span className="text-[#F4F5F7]">Result</span>
            </div>
          )}
        </div>
      </div>

      {/* Empty Stage State */}
      {!hasAnyRig && (
        <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center p-6">
          <div className="pointer-events-auto max-w-md rounded-2xl border border-white/[0.08] bg-[#13161F]/90 p-6 text-center shadow-2xl backdrop-blur-md">
            <h2 className="font-display text-base font-semibold text-[#F4F5F7]">
              3D Stage Ready
            </h2>
            <p className="mt-2 text-sm text-[#9CA3AF]">
              Drop source motion + target character on the left, or load a sample pair
            </p>
            <button
              type="button"
              onClick={onLoadSamplePair}
              className="mt-4 inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0A0C11] hover:bg-[#99F6E4]"
            >
              Load Sample Pair
            </button>
          </div>
        </div>
      )}

      {/* Non-overlapping Top Floating Stage HUD Row */}
      <div className="pointer-events-none absolute top-3.5 right-3.5 left-3.5 z-20 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <div
            role="tablist"
            aria-label="Viewport view mode"
            className="pointer-events-auto flex items-center gap-1 rounded-full border border-white/[0.08] bg-[#13161F]/85 p-1 shadow-lg backdrop-blur-md"
          >
            {(
              [
                { id: "result", label: "Result" },
                { id: "compare", label: "Compare" },
                { id: "source", label: "Source" },
                { id: "target", label: "Target" },
              ] as const
            ).map((tab) => {
              const active = viewMode === tab.id;
              return (
                <button
                  key={tab.id}
                  role="tab"
                  aria-selected={active}
                  type="button"
                  onClick={() => setViewMode(tab.id)}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "bg-[#5EEAD4]/18 text-[#5EEAD4]"
                      : "text-[#9CA3AF] hover:text-[#F4F5F7]"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          {viewMode === "compare" && (
            <div className="flex items-center gap-1 rounded-full border border-[#5EEAD4]/25 bg-[#13161F]/85 px-2.5 py-1 text-[11px] text-[#5EEAD4] backdrop-blur-md">
              <Link2 className="h-3 w-3 shrink-0" />
              <span className="whitespace-nowrap">Linked</span>
            </div>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => onToggleBones(!showBones)}
            className={`pointer-events-auto inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium backdrop-blur-md transition-colors ${
              showBones
                ? "border-[#5EEAD4]/50 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                : "border-white/[0.08] bg-[#13161F]/85 text-[#9CA3AF] hover:text-[#F4F5F7]"
            }`}
          >
            <Bone className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Show bones</span>
          </button>

          <button
            type="button"
            onClick={onResetView}
            className="pointer-events-auto inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-[#13161F]/85 px-2.5 py-1.5 text-xs font-medium text-[#9CA3AF] backdrop-blur-md hover:text-[#F4F5F7]"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Reset view</span>
          </button>

          <button
            type="button"
            onClick={onOpenMetrics}
            className="pointer-events-auto inline-flex items-center gap-1.5 rounded-lg border border-white/[0.08] bg-[#13161F]/85 px-2.5 py-1.5 text-xs font-medium text-[#9CA3AF] backdrop-blur-md hover:text-[#F4F5F7]"
            title="Open Metrics and Python CLI"
          >
            <Terminal className="h-3.5 w-3.5 text-[#5EEAD4]" />
            <span className="hidden md:inline">Metrics &amp; Python</span>
          </button>
        </div>
      </div>

      {/* Bottom Floating Playback Scrub Dock */}
      {hasAnyRig && (
        <div className="pointer-events-none absolute right-4 bottom-3.5 left-4 z-20 flex justify-center">
          <div className="pointer-events-auto flex w-full max-w-md items-center gap-2.5 rounded-full border border-white/[0.08] bg-[#13161F]/85 px-3 py-1.5 shadow-xl backdrop-blur-md">
            <button
              type="button"
              aria-label={playback.playing ? "Pause playback" : "Play animation"}
              disabled={!playback.hasAnimation}
              onClick={onTogglePlay}
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white/[0.08] text-[#F4F5F7] hover:bg-[#5EEAD4]/20 hover:text-[#5EEAD4] disabled:opacity-40"
            >
              {playback.playing ? (
                <Pause className="h-3.5 w-3.5" />
              ) : (
                <Play className="h-3.5 w-3.5" />
              )}
            </button>

            <input
              type="range"
              aria-label="Scrub animation timeline"
              disabled={!playback.hasAnimation || playback.duration <= 0}
              min={0}
              max={Math.max(playback.duration, 0.01)}
              step={0.01}
              value={Math.min(playback.time, Math.max(playback.duration, 0.01))}
              onChange={(e) => onSeek(Number(e.target.value))}
              className="h-1 flex-1 cursor-pointer accent-[#5EEAD4] disabled:opacity-40"
            />

            <span className="shrink-0 font-mono text-[11px] tabular-nums text-[#9CA3AF]">
              {fmtSec(playback.time)} / {fmtSec(playback.duration)}
            </span>

            <button
              type="button"
              onClick={() => onChangeSpeed(speed === 1 ? 0.5 : 1)}
              className="shrink-0 rounded-full border border-white/[0.1] bg-[#191D29] px-2 py-0.5 font-mono text-[11px] tabular-nums text-[#F4F5F7] hover:border-[#5EEAD4]/40 hover:text-[#5EEAD4]"
            >
              {speed}×
            </button>
          </div>
        </div>
      )}
    </main>
  );
}
