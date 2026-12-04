import { ArrowUpRight, ChevronDown } from "lucide-react";
import { useState, type Dispatch, type SetStateAction } from "react";
import type { RetargetConfigInput, RootMotionMode } from "../../types/boneSnap";

interface OutputCardProps {
  config: RetargetConfigInput;
  resolvedFormat: "glb" | "fbx";
  setConfig: Dispatch<SetStateAction<RetargetConfigInput>>;
  onOpenMetrics: () => void;
}

export function OutputCard({
  config,
  resolvedFormat,
  setConfig,
  onOpenMetrics,
}: OutputCardProps) {
  const [advOpen, setAdvOpen] = useState(false);

  const motionIsInPlace =
    config.root_motion_mode === "in_place" || config.root_motion_mode === "none";

  return (
    <section className="rounded-xl border border-white/[0.08] bg-[#191D29] p-3">
      {/* Output Format Segmented Control */}
      <div>
        <div className="mb-1.5 flex items-center justify-between">
          <span className="text-xs font-semibold text-[#F4F5F7]">Output Format</span>
          {config.output_format === "auto" && (
            <span className="font-mono text-[10px] text-[#6B7280]">
              Auto ({resolvedFormat.toUpperCase()})
            </span>
          )}
        </div>
        <div className="grid grid-cols-2 gap-1 rounded-lg border border-white/[0.08] bg-[#13161F] p-1">
          {(["glb", "fbx"] as const).map((fmt) => {
            const active = resolvedFormat === fmt;
            return (
              <button
                key={fmt}
                type="button"
                onClick={() => setConfig((c) => ({ ...c, output_format: fmt }))}
                className={`rounded-md py-1.5 font-mono text-xs font-medium uppercase transition-colors ${
                  active
                    ? "bg-[#5EEAD4]/18 text-[#5EEAD4]"
                    : "text-[#9CA3AF] hover:text-[#F4F5F7]"
                }`}
              >
                .{fmt}
              </button>
            );
          })}
        </div>
      </div>

      {/* Motion Style Toggle */}
      <div className="mt-3">
        <span className="mb-1.5 block text-xs font-medium text-[#9CA3AF]">Motion style</span>
        <div className="grid grid-cols-2 gap-1 rounded-lg border border-white/[0.08] bg-[#13161F] p-1">
          <button
            type="button"
            onClick={() => setConfig((c) => ({ ...c, root_motion_mode: "in_place" }))}
            className={`rounded-md py-1 text-[11px] font-medium transition-colors ${
              motionIsInPlace
                ? "bg-white/[0.1] text-[#F4F5F7]"
                : "text-[#9CA3AF] hover:text-[#F4F5F7]"
            }`}
          >
            Keep in place
          </button>
          <button
            type="button"
            onClick={() => setConfig((c) => ({ ...c, root_motion_mode: "preserve" }))}
            className={`rounded-md py-1 text-[11px] font-medium transition-colors ${
              !motionIsInPlace
                ? "bg-white/[0.1] text-[#F4F5F7]"
                : "text-[#9CA3AF] hover:text-[#F4F5F7]"
            }`}
          >
            Move forward
          </button>
        </div>
      </div>

      {/* Core Checkboxes */}
      <div className="mt-3 space-y-2 border-t border-white/[0.06] pt-3">
        <label className="flex cursor-pointer items-center justify-between text-xs text-[#F4F5F7]">
          <span>Foot-lock IK</span>
          <input
            type="checkbox"
            checked={config.ik_foot_lock}
            onChange={(e) => setConfig((c) => ({ ...c, ik_foot_lock: e.target.checked }))}
            className="h-4 w-4 accent-[#5EEAD4]"
          />
        </label>

        <label className="flex cursor-pointer items-center justify-between text-xs text-[#F4F5F7]">
          <span>Normalize scale</span>
          <input
            type="checkbox"
            checked={config.normalize_scale}
            onChange={(e) => setConfig((c) => ({ ...c, normalize_scale: e.target.checked }))}
            className="h-4 w-4 accent-[#5EEAD4]"
          />
        </label>
      </div>

      {/* Collapsed Advanced Accordion */}
      <div className="mt-3 border-t border-white/[0.06] pt-2">
        <button
          type="button"
          onClick={() => setAdvOpen((v) => !v)}
          className="flex w-full items-center justify-between py-1 text-xs font-medium text-[#9CA3AF] hover:text-[#F4F5F7]"
        >
          <span>Advanced</span>
          <ChevronDown
            className={`h-3.5 w-3.5 transition-transform ${advOpen ? "rotate-180" : ""}`}
          />
        </button>

        {advOpen && (
          <div className="mt-2 space-y-3 rounded-lg border border-white/[0.06] bg-[#13161F] p-2.5 text-[11px]">
            <label className="flex cursor-pointer items-center justify-between text-[#F4F5F7]">
              <span>Rest-pose align</span>
              <input
                type="checkbox"
                checked={config.rest_pose_align}
                onChange={(e) =>
                  setConfig((c) => ({ ...c, rest_pose_align: e.target.checked }))
                }
                className="h-3.5 w-3.5 accent-[#5EEAD4]"
              />
            </label>

            <div>
              <label className="mb-1 block text-[#9CA3AF]">Root motion mode</label>
              <select
                value={config.root_motion_mode}
                onChange={(e) =>
                  setConfig((c) => ({
                    ...c,
                    root_motion_mode: e.target.value as RootMotionMode,
                  }))
                }
                className="w-full rounded border border-white/[0.1] bg-[#191D29] px-2 py-1 text-[11px] text-[#F4F5F7]"
              >
                <option value="in_place">in_place (zero XZ drift)</option>
                <option value="preserve">preserve (scaled world travel)</option>
                <option value="bake_to_root">bake_to_root</option>
                <option value="none">none</option>
              </select>
            </div>

            <div>
              <div className="flex justify-between text-[#9CA3AF]">
                <span>Clavicle carryover</span>
                <span className="font-mono tabular-nums text-[#F4F5F7]">
                  {config.clavicle_carryover.toFixed(2)}
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={1}
                step={0.05}
                value={config.clavicle_carryover}
                onChange={(e) =>
                  setConfig((c) => ({ ...c, clavicle_carryover: Number(e.target.value) }))
                }
                className="mt-1 w-full accent-[#5EEAD4]"
              />
            </div>

            <div>
              <div className="flex justify-between text-[#9CA3AF]">
                <span>Forearm twist distribution</span>
                <span className="font-mono tabular-nums text-[#F4F5F7]">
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
                  setConfig((c) => ({ ...c, twist_distribution: Number(e.target.value) }))
                }
                className="mt-1 w-full accent-[#5EEAD4]"
              />
            </div>

            <div>
              <div className="flex justify-between text-[#9CA3AF]">
                <span>RDP compression tol</span>
                <span className="font-mono tabular-nums text-[#F4F5F7]">
                  {config.compress_tolerance.toFixed(4)}
                </span>
              </div>
              <input
                type="range"
                min={0}
                max={0.01}
                step={0.0005}
                value={config.compress_tolerance}
                onChange={(e) =>
                  setConfig((c) => ({ ...c, compress_tolerance: Number(e.target.value) }))
                }
                className="mt-1 w-full accent-[#5EEAD4]"
              />
            </div>

            <button
              type="button"
              onClick={onOpenMetrics}
              className="flex w-full items-center justify-between rounded-md border border-white/[0.08] bg-white/[0.03] px-2.5 py-1.5 text-[11px] font-medium text-[#5EEAD4] hover:border-[#5EEAD4]/40"
            >
              <span>Metrics &amp; Python</span>
              <ArrowUpRight className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>
    </section>
  );
}
