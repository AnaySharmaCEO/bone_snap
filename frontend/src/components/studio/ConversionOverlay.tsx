import { AlertCircle, RefreshCw } from "lucide-react";
import {
  getConversionStepCopy,
  type ConversionErrorState,
  type ConversionProgressState,
} from "../../hooks/conversionState";

interface ConversionOverlayProps {
  conversionState: ConversionProgressState | null;
  conversionError: ConversionErrorState | null;
  footLockIk: boolean;
  prefersReducedMotion: boolean;
  onRetry: () => void;
  onOpenMapper: () => void;
  onDismissError: () => void;
}

export function ConversionOverlay({
  conversionState,
  conversionError,
  footLockIk,
  prefersReducedMotion,
  onRetry,
  onOpenMapper,
  onDismissError,
}: ConversionOverlayProps) {
  if (conversionError) {
    return (
      <div
        role="alert"
        className="absolute inset-0 z-30 flex items-center justify-center p-6 studio-dotted-stage"
      >
        <div className="w-full max-w-md rounded-2xl border border-[#FF8A8A]/45 bg-[#11141B]/95 p-6 shadow-2xl backdrop-blur-md">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#FF8A8A]/12 text-[#FF8A8A]">
              <AlertCircle className="h-5 w-5" />
            </div>
            <div className="min-w-0 flex-1">
              <h2 className="font-display text-base font-semibold text-[#EDEFF4]">
                {conversionError.title}
              </h2>
              <p className="mt-1.5 text-sm leading-relaxed text-[#98A2B3]">
                {conversionError.message}
              </p>
            </div>
          </div>

          <div className="mt-5 flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={onRetry}
              className="inline-flex items-center gap-2 rounded-xl bg-[#5EEAD4] px-4 py-2 text-xs font-semibold text-[#0A0C11] transition-colors hover:bg-[#99F6E4] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4]"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Try again
            </button>

            {conversionError.showMapper && (
              <button
                type="button"
                onClick={onOpenMapper}
                className="rounded-xl border border-[#2A3140] bg-[#191D29] px-4 py-2 text-xs font-medium text-[#EDEFF4] transition-colors hover:border-[#3A4356] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#5EEAD4]"
              >
                Open bone mapper
              </button>
            )}

            <button
              type="button"
              onClick={onDismissError}
              className="ml-auto rounded-lg px-2.5 py-1.5 text-xs font-medium text-[#98A2B3] hover:text-[#EDEFF4]"
            >
              Dismiss
            </button>
          </div>
        </div>
      </div>
    );
  }

  const activeState: ConversionProgressState = conversionState ?? { step: "scanning" };
  const copy = getConversionStepCopy(activeState, footLockIk);
  const pctWidth = copy.stepIndex === 1 ? "33%" : copy.stepIndex === 2 ? "66%" : "100%";

  return (
    <div className="absolute inset-0 z-30 flex items-center justify-center p-6 studio-dotted-stage">
      <div className="flex w-full max-w-lg flex-col items-center text-center">
        {/* Dual-skeleton link animation matching Converting.dc.html */}
        <svg
          width="380"
          height="196"
          viewBox="0 0 380 196"
          fill="none"
          aria-hidden="true"
          className="h-auto w-full max-w-[380px]"
        >
          {/* Left Mint vertical scan guide line */}
          <rect x="6" y="18" width="2" height="140" rx="1" fill="#5EEAD4" opacity="0.65" />

          {/* Sweeping scan line on target rig */}
          {!prefersReducedMotion && (
            <rect
              x="252"
              y="26"
              width="72"
              height="2"
              rx="1"
              fill="#5EEAD4"
              opacity="0.7"
              style={{ animation: "bs-sweep 2.2s ease-in-out infinite" }}
            />
          )}

          {/* Ground rings */}
          <ellipse cx="90" cy="162" rx="46" ry="7" stroke="#1E2534" strokeWidth="1" />
          <ellipse cx="290" cy="162" rx="46" ry="7" stroke="#1E2534" strokeWidth="1" />

          {/* Source skeleton (Amber) */}
          <g stroke="#FFB454" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
            <circle cx="90" cy="36" r="10" fill="#141822" />
            <line x1="90" y1="46" x2="86" y2="92" />
            <line x1="89" y1="56" x2="72" y2="74" />
            <line x1="72" y1="74" x2="78" y2="90" />
            <line x1="89" y1="56" x2="105" y2="70" />
            <line x1="105" y1="70" x2="115" y2="57" />
            <line x1="86" y1="92" x2="74" y2="128" />
            <line x1="74" y1="128" x2="64" y2="159" />
            <line x1="86" y1="92" x2="100" y2="124" />
            <line x1="100" y1="124" x2="114" y2="150" />
            <circle cx="89" cy="56" r="2.6" fill="#FFB454" />
            <circle cx="86" cy="92" r="2.6" fill="#FFB454" />
            <circle cx="74" cy="128" r="2.6" fill="#FFB454" />
            <circle cx="100" cy="124" r="2.6" fill="#FFB454" />
          </g>

          {/* Target character (Blue) */}
          <g stroke="#6AA8FF" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round">
            <polygon points="274,56 306,56 297,94 283,94" fill="#182234" stroke="none" />
            <circle cx="290" cy="36" r="10" fill="#141822" />
            <line x1="290" y1="46" x2="290" y2="94" />
            <line x1="290" y1="56" x2="246" y2="56" />
            <line x1="290" y1="56" x2="334" y2="56" />
            <line x1="286" y1="94" x2="282" y2="128" />
            <line x1="282" y1="128" x2="278" y2="159" />
            <line x1="294" y1="94" x2="298" y2="128" />
            <line x1="298" y1="128" x2="302" y2="159" />
            <circle cx="290" cy="56" r="2.6" fill="#6AA8FF" />
            <circle cx="290" cy="94" r="2.6" fill="#6AA8FF" />
            <circle cx="282" cy="128" r="2.6" fill="#6AA8FF" />
            <circle cx="298" cy="128" r="2.6" fill="#6AA8FF" />
          </g>

          {/* Correspondence links (Mint dashed) */}
          <g
            stroke="#5EEAD4"
            strokeWidth="1.5"
            strokeDasharray="4 4"
            opacity="0.72"
            style={
              prefersReducedMotion
                ? undefined
                : { animation: "bs-dash 1.2s linear infinite" }
            }
          >
            <path d="M 100 36 C 170 20, 210 20, 280 36" />
            <path d="M 88 92 C 165 82, 215 82, 288 94" />
            <path d="M 74 128 C 155 118, 220 118, 282 128" />
            <path d="M 100 124 C 170 132, 225 132, 298 128" />
            <path d="M 64 159 C 155 166, 220 166, 278 159" />
          </g>

          <text
            x="90"
            y="186"
            textAnchor="middle"
            fill="#FFB454"
            fontSize="11"
            fontWeight="600"
            fontFamily="Inter, sans-serif"
          >
            Motion
          </text>
          <text
            x="290"
            y="186"
            textAnchor="middle"
            fill="#6AA8FF"
            fontSize="11"
            fontWeight="600"
            fontFamily="Inter, sans-serif"
          >
            Your character
          </text>
        </svg>

        {/* Live step announcement */}
        <div role="status" aria-live="polite" className="mt-2">
          <div className="font-mono text-[11px] font-medium tracking-[0.06em] text-[#8791A3]">
            {copy.stepLabel}
          </div>
          <h2 className="mt-1.5 font-display text-[22px] leading-tight font-semibold tracking-tight text-[#EDEFF4]">
            {copy.headline}
          </h2>
          <p className="mx-auto mt-1.5 max-w-[340px] text-[13px] leading-relaxed text-[#98A2B3]">
            {copy.subtitle}
          </p>
        </div>

        {/* Track */}
        <div
          className="mt-4 h-1.5 w-[280px] overflow-hidden rounded-full bg-[#1B2030]"
          role="progressbar"
          aria-valuemin={1}
          aria-valuemax={3}
          aria-valuenow={copy.stepIndex}
          aria-valuetext={`${copy.stepLabel}: ${copy.headline}`}
        >
          <div
            className="relative h-full rounded-full bg-[#5EEAD4] transition-all duration-300"
            style={{ width: pctWidth }}
          >
            {!prefersReducedMotion && (
              <span
                aria-hidden="true"
                className="absolute inset-y-0 left-0 w-1/3 rounded-full bg-white/35"
                style={{ animation: "bs-indeterminate 1.4s ease-in-out infinite" }}
              />
            )}
          </div>
        </div>

        {/* Bottom 3-step pills */}
        <div className="mt-3 flex w-[280px] items-center justify-between text-[11px]">
          <span className={copy.stepIndex === 1 ? "font-semibold text-[#5EEAD4]" : "text-[#98A2B3]"}>
            {copy.stepIndex > 1 ? "✓ Scanning" : "Scanning"}
          </span>
          <span
            className={
              copy.stepIndex === 2
                ? "font-semibold text-[#5EEAD4]"
                : copy.stepIndex > 2
                  ? "text-[#98A2B3]"
                  : "text-[#8791A3]"
            }
          >
            {copy.stepIndex > 2 ? "✓ Matching" : "Matching"}
          </span>
          <span className={copy.stepIndex === 3 ? "font-semibold text-[#5EEAD4]" : "text-[#8791A3]"}>
            Baking
          </span>
        </div>
      </div>
    </div>
  );
}
