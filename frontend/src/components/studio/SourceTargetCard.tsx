import { AlertCircle, Upload } from "lucide-react";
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

  const firstClip = sourceInspection?.animations[activeClipIndex] ?? sourceInspection?.animations[0];
  const targetPulsing = hasSource && !hasTarget;
  const showScaleChip =
    Boolean(targetInspection?.scaleWarning) &&
    normalizeScaleEnabled &&
    targetInspection !== null;

  return (
    <div className="space-y-3">
      {/* Motion Source Card */}
      <section
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver("source");
        }}
        onDragLeave={() => setDragOver(null)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(null);
          const f = e.dataTransfer.files?.[0];
          if (f) onUploadSource(f);
        }}
        className={`rounded-xl border p-3 transition-colors ${
          dragOver === "source"
            ? "border-[#5EEAD4] bg-[#5EEAD4]/8"
            : "border-white/[0.08] bg-[#191D29]"
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-[#FFB454]" />
            <span className="text-xs font-semibold text-[#F4F5F7]">Motion Source</span>
          </div>
          <button
            type="button"
            onClick={() => srcInputRef.current?.click()}
            className="text-[11px] font-medium text-[#5EEAD4] hover:text-[#99F6E4]"
          >
            Browse…
          </button>
          <input
            ref={srcInputRef}
            type="file"
            accept=".glb,.fbx"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadSource(f);
              e.target.value = "";
            }}
          />
        </div>

        {sourceName ? (
          <button
            type="button"
            onClick={() => srcInputRef.current?.click()}
            className="mt-2.5 flex w-full flex-col items-start rounded-lg border border-white/[0.08] bg-[#13161F] px-2.5 py-2 text-left hover:border-white/[0.16]"
          >
            <div className="flex w-full items-center justify-between gap-2">
              <span className="truncate font-mono text-xs font-medium text-[#F4F5F7]">
                {sourceName}
              </span>
              {sourceInspection?.sourceFormat && (
                <span className="shrink-0 rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] uppercase text-[#9CA3AF]">
                  {sourceInspection.sourceFormat}
                </span>
              )}
            </div>
            {sourceInspection && (
              <span className="mt-1 font-mono text-[11px] tabular-nums text-[#9CA3AF]">
                {sourceInspection.jointCount} bones
                {firstClip ? ` · ${firstClip.duration.toFixed(2)}s` : ""}
              </span>
            )}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => srcInputRef.current?.click()}
            className="mt-2.5 flex w-full items-center justify-center gap-2 rounded-lg border border-dashed border-white/[0.14] bg-[#13161F]/60 px-3 py-3 text-xs text-[#9CA3AF] hover:border-[#5EEAD4]/50 hover:text-[#F4F5F7]"
          >
            <Upload className="h-3.5 w-3.5 text-[#FFB454]" />
            <span>Drop .glb or .fbx</span>
          </button>
        )}

        <div className="mt-2 flex items-center gap-2">
          <select
            aria-label="Choose sample motion source"
            defaultValue=""
            onChange={(e) => {
              if (e.target.value) {
                onSelectSourceSample(e.target.value);
                e.target.value = "";
              }
            }}
            className="w-full rounded-lg border border-white/[0.08] bg-[#13161F] px-2 py-1.5 text-[11px] text-[#9CA3AF]"
          >
            <option value="">Sample motions…</option>
            {SOURCE_SAMPLES.map((s) => (
              <option key={s.id} value={s.url}>
                {s.label} ({s.tag})
              </option>
            ))}
          </select>
        </div>

        {sourceInspection && sourceInspection.animations.length > 1 && (
          <div className="mt-2">
            <label className="mb-1 block text-[10px] uppercase tracking-wider text-[#6B7280]">
              Animation Clip
            </label>
            <select
              value={activeClipIndex}
              onChange={(e) => onSelectClip(Number(e.target.value))}
              className="w-full rounded-lg border border-white/[0.08] bg-[#13161F] px-2 py-1 text-[11px] text-[#F4F5F7]"
            >
              {sourceInspection.animations.map((a) => (
                <option key={a.index} value={a.index}>
                  {a.name || `Clip ${a.index + 1}`} ({a.duration.toFixed(2)}s)
                </option>
              ))}
            </select>
          </div>
        )}
      </section>

      {/* Target Character Card */}
      <section
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver("target");
        }}
        onDragLeave={() => setDragOver(null)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(null);
          const f = e.dataTransfer.files?.[0];
          if (f) onUploadTarget(f);
        }}
        className={`rounded-xl border p-3 transition-colors ${
          dragOver === "target"
            ? "border-[#5EEAD4] bg-[#5EEAD4]/8"
            : targetPulsing
              ? "animate-pulse border-[#6AA8FF]/55 bg-[#191D29]"
              : "border-white/[0.08] bg-[#191D29]"
        }`}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-[#6AA8FF]" />
            <span className="text-xs font-semibold text-[#F4F5F7]">Target Character</span>
          </div>
          <button
            type="button"
            onClick={() => tgtInputRef.current?.click()}
            className="text-[11px] font-medium text-[#5EEAD4] hover:text-[#99F6E4]"
          >
            Browse…
          </button>
          <input
            ref={tgtInputRef}
            type="file"
            accept=".glb,.fbx"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadTarget(f);
              e.target.value = "";
            }}
          />
        </div>

        {targetName ? (
          <button
            type="button"
            onClick={() => tgtInputRef.current?.click()}
            className="mt-2.5 flex w-full flex-col items-start rounded-lg border border-white/[0.08] bg-[#13161F] px-2.5 py-2 text-left hover:border-white/[0.16]"
          >
            <div className="flex w-full items-center justify-between gap-2">
              <span className="truncate font-mono text-xs font-medium text-[#F4F5F7]">
                {targetName}
              </span>
              {targetInspection?.sourceFormat && (
                <span className="shrink-0 rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] uppercase text-[#9CA3AF]">
                  {targetInspection.sourceFormat}
                </span>
              )}
            </div>
            {targetInspection && (
              <span className="mt-1 font-mono text-[11px] tabular-nums text-[#9CA3AF]">
                {targetInspection.jointCount} bones · {targetInspection.heightM.toFixed(2)}m
              </span>
            )}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => tgtInputRef.current?.click()}
            className="mt-2.5 flex w-full items-center justify-center gap-2 rounded-lg border border-dashed border-white/[0.14] bg-[#13161F]/60 px-3 py-3 text-xs text-[#9CA3AF] hover:border-[#6AA8FF]/60 hover:text-[#F4F5F7]"
          >
            <Upload className="h-3.5 w-3.5 text-[#6AA8FF]" />
            <span>Drop .glb or .fbx</span>
          </button>
        )}

        <div className="mt-2">
          <select
            aria-label="Choose sample target character"
            defaultValue=""
            onChange={(e) => {
              if (e.target.value) {
                onSelectTargetSample(e.target.value);
                e.target.value = "";
              }
            }}
            className="w-full rounded-lg border border-white/[0.08] bg-[#13161F] px-2 py-1.5 text-[11px] text-[#9CA3AF]"
          >
            <option value="">Sample characters…</option>
            {TARGET_SAMPLES.map((s) => (
              <option key={s.id} value={s.url}>
                {s.label} ({s.tag})
              </option>
            ))}
          </select>
        </div>

        {/* SCALE-A Automatic Scale Notice Chip */}
        {showScaleChip && targetInspection && (
          <div className="mt-2.5 rounded-lg border border-[#FBBF24]/30 bg-[#FBBF24]/10 px-2.5 py-2 text-[11px]">
            <div className="flex items-start gap-1.5 text-[#FBBF24]">
              <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span className="font-mono leading-snug tabular-nums">
                Scaled {targetInspection.heightM.toFixed(1)}m → 1.75m in output
              </span>
            </div>
            <button
              type="button"
              onClick={onKeepOriginalScale}
              className="mt-1 font-medium text-[#F4F5F7] underline decoration-white/30 underline-offset-2 hover:text-[#5EEAD4]"
            >
              Keep original scale
            </button>
          </div>
        )}
      </section>
    </div>
  );
}
