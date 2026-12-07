import assert from "node:assert/strict";
import path from "node:path";
import { after, before, describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");

let vite;
let conversionStateMod;
let TopBar;
let SourceTargetCard;
let OutputCard;
let ConvertActions;
let StudioStage;
let ConversionOverlay;
let FinalCtaMod;

before(async () => {
  vite = await createServer({
    root: frontendRoot,
    server: { middlewareMode: true },
    appType: "custom",
    logLevel: "silent",
  });
  conversionStateMod = await vite.ssrLoadModule("/src/hooks/conversionState.ts");
  ({ TopBar } = await vite.ssrLoadModule("/src/components/studio/TopBar.tsx"));
  ({ SourceTargetCard } = await vite.ssrLoadModule(
    "/src/components/studio/SourceTargetCard.tsx"
  ));
  ({ OutputCard } = await vite.ssrLoadModule("/src/components/studio/OutputCard.tsx"));
  ({ ConvertActions } = await vite.ssrLoadModule("/src/components/studio/ConvertActions.tsx"));
  ({ StudioStage } = await vite.ssrLoadModule("/src/components/studio/StudioStage.tsx"));
  ({ ConversionOverlay } = await vite.ssrLoadModule(
    "/src/components/studio/ConversionOverlay.tsx"
  ));
  FinalCtaMod = await vite.ssrLoadModule("/src/components/landing/FinalCta.tsx");
});

after(async () => {
  if (vite) await vite.close();
});

describe("V1.21 conversionState state machine", () => {
  it("derives accurate StudioStatus across lifecycle", () => {
    const { deriveStudioStatus } = conversionStateMod;

    assert.equal(
      deriveStudioStatus({
        solving: false,
        runtimeReady: false,
        runtimeDetail: "Loading Python...",
        hasConversionError: false,
        hasResult: false,
        hasPair: false,
      }),
      "loading-engine"
    );

    assert.equal(
      deriveStudioStatus({
        solving: false,
        runtimeReady: true,
        runtimeDetail: "Python WASM ready",
        hasConversionError: false,
        hasResult: false,
        hasPair: true,
      }),
      "ready"
    );

    assert.equal(
      deriveStudioStatus({
        solving: true,
        runtimeReady: true,
        runtimeDetail: "Python WASM ready",
        hasConversionError: false,
        hasResult: true,
        hasPair: true,
      }),
      "converting"
    );

    assert.equal(
      deriveStudioStatus({
        solving: false,
        runtimeReady: true,
        runtimeDetail: "Python WASM ready",
        hasConversionError: true,
        hasResult: true,
        hasPair: true,
      }),
      "error"
    );

    assert.equal(
      deriveStudioStatus({
        solving: false,
        runtimeReady: true,
        runtimeDetail: "Python WASM ready",
        hasConversionError: false,
        hasResult: true,
        hasPair: true,
      }),
      "done"
    );
  });

  it("maps solver stages to 3-step copy with real counts and foot-lock context", () => {
    const { mapSolverStageToProgress, getConversionStepCopy } = conversionStateMod;

    const scanState = mapSolverStageToProgress("scan");
    assert.deepEqual(scanState, { step: "scanning" });
    assert.equal(getConversionStepCopy(scanState, true).stepLabel, "STEP 1 OF 3");

    const mapWithCounts = mapSolverStageToProgress("map", {
      mappedCount: 14,
      targetJoints: 21,
    });
    assert.deepEqual(mapWithCounts, { step: "matching", matched: 14, total: 21 });
    assert.equal(
      getConversionStepCopy(mapWithCounts, true).subtitle,
      "Linking 14 of 21 bones between the motion and your character."
    );

    const mapWithoutCounts = mapSolverStageToProgress("map", {});
    assert.equal(
      getConversionStepCopy(mapWithoutCounts, true).subtitle,
      "Linking the bones between the motion and your character."
    );

    const ikState = mapSolverStageToProgress("ik");
    assert.equal(
      getConversionStepCopy(ikState, true).subtitle,
      "Applying foot-lock IK and writing keyframes to your character."
    );
    assert.equal(
      getConversionStepCopy(ikState, false).subtitle,
      "Writing retargeted keyframes to your character."
    );
  });

  it("enforces >=600ms conversion overlay floor", () => {
    const { computeRemainingFloorMs, CONVERT_MIN_DISPLAY_MS } = conversionStateMod;
    assert.equal(CONVERT_MIN_DISPLAY_MS, 600);
    assert.equal(computeRemainingFloorMs(1000, 1180), 420);
    assert.equal(computeRemainingFloorMs(1000, 1600), 0);
    assert.equal(computeRemainingFloorMs(1000, 2400), 0);
  });
});

describe("V1.21 Studio Converting state DOM & accessibility locks", () => {
  it("renders TopBar without Debug view and locks Map bones while converting", () => {
    const htmlReady = renderToStaticMarkup(
      React.createElement(TopBar, {
        studioStatus: "ready",
        statusDetail: "Ready",
        canOpenMapper: true,
        attentionCount: 0,
        isConverting: false,
        onNavigateHome: () => {},
        onOpenMapper: () => {},
      })
    );
    assert.match(htmlReady, /Ready/);
    assert.doesNotMatch(htmlReady, /Debug view/);
    assert.doesNotMatch(htmlReady, /Debug UI/);

    const htmlConverting = renderToStaticMarkup(
      React.createElement(TopBar, {
        studioStatus: "converting",
        statusDetail: "Converting",
        canOpenMapper: true,
        attentionCount: 2,
        isConverting: true,
        onNavigateHome: () => {},
        onOpenMapper: () => {},
      })
    );
    assert.match(htmlConverting, /Converting/);
    assert.match(htmlConverting, /disabled=""/);
    assert.match(htmlConverting, /Available when conversion finishes/);
  });

  it("replaces Convert Animation with ConversionStatusBlock and disables rail cards while converting", () => {
    const actionsHtml = renderToStaticMarkup(
      React.createElement(ConvertActions, {
        canConvert: true,
        isConverting: true,
        runtimeReady: true,
        hasResult: true,
        outputExt: "glb",
        conversionState: { step: "matching", matched: 14, total: 21 },
        cancelBtnRef: { current: null },
        downloadBtnRef: { current: null },
        onConvert: () => {},
        onDownload: () => {},
        onCancel: () => {},
      })
    );
    assert.doesNotMatch(actionsHtml, /Convert Animation/);
    assert.match(actionsHtml, /Converting…/);
    assert.match(actionsHtml, /Cancel/);
    assert.match(actionsHtml, /Scanning ✓/);
    assert.match(actionsHtml, /Download \.GLB/);

    const railHtml = renderToStaticMarkup(
      React.createElement(SourceTargetCard, {
        sourceName: "Run_Forward.fbx",
        targetName: "Robot_Expressive.glb",
        hasSource: true,
        hasTarget: true,
        sourceInspection: {
          sourceFormat: "fbx",
          jointCount: 24,
          rootJointIndex: 0,
          skinCount: 1,
          isSkinless: false,
          armatureScale: 1,
          hasNonUniformScale: false,
          hasNegativeScale: false,
          upAxis: "Y",
          forwardAxis: "+Z",
          heightM: 1.75,
          legLengthM: 0.9,
          ibmMismatchMaxDeg: 0,
          animations: [{ index: 0, name: "Run_Forward", duration: 1.6, channelCount: 24 }],
          nodeCount: 30,
          meshCount: 2,
          hasDraco: false,
          canonicalMatrix: [],
          diagnostics: [],
          joints: [],
        },
        targetInspection: {
          sourceFormat: "glb",
          jointCount: 21,
          rootJointIndex: 0,
          skinCount: 1,
          isSkinless: false,
          armatureScale: 1,
          hasNonUniformScale: false,
          hasNegativeScale: false,
          upAxis: "Y",
          forwardAxis: "+Z",
          heightM: 150,
          scaleWarning: true,
          legLengthM: 75,
          ibmMismatchMaxDeg: 0,
          animations: [],
          nodeCount: 25,
          meshCount: 2,
          hasDraco: false,
          canonicalMatrix: [],
          diagnostics: [],
          joints: [],
        },
        normalizeScaleEnabled: true,
        activeClipIndex: 0,
        disabled: true,
        onUploadSource: () => {},
        onUploadTarget: () => {},
        onSelectSourceSample: () => {},
        onSelectTargetSample: () => {},
        onSelectClip: () => {},
        onKeepOriginalScale: () => {},
      })
    );
    assert.match(railHtml, /inert=""/);
    assert.match(railHtml, /150 m model detected · auto-fitted/);

    const outputHtml = renderToStaticMarkup(
      React.createElement(OutputCard, {
        config: {
          ik_foot_lock: true,
          root_motion_mode: "in_place",
          rest_pose_align: true,
          clavicle_carryover: 0.25,
          twist_distribution: 0.5,
          compress_tolerance: 0.002,
          allow_low_confidence: false,
          animation_index: 0,
          output_format: "glb",
          normalize_scale: true,
        },
        resolvedFormat: "glb",
        setConfig: () => {},
        onOpenMetrics: () => {},
        disabled: true,
      })
    );
    assert.match(outputHtml, /inert=""/);
    assert.match(outputHtml, /role="switch"/);
  });

  it("renders Converting overlay, error fallback, and reduced-motion static state inside StudioStage", () => {
    const stageConvertingHtml = renderToStaticMarkup(
      React.createElement(StudioStage, {
        viewMode: "result",
        setViewMode: () => {},
        hasAnyRig: true,
        hasSource: true,
        hasTarget: true,
        hasResult: false,
        sourceName: "Run_Forward.fbx",
        targetName: "Robot_Expressive.glb",
        showBones: false,
        onToggleBones: () => {},
        onResetView: () => {},
        onOpenMetrics: () => {},
        onLoadSamplePair: () => {},
        playback: {
          playing: true,
          time: 0.6,
          duration: 1.6,
          hasAnimation: true,
          clipNames: ["Run_Forward"],
          activeClipIndex: 0,
          speed: 1,
        },
        speed: 1,
        onTogglePlay: () => {},
        onSeek: () => {},
        onChangeSpeed: () => {},
        sourcePanelRef: { current: null },
        targetPanelRef: { current: null },
        resultPanelRef: { current: null },
        stageContainerRef: { current: null },
        isConverting: true,
        conversionState: { step: "matching", matched: 14, total: 21 },
        conversionError: null,
        prefersReducedMotion: true,
        footLockIk: true,
        onRetryConvert: () => {},
        onOpenMapper: () => {},
        onDismissError: () => {},
      })
    );
    assert.match(stageConvertingHtml, /STEP 2 OF 3/);
    assert.match(stageConvertingHtml, /Matching bones/);
    assert.match(stageConvertingHtml, /Linking 14 of 21 bones/);
    assert.match(stageConvertingHtml, /role="status"/);
    assert.match(stageConvertingHtml, /role="progressbar"/);
    assert.doesNotMatch(stageConvertingHtml, /bs-sweep/);
    assert.doesNotMatch(stageConvertingHtml, /bs-dash/);
    assert.match(stageConvertingHtml, /Run_Forward → Robot_Expressive/);

    const errHtml = renderToStaticMarkup(
      React.createElement(ConversionOverlay, {
        conversionState: null,
        conversionError: {
          code: "LOW_CONFIDENCE",
          title: "Could not finish conversion",
          message: "Ambiguous hip bone mapping.",
          showMapper: true,
        },
        footLockIk: true,
        prefersReducedMotion: false,
        onRetry: () => {},
        onOpenMapper: () => {},
        onDismissError: () => {},
      })
    );
    assert.match(errHtml, /role="alert"/);
    assert.match(errHtml, /Try again/);
    assert.match(errHtml, /Open bone mapper/);

    const footerHtml = renderToStaticMarkup(
      React.createElement(FinalCtaMod.LandingFooter, { onNavigate: () => {} })
    );
    assert.doesNotMatch(footerHtml, /Debug UI/);
  });
});
