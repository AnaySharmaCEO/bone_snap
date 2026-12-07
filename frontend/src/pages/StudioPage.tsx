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
    studioStatus,
    isConverting,
    conversionState,
    conversionError,
    dismissConversionError,
    prefersReducedMotion,
    cancelBtnRef,
    downloadBtnRef,
    stageContainerRef,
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
    handleCancelSolve,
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
    stage?.setPlaying(activePlaybackSlot, !activePlayback.playing);
  };

  const handleSeek = (t: number) => {
    stage?.seekTime(activePlaybackSlot, t);
  };

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-[#0A0C11] text-[#EDEFF4]">
      <TopBar
        studioStatus={studioStatus}
        statusDetail={runtime.detail}
        canOpenMapper={hasSource && hasTarget}
        attentionCount={attentionCount}
        isConverting={isConverting}
        onNavigateHome={() => onNavigate("/")}
        onOpenMapper={() => void handleOpenMapperModal()}
      />

      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        {/* Left Inspector Rail (compact 3-step cards) */}
        <aside className="flex w-full shrink-0 flex-col border-b border-[#1B2030] bg-[#0D1016] lg:w-[310px] lg:border-r lg:border-b-0">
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
              disabled={isConverting}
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
              disabled={isConverting}
            />
          </div>

          <ConvertActions
            canConvert={hasSource && hasTarget}
            isConverting={isConverting}
            runtimeReady={runtime.ready}
            hasResult={hasResult}
            outputExt={hasResult ? resultFormat : resolvedOutputExt}
            conversionState={conversionState}
            cancelBtnRef={cancelBtnRef}
            downloadBtnRef={downloadBtnRef}
            onConvert={() => void executeRetarget(false)}
            onDownload={downloadResult}
            onCancel={handleCancelSolve}
          />
        </aside>

        {/* Main 3D Stage */}
        <div className="relative flex min-h-[460px] flex-1 lg:min-h-0">
          <StudioStage
            viewMode={viewMode}
            setViewMode={setViewMode}
            hasAnyRig={hasSource || hasTarget || hasResult}
            hasSource={hasSource}
            hasTarget={hasTarget}
            hasResult={hasResult}
            sourceName={sourceName}
            targetName={targetName}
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
            stageContainerRef={stageContainerRef}
            isConverting={isConverting}
            conversionState={conversionState}
            conversionError={conversionError}
            prefersReducedMotion={prefersReducedMotion}
            footLockIk={config.ik_foot_lock}
            onRetryConvert={() => void executeRetarget(false)}
            onOpenMapper={() => void handleOpenMapperModal()}
            onDismissError={dismissConversionError}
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
