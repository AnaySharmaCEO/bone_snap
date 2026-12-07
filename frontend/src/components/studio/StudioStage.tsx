import {
  ChevronRight,
  Link2,
  Maximize2,
  Pause,
  Play,
  Share2,
} from "lucide-react";
import type { RefObject } from "react";
import type {
  ConversionErrorState,
  ConversionProgressState,
} from "../../hooks/conversionState";
import type { PlaybackState } from "../../three/ScissorStageManager";
import type { StudioViewMode } from "../../types/boneSnap";
import { ConversionOverlay } from "./ConversionOverlay";

interface StudioStageProps {
  viewMode: StudioViewMode;
  setViewMode: (m: StudioViewMode) => void;
  hasAnyRig: boolean;
  hasSource: boolean;
  hasTarget: boolean;
  hasResult: boolean;
  sourceName: string | null;
  targetName: string | null;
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
  stageContainerRef: RefObject<HTMLDivElement | null>;
  isConverting: boolean;
  conversionState: ConversionProgressState | null;
  conversionError: ConversionErrorState | null;
  prefersReducedMotion: boolean;
  footLockIk: boolean;
  onRetryConvert: () => void;
  onOpenMapper: () => void;
  onDismissError: () => void;
}

function fmtSec(s: number): string {
  if (!Number.isFinite(s) || s < 0) return "0.0s";
  return `${s.toFixed(1)}s`;
}

function fileStemShort(name: string | null): string {
  if (!name) return "";
  const idx = name.lastIndexOf(".");
  return idx > 0 ? name.slice(0, idx) : name;
}

