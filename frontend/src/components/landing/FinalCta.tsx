import { ArrowRight } from "lucide-react";

interface FinalCtaProps {
  onNavigate: (path: string) => void;
  onPrefetchEngine: () => void;
}

export function FinalCta({ onNavigate, onPrefetchEngine }: FinalCtaProps) {
  return (
    <footer className="relative z-20 border-t border-white/[0.08] bg-[#0A0C11] py-16">
      <div className="mx-auto max-w-[1200px] px-4 sm:px-6">
        <div className="flex flex-col items-start justify-between gap-6 rounded-2xl border border-white/[0.08] bg-[#13161F] p-6 sm:flex-row sm:items-center sm:p-8">
          <div>
            <h2 className="font-display text-2xl font-bold tracking-tight text-[#F4F5F7]">
              Ready to snap your animation?
            </h2>
            <p className="mt-1 text-sm text-[#9CA3AF]">
              No account, no cloud queue, no Blender install required.
            </p>
          </div>
          <button
            type="button"
            onMouseEnter={onPrefetchEngine}
            onFocus={onPrefetchEngine}
            onClick={() => onNavigate("/app")}
            className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-[#5EEAD4] px-6 py-3 text-sm font-semibold text-[#0A0C11] hover:bg-[#99F6E4]"
          >
            Open Studio
            <ArrowRight className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-4 text-xs text-[#6B7280]">
          <span>bone-snap · Pure-CS Skeletal Retargeting (MIT License)</span>
          <div className="flex items-center gap-4">
            <a
              href="/app?demo=1"
              onClick={(e) => {
                e.preventDefault();
                onNavigate("/app?demo=1");
              }}
              className="hover:text-[#F4F5F7]"
            >
              Instant Demo
            </a>
            <a
              href="/app?ui=debug"
              onClick={(e) => {
                e.preventDefault();
                onNavigate("/app?ui=debug");
              }}
              className="hover:text-[#F4F5F7]"
            >
              Debug UI
            </a>
          </div>
        </div>
      </div>
    </footer>
  );
}
