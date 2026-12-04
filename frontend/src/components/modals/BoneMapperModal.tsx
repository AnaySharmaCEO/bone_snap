import {
  Check,
  FlipHorizontal2,
  GitBranch,
  Layers,
  Play,
  RotateCcw,
  Search,
  Square,
  X,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { ModalHoverInfo, ScissorStageManager } from "../../three/ScissorStageManager";
import type { BoneMappingEntry, JointDot, SceneInspection } from "../../types/boneSnap";

export interface BoneMapperModalProps {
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

export function BoneMapperModal({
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
}: BoneMapperModalProps) {
  const modalViewportRef = useRef<HTMLDivElement | null>(null);
  const [selectedTargetNode, setSelectedTargetNode] = useState<number | null>(null);
  const [searchTerm, setSearchTerm] = useState("");
  const [filterMode, setFilterMode] = useState<"all" | "attention">("all");
  const [ghostOverlay, setGhostOverlay] = useState(false);
  const [liveTesting, setLiveTesting] = useState(false);
  const [liveBusy, setLiveBusy] = useState(false);
  const [hoverInfo, setHoverInfo] = useState<ModalHoverInfo | null>(null);

  const sourceJointByName = useMemo(() => {
    const m = new Map<string, JointDot>();
    for (const j of sourceInspection?.joints ?? []) m.set(j.name, j);
    return m;
  }, [sourceInspection]);

  const effectiveEntries = useMemo(() => {
    return entries.map((e) => {
      if (Object.prototype.hasOwnProperty.call(overrides, e.targetName)) {
        const srcName = overrides[e.targetName];
        const sJoint = srcName ? sourceJointByName.get(srcName) : undefined;
        return {
          ...e,
          sourceNodeIndex: sJoint ? sJoint.nodeIndex : null,
          sourceName: sJoint ? sJoint.name : srcName || null,
          confidence: sJoint ? 1.0 : 0.0,
          strategy: "manual_override",
        };
      }
      return e;
    });
  }, [entries, overrides, sourceJointByName]);

  const selectedEntry = useMemo(() => {
    return (
      effectiveEntries.find((e) => e.targetNodeIndex === selectedTargetNode) ??
      effectiveEntries.find((e) => e.confidence < 0.7 || e.sourceNodeIndex === null) ??
      effectiveEntries[0] ??
      null
    );
  }, [effectiveEntries, selectedTargetNode]);

  useEffect(() => {
    if (open && selectedEntry && selectedTargetNode === null) {
      setSelectedTargetNode(selectedEntry.targetNodeIndex);
    }
  }, [open, selectedEntry, selectedTargetNode]);

  // Escape closes cleanly
  useEffect(() => {
    if (!open) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  const selectedTargetNameRef = useRef<string | null>(null);
  useEffect(() => {
    selectedTargetNameRef.current = selectedEntry?.targetName ?? null;
  }, [selectedEntry]);

  // Attach modal scissor viewport while open
  useEffect(() => {
    if (!open || !stage || !modalViewportRef.current) return;
    const detach = stage.attachViewport("modal", modalViewportRef.current, {
      onHoverDot: setHoverInfo,
      onSelectDot: (side, nodeIndex) => {
        if (side === "target") {
          setSelectedTargetNode(nodeIndex);
          return;
        }
        const tName = selectedTargetNameRef.current;
        const sJoint = sourceInspection?.joints.find((j) => j.nodeIndex === nodeIndex);
        if (tName && sJoint) {
          onChangeOverride(tName, sJoint.name);
        }
      },
    });
    return detach;
  }, [open, stage, sourceInspection, onChangeOverride]);

  useEffect(() => {
    if (!open || !stage) return;
    stage.updateModalMappingVisuals(
      effectiveEntries,
      selectedEntry ? selectedEntry.targetNodeIndex : null
    );
  }, [open, stage, effectiveEntries, selectedEntry]);

  const filteredEntries = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return effectiveEntries.filter((e) => {
      if (filterMode === "attention" && e.sourceNodeIndex !== null && e.confidence >= 0.72) {
        return false;
      }
      if (!q) return true;
      return (
        e.targetName.toLowerCase().includes(q) ||
        (e.sourceName?.toLowerCase().includes(q) ?? false) ||
        (e.canonicalSlot?.toLowerCase().includes(q) ?? false)
      );
    });
  }, [effectiveEntries, filterMode, searchTerm]);

  if (!open) return null;

  const mappedCount = effectiveEntries.filter((e) => e.sourceNodeIndex !== null).length;
  const attentionCount = effectiveEntries.filter(
    (e) => e.sourceNodeIndex === null || e.confidence < 0.72
  ).length;
  const overrideCount = Object.keys(overrides).length;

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
    setLiveBusy(true);
    try {
      const buf = await onRunLivePreview();
      if (buf) {
        setLiveTesting(true);
        await stage.setModalLivePreview(buf, true);
      }
    } finally {
      setLiveBusy(false);
    }
  };

  const handleAutoMirror = () => {
    if (!sourceInspection || !targetInspection) return;
    const tByNode = new Map(targetInspection.joints.map((j) => [j.nodeIndex, j]));
    const sByNode = new Map(sourceInspection.joints.map((j) => [j.nodeIndex, j]));
    const next = { ...overrides };
    let added = 0;

    for (const entry of effectiveEntries) {
      if (entry.sourceNodeIndex === null) continue;
      const tJoint = tByNode.get(entry.targetNodeIndex);
      const sJoint = sByNode.get(entry.sourceNodeIndex);
      if (
        !tJoint ||
        !sJoint ||
        tJoint.mirrorNodeIndex === null ||
        sJoint.mirrorNodeIndex === null
      ) {
        continue;
      }
      const tMirror = tByNode.get(tJoint.mirrorNodeIndex);
      const sMirror = sByNode.get(sJoint.mirrorNodeIndex);
      if (tMirror && sMirror && !Object.prototype.hasOwnProperty.call(next, tMirror.name)) {
        next[tMirror.name] = sMirror.name;
        added += 1;
      }
    }
    if (added > 0) {
      onBatchOverrides(next);
    }
  };

  const handleClearOverrides = () => {
    onBatchOverrides({});
  };

  const confPct = Math.round(overallConfidence * 100);

  return (
    <>
      <div
        className="fixed inset-0 z-[20] bg-[#04060b]/85 backdrop-blur-sm"
        onClick={onClose}
      />
      <div
        className="pointer-events-none fixed inset-0 z-[35] flex items-center justify-center p-3 sm:p-5"
        role="dialog"
        aria-modal="true"
        aria-label="Bone correspondence editor"
      >
        <div className="pointer-events-auto flex h-[88vh] w-full max-w-[1100px] flex-col overflow-hidden rounded-2xl border border-white/[0.12] bg-transparent shadow-2xl">
          {/* Header */}
          <div className="flex h-14 shrink-0 items-center justify-between border-b border-white/[0.08] bg-[#13161F]/95 px-4 backdrop-blur-md">
            <div className="flex items-center gap-3">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#5EEAD4]/15 text-[#5EEAD4]">
                <GitBranch className="h-4 w-4" />
              </div>
              <div>
                <h2 className="font-display text-sm font-semibold text-[#F4F5F7]">
                  Map Bones
                </h2>
                <p className="text-[11px] text-[#9CA3AF]">
                  <span className="text-[#6AA8FF]">Target (Blue)</span> ↔{" "}
                  <span className="text-[#FFB454]">Source (Amber)</span> · Click any 3D joint or
                  pick a top candidate
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2.5">
              <span className="hidden rounded-full border border-white/[0.1] bg-[#191D29] px-2.5 py-1 font-mono text-[11px] tabular-nums text-[#F4F5F7] sm:inline-block">
                {mappedCount}/{effectiveEntries.length} mapped · {confPct}% conf
              </span>
              <button
                type="button"
                aria-label="Close bone mapper"
                onClick={onClose}
                className="rounded-lg border border-white/[0.1] bg-[#191D29] p-1.5 text-[#9CA3AF] hover:text-[#F4F5F7]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          </div>

          {/* Main 2-column body: Left list + Center/Right 3D Viewport */}
          <div className="flex min-h-0 flex-1 flex-col md:flex-row">
            {/* Left Bone Correspondence Rail */}
            <aside className="flex w-full shrink-0 flex-col border-b border-white/[0.08] bg-[#13161F]/95 md:w-80 md:border-r md:border-b-0">
              <div className="space-y-2 border-b border-white/[0.08] p-3">
                <div className="relative">
                  <Search className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-[#6B7280]" />
                  <input
                    type="text"
                    value={searchTerm}
                    onChange={(e) => setSearchTerm(e.target.value)}
                    placeholder="Filter bones or slots…"
                    className="w-full rounded-lg border border-white/[0.1] bg-[#191D29] py-1.5 pr-3 pl-8 text-xs text-[#F4F5F7] placeholder:text-[#6B7280]"
                  />
                </div>
                <div className="flex gap-1.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setFilterMode("all")}
                    className={`flex-1 rounded-md px-2 py-1 font-medium ${
                      filterMode === "all"
                        ? "bg-white/[0.1] text-[#F4F5F7]"
                        : "text-[#9CA3AF] hover:bg-white/[0.04]"
                    }`}
                  >
                    All ({effectiveEntries.length})
                  </button>
                  <button
                    type="button"
                    onClick={() => setFilterMode("attention")}
                    className={`flex-1 rounded-md px-2 py-1 font-medium ${
                      filterMode === "attention"
                        ? "bg-[#FBBF24]/15 text-[#FBBF24]"
                        : "text-[#9CA3AF] hover:bg-white/[0.04]"
                    }`}
                  >
                    Needs review ({attentionCount})
                  </button>
                </div>
              </div>

              <div className="flex-1 divide-y divide-white/[0.05] overflow-y-auto">
                {filteredEntries.map((entry) => {
                  const isSel = selectedEntry?.targetNodeIndex === entry.targetNodeIndex;
                  const pct = Math.round(entry.confidence * 100);
                  const dotCls =
                    entry.sourceNodeIndex === null
                      ? "bg-[#F87171]"
                      : entry.confidence < 0.72
                        ? "bg-[#FBBF24]"
                        : "bg-[#34D399]";
                  return (
                    <button
                      key={entry.targetNodeIndex}
                      type="button"
                      onClick={() => setSelectedTargetNode(entry.targetNodeIndex)}
                      className={`flex w-full items-center justify-between gap-2 px-3 py-2 text-left transition-colors ${
                        isSel ? "bg-[#5EEAD4]/10" : "hover:bg-white/[0.03]"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className={`h-2 w-2 shrink-0 rounded-full ${dotCls}`} />
                          <span className="truncate text-xs font-medium text-[#F4F5F7]">
                            {entry.targetName}
                          </span>
                        </div>
                        <div className="mt-0.5 truncate pl-3.5 font-mono text-[11px] text-[#9CA3AF]">
                          → {entry.sourceName ?? "Unmapped"}
                        </div>
                      </div>
                      <span className="shrink-0 font-mono text-[10px] tabular-nums text-[#6B7280]">
                        {pct}%
                      </span>
                    </button>
                  );
                })}
              </div>

              {/* Selected bone Top-3 Candidates */}
              {selectedEntry && (
                <div className="border-t border-white/[0.08] bg-[#191D29] p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="truncate text-xs font-semibold text-[#6AA8FF]">
                      {selectedEntry.targetName}
                    </span>
                    {selectedEntry.sourceName && (
                      <button
                        type="button"
                        onClick={() => onChangeOverride(selectedEntry.targetName, null)}
                        className="text-[10px] font-medium text-[#F87171] hover:underline"
                      >
                        Clear
                      </button>
                    )}
                  </div>
                  <div className="mt-2 space-y-1.5">
                    {selectedEntry.candidates.slice(0, 3).map((c) => {
                      const active = selectedEntry.sourceName === c.sourceName;
                      return (
                        <button
                          key={c.sourceNodeIndex}
                          type="button"
                          onClick={() =>
                            onChangeOverride(selectedEntry.targetName, c.sourceName)
                          }
                          className={`flex w-full items-center justify-between rounded-lg border px-2.5 py-1.5 text-left text-[11px] transition-colors ${
                            active
                              ? "border-[#5EEAD4]/60 bg-[#5EEAD4]/12 text-[#F4F5F7]"
                              : "border-white/[0.08] bg-[#13161F] text-[#9CA3AF] hover:border-white/[0.16] hover:text-[#F4F5F7]"
                          }`}
                        >
                          <span className="truncate font-mono text-[#FFB454]">{c.sourceName}</span>
                          <span className="ml-2 shrink-0 font-mono tabular-nums text-[#9CA3AF]">
                            {Math.round(c.score * 100)}%
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </aside>

            {/* Transparent Cutout revealing shared WebGL Canvas */}
            <div className="relative flex-1 bg-transparent">
              <div ref={modalViewportRef} className="h-full w-full cursor-grab active:cursor-grabbing" />

              {/* Viewport Top Toolbar */}
              <div className="pointer-events-none absolute top-3 right-3 left-3 flex flex-wrap items-center justify-between gap-2">
                <div className="pointer-events-auto flex items-center gap-1.5 rounded-full border border-white/[0.1] bg-[#13161F]/85 px-2.5 py-1 text-[11px] backdrop-blur-md">
                  <span className="inline-block h-2 w-2 rounded-full bg-[#6AA8FF]" />
                  <span className="text-[#9CA3AF]">Target</span>
                  <span className="mx-1 text-[#6B7280]">|</span>
                  <span className="inline-block h-2 w-2 rounded-full bg-[#FFB454]" />
                  <span className="text-[#9CA3AF]">Source</span>
                </div>

                <div className="pointer-events-auto flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    onClick={handleToggleGhost}
                    className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium backdrop-blur-md ${
                      ghostOverlay
                        ? "border-[#5EEAD4]/50 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                        : "border-white/[0.1] bg-[#13161F]/85 text-[#F4F5F7] hover:bg-[#191D29]"
                    }`}
                  >
                    <Layers className="h-3.5 w-3.5" />
                    Ghost Overlay
                  </button>
                  <button
                    type="button"
                    onClick={handleAutoMirror}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-white/[0.1] bg-[#13161F]/85 px-2.5 py-1.5 text-xs font-medium text-[#F4F5F7] backdrop-blur-md hover:bg-[#191D29]"
                  >
                    <FlipHorizontal2 className="h-3.5 w-3.5" />
                    Auto-Mirror L↔R
                  </button>
                  <button
                    type="button"
                    disabled={liveBusy}
                    onClick={() => void handleToggleLiveTest()}
                    className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium backdrop-blur-md ${
                      liveTesting
                        ? "border-[#5EEAD4]/50 bg-[#5EEAD4]/15 text-[#5EEAD4]"
                        : "border-white/[0.1] bg-[#13161F]/85 text-[#F4F5F7] hover:bg-[#191D29]"
                    }`}
                  >
                    {liveTesting ? (
                      <Square className="h-3.5 w-3.5" />
                    ) : (
                      <Play className="h-3.5 w-3.5" />
                    )}
                    {liveBusy ? "Sampling..." : liveTesting ? "Stop Test" : "Test Motion"}
                  </button>
                </div>
              </div>

              {hoverInfo && (
                <div className="pointer-events-none absolute bottom-3 left-3 rounded-lg border border-white/[0.12] bg-[#0A0C11]/90 px-2.5 py-1 font-mono text-[11px] text-[#F4F5F7] backdrop-blur-md">
                  <span
                    className={
                      hoverInfo.side === "target" ? "text-[#6AA8FF]" : "text-[#FFB454]"
                    }
                  >
                    {hoverInfo.side.toUpperCase()}
                  </span>{" "}
                  · {hoverInfo.name}
                </div>
              )}
            </div>
          </div>

          {/* Footer Action Bar */}
          <div className="flex h-14 shrink-0 items-center justify-between border-t border-white/[0.08] bg-[#13161F]/95 px-4 backdrop-blur-md">
            <div className="flex items-center gap-2 text-xs text-[#9CA3AF]">
              <span>
                Overrides active:{" "}
                <strong className="font-mono tabular-nums text-[#F4F5F7]">{overrideCount}</strong>
              </span>
              {overrideCount > 0 && (
                <button
                  type="button"
                  onClick={handleClearOverrides}
                  className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-[11px] text-[#9CA3AF] hover:bg-white/[0.06] hover:text-[#F4F5F7]"
                >
                  <RotateCcw className="h-3 w-3" />
                  Reset overrides
                </button>
              )}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-white/[0.12] px-3.5 py-1.5 text-xs font-medium text-[#9CA3AF] hover:text-[#F4F5F7]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={onApplyAndClose}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#5EEAD4] px-4 py-1.5 text-xs font-semibold text-[#0A0C11] hover:bg-[#99F6E4]"
              >
                <Check className="h-3.5 w-3.5" />
                Apply Mapping &amp; Convert
              </button>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}
