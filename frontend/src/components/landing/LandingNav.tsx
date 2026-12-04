interface LandingNavProps {
  onNavigate: (path: string) => void;
  onPrefetchEngine: () => void;
}

export function LandingNav({ onNavigate, onPrefetchEngine }: LandingNavProps) {
  return (
    <header className="sticky top-0 z-30 h-16 border-b border-white/[0.08] bg-[#0A0C11]/90 backdrop-blur-md">
      <div className="mx-auto flex h-full max-w-[1200px] items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-3">
          <a
            href="/"
            onClick={(e) => {
              e.preventDefault();
              onNavigate("/");
            }}
            className="flex items-center gap-2.5 text-[#F4F5F7]"
          >
            <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#5EEAD4]/35 bg-[#5EEAD4]/12 font-display text-sm font-bold text-[#5EEAD4]">
              B
            </span>
            <span className="font-display text-base font-bold tracking-tight">bone-snap</span>
          </a>
          <span className="hidden rounded-full border border-white/[0.08] bg-[#13161F] px-2.5 py-0.5 text-[11px] text-[#9CA3AF] sm:inline-block">
            Client-side Python · WASM
          </span>
        </div>

        <nav className="flex items-center gap-3 sm:gap-5">
          <a
            href="#how-it-works"
            className="hidden text-sm text-[#9CA3AF] transition-colors hover:text-[#F4F5F7] md:inline-block"
          >
            How It Works
          </a>
          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app?demo=1")}
            className="hidden rounded-lg border border-white/[0.12] px-3.5 py-1.5 text-sm font-medium text-[#F4F5F7] transition-colors hover:bg-white/[0.06] sm:inline-flex"
          >
            Try Demo
          </button>
          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app")}
            className="rounded-lg bg-[#5EEAD4] px-4 py-2 text-sm font-semibold text-[#0A0C11] transition-colors hover:bg-[#99F6E4]"
          >
            Open App
          </button>
        </nav>
      </div>
    </header>
  );
}
