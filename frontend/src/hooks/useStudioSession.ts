import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ToastNotice } from "../components/feedback/ErrorToast";
import { EngineClient } from "../engine/engineClient";
import {
  CONVERT_MIN_DISPLAY_MS,
  computeRemainingFloorMs,
  deriveStudioStatus,
  mapConversionErrorState,
  mapSolverStageToProgress,
  type ConversionErrorState,
  type ConversionProgressState,
  type StudioStatus,
} from "./conversionState";
import {
  DEFAULT_PREBAKED_RESULT_URL,
  HERO_SENTINEL_RESULT_URL,
  SOURCE_SAMPLES,
  TARGET_SAMPLES,
} from "../samples";
import {
  ScissorStageManager,
  type PlaybackState,
  type ViewportId,
} from "../three/ScissorStageManager";
import type {
  ConversionTelemetry,
  MappingPlan,
  RetargetConfigInput,
  RetargetReport,
  RuntimeStatus,
  SceneInspection,
  SolverStageId,
  StudioViewMode,
} from "../types/boneSnap";

const DEFAULT_PLAYBACK: PlaybackState = {
  playing: true,
  time: 0,
  duration: 0,
  hasAnimation: false,
  clipNames: [],
  activeClipIndex: 0,
  speed: 1,
};

function fileExtLower(name: string): string {
  const idx = name.lastIndexOf(".");
  return idx >= 0 ? name.slice(idx).toLowerCase() : "";
}

function fileStem(name: string): string {
  const idx = name.lastIndexOf(".");
  return idx > 0 ? name.slice(0, idx) : name;
}

