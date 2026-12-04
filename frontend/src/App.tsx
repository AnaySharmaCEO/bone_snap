import { useCallback, useEffect, useState } from "react";
import { ErrorToast } from "./components/feedback/ErrorToast";
import { LowConfidencePrompt } from "./components/feedback/LowConfidencePrompt";
import { BoneMapperModal } from "./components/modals/BoneMapperModal";
import { useStudioSession } from "./hooks/useStudioSession";
import { DebugStudioPage } from "./pages/DebugStudioPage";
import { LandingPage } from "./pages/LandingPage";
import { StudioPage } from "./pages/StudioPage";

interface LocationState {
  route: "landing" | "studio";
  uiMode: "production" | "debug";
  isDemoParam: boolean;
}

function parseLocationState(): LocationState {
  const path = window.location.pathname;
  const params = new URLSearchParams(window.location.search);
  const uiMode = params.get("ui") === "debug" ? "debug" : "production";
  const isDemoParam = params.get("demo") === "1";
  const route: "landing" | "studio" =
    path.startsWith("/app") || uiMode === "debug" ? "studio" : "landing";
  return { route, uiMode, isDemoParam };
}

export function App() {
  const [loc, setLoc] = useState<LocationState>(parseLocationState);

  useEffect(() => {
    const onPop = () => setLoc(parseLocationState());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((to: string) => {
    const targetUrl = new URL(to, window.location.origin);
    window.history.pushState({}, "", `${targetUrl.pathname}${targetUrl.search}${targetUrl.hash}`);
    setLoc(parseLocationState());
    if (!targetUrl.hash) {
      window.scrollTo({ top: 0 });
    }
  }, []);

  const session = useStudioSession(loc);

  return (
    <div className="relative min-h-screen bg-[#0A0C11] text-[#F4F5F7]">
      {/* Single Shared WebGL Scissor Canvas spanning Landing Hero, Studio, and 3D Bone Modal */}
      <canvas
        ref={session.canvasRef}
        className={`pointer-events-none fixed inset-0 h-screen w-screen ${
          session.modalOpen ? "z-[30]" : "z-[15]"
        }`}
      />

      {loc.route === "landing" ? (
        <LandingPage
          stage={session.stage}
          onNavigate={navigate}
          onPrefetchEngine={session.prefetchRuntime}
        />
      ) : loc.uiMode === "debug" ? (
        <DebugStudioPage session={session} onNavigate={navigate} />
      ) : (
        <StudioPage session={session} onNavigate={navigate} />
      )}

      {/* Low Confidence Gate Prompt */}
      <LowConfidencePrompt
        open={Boolean(session.lowConfGate)}
        confidence={session.lowConfGate?.confidence ?? 0}
        plan={session.lowConfGate?.plan ?? null}
        onMapManually={() => {
          session.setLowConfGate(null);
          void session.handleOpenMapperModal();
        }}
        onContinueAnyway={() => {
          session.setLowConfGate(null);
          void session.executeRetarget(true);
        }}
        onDismiss={() => session.setLowConfGate(null)}
      />

      {/* Error & Scale Warning Toast Stack */}
      <ErrorToast notices={session.notices} onDismiss={session.dismissNotice} />

      {/* Interactive 3D Bone Correspondence Modal */}
      <BoneMapperModal
        open={session.modalOpen}
        stage={session.stage}
        sourceInspection={session.sourceInspection}
        targetInspection={session.targetInspection}
        entries={session.mappingPlan?.entries ?? []}
        overallConfidence={session.mappingPlan?.overallConfidence ?? 0}
        overrides={session.mappingOverrides}
        onChangeOverride={(tName, sName) => {
          session.setMappingOverrides((prev) => {
            const next = { ...prev };
            if (sName === null) next[tName] = "";
            else next[tName] = sName;
            return next;
          });
        }}
        onBatchOverrides={(next) => session.setMappingOverrides(next)}
        onRunLivePreview={session.handleRunLivePreviewForModal}
        onApplyAndClose={() => {
          session.setModalOpen(false);
          void session.executeRetarget(true, session.mappingOverrides);
        }}
        onClose={() => session.setModalOpen(false)}
      />
    </div>
  );
}

export default App;
