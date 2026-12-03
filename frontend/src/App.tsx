import {
  AlertTriangle,
  Axis3d,
  Bone,
  CheckCircle2,
  Cpu,
  Download,
  FileUp,
  GitCompareArrows,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Sparkles,
  Wrench,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ConversionTheater } from "./components/ConversionTheater";
import { DiagnosticsDrawer } from "./components/DiagnosticsDrawer";
import { ManualMappingModal } from "./components/ManualMappingModal";
import { EngineClient } from "./engine/engineClient";
import {
  DEFAULT_PREBAKED_RESULT_URL,
  SOURCE_SAMPLES,
  TARGET_SAMPLES,
} from "./samples";
import {
  ScissorStageManager,
  type PlaybackState,
  type ViewportId,
} from "./three/ScissorStageManager";
import type {
  ConversionTelemetry,
  LowConfidenceFailure,
  MappingPlan,
  RetargetConfigInput,
  RetargetReport,
  RuntimeStatus,
  SceneInspection,
  SolverStageId,
} from "./types/boneSnap";

const DEFAULT_CONFIG: RetargetConfigInput = {
  ik_foot_lock: true,
  root_motion_mode: "in_place",
  rest_pose_align: true,
  clavicle_carryover: 0.25,
  twist_distribution: 0.5,
  compress_tolerance: 0.002,
  allow_low_confidence: false,
  animation_index: 0,
};

const EMPTY_PLAYBACK: PlaybackState = {
  playing: false,
  time: 0,
  duration: 0,
  hasAnimation: false,
  clipNames: [],
  activeClipIndex: 0,
};

async function fetchSampleBuffer(url: string): Promise<ArrayBuffer> {
  const res = await fetch(url);
  if (!res.ok) {
    throw new Error(`Failed to fetch sample asset ${url} (${res.status})`);
  }
  return res.arrayBuffer();
}

