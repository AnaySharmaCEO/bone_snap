import { ArrowRight } from "lucide-react";
import { SITE_CONFIG } from "../../config/siteConfig";
import { RevealSection } from "../common/RevealSection";

interface FinalCtaProps {
  onNavigate: (path: string) => void;
  onPrefetchEngine: () => void;
}

export function FinalCta({ onNavigate, onPrefetchEngine }: FinalCtaProps) {
  return (
    <section className="relative z-20 border-y border-[#1B2030] bg-[#0D1016] py-[72px] min-[760px]:py-[112px]">
      <RevealSection className="mx-auto max-w-[1200px] px-6 text-center">
        <h2 className="mx-auto max-w-[620px] font-display text-[32px] leading-[1.15] font-semibold tracking-[-0.02em] text-[#EDEFF4] min-[760px]:text-[40px]">
          Ready to snap your animation?
        </h2>
        <p className="mx-auto mt-4 max-w-[520px] text-[16px] leading-[1.6] text-[#98A2B3] min-[760px]:text-[17px]">
          Open the app and try the sample files, or drop in your own.
        </p>

        <div className="mt-7 flex flex-wrap items-center justify-center gap-4">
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
            className="inline-flex min-h-[44px] items-center px-2 text-[15px] font-medium text-[#EDEFF4] underline underline-offset-4 hover:text-[#5EEAD4]"
          >
            Try with sample files
          </button>
        </div>

        <p className="mt-3 text-[13px] text-[#8791A3]">
          No sign-up. Your files never leave your device.
        </p>
      </RevealSection>
    </section>
  );
}

export function LandingFooter({
  onNavigate,
  onPrefetchEngine,
}: FinalCtaProps) {
  return (
    <footer className="relative z-20 bg-[#0A0C11] py-8">
      <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-4 px-6 text-[13px] text-[#8791A3]">
        <div className="flex items-center gap-2.5">
          <svg width="18" height="18" viewBox="0 0 26 26" fill="none" aria-hidden="true">
            <circle cx="6" cy="6" r="3.5" fill="#FFB454" />
            <circle cx="20" cy="20" r="3.5" fill="#5EEAD4" />
            <path d="M8.5 8.5L17.5 17.5" stroke="#EDEFF4" strokeWidth="2.5" strokeLinecap="round" />
          </svg>
          <span>
            {SITE_CONFIG.brandName} · {SITE_CONFIG.descriptor}
          </span>
        </div>

        <nav aria-label="Footer navigation" className="flex flex-wrap items-center gap-5">
          <a
            href="/app"
            onMouseEnter={onPrefetchEngine}
            onClick={(e) => {
              e.preventDefault();
              onNavigate("/app");
            }}
            className="hover:text-[#EDEFF4]"
          >
            Open the app
          </a>
          <a href="#how" className="hover:text-[#EDEFF4]">
            How it works
          </a>
          <a href="#faq" className="hover:text-[#EDEFF4]">
            FAQ
          </a>
          <a
            href={SITE_CONFIG.githubUrl}
            target="_blank"
            rel="noreferrer"
            className="hover:text-[#EDEFF4]"
          >
            GitHub
          </a>
          <a href="#privacy" className="hover:text-[#EDEFF4]">
            Privacy
          </a>
        </nav>
      </div>
    </footer>
  );
}
