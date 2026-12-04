import { useEffect, useRef } from "react";
import { FeaturesStrip } from "../components/landing/FeaturesStrip";
import { FinalCta } from "../components/landing/FinalCta";
import { HeroStage } from "../components/landing/HeroStage";
import { HowItWorks } from "../components/landing/HowItWorks";
import { LandingNav } from "../components/landing/LandingNav";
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

  return (
    <div className="min-h-screen bg-[#0A0C11] text-[#F4F5F7]">
      <LandingNav onNavigate={onNavigate} onPrefetchEngine={onPrefetchEngine} />
      <main>
        <HeroStage
          sourceRef={sourceRef}
          targetRef={targetRef}
          resultRef={resultRef}
          onNavigate={onNavigate}
          onPrefetchEngine={onPrefetchEngine}
        />
        <HowItWorks />
        <FeaturesStrip />
      </main>
      <FinalCta onNavigate={onNavigate} onPrefetchEngine={onPrefetchEngine} />
    </div>
  );
}