export function App() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const sourcePanelRef = useRef<HTMLDivElement | null>(null);
  const targetPanelRef = useRef<HTMLDivElement | null>(null);
  const resultPanelRef = useRef<HTMLDivElement | null>(null);

  const engine = useMemo(() => new EngineClient(), []);
  const [stage, setStage] = useState<ScissorStageManager | null>(null);
  const [runtimeStatus, setRuntimeStatus] = useState<RuntimeStatus>({
    backend: "pyodide",
    ready: false,
    detail: "Initializing Python WASM runtime...",
  });

  // Active buffers + sample/upload metadata
  const pairSeqRef = useRef(1);
  const [pairId, setPairId] = useState("pair_1");
  const pairIdRef = useRef("pair_1");
  pairIdRef.current = pairId;
  const pairLoadedIdRef = useRef<string | null>(null);

  const [sourceSampleId, setSourceSampleId] = useState<string>(SOURCE_SAMPLES[0].id);
  const [targetSampleId, setTargetSampleId] = useState<string>(TARGET_SAMPLES[0].id);
  const [sourceName, setSourceName] = useState<string>(SOURCE_SAMPLES[0].label);
  const [targetName, setTargetName] = useState<string>(TARGET_SAMPLES[0].label);

  const sourceBufRef = useRef<ArrayBuffer | null>(null);
  const targetBufRef = useRef<ArrayBuffer | null>(null);
  const [resultBuffer, setResultBuffer] = useState<ArrayBuffer | null>(null);
  const [resultStale, setResultStale] = useState(false);

  // Solver states & artifacts
  const [config, setConfig] = useState<RetargetConfigInput>(DEFAULT_CONFIG);
  const [sourceInspection, setSourceInspection] = useState<SceneInspection | null>(null);
  const [targetInspection, setTargetInspection] = useState<SceneInspection | null>(null);
  const [mappingPlan, setMappingPlan] = useState<MappingPlan | null>(null);
  const [mappingOverrides, setMappingOverrides] = useState<Record<string, string>>({});
  const [report, setReport] = useState<RetargetReport | null>(null);
  const [telemetry, setTelemetry] = useState<ConversionTelemetry | null>(null);
  const [pythonCode, setPythonCode] = useState("");

  // Conversion progress & alerts
  const [solving, setSolving] = useState(false);
  const [currentStage, setCurrentStage] = useState<SolverStageId | null>(null);
  const [completedStages, setCompletedStages] = useState<Set<SolverStageId>>(new Set());
  const [stagePayloads, setStagePayloads] = useState<
    Partial<Record<SolverStageId, Record<string, unknown>>>
  >({});
  const [lowConfGate, setLowConfGate] = useState<LowConfidenceFailure | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const configDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  // Per-panel playback & debug visualization toggles
  const [playbackBySlot, setPlaybackBySlot] = useState<
    Record<Exclude<ViewportId, "modal">, PlaybackState>
  >({
    source: EMPTY_PLAYBACK,
    target: EMPTY_PLAYBACK,
    result: EMPTY_PLAYBACK,
  });
  const [helpersBySlot, setHelpersBySlot] = useState<
    Record<Exclude<ViewportId, "modal">, { skeleton: boolean; triads: boolean }>
  >({
    source: { skeleton: false, triads: false },
    target: { skeleton: false, triads: false },
    result: { skeleton: false, triads: false },
  });
  const [dragOverSlot, setDragOverSlot] = useState<"source" | "target" | null>(null);

  useEffect(() => engine.subscribeStatus(setRuntimeStatus), [engine]);

  useEffect(() => {
    if (!canvasRef.current) return;
    const mgr = new ScissorStageManager(canvasRef.current);
    setStage(mgr);
    return () => {
      mgr.dispose();
      setStage(null);
    };
  }, []);

  useEffect(() => {
    stage?.setModalOpen(modalOpen);
  }, [stage, modalOpen]);

  // Attach the 3 hero scissor viewports once stage & refs mount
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
  }, [stage]);

  const ensurePairLoadedInEngine = useCallback(
    async (pid: string, srcBuf: ArrayBuffer, tgtBuf: ArrayBuffer) => {
      if (pairLoadedIdRef.current === pid) return true;
      const res = await engine.loadPair(pid, srcBuf, tgtBuf);
      if (res.ok) {
        pairLoadedIdRef.current = pid;
        setSourceInspection(res.sourceInspection);
        setTargetInspection(res.targetInspection);
        setMappingPlan(res.mapping);
        return true;
      }
      setErrorBanner(`[${res.code}] ${res.message}`);
      return false;
    },
    [engine]
  );

  const executeRetarget = useCallback(
    async (
      allowLowConfidence: boolean,
      customOverrides?: Record<string, string>,
      customConfig?: RetargetConfigInput
    ) => {
      const srcBuf = sourceBufRef.current;
      const tgtBuf = targetBufRef.current;
      if (!srcBuf || !tgtBuf) return;

      const activeOverrides = customOverrides ?? mappingOverrides;
      const activeConfig = customConfig ?? config;

      setSolving(true);
      setLowConfGate(null);
      setErrorBanner(null);
      setCurrentStage("scan");
      setCompletedStages(new Set());
      setStagePayloads({});

      try {
        const okLoaded = await ensurePairLoadedInEngine(pairId, srcBuf, tgtBuf);
        if (!okLoaded) return;

        const res = await engine.retargetPair(
          pairId,
          {
            ...activeConfig,
            allow_low_confidence: allowLowConfidence,
            animation_index: playbackBySlot.source.activeClipIndex,
          },
          {
            sourceBuffer: srcBuf,
            targetBuffer: tgtBuf,
            mappingOverrides:
              Object.keys(activeOverrides).length > 0 ? activeOverrides : null,
            onStage: (st, payload) => {
              setCurrentStage(st);
              setStagePayloads((prev) => ({ ...prev, [st]: payload }));
              setCompletedStages((prev) => {
                const next = new Set(prev);
                const order: SolverStageId[] = ["scan", "map", "align", "ik", "pack"];
                const idx = order.indexOf(st);
                for (let i = 0; i <= idx; i++) next.add(order[i]);
                return next;
              });
            },
          }
        );

        if (res.ok) {
          setResultBuffer(res.outputBuffer);
          setResultStale(false);
          setMappingPlan(res.mapping);
          setReport(res.report);
          setTelemetry(res.telemetry);
          setPythonCode(res.pythonCode);
          setCompletedStages(new Set(["scan", "map", "align", "ik", "pack"]));
          setCurrentStage(null);
          if (stage) {
            await stage.loadHeroGLB("result", res.outputBuffer.slice(0), {
              autoPlay: true,
              clipIndex: 0,
            });
          }
        } else if (res.reason === "low_confidence") {
          const failure = res as LowConfidenceFailure;
          setMappingPlan(failure.mapping);
          setReport(failure.report);
          setLowConfGate(failure);
        } else {
          setErrorBanner(`[${res.code}] ${res.message}`);
        }
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : String(err));
      } finally {
        setSolving(false);
      }
    },
    [
      config,
      engine,
      ensurePairLoadedInEngine,
      mappingOverrides,
      pairId,
      playbackBySlot.source.activeClipIndex,
      stage,
    ]
  );

  // Boot sequence: instant 3-panel hero samples (or local-server initial pair) + lazy engine inspection
  useEffect(() => {
    if (!stage) return;
    let cancelled = false;

    const boot = async () => {
      try {
        const localInit = await engine.fetchInitialLocalPair();
        if (cancelled) return;

        if (localInit.hasCustomInitial && localInit.sourceBuffer && localInit.targetBuffer) {
          sourceBufRef.current = localInit.sourceBuffer;
          targetBufRef.current = localInit.targetBuffer;
          setSourceSampleId("custom");
          setTargetSampleId("custom");
          setSourceName(localInit.sourceName ?? "source.glb");
          setTargetName(localInit.targetName ?? "target.glb");
          await Promise.all([
            stage.loadHeroGLB("source", localInit.sourceBuffer.slice(0), { autoPlay: true }),
            stage.loadHeroGLB("target", localInit.targetBuffer.slice(0), { autoPlay: false }),
          ]);
          const pid = `pair_${++pairSeqRef.current}`;
          setPairId(pid);
          pairLoadedIdRef.current = null;
          await ensurePairLoadedInEngine(pid, localInit.sourceBuffer, localInit.targetBuffer);
          return;
        }

        const [srcBuf, tgtBuf, resBuf] = await Promise.all([
          fetchSampleBuffer(SOURCE_SAMPLES[0].url),
          fetchSampleBuffer(TARGET_SAMPLES[0].url),
          fetchSampleBuffer(DEFAULT_PREBAKED_RESULT_URL),
        ]);
        if (cancelled) return;

        sourceBufRef.current = srcBuf;
        targetBufRef.current = tgtBuf;
        setResultBuffer(resBuf);
        setResultStale(false);

        await Promise.all([
          stage.loadHeroGLB("source", srcBuf.slice(0), { autoPlay: true }),
          stage.loadHeroGLB("target", tgtBuf.slice(0), { autoPlay: false }),
          stage.loadHeroGLB("result", resBuf.slice(0), { autoPlay: true }),
        ]);

        // Warm-inspect the default pair in background once engine finishes booting
        const initPid = pairIdRef.current;
        await engine.waitReady();
        if (!cancelled && pairIdRef.current === initPid && sourceBufRef.current && targetBufRef.current) {
          await ensurePairLoadedInEngine(initPid, sourceBufRef.current, targetBufRef.current);
        }
      } catch (err) {
        if (!cancelled) {
          setErrorBanner(err instanceof Error ? err.message : String(err));
        }
      }
    };

    void boot();
    return () => {
      cancelled = true;
    };
    // Run once when Three.js stage initializes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stage]);

  const applyNewPairBuffers = async (
    nextSrc: ArrayBuffer | null,
    nextTgt: ArrayBuffer | null
  ) => {
    const srcBuf = nextSrc ?? sourceBufRef.current;
    const tgtBuf = nextTgt ?? targetBufRef.current;
    if (!srcBuf || !tgtBuf) return;

    const pid = `pair_${++pairSeqRef.current}`;
    pairIdRef.current = pid;
    pairLoadedIdRef.current = null;
    setPairId(pid);
    setMappingOverrides({});
    setLowConfGate(null);
    setErrorBanner(null);
    setResultStale(true);

    try {
      await ensurePairLoadedInEngine(pid, srcBuf, tgtBuf);
    } catch (err) {
      setErrorBanner(err instanceof Error ? err.message : String(err));
    }
  };

  const handleSelectSourceSample = async (sampleId: string) => {
    const sample = SOURCE_SAMPLES.find((s) => s.id === sampleId);
    if (!sample) return;
    setSourceSampleId(sampleId);
    setSourceName(sample.label);
    const buf = await fetchSampleBuffer(sample.url);
    sourceBufRef.current = buf;
    await stage?.loadHeroGLB("source", buf.slice(0), { autoPlay: true });
    await applyNewPairBuffers(buf, null);
  };

  const handleSelectTargetSample = async (sampleId: string) => {
    const sample = TARGET_SAMPLES.find((s) => s.id === sampleId);
    if (!sample) return;
    setTargetSampleId(sampleId);
    setTargetName(sample.label);
    const buf = await fetchSampleBuffer(sample.url);
    targetBufRef.current = buf;
    await stage?.loadHeroGLB("target", buf.slice(0), { autoPlay: false });
    await applyNewPairBuffers(null, buf);
  };

  const handleUploadFile = async (side: "source" | "target", file: File) => {
    if (!file.name.toLowerCase().endsWith(".glb")) {
      setErrorBanner("Please upload a binary glTF 2.0 (.glb) file.");
      return;
    }
    const buf = await file.arrayBuffer();
    if (side === "source") {
      sourceBufRef.current = buf;
      setSourceSampleId("custom");
      setSourceName(file.name);
      try {
        await stage?.loadHeroGLB("source", buf.slice(0), { autoPlay: true });
      } catch {
        // Defer structured validation messaging (e.g. Draco / malformed GLB) to engine.loadPair
      }
      await applyNewPairBuffers(buf, null);
    } else {
      targetBufRef.current = buf;
      setTargetSampleId("custom");
      setTargetName(file.name);
      try {
        await stage?.loadHeroGLB("target", buf.slice(0), { autoPlay: false });
      } catch {
        // Defer structured validation messaging (e.g. Draco / malformed GLB) to engine.loadPair
      }
      await applyNewPairBuffers(null, buf);
    }
  };

  const handleOpenManualMapping = async () => {
    const srcBuf = sourceBufRef.current;
    const tgtBuf = targetBufRef.current;
    if (!srcBuf || !tgtBuf || !stage) return;

    const ok = await ensurePairLoadedInEngine(pairId, srcBuf, tgtBuf);
    if (!ok) return;

    setModalOpen(true);
  };

  // Load current pair into normalized 3D modal stage whenever modal opens with valid inspection
  useEffect(() => {
    if (!modalOpen || !stage || !sourceInspection || !targetInspection || !mappingPlan) return;
    const srcBuf = sourceBufRef.current;
    const tgtBuf = targetBufRef.current;
    if (!srcBuf || !tgtBuf) return;

    void stage.loadModalPair(
      srcBuf.slice(0),
      tgtBuf.slice(0),
      sourceInspection,
      targetInspection,
      mappingPlan.entries,
      null,
      playbackBySlot.source.activeClipIndex
    );
  }, [
    modalOpen,
    stage,
    sourceInspection,
    targetInspection,
    mappingPlan,
    playbackBySlot.source.activeClipIndex,
  ]);

  const handleRunModalLivePreview = useCallback(async (): Promise<ArrayBuffer | null> => {
    const srcBuf = sourceBufRef.current;
    const tgtBuf = targetBufRef.current;
    if (!srcBuf || !tgtBuf) return null;

    const res = await engine.retargetPair(
      pairId,
      {
        ...config,
        allow_low_confidence: true,
        animation_index: playbackBySlot.source.activeClipIndex,
      },
      {
        sourceBuffer: srcBuf,
        targetBuffer: tgtBuf,
        mappingOverrides:
          Object.keys(mappingOverrides).length > 0 ? mappingOverrides : null,
      }
    );
    if (res.ok) {
      return res.outputBuffer;
    }
    return null;
  }, [config, engine, mappingOverrides, pairId, playbackBySlot.source.activeClipIndex]);

  const handleToggleHelper = (
    id: Exclude<ViewportId, "modal">,
    kind: "skeleton" | "triads"
  ) => {
    setHelpersBySlot((prev) => {
      const nextSlot = { ...prev[id], [kind]: !prev[id][kind] };
      stage?.setHeroHelpers(id, nextSlot.skeleton, nextSlot.triads);
      return { ...prev, [id]: nextSlot };
    });
  };

  const handleDownloadGLB = () => {
    if (!resultBuffer) return;
    const blob = new Blob([resultBuffer], { type: "model/gltf-binary" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const cleanTarget = targetName.replace(/[^a-zA-Z0-9._-]+/g, "_").replace(/\.glb$/i, "");
    a.download = `${cleanTarget}_snapped.glb`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const renderViewportCard = (
    id: Exclude<ViewportId, "modal">,
    title: string,
    accentClass: string,
    subtitle: string,
    panelRef: React.RefObject<HTMLDivElement | null>,
    extraBadge?: string
  ) => {
    const pb = playbackBySlot[id];
    const h = helpersBySlot[id];
    const isDropSlot = id === "source" || id === "target";
    const isDragged = dragOverSlot === id;

    return (
      <div
        onDragOver={
          isDropSlot
            ? (e) => {
                e.preventDefault();
                setDragOverSlot(id);
              }
            : undefined
        }
        onDragLeave={
          isDropSlot ? () => setDragOverSlot((cur) => (cur === id ? null : cur)) : undefined
        }
        onDrop={
          isDropSlot
            ? (e) => {
                e.preventDefault();
                setDragOverSlot(null);
                const f = e.dataTransfer.files?.[0];
                if (f) void handleUploadFile(id, f);
              }
            : undefined
        }
        className={`relative z-[1] flex flex-col overflow-hidden rounded-2xl border bg-[#0c111c]/40 transition ${
          isDragged
            ? "border-cyan-400 ring-2 ring-cyan-400/35"
            : id === "result" && !resultStale && report
              ? "border-emerald-500/45"
              : "border-slate-800/90"
        }`}
      >
        {/* Card Header */}
        <div className="relative z-10 flex items-center justify-between gap-2 border-b border-slate-800/80 bg-[#0d1320]/90 px-3.5 py-2.5">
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
              onClick={() => handleToggleHelper(id, "skeleton")}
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
              onClick={() => handleToggleHelper(id, "triads")}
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

        {/* Transparent Scissor Viewport Target */}
        <div className="relative h-[330px] w-full bg-transparent sm:h-[380px]">
          <div ref={panelRef} className="h-full w-full cursor-grab active:cursor-grabbing" />

          {isDragged && (
            <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center bg-cyan-500/15 backdrop-blur-[1px]">
              <div className="rounded-xl border border-cyan-300/70 bg-[#090d16]/90 px-4 py-2 font-mono text-xs text-cyan-200">
                Drop .glb to replace {title}
              </div>
            </div>
          )}

          {id === "result" && resultStale && !solving && (
            <div className="pointer-events-none absolute top-2.5 right-2.5 z-10 rounded-full border border-amber-400/50 bg-[#090d16]/85 px-2.5 py-0.5 font-mono text-[10px] text-amber-300">
              Preview out of date · Click Snap Rig
            </div>
          )}

          {/* Bottom Viewport Controls */}
          <div className="pointer-events-none absolute right-2.5 bottom-2.5 left-2.5 z-10 flex items-center justify-between gap-2">
            {pb.hasAnimation ? (
              <div className="pointer-events-auto flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-[#070b13]/85 px-2 py-1 backdrop-blur">
                <button
                  type="button"
                  onClick={() => stage?.setPlaying(id, !pb.playing)}
                  className="text-slate-100 hover:text-cyan-300"
                  title={pb.playing ? "Pause animation" : "Play animation"}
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
              <span className="rounded-lg border border-slate-800/80 bg-[#070b13]/75 px-2 py-1 font-mono text-[10px] text-slate-400">
                Rest / Bind Pose
              </span>
            )}

            <span className="rounded-lg border border-slate-800/70 bg-[#070b13]/75 px-2 py-1 font-mono text-[10px] text-slate-500">
              Drag to orbit · Scroll zoom
            </span>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="relative min-h-screen bg-[#090c12] text-slate-100">
      {/* Single Shared WebGL Scissor Canvas */}
      <canvas
        ref={canvasRef}
        className={`pointer-events-none fixed inset-0 h-screen w-screen ${
          modalOpen ? "z-[30]" : "z-[5]"
        }`}
      />

      <div className="relative z-10 mx-auto flex max-w-[1440px] flex-col gap-4 px-4 py-4 sm:px-6">
        {/* Top Studio Navbar */}
        <header className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-800/90 bg-[#0c111c]/95 px-4 py-3 shadow-lg">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-emerald-400 text-slate-950 shadow">
              <GitCompareArrows className="h-5 w-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-white">bone-snap</h1>
                <span className="rounded-md border border-slate-700 bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300">
                  v0.1.0 · Pure-CS NumPy
                </span>
              </div>
              <p className="text-xs text-slate-400">
                Zero-Blender automatic .glb skeletal retargeting studio (runs locally in your browser)
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Engine Runtime Badge */}
            <div
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-[11px] ${
                runtimeStatus.ready
                  ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                  : "border-amber-500/40 bg-amber-500/10 text-amber-200"
              }`}
            >
              {runtimeStatus.ready ? (
                <CheckCircle2 className="h-3.5 w-3.5" />
              ) : (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              )}
              <span>{runtimeStatus.detail}</span>
            </div>

            <button
              type="button"
              onClick={() => void handleOpenManualMapping()}
              disabled={!runtimeStatus.ready}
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
              onClick={handleDownloadGLB}
              disabled={!resultBuffer}
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/45 bg-emerald-500/15 px-3 py-2 text-xs font-semibold text-emerald-200 transition hover:bg-emerald-500/25 disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" />
              Export .glb
            </button>
          </div>
        </header>

        {/* Source / Target Sample Selectors + Primary CTA */}
        <section className="grid gap-3 rounded-2xl border border-slate-800/90 bg-[#0c111c]/95 p-3.5 lg:grid-cols-[1fr_1fr_auto]">
          {/* Source Selector */}
          <div className="flex flex-col gap-1.5 rounded-xl border border-slate-800 bg-slate-900/50 p-2.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-semibold text-amber-300">1. Source Animation (.glb)</span>
              {sourceInspection && (
                <span className="font-mono text-slate-400">
                  {sourceInspection.jointCount} bones · {sourceInspection.heightM.toFixed(2)}m
                </span>
              )}
            </div>
            <div className="flex gap-2">
              <select
                value={sourceSampleId}
                onChange={(e) => void handleSelectSourceSample(e.target.value)}
                className="min-w-0 flex-1 rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-amber-400 focus:outline-none"
              >
                {SOURCE_SAMPLES.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label} ({s.tag})
                  </option>
                ))}
                {sourceSampleId === "custom" && (
                  <option value="custom">Uploaded: {sourceName}</option>
                )}
              </select>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:border-amber-400">
                <FileUp className="h-3.5 w-3.5 text-amber-300" />
                <span>Upload</span>
                <input
                  type="file"
                  accept=".glb"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void handleUploadFile("source", f);
                    e.target.value = "";
                  }}
                />
              </label>
            </div>
          </div>

          {/* Target Selector */}
          <div className="flex flex-col gap-1.5 rounded-xl border border-slate-800 bg-slate-900/50 p-2.5">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-semibold text-emerald-300">2. Target Character (.glb)</span>
              {targetInspection && (
                <span className="font-mono text-slate-400">
                  {targetInspection.jointCount} bones · {targetInspection.heightM.toFixed(2)}m · scale{" "}
                  {targetInspection.armatureScale.toFixed(2)}
                </span>
              )}
            </div>
            <div className="flex gap-2">
              <select
                value={targetSampleId}
                onChange={(e) => void handleSelectTargetSample(e.target.value)}
                className="min-w-0 flex-1 rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100 focus:border-emerald-400 focus:outline-none"
              >
                {TARGET_SAMPLES.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label} ({s.tag})
                  </option>
                ))}
                {targetSampleId === "custom" && (
                  <option value="custom">Uploaded: {targetName}</option>
                )}
              </select>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800 px-2.5 py-1.5 text-xs text-slate-200 hover:border-emerald-400">
                <FileUp className="h-3.5 w-3.5 text-emerald-300" />
                <span>Upload</span>
                <input
                  type="file"
                  accept=".glb"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) void handleUploadFile("target", f);
                    e.target.value = "";
                  }}
                />
              </label>
            </div>
          </div>

          {/* Primary CTA */}
          <button
            type="button"
            disabled={!runtimeStatus.ready || solving}
            onClick={() => void executeRetarget(false)}
            className="flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-400 via-teal-400 to-emerald-400 px-6 py-3 text-sm font-bold text-slate-950 shadow-lg shadow-cyan-500/20 transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-45"
          >
            {solving ? (
              <>
                <Cpu className="h-4 w-4 animate-spin" />
                <span>Snapping Rig...</span>
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                <span>Snap Rig & Retarget</span>
              </>
            )}
          </button>
        </section>

        {/* Honest Low-Confidence Gate Banner */}
        {lowConfGate && (
          <div className="flex flex-col justify-between gap-3 rounded-2xl border border-amber-500/50 bg-amber-500/10 p-4 sm:flex-row sm:items-center">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-amber-400" />
              <div className="space-y-1">
                <div className="text-sm font-bold text-amber-200">
                  Sorry bro, this one&apos;s genuinely hard ({Math.round(lowConfGate.mapping.overallConfidence * 100)}% match confidence)
                </div>
                <p className="text-xs text-amber-100/80">{lowConfGate.message}</p>
                {lowConfGate.mapping.reviewReasons.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-0.5">
                    {lowConfGate.mapping.reviewReasons.map((r, i) => (
                      <span
                        key={i}
                        className="rounded border border-amber-400/35 bg-amber-950/50 px-2 py-0.5 font-mono text-[10px] text-amber-200"
                      >
                        {r}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="flex shrink-0 flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void handleOpenManualMapping()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-amber-400 px-3.5 py-2 text-xs font-bold text-slate-950 hover:bg-amber-300"
              >
                <Wrench className="h-3.5 w-3.5" />
                Map Bones Manually
              </button>
              <button
                type="button"
                onClick={() => void executeRetarget(true)}
                className="rounded-xl border border-amber-400/50 bg-slate-900/80 px-3 py-2 text-xs font-medium text-amber-200 hover:bg-slate-800"
              >
                Preview Best-Effort Anyway
              </button>
            </div>
          </div>
        )}

        {/* Generic Validation / Error Banner */}
        {errorBanner && (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/50 bg-rose-500/10 px-4 py-2.5 text-xs text-rose-200">
            <span className="font-mono">{errorBanner}</span>
            <button
              type="button"
              onClick={() => setErrorBanner(null)}
              className="rounded border border-rose-400/40 px-2 py-0.5 text-[11px] hover:bg-rose-500/20"
            >
              Dismiss
            </button>
          </div>
        )}

        {/* Conversion Theater */}
        <ConversionTheater
          active={solving}
          currentStage={currentStage}
          completedStages={completedStages}
          stagePayloads={stagePayloads}
        />

        {/* 3-Panel Hero Stage */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {renderViewportCard(
            "source",
            "SOURCE MOTION",
            "bg-amber-400",
            sourceName,
            sourcePanelRef,
            sourceInspection ? `${sourceInspection.heightM.toFixed(2)}m` : undefined
          )}
          {renderViewportCard(
            "target",
            "TARGET RIG",
            "bg-emerald-400",
            targetName,
            targetPanelRef,
            targetInspection ? `${targetInspection.heightM.toFixed(2)}m` : undefined
          )}
          {renderViewportCard(
            "result",
            "RETARGETED RESULT",
            "bg-cyan-400",
            report
              ? `${Math.round(report.overallConfidence * 100)}% conf · Slide ${report.footSlideAfterCmS.toFixed(1)} cm/s`
              : "Pre-baked CyberRunner → MechChibi demo",
            resultPanelRef,
            report ? `${report.keyframeCountAfter} keys` : "Ready"
          )}
        </section>

        {/* Expandable Solver Controls, Telemetry & Reproducible Python */}
        <DiagnosticsDrawer
          config={config}
          onChangeConfig={(next) => {
            setConfig(next);
            if (configDebounceRef.current) clearTimeout(configDebounceRef.current);
            if (runtimeStatus.ready && !lowConfGate && report) {
              configDebounceRef.current = setTimeout(() => {
                void executeRetarget(next.allow_low_confidence, undefined, next);
              }, 220);
            }
          }}
          report={report}
          telemetry={telemetry}
          pythonCode={pythonCode}
        />
      </div>

      {/* Upgraded Normalized Side-by-Side 3D Bone-Mapping Modal */}
      <ManualMappingModal
        open={modalOpen}
        stage={stage}
        sourceInspection={sourceInspection}
        targetInspection={targetInspection}
        entries={mappingPlan?.entries ?? []}
        overallConfidence={mappingPlan?.overallConfidence ?? 0}
        overrides={mappingOverrides}
        onChangeOverride={(tgtName, srcName) => {
          setMappingOverrides((prev) => {
            const next = { ...prev };
            if (srcName === null) {
              next[tgtName] = "";
            } else {
              next[tgtName] = srcName;
            }
            return next;
          });
        }}
        onBatchOverrides={(next) => setMappingOverrides(next)}
        onRunLivePreview={handleRunModalLivePreview}
        onApplyAndClose={() => {
          setModalOpen(false);
          // When manually mapped, let user snap cleanly with their overrides
          void executeRetarget(true, mappingOverrides);
        }}
        onClose={() => setModalOpen(false)}
      />
    </div>
  );
}

export default App;
