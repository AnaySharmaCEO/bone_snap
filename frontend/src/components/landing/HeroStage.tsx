import { ArrowRight, Play, Plus, ShieldCheck } from "lucide-react";
import type { RefObject } from "react";

interface HeroStageProps {
  sourceRef: RefObject<HTMLDivElement | null>;
  targetRef: RefObject<HTMLDivElement | null>;
  resultRef: RefObject<HTMLDivElement | null>;
  onNavigate: (path: string) => void;
  onPrefetchEngine: () => void;
}

export function HeroStage({
  sourceRef,
  targetRef,
  resultRef,
  onNavigate,
  onPrefetchEngine,
}: HeroStageProps) {
  return (
    <section className="relative mx-auto max-w-[1200px] px-4 pt-10 pb-14 sm:px-6 sm:pt-14 sm:pb-20">
      {/* Centered Editorial Copy */}
      <div className="relative z-20 mx-auto max-w-3xl text-center">
        <div className="inline-flex items-center gap-2 rounded-full border border-[#5EEAD4]/25 bg-[#13161F] px-3.5 py-1.5 text-xs text-[#9CA3AF]">
          <ShieldCheck className="h-3.5 w-3.5 text-[#5EEAD4]" />
          <span>Runs 100% locally in your browser · Files never leave your device</span>
        </div>

        <h1
          className="mt-6 font-display text-4xl font-bold tracking-[-0.03em] text-[#F4F5F7] sm:text-[54px] sm:leading-[1.05]"
        >
          Any animation. Any character. Snapped.
        </h1>

        <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-[#9CA3AF] sm:text-[17px]">
          Drag any .fbx or .glb motion onto any character rig. Auto-maps bones, locks feet to the
          ground, and exports clean GLB or FBX.
        </p>

        <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app")}
            className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-6 py-3 text-sm font-semibold text-[#0A0C11] shadow-lg shadow-[#5EEAD4]/10 transition-colors hover:bg-[#99F6E4]"
          >
            Open App
            <ArrowRight className="h-4 w-4" />
          </button>

          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app?demo=1")}
            className="inline-flex items-center gap-2 rounded-xl border border-white/[0.14] bg-[#13161F] px-5 py-3 text-sm font-medium text-[#F4F5F7] transition-colors hover:border-white/[0.25] hover:bg-[#191D29]"
          >
            <Play className="h-3.5 w-3.5 text-[#5EEAD4]" />
            Try Instant Demo (No Sign-Up)
          </button>
        </div>
      </div>

      {/* Synced 3-Window Real-Time 3D Hero Showcase */}
      <div className="mt-10 flex flex-col items-stretch gap-3 lg:mt-12 lg:flex-row lg:items-center">
        {/* Source Motion Window */}
        <div className="relative h-[260px] w-full overflow-hidden rounded-2xl border border-white/[0.08] studio-stage-well lg:h-[380px] lg:flex-1">
          <div ref={sourceRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          <div className="pointer-events-none absolute top-3 left-3 z-20 flex items-center gap-2 rounded-full border border-white/[0.08] bg-[#0A0C11]/75 px-2.5 py-1 text-[11px] backdrop-blur-md">
            <span className="h-2 w-2 rounded-full bg-[#FFB454]" />
            <span className="font-medium text-[#F4F5F7]">Source</span>
            <span className="font-mono text-[#9CA3AF]">Run_Forward.fbx</span>
          </div>
          <div className="pointer-events-none absolute right-3 bottom-2.5 z-20 text-[10px] text-[#6B7280]">
            Drag to orbit
          </div>
        </div>

        <div className="relative z-20 flex shrink-0 items-center justify-center py-0.5 text-[#6B7280] lg:px-1">
          <Plus className="h-4 w-4" />
        </div>

        {/* Target Character Window */}
        <div className="relative h-[260px] w-full overflow-hidden rounded-2xl border border-white/[0.08] studio-stage-well lg:h-[380px] lg:flex-1">
          <div ref={targetRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          <div className="pointer-events-none absolute top-3 left-3 z-20 flex items-center gap-2 rounded-full border border-white/[0.08] bg-[#0A0C11]/75 px-2.5 py-1 text-[11px] backdrop-blur-md">
            <span className="h-2 w-2 rounded-full bg-[#6AA8FF]" />
            <span className="font-medium text-[#F4F5F7]">Target</span>
            <span className="font-mono text-[#9CA3AF]">Sentinel.glb</span>
          </div>
        </div>

        <div className="relative z-20 flex shrink-0 items-center justify-center py-0.5 text-[#5EEAD4] lg:px-1">
          <ArrowRight className="h-5 w-5" />
        </div>

        {/* Snapped Result Window (1.5x prominence) */}
        <div className="relative h-[300px] w-full overflow-hidden rounded-2xl border border-[#5EEAD4]/35 studio-stage-well shadow-2xl shadow-[#5EEAD4]/5 lg:h-[380px] lg:flex-[1.45]">
          <div ref={resultRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          <div className="pointer-events-none absolute top-3 left-3 z-20 flex items-center gap-2 rounded-full border border-[#5EEAD4]/35 bg-[#0A0C11]/80 px-3 py-1 text-[11px] backdrop-blur-md">
            <span className="h-2 w-2 rounded-full bg-[#5EEAD4]" />
            <span className="font-semibold text-[#F4F5F7]">Result</span>
            <span className="text-[#5EEAD4]">Ready · Foot-locked</span>
          </div>
          <div className="pointer-events-none absolute right-3 bottom-2.5 z-20 rounded-full border border-white/[0.08] bg-[#0A0C11]/75 px-2.5 py-0.5 font-mono text-[10px] text-[#9CA3AF]">
            Interactive 3D · Scrub &amp; Orbit
          </div>
        </div>
      </div>
    </section>
  );
}
