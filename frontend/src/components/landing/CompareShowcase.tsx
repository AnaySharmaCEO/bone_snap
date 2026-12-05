import { Eye, Move3d, Sliders } from "lucide-react";
import { RevealSection } from "../common/RevealSection";

const CALLOUTS = [
  {
    icon: Eye,
    title: "Side-by-side compare",
    body: "Check timing and stride directly against the source motion.",
  },
  {
    icon: Sliders,
    title: "Scrub frame by frame",
    body: "Step through foot contacts or slow down to 0.5× playback.",
  },
  {
    icon: Move3d,
    title: "Orbit, pan and zoom",
    body: "Inspect knees, elbows and hands from every angle before export.",
  },
];

export function CompareShowcase() {
  return (
    <section className="relative z-20 border-y border-[#1B2030] bg-[#0D1016] py-[72px] min-[760px]:py-[112px]">
      <RevealSection className="mx-auto max-w-[1200px] px-6">
        <div className="max-w-[620px]">
          <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#8791A3]">
            See before you save
          </div>
          <h2 className="mt-3 font-display text-[32px] leading-[1.15] font-semibold tracking-[-0.02em] text-[#EDEFF4] min-[760px]:text-[40px]">
            Judge the result before you download.
          </h2>
          <p className="mt-4 max-w-[62ch] text-[16px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[17px]">
            Put the source motion and your retargeted character side by side, scrub through the
            animation and orbit around it.
          </p>
        </div>

        {/* Static Dual-Pane Compare Visual (0 extra WebGL contexts) */}
        <div
          className="mt-10 overflow-hidden rounded-2xl border border-[#232938] bg-[#11141B]"
          role="img"
          aria-label="Preview of the studio compare view with source motion on the left, retargeted result on the right, and a playback scrub bar"
        >
          <div className="relative grid divide-y divide-[#1B2030] md:grid-cols-2 md:divide-x md:divide-y-0">
            <div className="relative flex h-[280px] items-center justify-center studio-dotted-stage p-6">
              <span className="absolute top-4 left-4 inline-flex items-center gap-2 rounded-full border border-[#2A3140] bg-[#11141B]/90 px-3 py-1 text-xs text-[#EDEFF4]">
                <span className="h-2 w-2 rounded-full bg-[#FFB454]" aria-hidden="true" />
                Source motion
              </span>
              <svg viewBox="0 0 200 210" className="h-52 w-52" aria-hidden="true">
                <ellipse cx="100" cy="192" rx="64" ry="9" fill="none" stroke="#232938" />
                <g stroke="#FFB454" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" fill="none">
                  <circle cx="100" cy="40" r="13" />
                  <path d="M100 56v64M100 66l-24 22 14 22M100 66l24-16 16-18M100 120l-20 34-18 36M100 120l22 30 10 38" />
                </g>
              </svg>
            </div>

            <div className="relative flex h-[280px] items-center justify-center studio-dotted-stage p-6">
              <span className="absolute top-4 left-4 inline-flex items-center gap-2 rounded-full border border-[#5EEAD4]/35 bg-[#11141B]/90 px-3 py-1 text-xs text-[#EDEFF4]">
                <span className="h-2 w-2 rounded-full bg-[#5EEAD4]" aria-hidden="true" />
                Retargeted result
              </span>
              <svg viewBox="0 0 200 210" className="h-52 w-52" aria-hidden="true">
                <ellipse cx="100" cy="192" rx="64" ry="9" fill="none" stroke="#232938" />
                <g stroke="#5EEAD4" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round" fill="none">
                  <circle cx="100" cy="40" r="14" />
                  <path d="M100 57v63M100 67l-24 22 14 22M100 67l24-16 16-18M100 120l-20 34-16 36M100 120l22 30 10 38" />
                </g>
              </svg>
            </div>

            {/* Decorative playback bar */}
            <div className="pointer-events-none flex items-center justify-center border-t border-[#1B2030] bg-[#0D1016] px-4 py-3 md:col-span-2">
              <div className="flex w-full max-w-md items-center gap-3 rounded-full border border-[#232938] bg-[#11141B] px-3 py-1.5">
                <span className="h-5 w-5 rounded-full bg-[#5EEAD4]" />
                <div className="h-1 flex-1 rounded-full bg-[#232938]">
                  <div className="h-full w-2/5 rounded-full bg-[#5EEAD4]" />
                </div>
                <span className="font-mono text-[11px] text-[#98A2B3]">0.6s / 1.6s · 1×</span>
              </div>
            </div>
          </div>
        </div>

        <div className="mt-6 grid gap-4 md:grid-cols-3">
          {CALLOUTS.map((c) => {
            const Icon = c.icon;
            return (
              <div
                key={c.title}
                className="rounded-xl border border-[#232938] bg-[#11141B] p-4"
              >
                <div className="flex items-center gap-2.5 text-sm font-semibold text-[#EDEFF4]">
                  <Icon className="h-4 w-4 text-[#98A2B3]" aria-hidden="true" />
                  <span>{c.title}</span>
                </div>
                <p className="mt-1.5 text-sm leading-relaxed text-[#98A2B3]">{c.body}</p>
              </div>
            );
          })}
        </div>
      </RevealSection>
    </section>
  );
}
