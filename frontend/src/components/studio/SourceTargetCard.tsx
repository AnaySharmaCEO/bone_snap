import { Upload } from "lucide-react";
import { useRef, useState } from "react";
import { SOURCE_SAMPLES, TARGET_SAMPLES } from "../../samples";
import type { SceneInspection } from "../../types/boneSnap";

interface SourceTargetCardProps {
  sourceName: string | null;
  targetName: string | null;
  hasSource: boolean;
  hasTarget: boolean;
  sourceInspection: SceneInspection | null;
  targetInspection: SceneInspection | null;
  normalizeScaleEnabled: boolean;
  activeClipIndex: number;
  disabled?: boolean;
  onUploadSource: (file: File) => void;
  onUploadTarget: (file: File) => void;
  onSelectSourceSample: (url: string) => void;
  onSelectTargetSample: (url: string) => void;
  onSelectClip: (clipIdx: number) => void;
  onKeepOriginalScale: () => void;
}

export function SourceTargetCard({
  sourceName,
  targetName,
  hasSource,
  hasTarget,
  sourceInspection,
  targetInspection,
  normalizeScaleEnabled,
  activeClipIndex,
  disabled = false,
  onUploadSource,
  onUploadTarget,
  onSelectSourceSample,
  onSelectTargetSample,
  onSelectClip,
  onKeepOriginalScale,
}: SourceTargetCardProps) {
  const srcInputRef = useRef<HTMLInputElement | null>(null);
  const tgtInputRef = useRef<HTMLInputElement | null>(null);
  const [dragOver, setDragOver] = useState<"source" | "target" | null>(null);

  const firstClip =
    sourceInspection?.animations[activeClipIndex] ?? sourceInspection?.animations[0];
  const targetPulsing = hasSource && !hasTarget && !disabled;
  const showScaleChip =
    Boolean(targetInspection?.scaleWarning) &&
    normalizeScaleEnabled &&
    targetInspection !== null;

  return (
    <div
      inert={disabled ? true : undefined}
      aria-disabled={disabled || undefined}
      className={`space-y-3 transition-opacity ${disabled ? "opacity-50" : ""}`}
    >
      {/* 1. Motion Source Card */}
      <section
        onDragOver={(e) => {
          if (disabled) return;
          e.preventDefault();
          setDragOver("source");
        }}
        onDragLeave={() => setDragOver(null)}
        onDrop={(e) => {
          if (disabled) return;
          e.preventDefault();
          setDragOver(null);
          const f = e.dataTransfer.files?.[0];
          if (f) onUploadSource(f);
        }}
        className={`rounded-xl border p-3 transition-colors ${
          dragOver === "source"
            ? "border-[#5EEAD4] bg-[#5EEAD4]/8"
            : "border-[#232938] bg-[#11141B]"
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#FFB454] text-[11px] font-bold text-[#0A0C11]">
              1
            </span>
            <span className="text-xs font-semibold text-[#EDEFF4]">Motion source</span>
          </div>
          {sourceInspection?.sourceFormat && (
            <span className="shrink-0 rounded border border-[#FFB454]/45 px-1.5 py-0.5 font-mono text-[10px] font-medium uppercase text-[#FFB454]">
              {sourceInspection.sourceFormat}
            </span>
          )}
        </div>

        <input
          ref={srcInputRef}
          type="file"
          accept=".glb,.fbx"
          className="hidden"
          disabled={disabled}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onUploadSource(f);
            e.target.value = "";
          }}
        />

        {sourceName && (
          <div className="mt-2.5 flex items-center gap-2.5 px-1">
            <svg
              width="14"
              height="14"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
              className="shrink-0 text-[#FFB454]"
            >
              <circle cx="8" cy="3" r="1.8" stroke="currentColor" strokeWidth="1.4" />
              <path
                d="M8 5v4l-2.5 4M8 9l3 3.5M5.5 7l2.5-1 2.5 1"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <div className="min-w-0 flex-1">
              <div className="truncate font-mono text-xs font-medium text-[#EDEFF4]">
                {sourceName}
              </div>
              <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[#8791A3]">
                {firstClip ? `${firstClip.duration.toFixed(1)}s` : `${sourceInspection?.jointCount ?? 0} bones`}
                {sourceInspection && firstClip ? ` · ${sourceInspection.jointCount} bones` : ""}
              </div>
            </div>
          </div>
        )}

        {sourceInspection && sourceInspection.animations.length > 0 && (
          <div className="mt-2.5">
            <select
              aria-label="Select source animation clip"
              disabled={disabled || sourceInspection.animations.length <= 1}
              value={activeClipIndex}
              onChange={(e) => onSelectClip(Number(e.target.value))}
              className="w-full rounded-lg border border-[#232938] bg-[#0D1016] px-2.5 py-1.5 text-[11px] text-[#EDEFF4] disabled:cursor-default disabled:opacity-80 focus-visible:outline-2 focus-visible:outline-[#5EEAD4]"
            >
              {sourceInspection.animations.map((a, idx) => (
                <option key={a.index} value={a.index}>
                  Clip: {a.name || `Clip ${idx + 1}`} · {idx + 1} of {sourceInspection.animations.length}
                </option>
              ))}
            </select>
          </div>
        )}

        <div className="mt-2.5 flex items-center gap-1.5">
          <button
            type="button"
            disabled={disabled}
            onClick={() => srcInputRef.current?.click()}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-dashed border-[#2A3140] bg-[#0D1016] px-2.5 py-1.5 text-[11px] text-[#98A2B3] transition-colors hover:border-[#FFB454]/60 hover:text-[#EDEFF4] focus-visible:outline-2 focus-visible:outline-[#5EEAD4]"
          >
            <Upload className="h-3 w-3 text-[#FFB454]" />
            <span className="truncate">
              {sourceName ? "Drop .glb / .fbx to replace" : "Drop .glb or .fbx"}
            </span>
          </button>

          <select
            aria-label="Choose preset motion source"
            disabled={disabled}
            defaultValue=""
            onChange={(e) => {
              if (e.target.value) {
                onSelectSourceSample(e.target.value);
                e.target.value = "";
              }
            }}
            className="w-[82px] shrink-0 rounded-lg border border-[#2A3140] bg-[#0D1016] px-2 py-1.5 text-[11px] font-medium text-[#EDEFF4] hover:border-[#3A4356] focus-visible:outline-2 focus-visible:outline-[#5EEAD4]"
          >
            <option value="">Presets</option>
            {SOURCE_SAMPLES.map((s) => (
              <option key={s.id} value={s.url}>
                {s.label} ({s.tag})
              </option>
            ))}
          </select>
        </div>
      </section>

      {/* 2. Target Character Card */}
      <section
        onDragOver={(e) => {
          if (disabled) return;
          e.preventDefault();
          setDragOver("target");
        }}
        onDragLeave={() => setDragOver(null)}
        onDrop={(e) => {
          if (disabled) return;
          e.preventDefault();
          setDragOver(null);
          const f = e.dataTransfer.files?.[0];
          if (f) onUploadTarget(f);
        }}
        className={`rounded-xl border p-3 transition-colors ${
          dragOver === "target"
            ? "border-[#5EEAD4] bg-[#5EEAD4]/8"
            : targetPulsing
              ? "animate-pulse border-[#6AA8FF]/60 bg-[#11141B] motion-reduce:animate-none"
              : "border-[#232938] bg-[#11141B]"
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#6AA8FF] text-[11px] font-bold text-[#0A0C11]">
              2
            </span>
            <span className="text-xs font-semibold text-[#EDEFF4]">Target character</span>
          </div>
          {targetInspection?.sourceFormat && (
            <span className="shrink-0 rounded border border-[#6AA8FF]/45 px-1.5 py-0.5 font-mono text-[10px] font-medium uppercase text-[#6AA8FF]">
              {targetInspection.sourceFormat}
            </span>
          )}
        </div>

        <input
          ref={tgtInputRef}
          type="file"
          accept=".glb,.fbx"
          className="hidden"
          disabled={disabled}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onUploadTarget(f);
            e.target.value = "";
          }}
        />

        {targetName && (
          <div className="mt-2.5 flex items-center gap-2.5 px-1">
            <svg
              width="14"
              height="14"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
              className="shrink-0 text-[#6AA8FF]"
            >
              <circle cx="8" cy="3" r="1.8" stroke="currentColor" strokeWidth="1.4" />
              <path
                d="M8 5v4.5m-4-3h8M8 9.5L5.8 14M8 9.5L10.2 14"
                stroke="currentColor"
                strokeWidth="1.4"
                strokeLinecap="round"
              />
            </svg>
            <div className="min-w-0 flex-1">
              <div className="truncate font-mono text-xs font-medium text-[#EDEFF4]">
                {targetName}
              </div>
              {targetInspection && (
                <div className="mt-0.5 font-mono text-[11px] tabular-nums text-[#8791A3]">
                  {targetInspection.jointCount} bones · {targetInspection.heightM.toFixed(2)} m
                </div>
              )}
            </div>
          </div>
        )}

        {/* Blue Auto-fit Scale Notice Pill */}
        {showScaleChip && targetInspection && (
          <div className="mt-2.5 flex items-center justify-between gap-2 rounded-lg border border-[#6AA8FF]/30 bg-[#6AA8FF]/12 px-2.5 py-1.5 text-[11px]">
            <div className="flex items-center gap-1.5 text-[#6AA8FF]">
              <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#6AA8FF]" />
              <span className="truncate font-medium tabular-nums">
                {targetInspection.heightM >= 10
                  ? `${Math.round(targetInspection.heightM)} m`
                  : `${targetInspection.heightM.toFixed(1)} m`}{" "}
                model detected · auto-fitted
              </span>
            </div>
            <button
              type="button"
              disabled={disabled}
              onClick={onKeepOriginalScale}
              className="shrink-0 text-[10px] font-medium text-[#98A2B3] underline decoration-[#98A2B3]/40 underline-offset-2 hover:text-[#EDEFF4]"
            >
              Keep
            </button>
          </div>
        )}

        <div className="mt-2.5 flex items-center gap-1.5">
          <button
            type="button"
            disabled={disabled}
            onClick={() => tgtInputRef.current?.click()}
            className="flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-dashed border-[#2A3140] bg-[#0D1016] px-2.5 py-1.5 text-[11px] text-[#98A2B3] transition-colors hover:border-[#6AA8FF]/60 hover:text-[#EDEFF4] focus-visible:outline-2 focus-visible:outline-[#5EEAD4]"
          >
            <Upload className="h-3 w-3 text-[#6AA8FF]" />
            <span className="truncate">
              {targetName ? "Drop .glb / .fbx to replace" : "Drop .glb or .fbx"}
            </span>
          </button>

          <select
            aria-label="Choose preset target character"
            disabled={disabled}
            defaultValue=""
            onChange={(e) => {
              if (e.target.value) {
                onSelectTargetSample(e.target.value);
                e.target.value = "";
              }
            }}
            className="w-[82px] shrink-0 rounded-lg border border-[#2A3140] bg-[#0D1016] px-2 py-1.5 text-[11px] font-medium text-[#EDEFF4] hover:border-[#3A4356] focus-visible:outline-2 focus-visible:outline-[#5EEAD4]"
          >
            <option value="">Presets</option>
            {TARGET_SAMPLES.map((s) => (
              <option key={s.id} value={s.url}>
                {s.label} ({s.tag})
              </option>
            ))}
          </select>
        </div>
      </section>
    </div>
  );
}
