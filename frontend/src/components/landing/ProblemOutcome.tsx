import { Check, X } from "lucide-react";
import { RevealSection } from "../common/RevealSection";

const ROWS = [
  {
    without: "Skeletons don't match and the character twists into knots.",
    withBoneSnap: "Bones are matched for you, even when the names and poses differ.",
  },
  {
    without: "Feet slide across the floor.",
    withBoneSnap: "Feet stay planted on the ground.",
  },
  {
    without: "The model arrives 150 times too big.",
    withBoneSnap: "Giant or tiny models are resized to normal human height.",
  },
  {
    without: "Every fix means another export.",
    withBoneSnap: "Preview the result live, then download once.",
  },
];

export function ProblemOutcome() {
  return (
    <section className="relative z-20 bg-[#0A0C11] py-[72px] min-[760px]:py-[112px]">
      <RevealSection className="mx-auto max-w-[1200px] px-6">
        <div className="max-w-[620px]">
          <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#8791A3]">
            Why bone-snap
          </div>
          <h2 className="mt-3 font-display text-[32px] leading-[1.15] font-semibold tracking-[-0.02em] text-[#EDEFF4] min-[760px]:text-[40px]">
            Retargeting shouldn&apos;t take an afternoon.
          </h2>
          <p className="mt-4 max-w-[62ch] text-[16px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[17px]">
            Moving an animation to a new character usually means fixing the same four things by
            hand. bone-snap handles them for you.
          </p>
        </div>

        {/* Desktop Comparison Table */}
        <div className="mt-10 hidden overflow-hidden rounded-2xl border border-[#232938] bg-[#11141B] md:block">
          <div className="grid grid-cols-2 border-b border-[#1B2030] bg-[#0D1016]">
            <div className="border-r border-[#1B2030] px-6 py-4 text-[13px] font-semibold uppercase tracking-[0.06em] text-[#98A2B3]">
              Without bone-snap
            </div>
            <div className="px-6 py-4 text-[13px] font-semibold uppercase tracking-[0.06em] text-[#EDEFF4]">
              With bone-snap
            </div>
          </div>

          <div className="divide-y divide-[#1B2030]">
            {ROWS.map((row) => (
              <div key={row.without} className="grid grid-cols-2">
                <div className="flex items-start gap-3 border-r border-[#1B2030] px-6 py-5 text-[15px] leading-[1.6] text-[#98A2B3]">
                  <X className="mt-1 h-4 w-4 shrink-0 text-[#FF8A8A]" aria-hidden="true" />
                  <span>{row.without}</span>
                </div>
                <div className="flex items-start gap-3 px-6 py-5 text-[15px] leading-[1.6] text-[#EDEFF4]">
                  <Check className="mt-1 h-4 w-4 shrink-0 text-[#5EEAD4]" aria-hidden="true" />
                  <span>{row.withBoneSnap}</span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Mobile Stacked Comparison Cards (<768px) */}
        <div className="mt-8 space-y-3 md:hidden">
          {ROWS.map((row) => (
            <div
              key={row.without}
              className="rounded-xl border border-[#232938] bg-[#11141B] p-4"
            >
              <div className="flex items-start gap-2.5 text-[15px] leading-[1.55] text-[#98A2B3]">
                <X className="mt-1 h-4 w-4 shrink-0 text-[#FF8A8A]" aria-hidden="true" />
                <span>{row.without}</span>
              </div>
              <div className="mt-3 flex items-start gap-2.5 border-t border-[#1B2030] pt-3 text-[15px] leading-[1.55] text-[#EDEFF4]">
                <Check className="mt-1 h-4 w-4 shrink-0 text-[#5EEAD4]" aria-hidden="true" />
                <span>{row.withBoneSnap}</span>
              </div>
            </div>
          ))}
        </div>
      </RevealSection>
    </section>
  );
}
