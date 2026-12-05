import { Menu, X } from "lucide-react";
import { useState } from "react";
import { SITE_CONFIG } from "../../config/siteConfig";

interface LandingNavProps {
  onNavigate: (path: string) => void;
  onPrefetchEngine: () => void;
}

export function LandingNav({ onNavigate, onPrefetchEngine }: LandingNavProps) {
  const [menuOpen, setMenuOpen] = useState(false);

  const navLinks = [
    { href: "#how", label: "How it works" },
    { href: "#features", label: "Features" },
    { href: "#privacy", label: "Privacy" },
    { href: "#faq", label: "FAQ" },
  ];

  return (
    <header className="sticky top-0 z-30 h-16 border-b border-[#1B2030] bg-[#0A0C11]/85 backdrop-blur-[10px]">
      <div className="mx-auto flex h-full max-w-[1200px] items-center justify-between gap-4 px-6">
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            onNavigate("/");
          }}
          className="flex items-center gap-2.5 text-[#EDEFF4]"
        >
          <svg
            width="24"
            height="24"
            viewBox="0 0 26 26"
            fill="none"
            aria-hidden="true"
          >
            <circle cx="6" cy="6" r="3.5" fill="#FFB454" />
            <circle cx="20" cy="20" r="3.5" fill="#5EEAD4" />
            <path
              d="M8.5 8.5L17.5 17.5"
              stroke="#EDEFF4"
              strokeWidth="2.5"
              strokeLinecap="round"
            />
          </svg>
          <span className="font-display text-[17px] font-semibold tracking-tight">
            {SITE_CONFIG.brandName}
          </span>
        </a>

        <nav
          aria-label="Primary navigation"
          className="flex items-center gap-5 min-[760px]:gap-7"
        >
          <div className="hidden items-center gap-6 text-[14px] text-[#98A2B3] min-[760px]:flex">
            {navLinks.map((lnk) => (
              <a
                key={lnk.href}
                href={lnk.href}
                className="transition-colors hover:text-[#EDEFF4]"
              >
                {lnk.label}
              </a>
            ))}
            <a
              href={SITE_CONFIG.githubUrl}
              target="_blank"
              rel="noreferrer"
              className="transition-colors hover:text-[#EDEFF4]"
            >
              GitHub
            </a>
          </div>

          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app")}
            className="inline-flex min-h-[40px] items-center justify-center rounded-[10px] bg-[#5EEAD4] px-4 py-2 text-[14px] font-semibold text-[#04201C] transition-colors hover:bg-[#7DF3E0]"
          >
            Open the app
          </button>

          <button
            type="button"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((o) => !o)}
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg border border-[#232938] text-[#EDEFF4] min-[760px]:hidden"
          >
            {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </nav>
      </div>

      {/* Responsive mobile drawer (<760px) */}
      {menuOpen && (
        <div className="border-b border-[#1B2030] bg-[#0D1016] px-6 py-4 min-[760px]:hidden">
          <div className="flex flex-col gap-1">
            {navLinks.map((lnk) => (
              <a
                key={lnk.href}
                href={lnk.href}
                onClick={() => setMenuOpen(false)}
                className="flex min-h-[44px] items-center rounded-lg px-2 text-sm text-[#98A2B3] hover:bg-white/[0.04] hover:text-[#EDEFF4]"
              >
                {lnk.label}
              </a>
            ))}
            <a
              href={SITE_CONFIG.githubUrl}
              target="_blank"
              rel="noreferrer"
              onClick={() => setMenuOpen(false)}
              className="flex min-h-[44px] items-center rounded-lg px-2 text-sm text-[#98A2B3] hover:bg-white/[0.04] hover:text-[#EDEFF4]"
            >
              GitHub
            </a>
          </div>
        </div>
      )}
    </header>
  );
}
