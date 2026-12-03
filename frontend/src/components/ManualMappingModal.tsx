import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  FlipHorizontal2,
  Ghost,
  Link2Off,
  Play,
  RotateCcw,
  Search,
  Square,
  X,
} from "lucide-react";
import type { BoneMappingEntry, SceneInspection } from "../types/boneSnap";
import type { ModalHoverInfo, ScissorStageManager } from "../three/ScissorStageManager";

interface ManualMappingModalProps {
  open: boolean;
  stage: ScissorStageManager | null;
  sourceInspection: SceneInspection | null;
  targetInspection: SceneInspection | null;
  entries: BoneMappingEntry[];
  overallConfidence: number;
  overrides: Record<string, string>;
  onChangeOverride: (targetName: string, sourceName: string | null) => void;
  onBatchOverrides: (next: Record<string, string>) => void;
  onRunLivePreview: () => Promise<ArrayBuffer | null>;
  onApplyAndClose: () => void;
  onClose: () => void;
}

export function ManualMappingModal({
  open,
  stage,
  sourceInspection,
  targetInspection,
  entries,
  overallConfidence,
  overrides,
  onChangeOverride,
  onBatchOverrides,
  onRunLivePreview,
  onApplyAndClose,
  onClose,
}: ManualMappingModalProps) {
  const modalViewportRef = useRef<HTMLDivElement | null>(null);
  const [selectedTargetNode, setSelectedTargetNode] = useState<number | null>(null);
  const [searchTarget, setSearchTarget] = useState("");
  const [filterMode, setFilterMode] = useState<"all" | "attention">("all");
  const [searchSource, setSearchSource] = useState("");
  const [ghostOverlay, setGhostOverlay] = useState(false);
  const [liveTesting, setLiveTesting] = useState(false);
  const [liveLoading, setLiveLoading] = useState(false);
  const [hoverInfo, setHoverInfo] = useState<ModalHoverInfo | null>(null);

  // Merge live overrides onto baseline MappingPlan entries for display & 3D rendering
  const effectiveEntries = useMemo(() => {
    if (!sourceInspection) return entries;
    const srcByName = new Map(sourceInspection.joints.map((j) => [j.name, j]));
    return entries.map((e) => {
      if (!(e.targetName in overrides)) return e;
      const ovName = overrides[e.targetName];
      if (!ovName) {
        return {
          ...e,
          sourceNodeIndex: null,
          sourceName: null,
          confidence: 0,
          strategy: "manual_unmapped",
          rationale: "Manually cleared by user.",
        };
      }
      const srcJoint = srcByName.get(ovName);
      return {
        ...e,
        sourceNodeIndex: srcJoint ? srcJoint.nodeIndex : e.sourceNodeIndex,
        sourceName: ovName,
        confidence: 1.0,
        strategy: "manual_override",
        rationale: "Manually snapped by user.",
      };
    });
  }, [entries, overrides, sourceInspection]);

  useEffect(() => {
    if (!open) return;
    if (selectedTargetNode === null && effectiveEntries.length > 0) {
      const firstIssue =
        effectiveEntries.find((e) => e.sourceNodeIndex === null || e.confidence < 0.6) ??
        effectiveEntries[0];
      setSelectedTargetNode(firstIssue.targetNodeIndex);
    }
  }, [open, effectiveEntries, selectedTargetNode]);

  // Keep latest callbacks/selections in refs so OrbitControls doesn't detach on every dot click
  const selectedRef = useRef<number | null>(selectedTargetNode);
  const entriesRef = useRef(effectiveEntries);
  const srcInspRef = useRef(sourceInspection);
  const onChangeOvrRef = useRef(onChangeOverride);
  selectedRef.current = selectedTargetNode;
  entriesRef.current = effectiveEntries;
  srcInspRef.current = sourceInspection;
  onChangeOvrRef.current = onChangeOverride;

  // Attach/detach scissor viewport only when modal opens/closes or stage changes
  useEffect(() => {
    if (!open || !stage || !modalViewportRef.current) return;
    const detach = stage.attachViewport("modal", modalViewportRef.current, {
      onHoverDot: setHoverInfo,
      onSelectDot: (side, nodeIndex) => {
        if (side === "target") {
          setSelectedTargetNode(nodeIndex);
          return;
        }
        // Clicked a source dot -> bind it to the currently selected target joint!
        const curSrcInsp = srcInspRef.current;
        const curSel = selectedRef.current;
        if (!curSrcInsp || curSel === null) return;
        const tgt = entriesRef.current.find((e) => e.targetNodeIndex === curSel);
        const src = curSrcInsp.joints.find((j) => j.nodeIndex === nodeIndex);
        if (tgt && src) {
          onChangeOvrRef.current(tgt.targetName, src.name);
        }
      },
    });
    return detach;
  }, [open, stage]);

  useEffect(() => {
    if (!open || !stage) return;
    stage.updateModalMappingVisuals(effectiveEntries, selectedTargetNode);
  }, [open, stage, effectiveEntries, selectedTargetNode]);

  useEffect(() => {
    if (!open) {
      setLiveTesting(false);
      setHoverInfo(null);
      setSelectedTargetNode(null);
      setGhostOverlay(false);
    }
  }, [open]);

  const selectedEntry = useMemo(
    () => effectiveEntries.find((e) => e.targetNodeIndex === selectedTargetNode) ?? null,
    [effectiveEntries, selectedTargetNode]
  );

  const targetJointByNode = useMemo(
    () => new Map((targetInspection?.joints ?? []).map((j) => [j.nodeIndex, j])),
    [targetInspection]
  );
  const sourceJointByNode = useMemo(
    () => new Map((sourceInspection?.joints ?? []).map((j) => [j.nodeIndex, j])),
    [sourceInspection]
  );

  const selectedTargetJoint =
    selectedEntry !== null ? targetJointByNode.get(selectedEntry.targetNodeIndex) ?? null : null;

  const canAutoMirror = useMemo(() => {
    if (!selectedTargetJoint || selectedTargetJoint.mirrorNodeIndex === null) return false;
    if (selectedEntry === null || typeof selectedEntry.sourceNodeIndex !== "number") return false;
    const srcJoint = sourceJointByNode.get(selectedEntry.sourceNodeIndex);
    return Boolean(srcJoint && srcJoint.mirrorNodeIndex !== null);
  }, [selectedTargetJoint, selectedEntry, sourceJointByNode]);

  const handleAutoMirrorOne = () => {
    if (!selectedTargetJoint || selectedTargetJoint.mirrorNodeIndex === null) return;
    if (selectedEntry === null || typeof selectedEntry.sourceNodeIndex !== "number") return;
    const mirrorTgt = targetJointByNode.get(selectedTargetJoint.mirrorNodeIndex);
    const curSrc = sourceJointByNode.get(selectedEntry.sourceNodeIndex);
    if (!mirrorTgt || !curSrc || curSrc.mirrorNodeIndex === null) return;
    const mirrorSrc = sourceJointByNode.get(curSrc.mirrorNodeIndex);
    if (!mirrorSrc) return;
    onChangeOverride(mirrorTgt.name, mirrorSrc.name);
  };

  const handleAutoMirrorAll = () => {
    const next = { ...overrides };
    let applied = 0;
    for (const entry of effectiveEntries) {
      if (typeof entry.sourceNodeIndex !== "number") continue;
      const tJoint = targetJointByNode.get(entry.targetNodeIndex);
      const sJoint = sourceJointByNode.get(entry.sourceNodeIndex);
      if (!tJoint || tJoint.mirrorNodeIndex === null || !sJoint || sJoint.mirrorNodeIndex === null) {
        continue;
      }
      const mTgt = targetJointByNode.get(tJoint.mirrorNodeIndex);
      const mSrc = sourceJointByNode.get(sJoint.mirrorNodeIndex);
      if (mTgt && mSrc && !(mTgt.name in next)) {
        next[mTgt.name] = mSrc.name;
        applied++;
      }
    }
    if (applied > 0) {
      onBatchOverrides(next);
    } else if (canAutoMirror) {
      handleAutoMirrorOne();
    }
  };

  const handleToggleGhost = () => {
    const next = !ghostOverlay;
    setGhostOverlay(next);
    stage?.setModalGhostOverlay(next);
  };

  const handleToggleLiveTest = async () => {
    if (!stage) return;
    if (liveTesting) {
      setLiveTesting(false);
      await stage.setModalLivePreview(null, false);
      return;
    }
    setLiveLoading(true);
    try {
      const buf = await onRunLivePreview();
      if (buf) {
        await stage.setModalLivePreview(buf, true);
        setLiveTesting(true);
      }
    } finally {
      setLiveLoading(false);
    }
  };

  const filteredTargets = useMemo(() => {
    const q = searchTarget.trim().toLowerCase();
    return effectiveEntries.filter((e) => {
      if (filterMode === "attention" && e.sourceNodeIndex !== null && e.confidence >= 0.65) {
        return false;
      }
      if (!q) return true;
      return (
        e.targetName.toLowerCase().includes(q) ||
        (e.canonicalSlot ?? "").toLowerCase().includes(q) ||
        (e.sourceName ?? "").toLowerCase().includes(q)
      );
    });
  }, [effectiveEntries, filterMode, searchTarget]);

  const filteredSourceJoints = useMemo(() => {
    const joints = sourceInspection?.joints ?? [];
    const q = searchSource.trim().toLowerCase();
    if (!q) return joints;
    return joints.filter((j) => j.name.toLowerCase().includes(q));
  }, [sourceInspection, searchSource]);

  const liveConfidencePct = useMemo(() => {
    if (effectiveEntries.length === 0) return Math.round(overallConfidence * 100);
    const mapped = effectiveEntries.filter((e) => e.sourceNodeIndex !== null);
    if (mapped.length === 0) return 0;
    const avg = mapped.reduce((acc, e) => acc + e.confidence, 0) / effectiveEntries.length;
    return Math.round(avg * 100);
  }, [effectiveEntries, overallConfidence]);

  if (!open) return null;

  return (
    <>
      <div
        className="fixed inset-0 z-[20] bg-[#04060b]/85 backdrop-blur-sm"
        onClick={onClose}
      />
      <div className="pointer-events-none fixed inset-0 z-[35] flex items-center justify-center p-3 sm:p-5">
        <div className="pointer-events-auto flex h-[90vh] w-full max-w-[1440px] flex-col overflow-hidden rounded-2xl border border-slate-700/80 bg-transparent shadow-2xl">
          {/* Header Bar */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-[#0d1320] px-4 py-3">
          <div className="flex items-center gap-3">
            <div>
              <h2 className="text-sm font-semibold text-white sm:text-base">
                Normalized 3D Bone Mapping Studio
              </h2>
              <p className="text-xs text-slate-400">
                Click a <span className="text-emerald-400">Green Target</span> joint, then click any{" "}
                <span className="text-amber-300">Yellow Source</span> joint in 3D or pick a ranked candidate.
              </p>
            </div>
            <span className="rounded-full border border-slate-700 bg-slate-900 px-2.5 py-0.5 font-mono text-xs text-cyan-300">
              {liveConfidencePct}% confidence · {Object.keys(overrides).length} manual
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleToggleGhost}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                ghostOverlay
                  ? "border-cyan-400/60 bg-cyan-500/15 text-cyan-200"
                  : "border-slate-700 bg-slate-800/80 text-slate-200 hover:border-slate-500"
              }`}
            >
              <Ghost className="h-3.5 w-3.5" />
              Ghost Overlay
            </button>

            <button
              type="button"
              onClick={handleAutoMirrorAll}
              title="Mirror current L ↔ R overrides symmetrically"
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-emerald-400/60 hover:text-emerald-200"
            >
              <FlipHorizontal2 className="h-3.5 w-3.5" />
              Auto-Mirror L ↔ R
            </button>

            <button
              type="button"
              disabled={liveLoading}
              onClick={handleToggleLiveTest}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                liveTesting
                  ? "border-amber-400/70 bg-amber-500/15 text-amber-200"
                  : "border-emerald-500/50 bg-emerald-500/15 text-emerald-200 hover:bg-emerald-500/25"
              }`}
            >
              {liveTesting ? <Square className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              {liveLoading ? "Solving Preview..." : liveTesting ? "Stop Live Test" : "Live Motion Test"}
            </button>

            <button
              type="button"
              onClick={() => stage?.resetCamera("modal")}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-700 bg-slate-800/80 px-2.5 py-1.5 text-xs text-slate-300 hover:text-white"
              title="Reset modal camera"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>

            <button
              type="button"
              onClick={onApplyAndClose}
              className="inline-flex items-center gap-1.5 rounded-lg bg-gradient-to-r from-cyan-500 to-emerald-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 shadow-sm hover:brightness-110"
            >
              <Check className="h-3.5 w-3.5" />
              Apply & Snap Rig
            </button>

            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-700 bg-slate-900 p-1.5 text-slate-400 hover:text-white"
              aria-label="Close mapping modal"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Main 3-column Body */}
        <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[290px_1fr_320px]">
          {/* Left Panel: Target Bones */}
          <div className="relative z-40 flex min-h-0 flex-col border-r border-slate-800 bg-[#0d1320]/95">
            <div className="space-y-2 border-b border-slate-800 p-3">
              <div className="relative">
                <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-slate-500" />
                <input
                  value={searchTarget}
                  onChange={(e) => setSearchTarget(e.target.value)}
                  placeholder="Filter target joints..."
                  className="w-full rounded-lg border border-slate-700/80 bg-slate-900 py-1.5 pr-3 pl-8 text-xs text-slate-200 placeholder:text-slate-500 focus:border-cyan-400 focus:outline-none"
                />
              </div>
              <div className="flex gap-1.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setFilterMode("all")}
                  className={`flex-1 rounded-md py-1 font-medium ${
                    filterMode === "all"
                      ? "bg-slate-700 text-white"
                      : "bg-slate-900 text-slate-400 hover:text-slate-200"
                  }`}
                >
                  All ({effectiveEntries.length})
                </button>
                <button
                  type="button"
                  onClick={() => setFilterMode("attention")}
                  className={`flex-1 rounded-md py-1 font-medium ${
                    filterMode === "attention"
                      ? "bg-amber-500/20 text-amber-300"
                      : "bg-slate-900 text-slate-400 hover:text-slate-200"
                  }`}
                >
                  Needs Attention (
                  {
                    effectiveEntries.filter(
                      (e) => e.sourceNodeIndex === null || e.confidence < 0.65
                    ).length
                  }
                  )
                </button>
              </div>
            </div>

            <div className="flex-1 space-y-1 overflow-y-auto p-2">
              {filteredTargets.map((entry) => {
                const isSel = entry.targetNodeIndex === selectedTargetNode;
                const badgeColor =
                  entry.sourceNodeIndex === null
                    ? "bg-rose-500"
                    : entry.confidence < 0.55
                      ? "bg-amber-400"
                      : "bg-emerald-400";
                return (
                  <button
                    key={entry.targetNodeIndex}
                    type="button"
                    onClick={() => setSelectedTargetNode(entry.targetNodeIndex)}
                    className={`flex w-full items-center justify-between rounded-lg border px-2.5 py-2 text-left transition ${
                      isSel
                        ? "border-cyan-400/70 bg-cyan-500/12"
                        : "border-transparent bg-slate-900/50 hover:border-slate-700"
                    }`}
                  >
                    <div className="min-w-0 flex-1 pr-2">
                      <div className="flex items-center gap-1.5">
                        <span className={`h-2 w-2 shrink-0 rounded-full ${badgeColor}`} />
                        <span className="truncate font-mono text-xs font-medium text-slate-100">
                          {entry.targetName}
                        </span>
                      </div>
                      <div className="mt-0.5 truncate pl-3.5 font-mono text-[10px] text-slate-400">
                        {entry.sourceName ? `← ${entry.sourceName}` : "Unmapped"}
                      </div>
                    </div>
                    <span className="shrink-0 font-mono text-[10px] text-slate-400">
                      {entry.sourceName ? `${Math.round(entry.confidence * 100)}%` : "--"}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Center 3D Normalized Scissor Stage */}
          <div className="relative z-35 min-h-[340px] flex-1 select-none bg-transparent">
            <div ref={modalViewportRef} className="h-full w-full" />

            {/* Corner Legends (pointer-events-none so OrbitControls & clicking work cleanly) */}
            <div className="pointer-events-none absolute top-3 left-3 flex flex-wrap gap-2 text-[11px]">
              <span className="rounded-md border border-emerald-500/40 bg-[#070b13]/85 px-2 py-1 font-mono text-emerald-300 backdrop-blur">
                ● Target ({targetInspection?.jointCount ?? 0})
              </span>
              <span className="rounded-md border border-amber-500/40 bg-[#070b13]/85 px-2 py-1 font-mono text-amber-300 backdrop-blur">
                ● Source ({sourceInspection?.jointCount ?? 0})
              </span>
              <span className="rounded-md border border-cyan-500/40 bg-[#070b13]/85 px-2 py-1 font-mono text-cyan-200 backdrop-blur">
                ◎ Top-3 Halo · Arc Link
              </span>
            </div>

            {hoverInfo && (
              <div className="pointer-events-none absolute bottom-3 left-3 rounded-lg border border-slate-700 bg-[#070b13]/90 px-3 py-1.5 font-mono text-xs text-slate-100 shadow">
                <span
                  className={
                    hoverInfo.side === "target" ? "text-emerald-400" : "text-amber-300"
                  }
                >
                  {hoverInfo.side.toUpperCase()}
                </span>
                {" · "}
                {hoverInfo.name}{" "}
                <span className="text-slate-500">(#{hoverInfo.nodeIndex})</span>
              </div>
            )}
          </div>

          {/* Right Panel: Candidate Inspector & Source Bone Search */}
          <div className="relative z-40 flex min-h-0 flex-col border-l border-slate-800 bg-[#0d1320]/95">
            {selectedEntry ? (
              <>
                <div className="space-y-2 border-b border-slate-800 p-3">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <div className="text-[10px] font-mono uppercase tracking-wider text-emerald-400">
                        Selected Target Bone
                      </div>
                      <div className="font-mono text-sm font-semibold text-white">
                        {selectedEntry.targetName}
                      </div>
                    </div>
                    {selectedEntry.canonicalSlot && (
                      <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-cyan-300">
                        {selectedEntry.canonicalSlot}
                      </span>
                    )}
                  </div>

                  <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="text-slate-400">Mapped Source:</span>
                      <div className="flex items-center gap-1.5">
                        {canAutoMirror && (
                          <button
                            type="button"
                            onClick={handleAutoMirrorOne}
                            className="rounded border border-slate-700 px-1.5 py-0.5 text-[10px] text-emerald-300 hover:border-emerald-400"
                          >
                            Mirror Pair
                          </button>
                        )}
                        {selectedEntry.sourceName && (
                          <button
                            type="button"
                            onClick={() => onChangeOverride(selectedEntry.targetName, null)}
                            className="inline-flex items-center gap-1 rounded border border-rose-500/40 bg-rose-500/10 px-1.5 py-0.5 text-[10px] text-rose-300 hover:bg-rose-500/20"
                          >
                            <Link2Off className="h-3 w-3" />
                            Clear
                          </button>
                        )}
                      </div>
                    </div>
                    <div className="mt-1 font-mono text-xs font-medium text-cyan-300">
                      {selectedEntry.sourceName ?? "Unmapped (static rest bone)"}
                    </div>
                    <p className="mt-1 text-[11px] leading-relaxed text-slate-400">
                      {selectedEntry.rationale}
                    </p>
                  </div>
                </div>

                {/* Ranked Top Candidates */}
                <div className="border-b border-slate-800 p-3">
                  <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-amber-300">
                    Top-3 Ranked Candidates
                  </div>
                  <div className="space-y-1">
                    {selectedEntry.candidates.slice(0, 3).map((cand, idx) => {
                      const active = selectedEntry.sourceNodeIndex === cand.sourceNodeIndex;
                      return (
                        <button
                          key={cand.sourceNodeIndex}
                          type="button"
                          onClick={() =>
                            onChangeOverride(selectedEntry.targetName, cand.sourceName)
                          }
                          className={`flex w-full items-center justify-between rounded-md border px-2.5 py-1.5 text-left text-xs transition ${
                            active
                              ? "border-cyan-400 bg-cyan-500/15 text-cyan-200"
                              : "border-slate-800 bg-slate-900/70 text-slate-200 hover:border-amber-400/50"
                          }`}
                        >
                          <span className="truncate font-mono">
                            #{idx + 1} {cand.sourceName}
                          </span>
                          <span className="ml-2 shrink-0 font-mono text-[11px] text-amber-300">
                            {Math.round(cand.score * 100)}%
                          </span>
                        </button>
                      );
                    })}
                    {selectedEntry.candidates.length === 0 && (
                      <div className="text-[11px] text-slate-500">
                        No structural candidates ranked; pick from all source joints below.
                      </div>
                    )}
                  </div>
                </div>

                {/* All Source Joints Picker */}
                <div className="flex min-h-0 flex-1 flex-col p-3">
                  <div className="mb-1.5 flex items-center justify-between font-mono text-[10px] uppercase tracking-wider text-slate-400">
                    <span>All Source Joints</span>
                    <span>{filteredSourceJoints.length}</span>
                  </div>
                  <div className="relative mb-2">
                    <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-slate-500" />
                    <input
                      value={searchSource}
                      onChange={(e) => setSearchSource(e.target.value)}
                      placeholder="Search any source bone..."
                      className="w-full rounded-lg border border-slate-700/80 bg-slate-900 py-1.5 pr-3 pl-8 text-xs text-slate-200 placeholder:text-slate-500 focus:border-amber-400 focus:outline-none"
                    />
                  </div>
                  <div className="flex-1 space-y-1 overflow-y-auto pr-1">
                    {filteredSourceJoints.map((src) => {
                      const active = selectedEntry.sourceNodeIndex === src.nodeIndex;
                      return (
                        <button
                          key={src.nodeIndex}
                          type="button"
                          onClick={() => onChangeOverride(selectedEntry.targetName, src.name)}
                          className={`flex w-full items-center justify-between rounded px-2 py-1 text-left font-mono text-[11px] transition ${
                            active
                              ? "bg-cyan-500/20 text-cyan-200"
                              : "text-slate-300 hover:bg-slate-800"
                          }`}
                        >
                          <span className="truncate">{src.name}</span>
                          <span className="text-[10px] text-slate-500">#{src.nodeIndex}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            ) : (
              <div className="flex flex-1 items-center justify-center p-6 text-center text-xs text-slate-500">
                Select a target bone from the left list or click a green dot in the 3D view.
              </div>
            )}
          </div>
        </div>
        </div>
      </div>
    </>
  );
}
