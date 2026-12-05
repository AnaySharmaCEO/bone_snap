import { ArrowDown, ArrowRight, Plus, ShieldCheck } from "lucide-react";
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
    <section className="relative mx-auto max-w-[1200px] px-6 pt-10 pb-6 min-[760px]:pt-12">
      {/* Centered Hero Copy (ends around y=470 on 1440x900) */}
      <div className="relative z-20 mx-auto max-w-[820px] text-center">
        <div className="inline-flex items-center gap-2 rounded-full border border-[#232938] bg-[#11141B] px-3.5 py-1.5 text-[13px] text-[#98A2B3]">
          <ShieldCheck className="h-3.5 w-3.5 text-[#5EEAD4]" aria-hidden="true" />
          <span>Runs in your browser. Nothing is uploaded.</span>
        </div>

        <h1 className="mx-auto mt-6 max-w-[820px] font-display text-[40px] leading-[1.08] font-semibold tracking-[-0.03em] text-[#EDEFF4] min-[760px]:text-[56px]">
          Put any animation on any character.
        </h1>

        <p className="mx-auto mt-4 max-w-[62ch] text-[16px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[17px]">
          Drop in a motion file and your rigged character. bone-snap matches the skeletons, keeps the
          feet planted and gives you a clean .glb or .fbx, right in your browser.
        </p>

        <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app")}
            className="inline-flex min-h-[44px] items-center justify-center gap-2 rounded-xl bg-[#5EEAD4] px-6 py-2.5 text-[15px] font-semibold text-[#04201C] transition-colors hover:bg-[#7DF3E0]"
          >
            <span>Open the app</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </button>

          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app?demo=1")}
            className="inline-flex min-h-[44px] items-center justify-center rounded-xl border border-[#2A3140] bg-[#11141B] px-5 py-2.5 text-[15px] font-medium text-[#EDEFF4] transition-colors hover:border-[#4A5368]"
          >
            Try with sample files
          </button>
        </div>

        <p className="mt-3 text-[13px] text-[#8791A3]">
          No sign-up. Your files never leave your device.
        </p>
      </div>

      {/* Synced 3-Window 300px High Hero Stage (overlaid chips, no header/footer bars) */}
      <div className="mt-8 flex flex-col items-stretch gap-3 min-[760px]:flex-row min-[760px]:items-center">
        {/* Source Window */}
        <div className="relative h-[300px] w-full overflow-hidden rounded-2xl border border-[#232938] studio-stage-well min-[760px]:flex-1">
          <div ref={sourceRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          <div className="pointer-events-none absolute top-3 left-3 z-20 flex items-center gap-2 rounded-full border border-[#2A3140] bg-[#11141B]/85 px-2.5 py-1 text-[11px] backdrop-blur-md">
            <span className="h-2 w-2 rounded-full bg-[#FFB454]" aria-hidden="true" />
            <span className="font-medium text-[#EDEFF4]">Source</span>
            <span className="font-mono text-[#98A2B3]">Run_Forward.fbx</span>
          </div>
          <div className="pointer-events-none absolute right-3 bottom-2.5 z-20 text-[11px] text-[#8791A3]">
            Drag to orbit
          </div>
        </div>

        <div className="relative z-20 flex shrink-0 items-center justify-center py-0.5 text-[#8791A3] min-[760px]:px-0.5">
          <Plus className="h-4 w-4" aria-hidden="true" />
        </div>

        {/* Target Window */}
        <div className="relative h-[300px] w-full overflow-hidden rounded-2xl border border-[#232938] studio-stage-well min-[760px]:flex-1">
          <div ref={targetRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          <div className="pointer-events-none absolute top-3 left-3 z-20 flex items-center gap-2 rounded-full border border-[#2A3140] bg-[#11141B]/85 px-2.5 py-1 text-[11px] backdrop-blur-md">
            <span className="h-2 w-2 rounded-full bg-[#6AA8FF]" aria-hidden="true" />
            <span className="font-medium text-[#EDEFF4]">Target</span>
            <span className="font-mono text-[#98A2B3]">Sentinel.glb</span>
          </div>
        </div>

        <div className="relative z-20 flex shrink-0 items-center justify-center py-0.5 text-[#5EEAD4] min-[760px]:px-0.5">
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </div>

        {/* Result Window */}
        <div className="relative h-[300px] w-full overflow-hidden rounded-2xl border border-[#5EEAD4]/40 studio-stage-well min-[760px]:flex-[1.35]">
          <div ref={resultRef} className="h-full w-full cursor-grab active:cursor-grabbing" />
          <div className="pointer-events-none absolute top-3 left-3 z-20 flex items-center gap-2 rounded-full border border-[#5EEAD4]/35 bg-[#11141B]/85 px-3 py-1 text-[11px] backdrop-blur-md">
            <span className="h-2 w-2 rounded-full bg-[#5EEAD4]" aria-hidden="true" />
            <span className="font-semibold text-[#EDEFF4]">Result</span>
            <span className="text-[#5EEAD4]">Ready</span>
          </div>
          <div className="pointer-events-none absolute right-3 bottom-2.5 z-20 rounded-full border border-[#2A3140] bg-[#11141B]/85 px-2.5 py-0.5 font-mono text-[10px] text-[#98A2B3]">
            Interactive 3D · Scrub &amp; Orbit
          </div>
        </div>
      </div>

      {/* Scroll Cue (~y=825 on 1440x900) */}
      <div className="relative z-20 mt-5 flex justify-center">
        <a
          href="#how"
          className="inline-flex min-h-[32px] items-center gap-1.5 text-[13px] text-[#8791A3] transition-colors hover:text-[#EDEFF4]"
        >
          <span>See how it works</span>
          <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
        </a>
      </div>
    </section>
  );
}
