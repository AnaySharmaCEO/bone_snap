import { RevealSection } from "../common/RevealSection";

const AUDIENCE_CARDS = [
  {
    title: "Indie game developers.",
    body: "Use one animation library across every character in your game.",
  },
  {
    title: "3D artists.",
    body: "Try a motion on a character without opening Blender.",
  },
  {
    title: "Students and hobbyists.",
    body: "See what a retargeted animation looks like with no setup.",
  },
];

export function AudienceSection() {
  return (
    <section className="relative z-20 border-y border-[#1B2030] bg-[#0D1016] py-[72px] min-[760px]:py-[112px]">
      <RevealSection className="mx-auto max-w-[1200px] px-6">
        <div className="max-w-[620px]">
          <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#8791A3]">
            Made for
          </div>
          <h2 className="mt-3 font-display text-[32px] leading-[1.15] font-semibold tracking-[-0.02em] text-[#EDEFF4] min-[760px]:text-[40px]">
            Built for people who ship characters.
          </h2>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {AUDIENCE_CARDS.map((card) => (
            <div
              key={card.title}
              className="rounded-2xl border border-[#232938] bg-[#11141B] p-6"
            >
              <h3 className="font-display text-lg font-semibold text-[#EDEFF4]">{card.title}</h3>
              <p className="mt-2 text-[15px] leading-[1.6] text-[#98A2B3]">{card.body}</p>
            </div>
          ))}
        </div>
      </RevealSection>
    </section>
  );
}
