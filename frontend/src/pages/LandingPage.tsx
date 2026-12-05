import { useEffect, useRef } from "react";
import { AudienceSection } from "../components/landing/AudienceSection";
import { CompareShowcase } from "../components/landing/CompareShowcase";
import { FaqSection } from "../components/landing/FaqSection";
import { FeaturesOutcomes } from "../components/landing/FeaturesOutcomes";
import { FinalCta, LandingFooter } from "../components/landing/FinalCta";
import { HeroStage } from "../components/landing/HeroStage";
import { HowItWorks } from "../components/landing/HowItWorks";
import { LandingNav } from "../components/landing/LandingNav";
import { PrivacySection } from "../components/landing/PrivacySection";
import { ProblemOutcome } from "../components/landing/ProblemOutcome";
import { TrustStrip } from "../components/landing/TrustStrip";
import type { ScissorStageManager } from "../three/ScissorStageManager";

interface LandingPageProps {
  stage: ScissorStageManager | null;
  onNavigate: (path: string) => void;
  onPrefetchEngine: () => void;
}

export function LandingPage({ stage, onNavigate, onPrefetchEngine }: LandingPageProps) {
  const sourceRef = useRef<HTMLDivElement | null>(null);
  const targetRef = useRef<HTMLDivElement | null>(null);
  const resultRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!stage) return;
    const d1 = stage.attachViewport("source", sourceRef.current);
    const d2 = stage.attachViewport("target", targetRef.current);
    const d3 = stage.attachViewport("result", resultRef.current);
    return () => {
      d1();
      d2();
      d3();
    };
  }, [stage]);

  // Idle Pyodide pre-warm only after first paint + short idle (does not block initial landing TTI)
  useEffect(() => {
    const id = setTimeout(() => onPrefetchEngine(), 2500);
    return () => clearTimeout(id);
  }, [onPrefetchEngine]);

  return (
    <div className="min-h-screen bg-[#0A0C11] text-[#EDEFF4]">
      <LandingNav onNavigate={onNavigate} onPrefetchEngine={onPrefetchEngine} />
      <main>
        <HeroStage
          sourceRef={sourceRef}
          targetRef={targetRef}
          resultRef={resultRef}
          onNavigate={onNavigate}
          onPrefetchEngine={onPrefetchEngine}
        />
        <TrustStrip />
        <ProblemOutcome />
        <HowItWorks onNavigate={onNavigate} onPrefetchEngine={onPrefetchEngine} />
        <FeaturesOutcomes />
        <CompareShowcase />
        <PrivacySection />
        <AudienceSection />
        <FaqSection />
        <FinalCta onNavigate={onNavigate} onPrefetchEngine={onPrefetchEngine} />
      </main>
      <LandingFooter onNavigate={onNavigate} onPrefetchEngine={onPrefetchEngine} />
    </div>
  );
}