export function useStudioSession(options: {
  route: "landing" | "studio";
  uiMode: "production" | "debug";
  isDemoParam: boolean;
}) {
  const { route, uiMode, isDemoParam } = options;

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const cancelBtnRef = useRef<HTMLButtonElement | null>(null);
  const downloadBtnRef = useRef<HTMLButtonElement | null>(null);
  const stageContainerRef = useRef<HTMLDivElement | null>(null);
  const solveSeqRef = useRef(0);
  const cancelledSeqRef = useRef<number | null>(null);
  const [stage, setStage] = useState<ScissorStageManager | null>(null);
  const engine = useMemo(() => new EngineClient({ lazy: true }), []);

  const prefersReducedMotion = useMemo(
    () =>
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    []
  );

  const [runtime, setRuntime] = useState<RuntimeStatus>({
    backend: "pyodide",
    ready: false,
    detail: "Loading Python...",
  });

  // Active buffers + cached decoded GLB previews when input is .fbx
  const sourceBufRef = useRef<ArrayBuffer | null>(null);
  const targetBufRef = useRef<ArrayBuffer | null>(null);
  const resultBufRef = useRef<ArrayBuffer | null>(null);
  const sourcePreviewBufRef = useRef<ArrayBuffer | null>(null);
  const targetPreviewBufRef = useRef<ArrayBuffer | null>(null);

  const [pairId, setPairId] = useState("pair_empty");
  const [sourceName, setSourceName] = useState<string | null>(null);
  const [targetName, setTargetName] = useState<string | null>(null);
  const [hasSource, setHasSource] = useState(false);
  const [hasTarget, setHasTarget] = useState(false);

  const [sourceInspection, setSourceInspection] = useState<SceneInspection | null>(null);
  const [targetInspection, setTargetInspection] = useState<SceneInspection | null>(null);
  const [mappingPlan, setMappingPlan] = useState<MappingPlan | null>(null);
  const [mappingOverrides, setMappingOverrides] = useState<Record<string, string>>({});
  const pairLoadedIdRef = useRef<string | null>(null);

  const [config, setConfig] = useState<RetargetConfigInput>({
    ik_foot_lock: true,
    root_motion_mode: "in_place",
    rest_pose_align: true,
    clavicle_carryover: 0.25,
    twist_distribution: 0.5,
    compress_tolerance: 0.002,
    allow_low_confidence: false,
    animation_index: 0,
    output_format: "auto",
    normalize_scale: true,
  });

  const [viewMode, setViewMode] = useState<StudioViewMode>("result");
  const [showBonesAll, setShowBonesAll] = useState(false);
  const [keepOriginalVisualScale, setKeepOriginalVisualScale] = useState(false);
  const [playbackSpeed, setPlaybackSpeedState] = useState<0.5 | 1>(1);

  const [solving, setSolving] = useState(false);
  const [showCancel, setShowCancel] = useState(false);
  const [conversionState, setConversionState] = useState<ConversionProgressState | null>(null);
  const [conversionError, setConversionError] = useState<ConversionErrorState | null>(null);
  const [currentStage, setCurrentStage] = useState<SolverStageId | null>(null);
  const [completedStages, setCompletedStages] = useState<Set<SolverStageId>>(new Set());
  const [stagePayloads, setStagePayloads] = useState<
    Partial<Record<SolverStageId, Record<string, unknown>>>
  >({});

  const [report, setReport] = useState<RetargetReport | null>(null);
  const [telemetry, setTelemetry] = useState<ConversionTelemetry | null>(null);
  const [pythonCode, setPythonCode] = useState("");
  const [resultFormat, setResultFormat] = useState<"glb" | "fbx">("glb");
  const [hasResult, setHasResult] = useState(false);
  const [targetWasDisplayNormalized, setTargetWasDisplayNormalized] = useState(false);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [lowConfGate, setLowConfGate] = useState<{
    confidence: number;
    message: string;
    plan: MappingPlan | null;
  } | null>(null);
  const [notices, setNotices] = useState<ToastNotice[]>([]);

  const [playbackBySlot, setPlaybackBySlot] = useState<
    Record<Exclude<ViewportId, "modal">, PlaybackState>
  >({
    source: DEFAULT_PLAYBACK,
    target: DEFAULT_PLAYBACK,
    result: DEFAULT_PLAYBACK,
  });

  const [helpersBySlot, setHelpersBySlot] = useState<
    Record<Exclude<ViewportId, "modal">, { skeleton: boolean; triads: boolean }>
  >({
    source: { skeleton: false, triads: false },
    target: { skeleton: false, triads: false },
    result: { skeleton: false, triads: false },
  });

  const pushNotice = useCallback(
    (notice: Omit<ToastNotice, "id">) => {
      const id = `toast_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      setNotices((prev) => [...prev.slice(-3), { ...notice, id }]);
    },
    []
  );

  const dismissNotice = useCallback((id: string) => {
    setNotices((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const prefetchRuntime = useCallback(() => {
    void engine.startRuntime();
  }, [engine]);

  // Subscribe to Python WASM / local server runtime updates
  useEffect(() => engine.subscribeStatus(setRuntime), [engine]);

  // Boot shared WebGL Scissor Stage once on mount
  useEffect(() => {
    if (!canvasRef.current) return;
    const mgr = new ScissorStageManager(canvasRef.current);
    setStage(mgr);
    return () => {
      mgr.dispose();
      setStage(null);
    };
  }, []);

  // Boot WASM automatically whenever user enters /app (Production or Debug)
  useEffect(() => {
    if (route === "studio") {
      void engine.startRuntime();
    }
  }, [route, engine]);

  // Sync stage mode, modal lock, viewports, linked compare orbit, and playback speed
  useEffect(() => {
    if (!stage) return;
    stage.setModalOpen(modalOpen);
  }, [stage, modalOpen]);

  useEffect(() => {
    if (!stage) return;
    if (route === "landing") {
      stage.setStudioAppearance("production");
      stage.setActiveViewports(["source", "target", "result"]);
      stage.setCompareLinkedCameras(false);
      stage.setSyncSlots(["source", "result"]);
      return;
    }

    if (uiMode === "debug") {
      stage.setStudioAppearance("debug");
      stage.setActiveViewports(["source", "target", "result"]);
      stage.setCompareLinkedCameras(false);
      stage.setSyncSlots(null);
      return;
    }

    stage.setStudioAppearance("production");
    if (viewMode === "compare") {
      stage.setActiveViewports(["source", "result"]);
      stage.setCompareLinkedCameras(true);
      stage.setSyncSlots(["source", "result"]);
    } else if (viewMode === "source") {
      stage.setActiveViewports(["source"]);
      stage.setCompareLinkedCameras(false);
      stage.setSyncSlots(null);
    } else if (viewMode === "target") {
      stage.setActiveViewports(["target"]);
      stage.setCompareLinkedCameras(false);
      stage.setSyncSlots(null);
    } else {
      stage.setActiveViewports(["result"]);
      stage.setCompareLinkedCameras(false);
      stage.setSyncSlots(null);
    }
  }, [stage, route, uiMode, viewMode]);

  // Cancel is immediately available while converting
  useEffect(() => {
    setShowCancel(solving);
  }, [solving]);

  const mapEngineErrorToast = useCallback(
    (code: string, rawMsg: string) => {
      let title = "Conversion Error";
      let message = rawMsg;
      if (code === "NO_SKELETON" || rawMsg.toLowerCase().includes("no skin")) {
        title = "No Skeleton Found";
        message = "No skeleton or bones detected in this model.";
      } else if (code === "NO_ANIMATION" || rawMsg.toLowerCase().includes("no animation")) {
        title = "No Animation Track";
        message = "No animation keyframes found in source file.";
      } else if (rawMsg.toLowerCase().includes("draco") || rawMsg.toLowerCase().includes("khr_draco")) {
        title = "Draco Compressed Mesh";
        message =
          "Draco-compressed meshes aren't supported yet. Export uncompressed glTF 2.0 / Binary FBX 2014+.";
      } else if (code === "FBX_FORMAT_ERROR" || code === "GLB_FORMAT_ERROR") {
        title = "Unsupported or Corrupt 3D File";
        message =
          "This file isn't a supported .glb or Binary/ASCII FBX 2014+ container.";
      }
      pushNotice({ severity: "error", title, message });
    },
    [pushNotice]
  );

  // Load Landing Hero trio (no Pyodide WASM needed on Landing!)
  const landingLoadedRef = useRef(false);
  useEffect(() => {
    if (route !== "landing" || !stage || landingLoadedRef.current) return;
    landingLoadedRef.current = true;
    let cancelled = false;
    void (async () => {
      try {
        const [srcBuf, tgtBuf, resBuf] = await Promise.all([
          fetch("/samples/anim_hero_strut.glb").then((r) => r.arrayBuffer()),
          fetch("/samples/char_sentinel_001.glb").then((r) => r.arrayBuffer()),
          fetch(HERO_SENTINEL_RESULT_URL).then((r) => r.arrayBuffer()),
        ]);
        if (cancelled) return;
        await Promise.all([
          stage.loadHeroGLB("source", srcBuf, { autoPlay: !prefersReducedMotion }),
          stage.loadHeroGLB("target", tgtBuf, { autoPlay: false }),
          stage.loadHeroGLB("result", resBuf, { autoPlay: !prefersReducedMotion }),
        ]);
      } catch {
        // Non-blocking on Hero
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [route, stage, prefersReducedMotion]);

  const ensurePairLoadedInEngine = useCallback(
    async (pid: string, srcBuf: ArrayBuffer, tgtBuf: ArrayBuffer) => {
      if (pairLoadedIdRef.current === pid) return null;
      const res = await engine.loadPair(pid, srcBuf, tgtBuf);
      if (res.ok) {
        pairLoadedIdRef.current = pid;
        setSourceInspection(res.sourceInspection);
        setTargetInspection(res.targetInspection);
        setMappingPlan(res.mapping);

        // Cache decoded GLB previews when inputs are .fbx (for stage + 3D Bone Mapper modal)
        sourcePreviewBufRef.current = res.sourcePreviewBuffer ?? null;
        targetPreviewBufRef.current = res.targetPreviewBuffer ?? null;

        // If either side was .fbx, render its decoded glTF preview inside Three.js immediately
        if (stage) {
          if (res.sourcePreviewBuffer) {
            await stage.loadHeroGLB("source", res.sourcePreviewBuffer.slice(0), {
              autoPlay: true,
              normalizeDisplay: !keepOriginalVisualScale,
            });
          }
          if (res.targetPreviewBuffer) {
            const loadRes = await stage.loadHeroGLB("target", res.targetPreviewBuffer.slice(0), {
              autoPlay: false,
              normalizeDisplay: !keepOriginalVisualScale,
            });
            setTargetWasDisplayNormalized(loadRes.wasDisplayNormalized);
          }
        }
        return res;
      }
      if (res.code !== "CANCELLED") {
        mapEngineErrorToast(res.code, res.message);
      }
      return null;
    },
    [engine, stage, keepOriginalVisualScale, mapEngineErrorToast]
  );

  // Single-file FBX inspection & preview when user drops one .fbx before the sibling file
  const previewSingleFbx = useCallback(
    async (slot: "source" | "target", buf: ArrayBuffer) => {
      const res = await engine.loadPair(`single_${slot}_${Date.now()}`, buf, buf);
      if (!res.ok) {
        if (res.code !== "CANCELLED") mapEngineErrorToast(res.code, res.message);
        return;
      }
      if (slot === "source") {
        sourcePreviewBufRef.current = res.sourcePreviewBuffer ?? null;
        setSourceInspection(res.sourceInspection);
        if (stage && res.sourcePreviewBuffer) {
          await stage.loadHeroGLB("source", res.sourcePreviewBuffer.slice(0), {
            autoPlay: true,
            normalizeDisplay: !keepOriginalVisualScale,
          });
        }
      } else {
        targetPreviewBufRef.current = res.targetPreviewBuffer ?? null;
        setTargetInspection(res.targetInspection);
        if (stage && res.targetPreviewBuffer) {
          const lr = await stage.loadHeroGLB("target", res.targetPreviewBuffer.slice(0), {
            autoPlay: false,
            normalizeDisplay: !keepOriginalVisualScale,
          });
          setTargetWasDisplayNormalized(lr.wasDisplayNormalized);
        }
      }
    },
    [engine, stage, keepOriginalVisualScale, mapEngineErrorToast]
  );

  const loadSamplePair = useCallback(
    async (opts?: { useFbxDemo?: boolean }) => {
      if (!stage) return;
      const useFbx = opts?.useFbxDemo ?? true;
      const srcUrl = useFbx ? SOURCE_SAMPLES[0].url : SOURCE_SAMPLES[1].url;
      const srcLabel = useFbx ? SOURCE_SAMPLES[0].label : "anim_hero_strut.glb";
      const tgtSample = TARGET_SAMPLES[useFbx ? 2 : 0]; // Sentinel (1.8m) or MechChibi
      const resUrl = useFbx ? HERO_SENTINEL_RESULT_URL : DEFAULT_PREBAKED_RESULT_URL;

      const [srcBuf, tgtBuf, resBuf] = await Promise.all([
        fetch(srcUrl).then((r) => r.arrayBuffer()),
        fetch(tgtSample.url).then((r) => r.arrayBuffer()),
        fetch(resUrl).then((r) => r.arrayBuffer()),
      ]);

      sourceBufRef.current = srcBuf;
      targetBufRef.current = tgtBuf;
      sourcePreviewBufRef.current = null;
      targetPreviewBufRef.current = null;
      resultBufRef.current = resBuf;
      setHasSource(true);
      setHasTarget(true);
      setHasResult(true);
      setResultFormat("glb");
      setSourceName(srcLabel);
      setTargetName(`${tgtSample.label.split("·")[0].trim()}.glb`);
      setMappingOverrides({});
      setLowConfGate(null);
      setReport(null);
      setTelemetry(null);
      setPythonCode("");
      const nextPid = `sample_${Date.now()}`;
      setPairId(nextPid);
      pairLoadedIdRef.current = null;

      await stage.loadHeroGLB("target", tgtBuf.slice(0), { autoPlay: false });
      await stage.loadHeroGLB("result", resBuf.slice(0), { autoPlay: true });
      if (!useFbx) {
        await stage.loadHeroGLB("source", srcBuf.slice(0), { autoPlay: true });
      }
      await ensurePairLoadedInEngine(nextPid, srcBuf, tgtBuf);
      setViewMode("result");
    },
    [stage, ensurePairLoadedInEngine]
  );

  // Studio initial mount behavior (/app, /app?demo=1, local-server CLI pair)
  const studioBootedRef = useRef(false);
  useEffect(() => {
    if (route !== "studio" || !stage || studioBootedRef.current) return;
    studioBootedRef.current = true;

    void (async () => {
      const localInit = await engine.fetchInitialLocalPair();
      if (localInit.hasCustomInitial && localInit.sourceBuffer && localInit.targetBuffer) {
        const sBuf = localInit.sourceBuffer;
        const tBuf = localInit.targetBuffer;
        sourceBufRef.current = sBuf;
        targetBufRef.current = tBuf;
        setHasSource(true);
        setHasTarget(true);
        setSourceName(localInit.sourceName ?? "source.glb");
        setTargetName(localInit.targetName ?? "target.glb");
        const pid = `cli_${Date.now()}`;
        setPairId(pid);
        pairLoadedIdRef.current = null;
        if (fileExtLower(localInit.sourceName ?? "") !== ".fbx") {
          await stage.loadHeroGLB("source", sBuf.slice(0), { autoPlay: true });
        }
        if (fileExtLower(localInit.targetName ?? "") !== ".fbx") {
          await stage.loadHeroGLB("target", tBuf.slice(0), { autoPlay: false });
        }
        await ensurePairLoadedInEngine(pid, sBuf, tBuf);
        return;
      }

      if (isDemoParam || uiMode === "debug") {
        await loadSamplePair({ useFbxDemo: isDemoParam });
      }
    })();
  }, [route, stage, engine, isDemoParam, uiMode, ensurePairLoadedInEngine, loadSamplePair]);

  const applyNewPairBuffers = useCallback(
    async (nextSrc: ArrayBuffer | null, nextTgt: ArrayBuffer | null) => {
      setConversionError(null);
      stage?.setStagePaused(false);
      if (nextSrc) {
        sourceBufRef.current = nextSrc;
        setHasSource(true);
      }
      if (nextTgt) {
        targetBufRef.current = nextTgt;
        setHasTarget(true);
      }
      setMappingOverrides({});
      setLowConfGate(null);

      const s = sourceBufRef.current;
      const t = targetBufRef.current;
      if (s && t) {
        const pid = `pair_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
        setPairId(pid);
        pairLoadedIdRef.current = null;
        await ensurePairLoadedInEngine(pid, s, t);
      } else if (nextSrc && fileExtLower(sourceName ?? "") === ".fbx") {
        await previewSingleFbx("source", nextSrc);
      } else if (nextTgt && fileExtLower(targetName ?? "") === ".fbx") {
        await previewSingleFbx("target", nextTgt);
      }
    },
    [ensurePairLoadedInEngine, previewSingleFbx, sourceName, targetName]
  );

  const validateAndReadRigFile = useCallback(
    async (file: File): Promise<ArrayBuffer | null> => {
      const ext = fileExtLower(file.name);
      if (ext !== ".glb" && ext !== ".fbx") {
        pushNotice({
          severity: "error",
          title: "Unsupported file format",
          message:
            "This file isn't a supported .glb or .fbx container. Export as .glb or Binary FBX 2014+.",
        });
        return null;
      }
      if (file.size > 50 * 1024 * 1024) {
        pushNotice({
          severity: "warning",
          title: "Large mesh in browser WASM",
          message: `${file.name} is ${(file.size / (1024 * 1024)).toFixed(0)} MB — expect a longer conversion.`,
        });
      }
      return file.arrayBuffer();
    },
    [pushNotice]
  );

  const handleUploadSource = useCallback(
    async (file: File) => {
      const buf = await validateAndReadRigFile(file);
      if (!buf) return;
      setConversionError(null);
      stage?.setStagePaused(false);
      setSourceName(file.name);
      sourceBufRef.current = buf;
      sourcePreviewBufRef.current = null;
      setHasSource(true);

      if (fileExtLower(file.name) === ".glb" && stage) {
        try {
          await stage.loadHeroGLB("source", buf.slice(0), { autoPlay: true });
        } catch {
          // Wait for engine loadPair structured diagnostics
        }
      }
      if (stage && !hasResult) {
        setViewMode("source");
      }

      if (targetBufRef.current) {
        const pid = `pair_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
        setPairId(pid);
        pairLoadedIdRef.current = null;
        setMappingOverrides({});
        setLowConfGate(null);
        await ensurePairLoadedInEngine(pid, buf, targetBufRef.current);
      } else if (fileExtLower(file.name) === ".fbx") {
        await previewSingleFbx("source", buf);
      }
    },
    [validateAndReadRigFile, stage, hasResult, ensurePairLoadedInEngine, previewSingleFbx]
  );

  const handleUploadTarget = useCallback(
    async (file: File) => {
      const buf = await validateAndReadRigFile(file);
      if (!buf) return;
      setConversionError(null);
      stage?.setStagePaused(false);
      setTargetName(file.name);
      targetBufRef.current = buf;
      targetPreviewBufRef.current = null;
      setHasTarget(true);

      if (fileExtLower(file.name) === ".glb" && stage) {
        try {
          const lr = await stage.loadHeroGLB("target", buf.slice(0), {
            autoPlay: false,
            normalizeDisplay: !keepOriginalVisualScale,
          });
          setTargetWasDisplayNormalized(lr.wasDisplayNormalized);
        } catch {
          // Wait for engine loadPair structured diagnostics
        }
      }
      if (stage && !hasResult) {
        setViewMode("target");
      }

      if (sourceBufRef.current) {
        const pid = `pair_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
        setPairId(pid);
        pairLoadedIdRef.current = null;
        setMappingOverrides({});
        setLowConfGate(null);
        await ensurePairLoadedInEngine(pid, sourceBufRef.current, buf);
      } else if (fileExtLower(file.name) === ".fbx") {
        await previewSingleFbx("target", buf);
      }
    },
    [
      validateAndReadRigFile,
      stage,
      keepOriginalVisualScale,
      hasResult,
      ensurePairLoadedInEngine,
      previewSingleFbx,
    ]
  );

  const handleSelectSourceSample = useCallback(
    async (url: string) => {
      const item = SOURCE_SAMPLES.find((s) => s.url === url);
      if (!item) return;
      const buf = await fetch(url).then((r) => r.arrayBuffer());
      setSourceName(item.label);
      sourceBufRef.current = buf;
      sourcePreviewBufRef.current = null;
      setHasSource(true);

      if (fileExtLower(url) === ".glb" && stage) {
        await stage.loadHeroGLB("source", buf.slice(0), { autoPlay: true });
      }
      await applyNewPairBuffers(buf, null);
    },
    [stage, applyNewPairBuffers]
  );

  const handleSelectTargetSample = useCallback(
    async (url: string) => {
      const item = TARGET_SAMPLES.find((s) => s.url === url);
      if (!item) return;
      const buf = await fetch(url).then((r) => r.arrayBuffer());
      setTargetName(`${item.label.split("·")[0].trim()}.glb`);
      targetBufRef.current = buf;
      targetPreviewBufRef.current = null;
      setHasTarget(true);
      if (stage) {
        await stage.loadHeroGLB("target", buf.slice(0), {
          autoPlay: false,
          normalizeDisplay: !keepOriginalVisualScale,
        });
      }
      await applyNewPairBuffers(null, buf);
    },
    [stage, keepOriginalVisualScale, applyNewPairBuffers]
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

      const seq = ++solveSeqRef.current;
      const startedAt = Date.now();

      setSolving(true);
      setShowCancel(true);
      setDrawerOpen(false);
      setLowConfGate(null);
      setConversionError(null);
      setConversionState({ step: "scanning" });
      setCurrentStage("scan");
      setCompletedStages(new Set());
      setStagePayloads({});
      stage?.setStagePaused(true);

      if (typeof requestAnimationFrame === "function") {
        requestAnimationFrame(() => cancelBtnRef.current?.focus());
      }

      try {
        await ensurePairLoadedInEngine(pairId, srcBuf, tgtBuf);
        if (cancelledSeqRef.current === seq) return;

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
              if (cancelledSeqRef.current === seq) return;
              setCurrentStage(st);
              setStagePayloads((prev) => ({ ...prev, [st]: payload }));
              setConversionState(
                mapSolverStageToProgress(st, payload, targetInspection?.jointCount ?? null)
              );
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

        if (cancelledSeqRef.current === seq) return;

        const remaining = computeRemainingFloorMs(
          startedAt,
          Date.now(),
          CONVERT_MIN_DISPLAY_MS
        );
        if (remaining > 0) {
          await new Promise((r) => setTimeout(r, remaining));
        }
        if (cancelledSeqRef.current === seq) return;

        if (res.ok) {
          resultBufRef.current = res.outputBuffer;
          setResultFormat(res.outputFormat);
          setHasResult(true);
          setMappingPlan(res.mapping);
          setReport(res.report);
          setTelemetry(res.telemetry);
          const sLabel = sourceName ?? "source.glb";
          const tLabel = targetName ?? "target.glb";
          const oLabel = `${fileStem(tLabel)}_snapped.${res.outputFormat}`;
          const formattedPy = res.pythonCode
            .replace("'source.glb'", JSON.stringify(sLabel))
            .replace("'target.glb'", JSON.stringify(tLabel))
            .replace("'output.glb'", JSON.stringify(oLabel));
          setPythonCode(formattedPy);

          const previewBuf =
            res.outputFormat === "fbx" && res.outputPreviewBuffer
              ? res.outputPreviewBuffer
              : res.outputBuffer;

          stage?.setStagePaused(false);
          if (stage) {
            await stage.loadHeroGLB("result", previewBuf.slice(0), {
              autoPlay: !prefersReducedMotion,
              clipIndex: 0,
              normalizeDisplay: !keepOriginalVisualScale,
            });
          }
          if (uiMode === "production") {
            setViewMode("result");
          }
          if (typeof requestAnimationFrame === "function") {
            requestAnimationFrame(() => downloadBtnRef.current?.focus());
          }
        } else if (res.reason === "low_confidence" && "mapping" in res) {
          stage?.setStagePaused(false);
          setMappingPlan(res.mapping);
          setLowConfGate({
            confidence: res.mapping.overallConfidence,
            message: res.message,
            plan: res.mapping,
          });
        } else if (res.code !== "CANCELLED") {
          setConversionError(
            mapConversionErrorState(
              res.code,
              res.message,
              Boolean(sourceBufRef.current && targetBufRef.current)
            )
          );
          mapEngineErrorToast(res.code, res.message);
        }
      } catch (err) {
        if (cancelledSeqRef.current === seq) return;
        const remaining = computeRemainingFloorMs(
          startedAt,
          Date.now(),
          CONVERT_MIN_DISPLAY_MS
        );
        if (remaining > 0) {
          await new Promise((r) => setTimeout(r, remaining));
        }
        if (cancelledSeqRef.current === seq) return;
        const msg = err instanceof Error ? err.message : String(err);
        setConversionError(
          mapConversionErrorState(
            "RUNTIME_ERROR",
            msg,
            Boolean(sourceBufRef.current && targetBufRef.current)
          )
        );
      } finally {
        if (cancelledSeqRef.current !== seq) {
          setSolving(false);
          setShowCancel(false);
          setConversionState(null);
        }
      }
    },
    [
      mappingOverrides,
      config,
      ensurePairLoadedInEngine,
      pairId,
      engine,
      playbackBySlot.source.activeClipIndex,
      targetInspection?.jointCount,
      sourceName,
      targetName,
      stage,
      prefersReducedMotion,
      keepOriginalVisualScale,
      uiMode,
      mapEngineErrorToast,
    ]
  );

  const handleCancelSolve = useCallback(() => {
    cancelledSeqRef.current = solveSeqRef.current;
    engine.cancelRetarget();
    pairLoadedIdRef.current = null;
    setSolving(false);
    setShowCancel(false);
    setConversionState(null);
    setConversionError(null);
    stage?.setStagePaused(false);
    pushNotice({
      severity: "info",
      title: "Conversion cancelled",
      message: "Conversion cancelled.",
    });
    if (typeof requestAnimationFrame === "function") {
      requestAnimationFrame(() => stageContainerRef.current?.focus());
    }
  }, [engine, stage, pushNotice]);

  const dismissConversionError = useCallback(() => {
    setConversionError(null);
    stage?.setStagePaused(false);
  }, [stage]);

  const studioStatus: StudioStatus = useMemo(
    () =>
      deriveStudioStatus({
        solving,
        runtimeReady: runtime.ready,
        runtimeDetail: runtime.detail,
        hasConversionError: conversionError !== null,
        hasResult,
        hasPair: hasSource && hasTarget,
      }),
    [solving, runtime.ready, runtime.detail, conversionError, hasResult, hasSource, hasTarget]
  );

  const handleOpenMapperModal = useCallback(async () => {
    const sBuf = sourceBufRef.current;
    const tBuf = targetBufRef.current;
    if (!sBuf || !tBuf || !stage) return;

    setConversionError(null);
    stage.setStagePaused(false);
    const loaded = await ensurePairLoadedInEngine(pairId, sBuf, tBuf);
    const sRender =
      (loaded?.ok && loaded.sourcePreviewBuffer ? loaded.sourcePreviewBuffer : null) ??
      sourcePreviewBufRef.current ??
      sBuf;
    const tRender =
      (loaded?.ok && loaded.targetPreviewBuffer ? loaded.targetPreviewBuffer : null) ??
      targetPreviewBufRef.current ??
      tBuf;

    setModalOpen(true);
    if (sourceInspection && targetInspection && mappingPlan) {
      await stage.loadModalPair(
        sRender.slice(0),
        tRender.slice(0),
        sourceInspection,
        targetInspection,
        mappingPlan.entries,
        mappingPlan.entries[0]?.targetNodeIndex ?? null,
        playbackBySlot.source.activeClipIndex
      );
    }
  }, [
    stage,
    ensurePairLoadedInEngine,
    pairId,
    sourceInspection,
    targetInspection,
    mappingPlan,
    playbackBySlot.source.activeClipIndex,
  ]);

  const handleRunLivePreviewForModal = useCallback(async (): Promise<ArrayBuffer | null> => {
    const sBuf = sourceBufRef.current;
    const tBuf = targetBufRef.current;
    if (!sBuf || !tBuf) return null;
    const res = await engine.retargetPair(
      pairId,
      {
        ...config,
        output_format: "glb", // modal preview uses direct fast glTF
        allow_low_confidence: true,
        compress_tolerance: 0,
        animation_index: playbackBySlot.source.activeClipIndex,
      },
      {
        sourceBuffer: sBuf,
        targetBuffer: tBuf,
        mappingOverrides:
          Object.keys(mappingOverrides).length > 0 ? mappingOverrides : null,
      }
    );
    if (res.ok) return res.outputBuffer;
    return null;
  }, [engine, pairId, config, playbackBySlot.source.activeClipIndex, mappingOverrides]);

  const handleToggleBonesAll = useCallback(
    (next: boolean) => {
      setShowBonesAll(next);
      setHelpersBySlot((prev) => ({
        source: { ...prev.source, skeleton: next },
        target: { ...prev.target, skeleton: next },
        result: { ...prev.result, skeleton: next },
      }));
      if (stage) {
        stage.setHeroHelpers("source", next, helpersBySlot.source.triads);
        stage.setHeroHelpers("target", next, helpersBySlot.target.triads);
        stage.setHeroHelpers("result", next, helpersBySlot.result.triads);
      }
    },
    [stage, helpersBySlot]
  );

  const toggleSlotHelper = useCallback(
    (id: Exclude<ViewportId, "modal">, field: "skeleton" | "triads") => {
      setHelpersBySlot((prev) => {
        const cur = prev[id];
        const nextSlot = { ...cur, [field]: !cur[field] };
        stage?.setHeroHelpers(id, nextSlot.skeleton, nextSlot.triads);
        return { ...prev, [id]: nextSlot };
      });
    },
    [stage]
  );

  const setPlaybackSpeed = useCallback(
    (spd: 0.5 | 1) => {
      setPlaybackSpeedState(spd);
      stage?.setPlaybackSpeed(spd);
    },
    [stage]
  );

  const keepOriginalScale = useCallback(() => {
    setConfig((c) => ({ ...c, normalize_scale: false }));
    setKeepOriginalVisualScale(true);
    pushNotice({
      severity: "info",
      title: "Original scale preserved",
      message: "Export will preserve the character's original world height without 1.75m normalization.",
    });
  }, [pushNotice]);

  const resolvedOutputExt: "glb" | "fbx" = useMemo(() => {
    if (config.output_format === "fbx" || config.output_format === "glb") {
      return config.output_format;
    }
    return targetInspection?.sourceFormat === "fbx" ? "fbx" : "glb";
  }, [config.output_format, targetInspection?.sourceFormat]);

  const downloadResult = useCallback(() => {
    const buf = resultBufRef.current;
    if (!buf) return;
    const ext = hasResult ? resultFormat : resolvedOutputExt;
    const stem = fileStem(targetName ?? "character");
    const outFilename = `${stem}_snapped.${ext}`;
    const blob = new Blob([buf], { type: "application/octet-stream" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = outFilename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }, [hasResult, resultFormat, resolvedOutputExt, targetName]);

  return {
    canvasRef,
    cancelBtnRef,
    downloadBtnRef,
    stageContainerRef,
    prefersReducedMotion,
    stage,
    runtime,
    prefetchRuntime,
    studioStatus,
    isConverting: solving,
    conversionState,
    conversionError,
    dismissConversionError,
    pairId,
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
    mappingOverrides,
    setMappingOverrides,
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
    stagePayloads,
    report,
    telemetry,
    pythonCode,
    targetWasDisplayNormalized,
    keepOriginalScale,
    drawerOpen,
    setDrawerOpen,
    modalOpen,
    setModalOpen,
    lowConfGate,
    setLowConfGate,
    notices,
    dismissNotice,
    playbackBySlot,
    setPlaybackBySlot,
    helpersBySlot,
    toggleSlotHelper,
    loadSamplePair,
    handleUploadSource,
    handleUploadTarget,
    handleSelectSourceSample,
    handleSelectTargetSample,
    executeRetarget,
    handleOpenMapperModal,
    handleRunLivePreviewForModal,
    downloadResult,
    resultBufRef,
    sourceBufRef,
    targetBufRef,
  };
}
