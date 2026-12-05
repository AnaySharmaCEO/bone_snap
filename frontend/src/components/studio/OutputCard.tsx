import { ArrowUpRight, ChevronRight } from "lucide-react";
import { useState, type Dispatch, type SetStateAction } from "react";
import type { RetargetConfigInput, RootMotionMode } from "../../types/boneSnap";

interface OutputCardProps {
  config: RetargetConfigInput;
  resolvedFormat: "glb" | "fbx";
  setConfig: Dispatch<SetStateAction<RetargetConfigInput>>;
  onOpenMetrics: () => void;
  disabled?: boolean;
}

export function OutputCard({
  config,
  resolvedFormat,
  setConfig,
  onOpenMetrics,
  disabled = false,
}: OutputCardProps) {
  const [advOpen, setAdvOpen] = useState(false);

  return (
    <section
      inert={disabled ? true : undefined}
      aria-disabled={disabled || undefined}
      className={`rounded-xl border border-[#232938] bg-[#11141B] p-3 transition-opacity ${
        disabled ? "opacity-50" : ""
      }`}
    >
      <div className="mb-2.5 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#5EEAD4] text-[11px] font-bold text-[#0A0C11]">
            3
          </span>
          <span className="text-xs font-semibold text-[#EDEFF4]">Output</span>
        </div>
        {config.output_format === "auto" && (
          <span className="font-mono text-[10px] text-[#8791A3]">
            Auto (.{resolvedFormat.toUpperCase()})
          </span>
        )}
      </div>

      {/* Format Segmented Control */}
      <div className="grid grid-cols-2 gap-1 rounded-lg border border-[#232938] bg-[#0D1016] p-1">
        {(["glb", "fbx"] as const).map((fmt) => {
          const active = resolvedFormat === fmt;
          return (
            <button
              key={fmt}
              type="button"
              disabled={disabled}
              aria-pressed={active}
              onClick={() => setConfig((c) => ({ ...c, output_format: fmt }))}
              className={`rounded-md py-1.5 font-mono text-xs font-semibold uppercase transition-colors focus-visible:outline-2 focus-visible:outline-[#5EEAD4] ${
                active
                  ? "bg-[#5EEAD4] text-[#0A0C11]"
                  : "text-[#98A2B3] hover:text-[#EDEFF4]"
              }`}
            >
              .{fmt}
            </button>
          );
        })}
      </div>

      {/* Motion Select */}
      <div className="mt-3">
        <label className="mb-1.5 block text-[11px] font-medium text-[#98A2B3]">
          Motion
        </label>
        <select
          disabled={disabled}
          value={config.root_motion_mode}
          onChange={(e) =>
            setConfig((c) => ({
              ...c,
              root_motion_mode: e.target.value as RootMotionMode,
            }))
          }
          className="w-full rounded-lg border border-[#232938] bg-[#0D1016] px-2.5 py-1.5 text-xs text-[#EDEFF4] focus-visible:outline-2 focus-visible:outline-[#5EEAD4]"
        >
          <option value="in_place">In-place loop</option>
          <option value="preserve">Preserve travel</option>
          <option value="bake_to_root">Bake to root</option>
          <option value="none">None (no root delta)</option>
        </select>
      </div>

      {/* Mint Pill Switches */}
      <div className="mt-3 space-y-2.5 border-t border-[#1B2030] pt-3">
        <div className="flex items-center justify-between gap-2 text-xs text-[#EDEFF4]">
          <span>Foot-lock IK</span>
          <button
            type="button"
            role="switch"
            aria-checked={config.ik_foot_lock}
            aria-label="Foot-lock IK"
            disabled={disabled}
            onClick={() => setConfig((c) => ({ ...c, ik_foot_lock: !c.ik_foot_lock }))}
            className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4] ${
              config.ik_foot_lock
                ? "border-[#5EEAD4] bg-[#5EEAD4]"
                : "border-[#2A3140] bg-[#1B2030]"
            }`}
          >
            <span
              className={`inline-block h-3.5 w-3.5 rounded-full bg-[#0A0C11] transition-transform ${
                config.ik_foot_lock ? "translate-x-4" : "translate-x-0.5 bg-[#98A2B3]"
              }`}
            />
          </button>
        </div>

        <div className="flex items-center justify-between gap-2 text-xs text-[#EDEFF4]">
          <span>
            Normalize scale{" "}
            <span className="font-mono text-[11px] text-[#8791A3]">(~1.75 m)</span>
          </span>
          <button
            type="button"
            role="switch"
            aria-checked={config.normalize_scale}
            aria-label="Normalize scale"
            disabled={disabled}
            onClick={() =>
              setConfig((c) => ({ ...c, normalize_scale: !c.normalize_scale }))
            }
            className={`relative inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4] ${
              config.normalize_scale
                ? "border-[#5EEAD4] bg-[#5EEAD4]"
                : "border-[#2A3140] bg-[#1B2030]"
            }`}
          >
            <span
              className={`inline-block h-3.5 w-3.5 rounded-full transition-transform ${
                config.normalize_scale
                  ? "translate-x-4 bg-[#0A0C11]"
                  : "translate-x-0.5 bg-[#98A2B3]"
              }`}
            />
          </button>
        </div>
      </div>

      {/* Collapsed Advanced Accordion */}
      <div className="mt-3 border-t border-[#1B2030] pt-2">
        <button
          type="button"
          disabled={disabled}
          aria-expanded={advOpen}
          onClick={() => setAdvOpen((v) => !v)}
          className="flex w-full items-center gap-1 py-1 text-xs font-medium text-[#98A2B3] hover:text-[#EDEFF4] focus-visible:outline-2 focus-visible:outline-[#5EEAD4]"
        >
          <span>Advanced</span>
          <ChevronRight
            className={`h-3.5 w-3.5 transition-transform ${advOpen ? "rotate-90" : ""}`}
          />
        </button>

        {advOpen && (
          <div className="mt-2 space-y-3 rounded-lg border border-[#1B2030] bg-[#0D1016] p-2.5 text-[11px]">
            <label className="flex cursor-pointer items-center justify-between text-[#EDEFF4]">
              <span>Rest-pose align</span>
              <input
                type="checkbox"
                disabled={disabled}
                checked={config.rest_pose_align}
                onChange={(e) =>
                  setConfig((c) => ({ ...c, rest_pose_align: e.target.checked }))
                }
                className="h-3.5 w-3.5 accent-[#5EEAD4]"
              />
            </label>

            <div>
              <div className="flex justify-between text-[#98A2B3]">
                <span>Clavicle carryover</span>
                <span className="font-mono tabular-nums text-[#EDEFF4]">
                  {config.clavicle_carryover.toFixed(2)}
                </span>
              </div>
              <input
                type="range"
                disabled={disabled}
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
              <div className="flex justify-between text-[#98A2B3]">
                <span>Forearm twist distribution</span>
                <span className="font-mono tabular-nums text-[#EDEFF4]">
                  {config.twist_distribution.toFixed(2)}
                </span>
              </div>
              <input
                type="range"
                disabled={disabled}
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
              <div className="flex justify-between text-[#98A2B3]">
                <span>RDP compression tol</span>
                <span className="font-mono tabular-nums text-[#EDEFF4]">
                  {config.compress_tolerance.toFixed(4)}
                </span>
              </div>
              <input
                type="range"
                disabled={disabled}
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
              disabled={disabled}
              onClick={onOpenMetrics}
              className="flex w-full items-center justify-between rounded-md border border-[#232938] bg-[#11141B] px-2.5 py-1.5 text-[11px] font-medium text-[#5EEAD4] hover:border-[#5EEAD4]/40"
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
