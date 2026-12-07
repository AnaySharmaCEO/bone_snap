import { Plus } from "lucide-react";
import { SITE_CONFIG } from "../../config/siteConfig";
import { RevealSection } from "../common/RevealSection";

export function FaqSection() {
  const items = [
    {
      q: "Is my file uploaded anywhere?",
      a: "No. bone-snap runs in your browser tab, so your files stay on your device.",
      defaultOpen: true,
    },
    {
      q: "Which files can I use?",
      a: ".glb and .fbx (binary or ASCII FBX), for both the motion and the character. Draco-compressed .glb files aren't supported yet. Re-export without Draco compression or use an .fbx.",
    },
    {
      q: "Does my character need to be posed a certain way?",
      a: "It needs a skeleton. bone-snap handles T-pose versus A-pose differences and bones with unusual names. For rigs it can't match safely, use the 3D bone mapper or preview a best-effort result.",
    },
    {
      q: "Does it work on non-human characters?",
      a: "Humanoid characters work best. For other rigs, match bones by hand in the bone mapper.",
    },
    {
      q: "Will my materials and textures survive?",
      a: "Yes. Materials, UVs and skinning are preserved in the exported file.",
    },
    {
      q: "How does it work under the hood?",
      a: (
        <>
          Retargeting runs as Python kinematics compiled to WebAssembly, with analytical two-bone
          IK for foot locking, entirely in your browser. The source and technical notes are on{" "}
          <a
            href={SITE_CONFIG.githubUrl}
            target="_blank"
            rel="noreferrer"
            className="text-[#5EEAD4] underline underline-offset-2 hover:text-[#7DF3E0]"
          >
            GitHub
          </a>
          .
        </>
      ),
    },
    {
      q: "How large can my files be?",
      a: SITE_CONFIG.fileSizeLimitNote,
    },
    {
      q: "Is bone-snap free, and is it open source?",
      a: SITE_CONFIG.pricingAndLicenseNote,
    },
  ];

  return (
    <section
      id="faq"
      className="relative z-20 bg-[#0A0C11] py-[72px] min-[760px]:py-[112px]"
    >
      <RevealSection className="mx-auto max-w-[1200px] px-6">
        <div className="mx-auto max-w-[820px]">
          <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#8791A3]">
            FAQ
          </div>
          <h2 className="mt-3 font-display text-[32px] leading-[1.15] font-semibold tracking-[-0.02em] text-[#EDEFF4] min-[760px]:text-[40px]">
            Questions, answered.
          </h2>

          <div className="mt-10 divide-y divide-[#1B2030] rounded-2xl border border-[#232938] bg-[#11141B]">
            {items.map((item) => (
              <details key={item.q} open={item.defaultOpen} className="group px-6 py-5">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-display text-[17px] font-semibold text-[#EDEFF4] [&::-webkit-details-marker]:hidden">
                  <span>{item.q}</span>
                  <Plus
                    className="faq-plus h-4 w-4 shrink-0 text-[#98A2B3]"
                    aria-hidden="true"
                  />
                </summary>
                <p className="mt-3 max-w-[65ch] text-[15px] leading-[1.6] text-[#98A2B3]">
                  {item.a}
                </p>
              </details>
            ))}
          </div>
        </div>
      </RevealSection>
    </section>
  );
}
