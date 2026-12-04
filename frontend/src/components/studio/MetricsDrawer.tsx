import { Check, ChevronDown, Copy, Terminal, X } from "lucide-react";
import { useState } from "react";
import type {
  ConversionTelemetry,
  RetargetReport,
  RuntimeStatus,
  SceneInspection,
} from "../../types/boneSnap";

interface MetricsDrawerProps {
  open: boolean;
  onClose: () => void;
  runtime: RuntimeStatus;
  sourceInspection: SceneInspection | null;
  targetInspection: SceneInspection | null;
  report: RetargetReport | null;
  telemetry: ConversionTelemetry | null;
  pythonCode: string;
}

export function MetricsDrawer({
  open,
  onClose,
  runtime,
  sourceInspection,
  targetInspection,
  report,
  telemetry,
  pythonCode,
}: MetricsDrawerProps) {
  const [copied, setCopied] = useState(false);
  const [diagOpen, setDiagOpen] = useState(false);

  if (!open) return null;

  const slideReduction =
    report && report.footSlideBeforeCmS > 1e-4
      ? Math.max(0, (1 - report.footSlideAfterCmS / report.footSlideBeforeCmS) * 100)
      : 0;

  const copySnippet = () => {
    if (!pythonCode) return;
    void navigator.clipboard.writeText(pythonCode);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <>
      <div
        className="fixed inset-0 z-[40] bg-black/50 backdrop-blur-[2px]"
        onClick={onClose}
      />
      <aside
        aria-label="Metrics and Python Inspector"
        className="fixed top-0 right-0 bottom-0 z-[45] flex w-full max-w-[380px] flex-col border-l border-white/[0.08] bg-[#13161F] shadow-2xl"
      >
        <div className="flex h-14 items-center justify-between border-b border-white/[0.08] px-4">
          <div className="flex items-center gap-2">
            <Terminal className="h-4 w-4 text-[#5EEAD4]" />
            <h2 className="font-display text-sm font-semibold text-[#F4F5F7]">
              Metrics &amp; Python
            </h2>
          </div>
          <button
            type="button"
            aria-label="Close Metrics and Python drawer"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#9CA3AF] hover:bg-white/[0.06] hover:text-[#F4F5F7]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-4">
          {/* Metrics summary */}
          <section>
            <h3 className="mb-2 text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
              Conversion Report
            </h3>
            {report ? (
              <div className="grid grid-cols-2 gap-2.5">
                <div className="rounded-xl border border-white/[0.08] bg-[#191D29] p-3">
                  <div className="text-[11px] text-[#9CA3AF]">Foot Slide</div>
                  <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-[#F4F5F7]">
                    {report.footSlideBeforeCmS.toFixed(1)} → {report.footSlideAfterCmS.toFixed(1)}{" "}
                    <span className="text-[11px] font-normal text-[#6B7280]">cm/s</span>
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[#34D399]">
                    -{slideReduction.toFixed(0)}% slip
                  </div>
                </div>

                <div className="rounded-xl border border-white/[0.08] bg-[#191D29] p-3">
                  <div className="text-[11px] text-[#9CA3AF]">Match Confidence</div>
                  <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-[#F4F5F7]">
                    {Math.round(report.overallConfidence * 100)}%
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[#9CA3AF]">
                    {report.mappedBoneCount}/{report.targetBoneCount} bones
                  </div>
                </div>

                <div className="rounded-xl border border-white/[0.08] bg-[#191D29] p-3">
                  <div className="text-[11px] text-[#9CA3AF]">Keyframes</div>
                  <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-[#F4F5F7]">
                    {report.keyframeCountBefore} → {report.keyframeCountAfter}
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] text-[#9CA3AF]">RDP curve decimated</div>
                </div>

                <div className="rounded-xl border border-white/[0.08] bg-[#191D29] p-3">
                  <div className="text-[11px] text-[#9CA3AF]">Rest Alignment</div>
                  <div className="mt-1 font-mono text-sm font-semibold tabular-nums text-[#F4F5F7]">
                    Δ {report.maxRestAlignmentDeg.toFixed(1)}°
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[#9CA3AF]">
                    Leg ratio {report.legScaleRatio.toFixed(2)}×
                  </div>
                </div>
              </div>
            ) : (
              <div className="rounded-xl border border-white/[0.08] bg-[#191D29] p-3 text-xs text-[#9CA3AF]">
                Run a conversion to inspect foot-slide reduction, rest pose alignment deltas, and
                keyframe compression.
              </div>
            )}
          </section>

          {/* Solver Stage Timings */}
          {telemetry && (
            <section>
              <h3 className="mb-2 text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
                Stage Timings
              </h3>
              <div className="divide-y divide-white/[0.06] rounded-xl border border-white/[0.08] bg-[#191D29]">
                {Object.entries(telemetry.stageTimingsMs).map(([stage, ms]) => (
                  <div
                    key={stage}
                    className="flex items-center justify-between px-3 py-2 text-xs"
                  >
                    <span className="font-mono uppercase text-[#9CA3AF]">{stage}</span>
                    <span className="font-mono tabular-nums text-[#F4F5F7]">{ms.toFixed(1)} ms</span>
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* Reproducible Python Code */}
          <section>
            <div className="mb-2 flex items-center justify-between">
              <h3 className="text-[11px] font-medium uppercase tracking-wider text-[#6B7280]">
                Reproducible Python CLI / API
              </h3>
              {pythonCode && (
                <button
                  type="button"
                  onClick={copySnippet}
                  className="inline-flex items-center gap-1 rounded-md border border-white/[0.1] bg-white/[0.04] px-2 py-1 text-[11px] font-medium text-[#5EEAD4] hover:border-[#5EEAD4]/40"
                >
                  {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                  {copied ? "Copied" : "Copy"}
                </button>
              )}
            </div>
            <pre className="max-h-56 overflow-auto rounded-xl border border-white/[0.08] bg-[#0A0C11] p-3 font-mono text-[11px] leading-relaxed text-[#9CA3AF]">
              {pythonCode ||
                `from bone_snap import retarget, RetargetConfig\n\nretarget("source.fbx", "target.glb", "output.glb")`}
            </pre>
          </section>

          {/* Runtime & Rig Diagnostics */}
          <section className="rounded-xl border border-white/[0.08] bg-[#191D29]">
            <button
              type="button"
              onClick={() => setDiagOpen((o) => !o)}
              className="flex w-full items-center justify-between px-3 py-2.5 text-left text-xs font-medium text-[#F4F5F7]"
            >
              <span>Engine &amp; Rig Diagnostics</span>
              <ChevronDown
                className={`h-4 w-4 text-[#9CA3AF] transition-transform ${
                  diagOpen ? "rotate-180" : ""
                }`}
              />
            </button>
            {diagOpen && (
              <div className="space-y-2 border-t border-white/[0.08] p-3 font-mono text-[11px] text-[#9CA3AF]">
                <div>
                  Runtime: {runtime.detail}
                  {runtime.warmupMs ? ` (${Math.round(runtime.warmupMs)} ms)` : ""}
                </div>
                {sourceInspection && (
                  <div>
                    Source: {sourceInspection.sourceFormat?.toUpperCase() ?? "GLB"} ·{" "}
                    {sourceInspection.jointCount} bones · {sourceInspection.heightM.toFixed(2)}m ·{" "}
                    {sourceInspection.upAxis} up
                  </div>
                )}
                {targetInspection && (
                  <div>
                    Target: {targetInspection.sourceFormat?.toUpperCase() ?? "GLB"} ·{" "}
                    {targetInspection.jointCount} bones · {targetInspection.heightM.toFixed(2)}m ·{" "}
                    {targetInspection.upAxis} up
                  </div>
                )}
                {(report?.diagnostics ?? []).map((d, i) => (
                  <div key={i} className="text-[#9CA3AF]">
                    [{d.code}] {d.message}
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </aside>
    </>
  );
}
