import { Globe, Trash2, UserCheck } from "lucide-react";
import { RevealSection } from "../common/RevealSection";

const PRIVACY_ITEMS = [
  {
    icon: Globe,
    title: "Runs in your browser",
    body: "Nothing is sent to a server to be processed.",
  },
  {
    icon: UserCheck,
    title: "No account",
    body: "Open the app and start. No sign-up, no queue.",
  },
  {
    icon: Trash2,
    title: "Nothing to delete",
    body: "Close the tab and your files are gone.",
  },
];

export function PrivacySection() {
  return (
    <section
      id="privacy"
      className="relative z-20 bg-[#0A0C11] py-[72px] min-[760px]:py-[112px]"
    >
      <RevealSection className="mx-auto max-w-[1200px] px-6">
        <div className="max-w-[620px]">
          <div className="font-mono text-[12px] font-medium uppercase tracking-[0.08em] text-[#8791A3]">
            Privacy
          </div>
          <h2 className="mt-3 font-display text-[32px] leading-[1.15] font-semibold tracking-[-0.02em] text-[#EDEFF4] min-[760px]:text-[40px]">
            Your files never leave your computer.
          </h2>
          <p className="mt-4 max-w-[62ch] text-[16px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[17px]">
            Everything runs inside your browser tab, so unreleased characters and unreleased
            animations stay private.
          </p>
        </div>

        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {PRIVACY_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.title}
                className="rounded-2xl border border-[#232938] bg-[#11141B] p-6"
              >
                <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#232938] bg-[#0D1016] text-[#EDEFF4]">
                  <Icon className="h-5 w-5" aria-hidden="true" />
                </div>
                <h3 className="mt-4 font-display text-lg font-semibold text-[#EDEFF4]">
                  {item.title}
                </h3>
                <p className="mt-1.5 text-[15px] leading-[1.6] text-[#98A2B3]">{item.body}</p>
              </div>
            );
          })}
        </div>

        <div className="mt-7">
          <a
            href="#faq"
            className="text-sm font-medium text-[#5EEAD4] hover:text-[#7DF3E0]"
          >
            How it works, in detail
          </a>
        </div>
      </RevealSection>
    </section>
  );
}
