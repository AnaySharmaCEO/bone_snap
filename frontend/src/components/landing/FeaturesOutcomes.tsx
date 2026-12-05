import { Check } from "lucide-react";
import { RevealSection } from "../common/RevealSection";

export function FeaturesOutcomes() {
  return (
    <section
      id="features"
      className="relative z-20 bg-[#0A0C11] py-[72px] min-[760px]:py-[112px]"
    >
      <RevealSection className="mx-auto max-w-[1200px] px-6">
        <div className="max-w-[620px]">
          <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#8791A3]">
            Built-in fixes
          </div>
          <h2 className="mt-3 font-display text-[32px] leading-[1.15] font-semibold tracking-[-0.02em] text-[#EDEFF4] min-[760px]:text-[40px]">
            The details that usually take hours, handled.
          </h2>
        </div>

        <div className="mt-14 space-y-16 min-[760px]:mt-16 min-[760px]:space-y-24">
          {/* Row A: Foot lock (Text Left, Visual Right) */}
          <div className="grid items-center gap-8 md:grid-cols-2 md:gap-12">
            <div>
              <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#8791A3]">
                Foot lock
              </div>
              <h3 className="mt-2 font-display text-[26px] leading-[1.2] font-semibold tracking-[-0.015em] text-[#EDEFF4] min-[760px]:text-[32px]">
                Feet stay on the ground.
              </h3>
              <p className="mt-3 max-w-[54ch] text-[15px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[16px]">
                Retargeted characters often skate across the floor. bone-snap keeps each foot
                planted wherever the original motion planted it.
              </p>
              <ul className="mt-5 space-y-2.5 text-[15px] text-[#EDEFF4]">
                {[
                  "Adjusts to your character's leg length",
                  "On by default, one switch to turn off",
                  "No manual cleanup",
                ].map((b) => (
                  <li key={b} className="flex items-center gap-2.5">
                    <Check className="h-4 w-4 shrink-0 text-[#5EEAD4]" aria-hidden="true" />
                    <span>{b}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div
              className="rounded-2xl border border-[#232938] bg-[#11141B] p-5"
              role="img"
              aria-label="Comparison showing drifting footprints without foot lock and an anchored footprint with foot lock"
            >
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-xl border border-[#1B2030] bg-[#0D1016] p-4">
                  <div className="font-mono text-[11px] uppercase tracking-wider text-[#FF8A8A]">
                    Without foot lock
                  </div>
                  <svg viewBox="0 0 180 96" className="mt-3 w-full" aria-hidden="true">
                    <line x1="12" y1="68" x2="168" y2="68" stroke="#232938" strokeWidth="2" />
                    <path
                      d="M28 60c12 0 18-8 32-8s22 8 36 8 24-6 44-6"
                      fill="none"
                      stroke="#FF8A8A"
                      strokeWidth="2"
                      strokeDasharray="4 4"
                    />
                    <circle cx="34" cy="60" r="5" fill="#FF8A8A" opacity="0.45" />
                    <circle cx="72" cy="56" r="5" fill="#FF8A8A" opacity="0.65" />
                    <circle cx="110" cy="60" r="5" fill="#FF8A8A" opacity="0.85" />
                    <circle cx="144" cy="54" r="5" fill="#FF8A8A" />
                  </svg>
                  <div className="mt-1 text-xs text-[#98A2B3]">Foot slips across floor</div>
                </div>

                <div className="rounded-xl border border-[#5EEAD4]/25 bg-[#0D1016] p-4">
                  <div className="font-mono text-[11px] uppercase tracking-wider text-[#5EEAD4]">
                    With foot lock
                  </div>
                  <svg viewBox="0 0 180 96" className="mt-3 w-full" aria-hidden="true">
                    <line x1="12" y1="68" x2="168" y2="68" stroke="#232938" strokeWidth="2" />
                    <circle cx="90" cy="68" r="14" fill="#5EEAD4" fillOpacity="0.16" />
                    <circle cx="90" cy="68" r="5.5" fill="#5EEAD4" />
                    <line x1="90" y1="22" x2="90" y2="62" stroke="#5EEAD4" strokeWidth="2.5" strokeLinecap="round" />
                  </svg>
                  <div className="mt-1 text-xs text-[#EDEFF4]">Planted on the ground</div>
                </div>
              </div>
            </div>
          </div>

          {/* Row B: Odd rigs (Visual Left on desktop, Text First on mobile) */}
          <div className="grid items-center gap-8 md:grid-cols-2 md:gap-12">
            <div className="md:order-2">
              <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#6AA8FF]">
                Bone mapper
              </div>
              <h3 className="mt-2 font-display text-[26px] leading-[1.2] font-semibold tracking-[-0.015em] text-[#EDEFF4] min-[760px]:text-[32px]">
                Unusual rig? Match the bones yourself, in 3D.
              </h3>
              <p className="mt-3 max-w-[54ch] text-[15px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[16px]">
                Most characters match automatically. When one doesn&apos;t, open the 3D bone
                mapper, click a bone on each side and see the motion on your character straight
                away.
              </p>
              <ul className="mt-5 space-y-2.5 text-[15px] text-[#EDEFF4]">
                {[
                  "Left and right sides mirror for you",
                  "Top three suggestions for every bone",
                  "Test the motion before you apply it",
                ].map((b) => (
                  <li key={b} className="flex items-center gap-2.5">
                    <Check className="h-4 w-4 shrink-0 text-[#5EEAD4]" aria-hidden="true" />
                    <span>{b}</span>
                  </li>
                ))}
              </ul>
            </div>

            <div
              className="rounded-2xl border border-[#232938] bg-[#11141B] p-5 md:order-1"
              role="img"
              aria-label="Interactive 3D bone mapper pairing target character bones on the left with motion source bones on the right"
            >
              <svg viewBox="0 0 420 210" className="w-full" aria-hidden="true">
                <text x="58" y="22" fill="#6AA8FF" fontSize="11" fontWeight="600" fontFamily="JetBrains Mono, monospace">
                  TARGET
                </text>
                <text x="308" y="22" fill="#FFB454" fontSize="11" fontWeight="600" fontFamily="JetBrains Mono, monospace">
                  SOURCE
                </text>
                {/* Target character (blue) */}
                <g stroke="#6AA8FF" strokeWidth="3" strokeLinecap="round" fill="none">
                  <circle cx="96" cy="52" r="13" />
                  <path d="M96 68v52M96 76H54h-22M96 76h42l18 0M96 120l-14 40v34M96 120l14 40v34" />
                </g>
                <circle cx="156" cy="76" r="7" fill="none" stroke="#5EEAD4" strokeWidth="2.5" />
                <circle cx="156" cy="76" r="3.5" fill="#5EEAD4" />
                {/* Source motion (amber) */}
                <g stroke="#FFB454" strokeWidth="3" strokeLinecap="round" fill="none">
                  <circle cx="326" cy="54" r="12" />
                  <path d="M326 69v52M326 77l-24 22 14 20M326 77l22-16 14-18M326 121l-18 32-18 36M326 121l20 28 8 40" />
                </g>
                <circle cx="316" cy="119" r="7" fill="none" stroke="#5EEAD4" strokeWidth="2.5" />
                <circle cx="316" cy="119" r="3.5" fill="#5EEAD4" />
                {/* Dashed Mint link */}
                <path
                  d="M162 74 C215 36, 265 44, 310 114"
                  fill="none"
                  stroke="#5EEAD4"
                  strokeWidth="2.2"
                  strokeDasharray="6 4"
                />
              </svg>
            </div>
          </div>

          {/* Row C: Scale (Text Left, Visual Right) */}
          <div className="grid items-center gap-8 md:grid-cols-2 md:gap-12">
            <div>
              <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#8791A3]">
                Auto fit
              </div>
              <h3 className="mt-2 font-display text-[26px] leading-[1.2] font-semibold tracking-[-0.015em] text-[#EDEFF4] min-[760px]:text-[32px]">
                Any size of model, sized right.
              </h3>
              <p className="mt-3 max-w-[54ch] text-[15px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[16px]">
                A character exported at 150 metres or 2 centimetres is fitted to a normal human
                height automatically. Prefer the original size? Turn it off.
              </p>
            </div>

            <div
              className="rounded-2xl border border-[#232938] bg-[#11141B] p-5"
              role="img"
              aria-label="Illustration showing 150 m and 0.02 m characters resized to 1.75 m human height"
            >
              <svg viewBox="0 0 420 210" className="w-full" aria-hidden="true">
                <line x1="20" y1="176" x2="400" y2="176" stroke="#1B2030" strokeWidth="2" />
                {/* 150 m figure */}
                <g stroke="#8791A3" strokeWidth="2.5" strokeLinecap="round" fill="none">
                  <circle cx="84" cy="40" r="14" />
                  <path d="M84 56v60M52 72h64M84 116l-18 56M84 116l18 56" />
                </g>
                <text x="84" y="198" textAnchor="middle" fill="#98A2B3" fontSize="12" fontFamily="JetBrains Mono, monospace">
                  150 m
                </text>
                {/* 1.75 m center figure (mint) */}
                <g stroke="#5EEAD4" strokeWidth="3" strokeLinecap="round" fill="none">
                  <circle cx="216" cy="96" r="10" />
                  <path d="M216 108v36M196 118h40M216 144l-11 30M216 144l11 30" />
                </g>
                <text x="216" y="198" textAnchor="middle" fill="#5EEAD4" fontSize="12" fontWeight="600" fontFamily="JetBrains Mono, monospace">
                  1.75 m
                </text>
                {/* 0.02 m tiny figure */}
                <g stroke="#8791A3" strokeWidth="2" strokeLinecap="round" fill="none">
                  <circle cx="344" cy="156" r="3" />
                  <path d="M344 160v10M338 163h12M344 170l-3 5M344 170l3 5" />
                </g>
                <text x="344" y="198" textAnchor="middle" fill="#98A2B3" fontSize="12" fontFamily="JetBrains Mono, monospace">
                  0.02 m
                </text>
                {/* Arrows toward center 1.75 m */}
                <path d="M118 112l62 18m-8-7l8 7-10 3" stroke="#5EEAD4" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
                <path d="M324 156l-68-16m9 7l-9-7 11-3" stroke="#5EEAD4" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
          </div>
        </div>
      </RevealSection>
    </section>
  );
}
