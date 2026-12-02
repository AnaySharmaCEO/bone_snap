import { useState } from "react";
import { Check, ChevronDown, ChevronUp, Code2, Copy, Sliders } from "lucide-react";
import type {
  ConversionTelemetry,
  RetargetConfigInput,
  RetargetReport,
  RootMotionMode,
} from "../types/boneSnap";

interface DiagnosticsDrawerProps {
  config: RetargetConfigInput;
  onChangeConfig: (next: RetargetConfigInput) => void;
  report: RetargetReport | null;
  telemetry: ConversionTelemetry | null;
  pythonCode: string;
}

export function DiagnosticsDrawer({
  config,
  onChangeConfig,
  report,
  telemetry,
  pythonCode,
}: DiagnosticsDrawerProps) {
  const [expanded, setExpanded] = useState(true);
  const [copied, setCopied] = useState(false);

  const handleCopyPython = async () => {
    if (!pythonCode) return;
    await navigator.clipboard.writeText(pythonCode);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <section className="rounded-2xl border border-slate-800/90 bg-[#0c111c]/95 shadow-lg">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full items-center justify-between px-4 py-3 text-left"
      >
        <div className="flex items-center gap-2.5">
          <Sliders className="h-4 w-4 text-cyan-400" />
          <span className="text-sm font-semibold text-slate-100">
            Solver Controls, Telemetry & Reproducible Python
          </span>
          {report && (
            <span className="hidden rounded-full border border-emerald-500/35 bg-emerald-500/10 px-2.5 py-0.5 font-mono text-[11px] text-emerald-300 sm:inline-block">
              Slide {report.footSlideBeforeCmS.toFixed(1)} → {report.footSlideAfterCmS.toFixed(1)} cm/s ·{" "}
              {report.keyframeCountBefore} → {report.keyframeCountAfter} keys
            </span>
          )}
        </div>
        {expanded ? (
          <ChevronUp className="h-4 w-4 text-slate-400" />
        ) : (
          <ChevronDown className="h-4 w-4 text-slate-400" />
        )}
      </button>

      {expanded && (
        <div className="grid gap-4 border-t border-slate-800/80 p-4 lg:grid-cols-[1.05fr_1.15fr_1fr]">
          {/* Column 1: Live Solver Tunables */}
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/45 p-3.5">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Retargeting Parameters
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-2">
                <span className="text-slate-200">IK Foot-Lock</span>
                <input
                  type="checkbox"
                  checked={config.ik_foot_lock}
                  onChange={(e) => onChangeConfig({ ...config, ik_foot_lock: e.target.checked })}
                  className="accent-cyan-400"
                />
              </label>

              <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-slate-950/60 px-2.5 py-2">
                <span className="text-slate-200">Pose Align</span>
                <input
                  type="checkbox"
                  checked={config.rest_pose_align}
                  onChange={(e) =>
                    onChangeConfig({ ...config, rest_pose_align: e.target.checked })
                  }
                  className="accent-cyan-400"
                />
              </label>
            </div>

            <label className="block space-y-1 text-xs">
              <span className="text-slate-400">Root Motion Mode</span>
              <select
                value={config.root_motion_mode}
                onChange={(e) =>
                  onChangeConfig({
                    ...config,
                    root_motion_mode: e.target.value as RootMotionMode,
                  })
                }
                className="w-full rounded-lg border border-slate-700/80 bg-slate-950 px-2.5 py-1.5 font-mono text-xs text-slate-100 focus:border-cyan-400 focus:outline-none"
              >
                <option value="in_place">in_place (loop XZ lock, keep stride IK)</option>
                <option value="preserve">preserve (scaled locomotion travel)</option>
                <option value="bake_to_root">bake_to_root (root node XZ + hips Y)</option>
                <option value="none">none (zero hip translation)</option>
              </select>
            </label>

            <div className="grid grid-cols-3 gap-2 pt-1 text-[11px]">
              <label className="space-y-1">
                <div className="flex justify-between text-slate-400">
                  <span>Clavicle</span>
                  <span className="font-mono text-slate-200">
                    {config.clavicle_carryover.toFixed(2)}
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.6}
                  step={0.05}
                  value={config.clavicle_carryover}
                  onChange={(e) =>
                    onChangeConfig({
                      ...config,
                      clavicle_carryover: Number(e.target.value),
                    })
                  }
                  className="w-full accent-cyan-400"
                />
              </label>

              <label className="space-y-1">
                <div className="flex justify-between text-slate-400">
                  <span>Twist Share</span>
                  <span className="font-mono text-slate-200">
                    {config.twist_distribution.toFixed(2)}
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={config.twist_distribution}
                  onChange={(e) =>
                    onChangeConfig({
                      ...config,
                      twist_distribution: Number(e.target.value),
                    })
                  }
                  className="w-full accent-cyan-400"
                />
              </label>

              <label className="space-y-1">
                <div className="flex justify-between text-slate-400">
                  <span>RDP ε</span>
                  <span className="font-mono text-slate-200">
                    {config.compress_tolerance.toFixed(4)}
                  </span>
                </div>
                <input
                  type="range"
                  min={0.0005}
                  max={0.01}
                  step={0.0005}
                  value={config.compress_tolerance}
                  onChange={(e) =>
                    onChangeConfig({
                      ...config,
                      compress_tolerance: Number(e.target.value),
                    })
                  }
                  className="w-full accent-cyan-400"
                />
              </label>
            </div>
          </div>

          {/* Column 2: Quantitative Proof Readouts */}
          <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/45 p-3.5">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Diagnostic Proof Readout
            </div>
            {report ? (
              <>
                <div className="grid grid-cols-2 gap-2 font-mono text-xs sm:grid-cols-3">
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
                    <div className="text-[10px] text-slate-400">Mapped Bones</div>
                    <div className="text-sm font-semibold text-emerald-300">
                      {report.mappedBoneCount}/{report.targetBoneCount}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
                    <div className="text-[10px] text-slate-400">Armature Scale</div>
                    <div className="text-sm font-semibold text-slate-100">
                      {report.sourceArmatureScale.toFixed(2)} → {report.targetArmatureScale.toFixed(2)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
                    <div className="text-[10px] text-slate-400">Leg Ratio</div>
                    <div className="text-sm font-semibold text-cyan-300">
                      {report.legScaleRatio.toFixed(2)}×
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
                    <div className="text-[10px] text-slate-400">Max Rest Δ</div>
                    <div className="text-sm font-semibold text-amber-300">
                      {report.maxRestAlignmentDeg.toFixed(1)}°
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
                    <div className="text-[10px] text-slate-400">Foot Slide</div>
                    <div className="text-sm font-semibold text-emerald-300">
                      {report.footSlideBeforeCmS.toFixed(1)} → {report.footSlideAfterCmS.toFixed(1)} cm/s
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-2">
                    <div className="text-[10px] text-slate-400">RDP Keys</div>
                    <div className="text-sm font-semibold text-slate-100">
                      {report.keyframeCountBefore} → {report.keyframeCountAfter}
                    </div>
                  </div>
                </div>

                {report.diagnostics.length > 0 && (
                  <div className="max-h-24 space-y-1 overflow-y-auto pr-1 text-[11px]">
                    {report.diagnostics.map((d, idx) => (
                      <div
                        key={`${d.code}_${idx}`}
                        className={`rounded border px-2 py-1 font-mono ${
                          d.severity === "error"
                            ? "border-rose-500/40 bg-rose-500/10 text-rose-200"
                            : d.severity === "warning"
                              ? "border-amber-500/40 bg-amber-500/10 text-amber-200"
                              : "border-slate-800 bg-slate-950/60 text-slate-300"
                        }`}
                      >
                        [{d.code}] {d.message}
                      </div>
                    ))}
                  </div>
                )}

                {telemetry && telemetry.stageTimingsMs && (
                  <div className="flex flex-wrap gap-2 font-mono text-[10px] text-slate-400">
                    {Object.entries(telemetry.stageTimingsMs).map(([k, v]) => (
                      <span key={k} className="rounded bg-slate-950 px-1.5 py-0.5">
                        {k}: {Number(v).toFixed(0)}ms
                      </span>
                    ))}
                  </div>
                )}
              </>
            ) : (
              <div className="flex h-36 items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
                Click &ldquo;Snap Rig & Retarget&rdquo; to inspect full pose-normalization, IK contact, and curve compression metrics.
              </div>
            )}
          </div>

          {/* Column 3: Reproducible Python Export */}
          <div className="flex flex-col rounded-xl border border-slate-800 bg-slate-900/45 p-3.5">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                <Code2 className="h-3.5 w-3.5 text-cyan-400" />
                <span>Reproducible Python</span>
              </div>
              <button
                type="button"
                disabled={!pythonCode}
                onClick={handleCopyPython}
                className="inline-flex items-center gap-1 rounded-md border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-[11px] text-slate-200 hover:border-cyan-400 disabled:opacity-40"
              >
                {copied ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                {copied ? "Copied" : "Copy"}
              </button>
            </div>
            <pre className="flex-1 overflow-auto rounded-lg border border-slate-800 bg-[#070a11] p-2.5 font-mono text-[11px] leading-relaxed text-cyan-200/90">
              {pythonCode ||
                `import bone_snap\n\nbone_snap.retarget(\n    "anim_hero_strut.glb",\n    "char_mech_chibi.glb",\n    "snapped_output.glb",\n    ik_foot_lock=${config.ik_foot_lock ? "True" : "False"},\n    root_motion_mode="${config.root_motion_mode}",\n)`}
            </pre>
          </div>
        </div>
      )}
    </section>
  );
}
