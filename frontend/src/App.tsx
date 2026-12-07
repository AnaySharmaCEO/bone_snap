import { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { ErrorToast } from "./components/feedback/ErrorToast";
import { LowConfidencePrompt } from "./components/feedback/LowConfidencePrompt";
import { BoneMapperModal } from "./components/modals/BoneMapperModal";
import { useStudioSession } from "./hooks/useStudioSession";
import { LandingPage } from "./pages/LandingPage";

const StudioPage = lazy(() =>
  import("./pages/StudioPage").then((m) => ({ default: m.StudioPage }))
);

const DebugStudioPage = import.meta.env.DEV
  ? lazy(() =>
      import("./pages/DebugStudioPage").then((m) => ({ default: m.DebugStudioPage }))
    )
  : null;

function parseLocation() {
  const path = window.location.pathname || "/";
  const params = new URLSearchParams(window.location.search);
  const debugRequested = import.meta.env.DEV && params.get("ui") === "debug";
  const uiMode: "production" | "debug" = debugRequested ? "debug" : "production";
  const isDemoParam = params.get("demo") === "1";
  const route: "landing" | "studio" =
    path.startsWith("/app") || uiMode === "debug" ? "studio" : "landing";
  return { route, uiMode, isDemoParam };
}

export function App() {
  const [loc, setLoc] = useState(parseLocation);

  useEffect(() => {
    const onPop = () => setLoc(parseLocation());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const navigate = useCallback((path: string) => {
    window.history.pushState({}, "", path);
    setLoc(parseLocation());
    window.scrollTo({ top: 0 });
  }, []);

  const session = useStudioSession({
    route: loc.route,
    uiMode: loc.uiMode,
    isDemoParam: loc.isDemoParam,
  });

  return (
    <div className="relative min-h-screen bg-[#0A0C11] text-[#EDEFF4]">
      {/* Single Shared WebGL Scissor Canvas behind all Viewports & Modal Cutouts */}
      <canvas
        ref={session.canvasRef}
        className="pointer-events-none fixed inset-0 z-10 h-full w-full"
        aria-hidden="true"
      />

      {loc.route === "landing" ? (
        <LandingPage
          stage={session.stage}
          onNavigate={navigate}
          onPrefetchEngine={session.prefetchRuntime}
        />
      ) : loc.uiMode === "debug" && DebugStudioPage ? (
        <Suspense fallback={<div className="min-h-screen bg-[#0A0C11]" />}>
          <DebugStudioPage session={session} onNavigate={navigate} />
        </Suspense>
      ) : (
        <Suspense fallback={<div className="min-h-screen bg-[#0A0C11]" />}>
          <StudioPage session={session} onNavigate={navigate} />
        </Suspense>
      )}

      {/* Low-Confidence Intervention Gate */}
      {session.lowConfGate && (
        <LowConfidencePrompt
          open={Boolean(session.lowConfGate)}
          confidence={session.lowConfGate.confidence}
          plan={session.lowConfGate.plan}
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
      )}

      {/* Fullscreen Interactive 3D Bone Mapper Modal */}
      {session.modalOpen && session.stage && (
        <BoneMapperModal
          open={session.modalOpen}
          stage={session.stage}
          sourceInspection={session.sourceInspection}
          targetInspection={session.targetInspection}
          entries={session.mappingPlan?.entries ?? []}
          overallConfidence={session.mappingPlan?.overallConfidence ?? 0}
          overrides={session.mappingOverrides}
          onChangeOverride={(tgt, src) => {
            session.setMappingOverrides((prev) => {
              const next = { ...prev };
              if (src === null) delete next[tgt];
              else next[tgt] = src;
              return next;
            });
          }}
          onBatchOverrides={(next) => session.setMappingOverrides(next)}
          onRunLivePreview={session.handleRunLivePreviewForModal}
          onClose={() => session.setModalOpen(false)}
          onApplyAndClose={() => {
            session.setModalOpen(false);
            void session.executeRetarget(true);
          }}
        />
      )}

      {/* Dismissible Actionable Toast Stack */}
      <ErrorToast notices={session.notices} onDismiss={session.dismissNotice} />
    </div>
  );
}

export default App;