export function StudioStage({
  viewMode,
  setViewMode,
  hasAnyRig,
  hasSource,
  hasTarget,
  hasResult,
  sourceName,
  targetName,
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
  stageContainerRef,
  isConverting,
  conversionState,
  conversionError,
  prefersReducedMotion,
  footLockIk,
  onRetryConvert,
  onOpenMapper,
  onDismissError,
}: StudioStageProps) {
  const overlayVisible = isConverting || conversionError !== null;
  const showSource = viewMode === "source" || viewMode === "compare";
  const showTarget = viewMode === "target";
  const showResult = viewMode === "result" || viewMode === "compare";

  const pairChipLabel =
    sourceName && targetName
      ? `${fileStemShort(sourceName)} → ${fileStemShort(targetName)}`
      : sourceName
        ? fileStemShort(sourceName)
        : targetName
          ? fileStemShort(targetName)
          : null;

  const lockHint = isConverting ? "Available when conversion finishes" : undefined;

  return (
    <main
      ref={stageContainerRef}
      tabIndex={-1}
      className="relative flex flex-1 flex-col overflow-hidden studio-dotted-stage outline-none"
    >
      {/* Viewport grid supporting Result, Compare (Source | Result), Source, Target */}
      <div
        className={`relative flex h-full w-full flex-1 transition-opacity ${
          overlayVisible ? "pointer-events-none opacity-0" : "opacity-100"
        }`}
      >
        {/* Source scissor host */}
        <div
          className={
            showSource
              ? viewMode === "compare"
                ? "relative h-full w-1/2 border-r border-[#1B2030]"
                : "relative h-full w-full"
              : "pointer-events-none absolute h-0 w-0 overflow-hidden opacity-0"
          }
        >
          <div
            ref={sourcePanelRef}
            className="h-full w-full cursor-grab active:cursor-grabbing"
          />
          {showSource && hasSource && viewMode === "compare" && (
            <div className="pointer-events-none absolute top-4 left-4 flex items-center gap-2 rounded-full border border-[#FFB454]/30 bg-[#0A0C11]/80 px-2.5 py-1 text-[11px] backdrop-blur-md">
              <span className="h-2 w-2 rounded-full bg-[#FFB454]" />
              <span className="font-medium text-[#FFB454]">Source motion</span>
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
          <div
            ref={targetPanelRef}
            className="h-full w-full cursor-grab active:cursor-grabbing"
          />
          {showTarget && hasTarget && (
            <div className="pointer-events-none absolute top-4 left-4 flex items-center gap-2 rounded-full border border-[#6AA8FF]/30 bg-[#0A0C11]/80 px-2.5 py-1 text-[11px] backdrop-blur-md">
              <span className="h-2 w-2 rounded-full bg-[#6AA8FF]" />
              <span className="font-medium text-[#EDEFF4]">Target character</span>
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
          <div
            ref={resultPanelRef}
            className="h-full w-full cursor-grab active:cursor-grabbing"
          />
          {showResult && hasResult && viewMode === "compare" && (
            <div className="pointer-events-none absolute top-4 left-4 flex items-center gap-2 rounded-full border border-[#5EEAD4]/30 bg-[#0A0C11]/80 px-2.5 py-1 text-[11px] backdrop-blur-md">
              <span className="h-2 w-2 rounded-full bg-[#5EEAD4]" />
              <span className="font-medium text-[#5EEAD4]">Retargeted result</span>
            </div>
          )}
        </div>
      </div>

      {/* Empty Stage State */}
      {!hasAnyRig && !overlayVisible && (
        <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center p-6">
          <div className="pointer-events-auto max-w-md rounded-2xl border border-[#232938] bg-[#11141B]/95 p-6 text-center shadow-2xl backdrop-blur-md">
            <h2 className="font-display text-base font-semibold text-[#EDEFF4]">
              3D stage ready
            </h2>
            <p className="mt-2 text-sm text-[#98A2B3]">
              Drop a motion source and target character on the left, or load a sample pair.
            </p>
            <button
              type="button"
              onClick={onLoadSamplePair}
              className="mt-4 inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0A0C11] hover:bg-[#99F6E4] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4]"
            >
              Load sample pair
            </button>
          </div>
        </div>
      )}

      {/* Converting / Error Overlay */}
      {overlayVisible && (
        <ConversionOverlay
          conversionState={conversionState}
          conversionError={conversionError}
          footLockIk={footLockIk}
          prefersReducedMotion={prefersReducedMotion}
          onRetry={onRetryConvert}
          onOpenMapper={onOpenMapper}
          onDismissError={onDismissError}
        />
      )}

      {/* Top Floating Stage HUD Row (above overlay so layout stays locked & visible) */}
      <div className="pointer-events-none absolute top-3.5 right-3.5 left-3.5 z-40 flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {pairChipLabel && (viewMode !== "compare" || overlayVisible) && (
            <div className="flex items-center gap-2 rounded-full border border-[#232938] bg-[#11141B]/90 px-3 py-1 text-xs backdrop-blur-md">
              <span
                className={`h-2 w-2 rounded-full ${
                  hasResult || isConverting ? "bg-[#5EEAD4]" : "bg-[#FFB454]"
                }`}
              />
              <span className="max-w-[260px] truncate font-medium text-[#EDEFF4]">
                {pairChipLabel}
              </span>
            </div>
          )}

          {viewMode === "compare" && !overlayVisible && (
            <div className="ml-2 flex items-center gap-1 rounded-full border border-[#5EEAD4]/25 bg-[#11141B]/90 px-2.5 py-1 text-[11px] text-[#5EEAD4] backdrop-blur-md">
              <Link2 className="h-3 w-3 shrink-0" />
              <span className="whitespace-nowrap">Linked</span>
            </div>
          )}
        </div>

        <div
          inert={isConverting ? true : undefined}
          className={`flex items-center gap-1.5 transition-opacity ${
            isConverting ? "opacity-40" : ""
          }`}
          title={lockHint}
        >
          <div
            role="tablist"
            aria-label="Viewport view mode"
            className="pointer-events-auto flex items-center gap-0.5 rounded-lg border border-[#232938] bg-[#11141B]/90 p-0.5 shadow-lg backdrop-blur-md"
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
                  disabled={isConverting}
                  title={lockHint}
                  onClick={() => setViewMode(tab.id)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-[#5EEAD4] ${
                    active
                      ? "bg-[#EDEFF4] text-[#0A0C11]"
                      : "text-[#98A2B3] hover:text-[#EDEFF4]"
                  }`}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            disabled={isConverting}
            onClick={() => onToggleBones(!showBones)}
            aria-label={showBones ? "Hide bones" : "Show bones"}
            title={lockHint ?? (showBones ? "Hide bones" : "Show bones")}
            className={`pointer-events-auto inline-flex h-8 w-8 items-center justify-center rounded-lg border backdrop-blur-md transition-colors disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-[#5EEAD4] ${
              showBones
                ? "border-[#5EEAD4]/55 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                : "border-[#232938] bg-[#11141B]/90 text-[#98A2B3] hover:text-[#EDEFF4]"
            }`}
          >
            <Share2 className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            disabled={isConverting}
            onClick={onResetView}
            aria-label="Reset camera view"
            title={lockHint ?? "Reset camera view"}
            className="pointer-events-auto inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[#232938] bg-[#11141B]/90 text-[#98A2B3] backdrop-blur-md transition-colors hover:text-[#EDEFF4] disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-[#5EEAD4]"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Bottom Floating Playback Scrub Dock */}
      {hasAnyRig && (
        <div
          inert={isConverting ? true : undefined}
          title={lockHint}
          className={`pointer-events-none absolute right-4 bottom-3.5 left-4 z-40 flex justify-center transition-opacity ${
            isConverting ? "opacity-40" : ""
          }`}
        >
          <div className="pointer-events-auto flex w-full max-w-[360px] items-center gap-2.5 rounded-full border border-[#232938] bg-[#11141B]/90 px-3 py-1.5 shadow-xl backdrop-blur-md">
            <button
              type="button"
              aria-label={playback.playing ? "Pause playback" : "Play animation"}
              disabled={isConverting || !playback.hasAnimation}
              onClick={onTogglePlay}
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#5EEAD4] text-[#0A0C11] transition-colors hover:bg-[#99F6E4] disabled:cursor-not-allowed disabled:opacity-50"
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
              disabled={isConverting || !playback.hasAnimation || playback.duration <= 0}
              min={0}
              max={Math.max(playback.duration, 0.01)}
              step={0.01}
              value={Math.min(playback.time, Math.max(playback.duration, 0.01))}
              onChange={(e) => onSeek(Number(e.target.value))}
              className="h-1 flex-1 cursor-pointer accent-[#5EEAD4] disabled:cursor-not-allowed disabled:opacity-50"
            />

            <span className="shrink-0 font-mono text-[11px] tabular-nums text-[#98A2B3]">
              {fmtSec(playback.time)} / {fmtSec(playback.duration)}
            </span>

            <div className="flex shrink-0 items-center gap-0.5 font-mono text-[11px]">
              <button
                type="button"
                disabled={isConverting}
                onClick={() => onChangeSpeed(0.5)}
                className={`rounded px-1.5 py-0.5 tabular-nums transition-colors disabled:cursor-not-allowed ${
                  speed === 0.5
                    ? "bg-[#232938] text-[#EDEFF4]"
                    : "text-[#8791A3] hover:text-[#EDEFF4]"
                }`}
              >
                0.5×
              </button>
              <button
                type="button"
                disabled={isConverting}
                onClick={() => onChangeSpeed(1)}
                className={`rounded px-1.5 py-0.5 tabular-nums transition-colors disabled:cursor-not-allowed ${
                  speed === 1
                    ? "bg-[#232938] text-[#EDEFF4]"
                    : "text-[#8791A3] hover:text-[#EDEFF4]"
                }`}
              >
                1×
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Bottom-Right Metrics & Python Drawer Chip */}
      <button
        type="button"
        disabled={isConverting}
        onClick={onOpenMetrics}
        title={lockHint ?? "Open Metrics & Python"}
        className={`pointer-events-auto absolute right-4 bottom-4 z-40 inline-flex items-center gap-1 rounded-lg border border-[#232938] bg-[#11141B]/90 px-3 py-1.5 text-xs font-medium text-[#98A2B3] backdrop-blur-md transition-colors hover:border-[#2A3140] hover:text-[#EDEFF4] disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-[#5EEAD4] ${
          isConverting ? "opacity-40" : ""
        }`}
      >
        <span>Metrics &amp; Python</span>
        <ChevronRight className="h-3.5 w-3.5" />
      </button>
    </main>
  );
}
