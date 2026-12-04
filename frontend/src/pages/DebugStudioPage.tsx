import {
  Axis3d,
  Bone,
  CheckCircle2,
  Download,
  FileUp,
  GitCompareArrows,
  LayoutTemplate,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
  Wrench,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { ConversionTheater } from "../components/ConversionTheater";
import { DiagnosticsDrawer } from "../components/DiagnosticsDrawer";
import type { useStudioSession } from "../hooks/useStudioSession";
import { SOURCE_SAMPLES, TARGET_SAMPLES } from "../samples";
import type { ViewportId } from "../three/ScissorStageManager";

interface DebugStudioPageProps {
  session: ReturnType<typeof useStudioSession>;
  onNavigate: (path: string) => void;
}

export function DebugStudioPage({ session, onNavigate }: DebugStudioPageProps) {
  const sourcePanelRef = useRef<HTMLDivElement | null>(null);
  const targetPanelRef = useRef<HTMLDivElement | null>(null);
  const resultPanelRef = useRef<HTMLDivElement | null>(null);
  const [dragOverSlot, setDragOverSlot] = useState<"source" | "target" | null>(null);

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
    mappingOverrides,
    config,
    setConfig,
    solving,
    currentStage,
    completedStages,
    stagePayloads,
    report,
    telemetry,
    pythonCode,
    playbackBySlot,
    setPlaybackBySlot,
    helpersBySlot,
    toggleSlotHelper,
    handleUploadSource,
    handleUploadTarget,
    handleSelectSourceSample,
    handleSelectTargetSample,
    executeRetarget,
    handleOpenMapperModal,
    downloadResult,
  } = session;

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

  const renderHeroCard = (
    id: Exclude<ViewportId, "modal">,
    title: string,
    subtitle: string,
    accentClass: string,
    panelRef: React.RefObject<HTMLDivElement | null>,
    extraBadge?: string
  ) => {
    const pb = playbackBySlot[id];
    const h = helpersBySlot[id];
    const droppable = id === "source" || id === "target";
    const isDragged = dragOverSlot === id;

    return (
      <div
        onDragOver={
          droppable
            ? (e) => {
                e.preventDefault();
                setDragOverSlot(id);
              }
            : undefined
        }
        onDragLeave={droppable ? () => setDragOverSlot(null) : undefined}
        onDrop={
          droppable
            ? (e) => {
                e.preventDefault();
                setDragOverSlot(null);
                const f = e.dataTransfer.files?.[0];
                if (!f) return;
                if (id === "source") void handleUploadSource(f);
                else void handleUploadTarget(f);
              }
            : undefined
        }
        className={`relative flex flex-col overflow-hidden rounded-2xl border transition-colors ${
          isDragged
            ? "border-cyan-400 bg-cyan-500/10"
            : id === "result"
              ? "border-emerald-500/30"
              : "border-slate-800/90"
        }`}
      >
        <div className="relative z-20 flex items-center justify-between gap-2 border-b border-slate-800/80 bg-[#0d1320]/95 px-3.5 py-2.5">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className={`h-2 w-2 rounded-full ${accentClass}`} />
              <span className="text-xs font-semibold tracking-wide text-slate-100">{title}</span>
              {extraBadge && (
                <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">
                  {extraBadge}
                </span>
              )}
            </div>
            <div className="truncate font-mono text-[11px] text-slate-400">{subtitle}</div>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => toggleSlotHelper(id, "skeleton")}
              title="Toggle Skeleton Overlay"
              className={`rounded-md border p-1.5 transition ${
                h.skeleton
                  ? "border-cyan-400/60 bg-cyan-500/20 text-cyan-200"
                  : "border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-100"
              }`}
            >
              <Bone className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => toggleSlotHelper(id, "triads")}
              title="Toggle Local Bone Axis Triads (RGB = XYZ)"
              className={`rounded-md border p-1.5 transition ${
                h.triads
                  ? "border-emerald-400/60 bg-emerald-500/20 text-emerald-200"
                  : "border-slate-700/80 bg-slate-900/70 text-slate-400 hover:text-slate-100"
              }`}
            >
              <Axis3d className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => stage?.resetCamera(id)}
              title="Reset Orbit Camera"
              className="rounded-md border border-slate-700/80 bg-slate-900/70 p-1.5 text-slate-400 hover:text-slate-100"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Transparent Scissor Hole over WebGL Canvas */}
        <div className="relative h-[330px] w-full bg-transparent sm:h-[380px]">
          <div ref={panelRef} className="h-full w-full cursor-grab active:cursor-grabbing" />

          {isDragged && (
            <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center bg-cyan-500/15 backdrop-blur-[1px]">
              <div className="rounded-xl border border-cyan-300/70 bg-[#090d16]/90 px-4 py-2 font-mono text-xs text-cyan-200">
                Drop .glb / .fbx to replace {title}
              </div>
            </div>
          )}

          <div className="pointer-events-none absolute right-2.5 bottom-2.5 left-2.5 z-20 flex items-center justify-between gap-2">
            {pb.hasAnimation ? (
              <div className="pointer-events-auto flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-[#070b13]/85 px-2 py-1 backdrop-blur">
                <button
                  type="button"
                  onClick={() => stage?.setPlaying(id, !pb.playing)}
                  className="text-slate-100 hover:text-cyan-300"
                >
                  {pb.playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
                </button>
                {pb.clipNames.length > 1 ? (
                  <select
                    value={pb.activeClipIndex}
                    onChange={(e) => stage?.selectClip(id, Number(e.target.value))}
                    className="bg-transparent font-mono text-[10px] text-slate-200 focus:outline-none"
                  >
                    {pb.clipNames.map((cn, idx) => (
                      <option key={`${cn}_${idx}`} value={idx} className="bg-slate-900">
                        {cn}
                      </option>
                    ))}
                  </select>
                ) : (
                  <span className="max-w-[130px] truncate font-mono text-[10px] text-slate-300">
                    {pb.clipNames[0] || "Clip 0"} · {pb.duration.toFixed(1)}s
                  </span>
                )}
              </div>
            ) : (
              <div className="rounded-lg border border-slate-800/80 bg-[#070b13]/75 px-2 py-1 font-mono text-[10px] text-slate-400">
                Rest / Bind Pose
              </div>
            )}
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="relative mx-auto flex max-w-[1440px] flex-col gap-4 px-4 py-4 sm:px-6">
      {/* Top Debug Navbar */}
      <header className="relative z-20 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800/90 bg-[#0c111c]/95 px-4 py-3 shadow-lg">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-slate-950 shadow">
            <GitCompareArrows className="h-5 w-5" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-base font-bold tracking-tight text-white">
                bone-snap · Debug UI
              </h1>
              <span className="rounded-md border border-slate-700 bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                v1.2 · Engineering View
              </span>
            </div>
            <p className="text-xs text-slate-400">
              Multi-viewport solver diagnostics &amp; WASM runtime inspector
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[11px] ${
              runtime.ready
                ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                : "border-amber-500/40 bg-amber-500/10 text-amber-200"
            }`}
          >
            {runtime.ready ? (
              <CheckCircle2 className="h-3.5 w-3.5" />
            ) : (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            )}
            <span>{runtime.detail}</span>
          </div>

          <button
            type="button"
            onClick={() => void handleOpenMapperModal()}
            disabled={!runtime.ready || !hasSource || !hasTarget}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 transition hover:border-cyan-400 hover:text-white disabled:opacity-45"
          >
            <Wrench className="h-3.5 w-3.5 text-cyan-400" />
            Map Bones
            {Object.keys(mappingOverrides).length > 0 && (
              <span className="rounded-full bg-cyan-500/20 px-1.5 font-mono text-[10px] text-cyan-300">
                {Object.keys(mappingOverrides).length}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={downloadResult}
            disabled={!hasResult}
            className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/45 bg-emerald-500/15 px-3 py-2 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/25 disabled:opacity-40"
          >
            <Download className="h-3.5 w-3.5" />
            Export .{(hasResult ? resultFormat : resolvedOutputExt).toUpperCase()}
          </button>

          <button
            type="button"
            onClick={() => onNavigate("/app")}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#5EEAD4]/40 bg-[#5EEAD4]/10 px-3 py-2 text-xs font-semibold text-[#5EEAD4] hover:bg-[#5EEAD4]/20"
          >
            <LayoutTemplate className="h-3.5 w-3.5" />
            Production UI
          </button>
        </div>
      </header>

      {/* Source / Target Pickers + Format + Primary Snap CTA */}
      <section className="relative z-20 grid gap-3 rounded-2xl border border-slate-800/90 bg-[#0c111c]/95 p-3.5 lg:grid-cols-[1fr_1fr_auto]">
        <div className="flex flex-col gap-1.5 rounded-xl border border-slate-800 bg-slate-900/50 p-2.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-semibold text-amber-300">1. Source Animation (.glb / .fbx)</span>
            {sourceInspection && (
              <span className="font-mono text-slate-400">
                {sourceInspection.jointCount} bones · {sourceInspection.heightM.toFixed(2)}m
              </span>
            )}
          </div>
          <div className="flex gap-2">
            <select
              aria-label="Debug source sample"
              defaultValue=""
              onChange={(e) => {
                if (e.target.value) {
                  void handleSelectSourceSample(e.target.value);
                  e.target.value = "";
                }
              }}
              className="min-w-0 flex-1 rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
            >
              <option value="">{sourceName ?? "Choose sample motion..."}</option>
              {SOURCE_SAMPLES.map((s) => (
                <option key={s.id} value={s.url}>
                  {s.label} ({s.tag})
                </option>
              ))}
            </select>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:border-amber-400">
              <FileUp className="h-3.5 w-3.5 text-amber-300" />
              <span>Upload</span>
              <input
                type="file"
                accept=".glb,.fbx"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void handleUploadSource(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
        </div>

        <div className="flex flex-col gap-1.5 rounded-xl border border-slate-800 bg-slate-900/50 p-2.5">
          <div className="flex items-center justify-between text-[11px]">
            <span className="font-semibold text-sky-300">2. Target Character (.glb / .fbx)</span>
            {targetInspection && (
              <span className="font-mono text-slate-400">
                {targetInspection.jointCount} bones · {targetInspection.heightM.toFixed(2)}m
              </span>
            )}
          </div>
          <div className="flex gap-2">
            <select
              aria-label="Debug target sample"
              defaultValue=""
              onChange={(e) => {
                if (e.target.value) {
                  void handleSelectTargetSample(e.target.value);
                  e.target.value = "";
                }
              }}
              className="min-w-0 flex-1 rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
            >
              <option value="">{targetName ?? "Choose sample character..."}</option>
              {TARGET_SAMPLES.map((s) => (
                <option key={s.id} value={s.url}>
                  {s.label} ({s.tag})
                </option>
              ))}
            </select>
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:border-sky-400">
              <FileUp className="h-3.5 w-3.5 text-sky-300" />
              <span>Upload</span>
              <input
                type="file"
                accept=".glb,.fbx"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void handleUploadTarget(f);
                  e.target.value = "";
                }}
              />
            </label>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <select
            aria-label="Output format"
            value={config.output_format}
            onChange={(e) =>
              setConfig((c) => ({
                ...c,
                output_format: e.target.value as "auto" | "glb" | "fbx",
              }))
            }
            className="rounded-xl border border-slate-700 bg-slate-900 px-3 py-3 font-mono text-xs text-slate-200"
          >
            <option value="auto">Auto (.{resolvedOutputExt})</option>
            <option value="glb">.GLB</option>
            <option value="fbx">.FBX</option>
          </select>

          <button
            type="button"
            disabled={!runtime.ready || !hasSource || !hasTarget || solving}
            onClick={() => void executeRetarget(false)}
            className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-400 to-emerald-400 px-5 py-3 text-sm font-bold text-slate-950 shadow-lg transition hover:brightness-110 disabled:opacity-45"
          >
            {solving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            <span>{solving ? "Snapping..." : "Snap Rig"}</span>
          </button>
        </div>
      </section>

      <div className="relative z-20">
        <ConversionTheater
          active={solving}
          currentStage={currentStage}
          completedStages={completedStages}
          stagePayloads={stagePayloads}
        />
      </div>

      {/* 3-Column Simultaneous Scissor Viewports */}
      <section className="grid gap-3.5 lg:grid-cols-3">
        {renderHeroCard(
          "source",
          "Source Motion",
          sourceName ?? "No source file",
          "bg-amber-400",
          sourcePanelRef,
          sourceInspection ? `${sourceInspection.upAxis} up` : undefined
        )}
        {renderHeroCard(
          "target",
          "Target Character",
          targetName ?? "No target file",
          "bg-sky-400",
          targetPanelRef,
          targetInspection ? `${targetInspection.heightM.toFixed(2)}m` : undefined
        )}
        {renderHeroCard(
          "result",
          "Retargeted Result",
          hasResult ? `${resolvedOutputExt.toUpperCase()} Ready` : "Run Snap Rig",
          "bg-emerald-400",
          resultPanelRef,
          report ? `${report.footSlideAfterCmS.toFixed(1)} cm/s` : undefined
        )}
      </section>

      <div className="relative z-20">
        <DiagnosticsDrawer
          config={config}
          onChangeConfig={setConfig}
          report={report}
          telemetry={telemetry}
          pythonCode={pythonCode}
        />
      </div>
    </div>
  );
}
