import { useEffect, useRef } from "react";
import type { useStudioSession } from "../hooks/useStudioSession";
import { ConvertActions } from "../components/studio/ConvertActions";
import { MetricsDrawer } from "../components/studio/MetricsDrawer";
import { OutputCard } from "../components/studio/OutputCard";
import { SourceTargetCard } from "../components/studio/SourceTargetCard";
import { StudioStage } from "../components/studio/StudioStage";
import { TopBar } from "../components/studio/TopBar";

interface StudioPageProps {
  session: ReturnType<typeof useStudioSession>;
  onNavigate: (path: string) => void;
}

export function StudioPage({ session, onNavigate }: StudioPageProps) {
  const sourcePanelRef = useRef<HTMLDivElement | null>(null);
  const targetPanelRef = useRef<HTMLDivElement | null>(null);
  const resultPanelRef = useRef<HTMLDivElement | null>(null);

  const {
    stage,
    runtime,
    sourceName,
    targetName,
    hasSource,
    hasTarget,
    hasResult,
    resultFormat,
    resolvedOutputExt,
    sourceInspection,
    targetInspection,
    mappingPlan,
    config,
    setConfig,
    viewMode,
    setViewMode,
    showBonesAll,
    handleToggleBonesAll,
    playbackSpeed,
    setPlaybackSpeed,
    solving,
    showCancel,
    handleCancelSolve,
    currentStage,
    completedStages,
    report,
    telemetry,
    pythonCode,
    keepOriginalScale,
    drawerOpen,
    setDrawerOpen,
    playbackBySlot,
    setPlaybackBySlot,
    loadSamplePair,
    handleUploadSource,
    handleUploadTarget,
    handleSelectSourceSample,
    handleSelectTargetSample,
    executeRetarget,
    handleOpenMapperModal,
    downloadResult,
  } = session;

  // Bind the 3 viewport containers to the single shared WebGL scissor stage
  useEffect(() => {
    if (!stage) return;
    const d1 = stage.attachViewport("source", sourcePanelRef.current, {
      onPlaybackChange: (pb) => setPlaybackBySlot((p) => ({ ...p, source: pb })),
    });
    const d2 = stage.attachViewport("target", targetPanelRef.current, {
      onPlaybackChange: (pb) => setPlaybackBySlot((p) => ({ ...p, target: pb })),
    });
    const d3 = stage.attachViewport("result", resultPanelRef.current, {
      onPlaybackChange: (pb) => setPlaybackBySlot((p) => ({ ...p, result: pb })),
    });
    return () => {
      d1();
      d2();
      d3();
    };
  }, [stage, setPlaybackBySlot]);

  const attentionCount = (mappingPlan?.entries ?? []).filter(
    (e) => e.sourceNodeIndex === null || e.confidence < 0.72
  ).length;

  const activePlaybackSlot: "source" | "target" | "result" =
    viewMode === "source"
      ? "source"
      : viewMode === "target"
        ? "target"
        : hasResult
          ? "result"
          : hasSource
            ? "source"
            : "result";

  const activePlayback = playbackBySlot[activePlaybackSlot];

  const handleTogglePlay = () => {
    if (!stage) return;
    const next = !activePlayback.playing;
    if (viewMode === "compare") {
      stage.setPlaying("source", next);
      stage.setPlaying("result", next);
    } else {
      stage.setPlaying(activePlaybackSlot, next);
    }
  };

  const handleSeek = (t: number) => {
    if (!stage) return;
    if (viewMode === "compare") {
      stage.seekTime("result", t);
      const rDur = playbackBySlot.result.duration;
      const sDur = playbackBySlot.source.duration;
      if (rDur > 0 && sDur > 0) {
        stage.seekTime("source", (t / rDur) * sDur);
      }
    } else {
      stage.seekTime(activePlaybackSlot, t);
    }
  };

  return (
    <div className="relative flex min-h-screen flex-col bg-[#0A0C11] text-[#F4F5F7] lg:h-[100dvh] lg:overflow-hidden">
      <TopBar
        runtime={runtime}
        solving={solving}
        hasPair={hasSource && hasTarget}
        attentionCount={attentionCount}
        onNavigateHome={() => onNavigate("/")}
        onOpenMapper={() => void handleOpenMapperModal()}
        onSwitchDebugView={() => onNavigate("/app?ui=debug")}
      />

      <div className="relative flex min-h-0 flex-1 flex-col lg:flex-row">
        {/* Left Inspector Rail (320px fixed on desktop, pinned bottom CTAs) */}
        <aside className="relative z-20 flex w-full shrink-0 flex-col border-b border-white/[0.08] bg-[#13161F] lg:w-[320px] lg:border-r lg:border-b-0">
          <div className="flex-1 space-y-3 overflow-y-auto p-3">
            <SourceTargetCard
              sourceName={sourceName}
              targetName={targetName}
              hasSource={hasSource}
              hasTarget={hasTarget}
              sourceInspection={sourceInspection}
              targetInspection={targetInspection}
              normalizeScaleEnabled={config.normalize_scale}
              activeClipIndex={playbackBySlot.source.activeClipIndex}
              onUploadSource={(f) => void handleUploadSource(f)}
              onUploadTarget={(f) => void handleUploadTarget(f)}
              onSelectSourceSample={(url) => void handleSelectSourceSample(url)}
              onSelectTargetSample={(url) => void handleSelectTargetSample(url)}
              onSelectClip={(idx) => stage?.selectClip("source", idx)}
              onKeepOriginalScale={keepOriginalScale}
            />

            <OutputCard
              config={config}
              resolvedFormat={resolvedOutputExt}
              setConfig={setConfig}
              onOpenMetrics={() => setDrawerOpen(true)}
            />
          </div>

          <ConvertActions
            canConvert={hasSource && hasTarget}
            solving={solving}
            runtimeReady={runtime.ready}
            hasResult={hasResult}
            outputExt={hasResult ? resultFormat : resolvedOutputExt}
            currentStage={currentStage}
            completedStages={completedStages}
            showCancel={showCancel}
            onConvert={() => void executeRetarget(false)}
            onDownload={downloadResult}
            onCancel={handleCancelSolve}
          />
        </aside>

        {/* Main 3D Stage (>=70% width) */}
        <div className="relative flex min-h-[460px] flex-1 lg:min-h-0">
          <StudioStage
            viewMode={viewMode}
            setViewMode={setViewMode}
            hasAnyRig={hasSource || hasTarget || hasResult}
            hasSource={hasSource}
            hasTarget={hasTarget}
            hasResult={hasResult}
            showBones={showBonesAll}
            onToggleBones={handleToggleBonesAll}
            onResetView={() => stage?.resetCamera()}
            onOpenMetrics={() => setDrawerOpen(true)}
            onLoadSamplePair={() => void loadSamplePair({ useFbxDemo: true })}
            playback={activePlayback}
            speed={playbackSpeed}
            onTogglePlay={handleTogglePlay}
            onSeek={handleSeek}
            onChangeSpeed={setPlaybackSpeed}
            sourcePanelRef={sourcePanelRef}
            targetPanelRef={targetPanelRef}
            resultPanelRef={resultPanelRef}
          />
        </div>
      </div>

      <MetricsDrawer
        open={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        runtime={runtime}
        sourceInspection={sourceInspection}
        targetInspection={targetInspection}
        report={report}
        telemetry={telemetry}
        pythonCode={pythonCode}
      />
    </div>
  );
}
