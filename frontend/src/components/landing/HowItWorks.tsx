import { ArrowRight } from "lucide-react";
import { RevealSection } from "../common/RevealSection";

interface HowItWorksProps {
  onNavigate: (path: string) => void;
  onPrefetchEngine: () => void;
}

const STEPS = [
  {
    step: "01",
    title: "Drop two files.",
    body: "Add an animation and a rigged character, as .glb or .fbx. No files handy? Try the sample pair.",
    visual: (
      <div className="flex h-[160px] items-center justify-center gap-3 rounded-xl border border-[#1B2030] bg-[#0A0C11] px-4">
        <div className="flex w-32 flex-col gap-1.5 rounded-lg border border-[#FFB454]/35 bg-[#11141B] p-3">
          <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#FFB454]">
            Motion
          </span>
          <span className="truncate font-mono text-xs text-[#EDEFF4]">Run_Forward.fbx</span>
        </div>
        <div className="flex w-32 flex-col gap-1.5 rounded-lg border border-[#6AA8FF]/35 bg-[#11141B] p-3">
          <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[#6AA8FF]">
            Character
          </span>
          <span className="truncate font-mono text-xs text-[#EDEFF4]">Sentinel.glb</span>
        </div>
      </div>
    ),
  },
  {
    step: "02",
    title: "We match the bones.",
    body: "bone-snap lines up the skeletons, even with different poses or unnamed bones, and keeps feet planted.",
    visual: (
      <div className="flex h-[160px] items-center justify-center rounded-xl border border-[#1B2030] bg-[#0A0C11] px-6">
        <div className="w-full max-w-[230px] rounded-xl border border-[#5EEAD4]/35 bg-[#11141B] p-3.5">
          <div className="flex items-center justify-between font-mono text-xs">
            <span className="text-[#EDEFF4]">Matching bones…</span>
            <span className="text-[#5EEAD4]">21/21</span>
          </div>
          <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-[#232938]">
            <div className="h-full w-full rounded-full bg-[#5EEAD4]" />
          </div>
          <div className="mt-2 font-mono text-[11px] text-[#8791A3]">Feet aligned to ground</div>
        </div>
      </div>
    ),
  },
  {
    step: "03",
    title: "Download and use.",
    body: "Get a .glb or .fbx with your character's materials, textures and skinning intact.",
    visual: (
      <div className="flex h-[160px] flex-col items-center justify-center gap-3 rounded-xl border border-[#1B2030] bg-[#0A0C11] px-6">
        <div className="flex rounded-lg border border-[#232938] bg-[#11141B] p-1 font-mono text-xs">
          <span className="rounded-md bg-[#5EEAD4] px-3 py-1 font-semibold text-[#04201C]">
            .GLB
          </span>
          <span className="px-3 py-1 text-[#98A2B3]">.FBX</span>
        </div>
        <div className="inline-flex items-center gap-1.5 rounded-lg border border-[#2A3140] bg-[#11141B] px-4 py-2 text-xs font-medium text-[#EDEFF4]">
          <span>Download .GLB</span>
        </div>
      </div>
    ),
  },
];

export function HowItWorks({ onNavigate, onPrefetchEngine }: HowItWorksProps) {
  return (
    <section
      id="how"
      className="relative z-20 border-y border-[#1B2030] bg-[#0D1016] py-[72px] min-[760px]:py-[112px]"
    >
      <RevealSection className="mx-auto max-w-[1200px] px-6">
        <div className="max-w-[620px]">
          <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#5EEAD4]">
            How it works
          </div>
          <h2 className="mt-3 font-display text-[32px] leading-[1.15] font-semibold tracking-[-0.02em] text-[#EDEFF4] min-[760px]:text-[40px]">
            Three steps from two files to a finished animation.
          </h2>
          <p className="mt-4 max-w-[62ch] text-[16px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[17px]">
            From two files to a finished animation in three steps.
          </p>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {STEPS.map((item) => (
            <div
              key={item.step}
              className="flex flex-col rounded-2xl border border-[#232938] bg-[#11141B] p-5"
            >
              <div aria-hidden="true">{item.visual}</div>
              <div className="mt-5 font-mono text-xs text-[#8791A3]">{item.step}</div>
              <h3 className="mt-1.5 font-display text-lg font-semibold text-[#EDEFF4]">
                {item.title}
              </h3>
              <p className="mt-2 text-[15px] leading-[1.6] text-[#98A2B3]">{item.body}</p>
            </div>
          ))}
        </div>

        <div className="mt-8">
          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app")}
            className="inline-flex min-h-[44px] items-center gap-2 text-[15px] font-medium text-[#5EEAD4] hover:text-[#7DF3E0]"
          >
            <span>Open the app</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>
      </RevealSection>
    </section>
  );
}
