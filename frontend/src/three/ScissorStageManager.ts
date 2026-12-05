import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader, type GLTF } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { BoneMappingEntry, JointDot, SceneInspection } from "../types/boneSnap";
import {
  buildSkinlessJointHelpers,
  buildStudioLights,
  computeObjectWorldBounds,
  disposeObjectTree,
  extractNodeMap,
  type StudioAppearance,
} from "./stageHelpers";

export type ViewportId = "source" | "target" | "result" | "modal";

export interface PlaybackState {
  playing: boolean;
  time: number;
  duration: number;
  hasAnimation: boolean;
  clipNames: string[];
  activeClipIndex: number;
  speed: number;
}

export interface ViewportLoadResult {
  rawHeightM: number;
  displayScale: number;
  wasDisplayNormalized: boolean;
  isSkinless: boolean;
}

export interface ModalHoverInfo {
  side: "target" | "source";
  nodeIndex: number;
  name: string;
}

interface ViewportSlot {
  id: ViewportId;
  element: HTMLElement | null;
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  controls: OrbitControls | null;
  prodGround: THREE.Group;
  debugGround: THREE.Group;
  displayNormGroup: THREE.Group;
  modelGroup: THREE.Group;
  helperGroup: THREE.Group;
  mixer: THREE.AnimationMixer | null;
  actions: THREE.AnimationAction[];
  activeAction: THREE.AnimationAction | null;
  clips: THREE.AnimationClip[];
  activeClipIndex: number;
  playing: boolean;
  showSkeleton: boolean;
  showTriads: boolean;
  isSkinless: boolean;
  nodeMap: Map<number, THREE.Object3D>;
  defaultCamPos: THREE.Vector3;
  defaultTarget: THREE.Vector3;
  onPlaybackChange?: (state: PlaybackState) => void;
}

interface ModalState {
  sourceInspection: SceneInspection | null;
  targetInspection: SceneInspection | null;
  entries: BoneMappingEntry[];
  selectedTargetNode: number | null;
  ghostOverlay: boolean;
  liveTestActive: boolean;
  targetOffsetGroup: THREE.Group;
  sourceOffsetGroup: THREE.Group;
  targetNormGroup: THREE.Group;
  sourceNormGroup: THREE.Group;
  targetModelScene: THREE.Object3D | null;
  sourceModelScene: THREE.Object3D | null;
  targetNodeMap: Map<number, THREE.Object3D>;
  sourceNodeMap: Map<number, THREE.Object3D>;
  targetMixer: THREE.AnimationMixer | null;
  sourceMixer: THREE.AnimationMixer | null;
  targetDotsGroup: THREE.Group;
  sourceDotsGroup: THREE.Group;
  targetLines: THREE.LineSegments | null;
  sourceLines: THREE.LineSegments | null;
  arcsGroup: THREE.Group;
  pickableMeshes: THREE.Mesh[];
  targetDotMeshes: Map<number, THREE.Mesh>;
  sourceDotMeshes: Map<number, THREE.Mesh>;
  hoverDot: ModalHoverInfo | null;
  onSelectDot?: (side: "target" | "source", nodeIndex: number) => void;
  onHoverDot?: (info: ModalHoverInfo | null) => void;
}

const ARC_SEGMENTS = 24;
const TARGET_BLUE_HEX = 0x6aa8ff;
const SOURCE_AMBER_HEX = 0xffb454;
const MINT_HEX = 0x5eead4;

export class ScissorStageManager {
  readonly canvas: HTMLCanvasElement;
  private renderer: THREE.WebGLRenderer;
  private loader = new GLTFLoader();
  private viewports = new Map<ViewportId, ViewportSlot>();
  private activeViewportIds: Exclude<ViewportId, "modal">[] = ["source", "target", "result"];
  private modalOpen = false;
  private modalState: ModalState;
  private studioAppearance: StudioAppearance = "production";
  private playbackSpeed = 1;
  private compareLinkedCameras = false;
  private isSyncingCamera = false;
  private syncSlots: ("source" | "result")[] | null = null;
  private intersectionObs: IntersectionObserver | null = null;
  private intersectingEls = new Set<Element>();
  private docHidden = typeof document !== "undefined" ? document.hidden : false;
  private stagePaused = false;
  private rafId = 0;
  private clock = new THREE.Clock();
  private raycaster = new THREE.Raycaster();
  private pointerDownPos = new THREE.Vector2();
  private sharedSphereGeo = new THREE.SphereGeometry(0.025, 14, 14);
  private sharedRingGeo = new THREE.TorusGeometry(0.042, 0.005, 8, 24);
  private targetRingMesh: THREE.Mesh;
  private candidateRings: THREE.Mesh[] = [];
  private tmpV1 = new THREE.Vector3();
  private tmpMid = new THREE.Vector3();
  private tmpCurve = new THREE.QuadraticBezierCurve3();
  private lastUiSync = 0;
  private disposed = false;

  private readonly onVisibilityChange = () => {
    this.docHidden = document.hidden;
    if (!this.docHidden) {
      this.clock.getDelta();
      this.ensureLoopRunning();
    }
  };

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    this.renderer.setClearColor(0x000000, 0);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.08;

    for (const id of ["source", "target", "result", "modal"] as const) {
      this.viewports.set(id, this.createSlot(id));
    }

    const modalScene = this.viewports.get("modal")!.scene;
    const targetOffsetGroup = new THREE.Group();
    const sourceOffsetGroup = new THREE.Group();
    const targetNormGroup = new THREE.Group();
    const sourceNormGroup = new THREE.Group();
    targetOffsetGroup.add(targetNormGroup);
    sourceOffsetGroup.add(sourceNormGroup);

    const targetDotsGroup = new THREE.Group();
    const sourceDotsGroup = new THREE.Group();
    const arcsGroup = new THREE.Group();
    modalScene.add(targetOffsetGroup, sourceOffsetGroup, targetDotsGroup, sourceDotsGroup, arcsGroup);

    this.targetRingMesh = new THREE.Mesh(
      this.sharedRingGeo,
      new THREE.MeshBasicMaterial({
        color: MINT_HEX,
        side: THREE.DoubleSide,
        depthTest: false,
        transparent: true,
        opacity: 0.98,
      })
    );
    this.targetRingMesh.visible = false;
    this.targetRingMesh.renderOrder = 30;
    modalScene.add(this.targetRingMesh);

    for (let i = 0; i < 3; i++) {
      const ring = new THREE.Mesh(
        this.sharedRingGeo,
        new THREE.MeshBasicMaterial({
          color: SOURCE_AMBER_HEX,
          side: THREE.DoubleSide,
          depthTest: false,
          transparent: true,
          opacity: 0.94 - i * 0.14,
        })
      );
      ring.visible = false;
      ring.renderOrder = 29;
      ring.scale.setScalar(1.16 - i * 0.11);
      modalScene.add(ring);
      this.candidateRings.push(ring);
    }

    this.modalState = {
      sourceInspection: null,
      targetInspection: null,
      entries: [],
      selectedTargetNode: null,
      ghostOverlay: false,
      liveTestActive: false,
      targetOffsetGroup,
      sourceOffsetGroup,
      targetNormGroup,
      sourceNormGroup,
      targetModelScene: null,
      sourceModelScene: null,
      targetNodeMap: new Map(),
      sourceNodeMap: new Map(),
      targetMixer: null,
      sourceMixer: null,
      targetDotsGroup,
      sourceDotsGroup,
      targetLines: null,
      sourceLines: null,
      arcsGroup,
      pickableMeshes: [],
      targetDotMeshes: new Map(),
      sourceDotMeshes: new Map(),
      hoverDot: null,
    };

    if (typeof IntersectionObserver !== "undefined") {
      this.intersectionObs = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            if (entry.isIntersecting) {
              this.intersectingEls.add(entry.target);
            } else {
              this.intersectingEls.delete(entry.target);
            }
          }
          if (this.intersectingEls.size > 0) {
            this.clock.getDelta();
            this.ensureLoopRunning();
          }
        },
        { threshold: 0.01 }
      );
    }

    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", this.onVisibilityChange);
    }

    this.bindModalPicking();
    this.ensureLoopRunning();
  }

  private createSlot(id: ViewportId): ViewportSlot {
    const scene = new THREE.Scene();
    const { prodGround, debugGround } = buildStudioLights(
      scene,
      id === "modal" ? "none" : this.studioAppearance
    );

    const camera = new THREE.PerspectiveCamera(id === "modal" ? 36 : 38, 1, 0.02, 240);
    const defaultCamPos =
      id === "modal" ? new THREE.Vector3(0, 1.08, 3.3) : new THREE.Vector3(1.1, 1.25, 2.75);
    const defaultTarget =
      id === "modal" ? new THREE.Vector3(0, 0.92, 0) : new THREE.Vector3(0, 0.88, 0);
    camera.position.copy(defaultCamPos);

    const displayNormGroup = new THREE.Group();
    const modelGroup = new THREE.Group();
    const helperGroup = new THREE.Group();
    displayNormGroup.add(modelGroup);
    scene.add(displayNormGroup);
    scene.add(helperGroup);

    return {
      id,
      element: null,
      scene,
      camera,
      controls: null,
      prodGround,
      debugGround,
      displayNormGroup,
      modelGroup,
      helperGroup,
      mixer: null,
      actions: [],
      activeAction: null,
      clips: [],
      activeClipIndex: 0,
      playing: true,
      showSkeleton: false,
      showTriads: false,
      isSkinless: false,
      nodeMap: new Map(),
      defaultCamPos,
      defaultTarget,
    };
  }

  setStudioAppearance(mode: StudioAppearance): void {
    this.studioAppearance = mode;
    for (const [id, slot] of this.viewports.entries()) {
      if (id === "modal") continue;
      slot.prodGround.visible = mode === "production";
      slot.debugGround.visible = mode === "debug";
    }
  }

  setActiveViewports(ids: Exclude<ViewportId, "modal">[]): void {
    this.activeViewportIds = ids.length > 0 ? ids : ["result"];
  }

  setCompareLinkedCameras(linked: boolean): void {
    this.compareLinkedCameras = linked;
    if (linked) {
      const src = this.viewports.get("source");
      const res = this.viewports.get("result");
      if (src?.controls && res?.controls) {
        this.mirrorCamera(src, res);
      }
    }
  }

  setSyncSlots(slots: ("source" | "result")[] | null): void {
    this.syncSlots = slots;
  }

  private mirrorCamera(fromSlot: ViewportSlot, toSlot: ViewportSlot): void {
    if (this.isSyncingCamera || !fromSlot.controls || !toSlot.controls) return;
    this.isSyncingCamera = true;
    toSlot.camera.position.copy(fromSlot.camera.position);
    toSlot.camera.quaternion.copy(fromSlot.camera.quaternion);
    toSlot.controls.target.copy(fromSlot.controls.target);
    toSlot.controls.update();
    this.isSyncingCamera = false;
  }

  private bindModalPicking(): void {
    const updateHover = (clientX: number, clientY: number) => {
      if (!this.modalOpen || !this.modalState.pickableMeshes.length) return;
      const modalEl = this.viewports.get("modal")?.element;
      const modalCam = this.viewports.get("modal")?.camera;
      if (!modalEl || !modalCam) return;

      const rect = modalEl.getBoundingClientRect();
      if (rect.width <= 1 || rect.height <= 1) return;
      const ndcX = ((clientX - rect.left) / rect.width) * 2 - 1;
      const ndcY = -((clientY - rect.top) / rect.height) * 2 + 1;
      if (Math.abs(ndcX) > 1 || Math.abs(ndcY) > 1) return;

      this.raycaster.setFromCamera(new THREE.Vector2(ndcX, ndcY), modalCam);
      const hits = this.raycaster.intersectObjects(this.modalState.pickableMeshes, false);
      const hitObj = hits[0]?.object;
      const next: ModalHoverInfo | null = hitObj
        ? (hitObj.userData as ModalHoverInfo)
        : null;
      const prev = this.modalState.hoverDot;
      if (
        prev?.side !== next?.side ||
        prev?.nodeIndex !== next?.nodeIndex
      ) {
        this.modalState.hoverDot = next;
        this.modalState.onHoverDot?.(next);
      }
    };

    const onPointerDown = (ev: PointerEvent) => {
      if (!this.modalOpen) return;
      this.pointerDownPos.set(ev.clientX, ev.clientY);
    };

    const onPointerMove = (ev: PointerEvent) => {
      updateHover(ev.clientX, ev.clientY);
    };

    const onPointerUp = (ev: PointerEvent) => {
      if (!this.modalOpen || ev.button !== 0) return;
      const moved = Math.hypot(
        ev.clientX - this.pointerDownPos.x,
        ev.clientY - this.pointerDownPos.y
      );
      if (moved > 6) return;
      const modalEl = this.viewports.get("modal")?.element;
      const modalCam = this.viewports.get("modal")?.camera;
      if (!modalEl || !modalCam) return;
      const rect = modalEl.getBoundingClientRect();
      if (rect.width <= 1 || rect.height <= 1) return;
      const ndcX = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
      const ndcY = -((ev.clientY - rect.top) / rect.height) * 2 + 1;
      if (Math.abs(ndcX) > 1 || Math.abs(ndcY) > 1) return;
      this.raycaster.setFromCamera(new THREE.Vector2(ndcX, ndcY), modalCam);
      const hits = this.raycaster.intersectObjects(this.modalState.pickableMeshes, false);
      const hit = hits[0]?.object;
      if (hit) {
        const info = hit.userData as ModalHoverInfo;
        this.modalState.onSelectDot?.(info.side, info.nodeIndex);
      }
    };

    const modalEl = () => this.viewports.get("modal")?.element;
    // Listen on window because canvas is pointer-events-none in scissor overlay mode
    window.addEventListener("pointerdown", onPointerDown);
    window.addEventListener("pointermove", onPointerMove);
    window.addEventListener("pointerup", onPointerUp);
    this._unbindWindowListeners = () => {
      void modalEl;
      window.removeEventListener("pointerdown", onPointerDown);
      window.removeEventListener("pointermove", onPointerMove);
      window.removeEventListener("pointerup", onPointerUp);
    };
  }

  private _unbindWindowListeners: () => void = () => {};

  setModalOpen(open: boolean): void {
    this.modalOpen = open;
    if (!open && this.modalState.liveTestActive) {
      this.modalState.liveTestActive = false;
    }
    for (const [id, slot] of this.viewports.entries()) {
      if (slot.controls) {
        slot.controls.enabled = id === "modal" ? open : !open;
      }
    }
    this.ensureLoopRunning();
  }

  attachViewport(
    id: ViewportId,
    element: HTMLElement | null,
    callbacks?: {
      onPlaybackChange?: (state: PlaybackState) => void;
      onSelectDot?: (side: "target" | "source", nodeIndex: number) => void;
      onHoverDot?: (info: ModalHoverInfo | null) => void;
    }
  ): () => void {
    const slot = this.viewports.get(id)!;
    if (slot.element && this.intersectionObs) {
      this.intersectionObs.unobserve(slot.element);
      this.intersectingEls.delete(slot.element);
    }
    slot.controls?.dispose();
    slot.controls = null;
    slot.element = element;
    slot.onPlaybackChange = callbacks?.onPlaybackChange;

    if (id === "modal") {
      this.modalState.onSelectDot = callbacks?.onSelectDot;
      this.modalState.onHoverDot = callbacks?.onHoverDot;
    }

    if (element) {
      if (this.intersectionObs) {
        this.intersectionObs.observe(element);
        this.intersectingEls.add(element);
      }
      const controls = new OrbitControls(slot.camera, element);
      controls.enableDamping = true;
      controls.dampingFactor = 0.08;
      controls.minDistance = 0.45;
      controls.maxDistance = 30;
      controls.target.copy(slot.defaultTarget);
      controls.enabled = id === "modal" ? this.modalOpen : !this.modalOpen;
      controls.update();

      if (id === "source" || id === "result") {
        controls.addEventListener("change", () => {
          if (!this.compareLinkedCameras || this.isSyncingCamera) return;
          const sibling = this.viewports.get(id === "source" ? "result" : "source");
          if (sibling) {
            this.mirrorCamera(slot, sibling);
          }
        });
      }
      slot.controls = controls;
      this.ensureLoopRunning();
    }

    return () => {
      if (slot.element === element) {
        if (element && this.intersectionObs) {
          this.intersectionObs.unobserve(element);
          this.intersectingEls.delete(element);
        }
        slot.controls?.dispose();
        slot.controls = null;
        slot.element = null;
      }
    };
  }

  private parseGLB(buffer: ArrayBuffer): Promise<GLTF> {
    return new Promise((resolve, reject) => {
      this.loader.parse(buffer, "", resolve, reject);
    });
  }

  private clearSlotContent(slot: ViewportSlot): void {
    slot.mixer?.stopAllAction();
    slot.mixer = null;
    slot.actions = [];
    slot.activeAction = null;
    slot.clips = [];
    slot.activeClipIndex = 0;
    slot.nodeMap.clear();

    while (slot.modelGroup.children.length > 0) {
      const ch = slot.modelGroup.children[0];
      slot.modelGroup.remove(ch);
      disposeObjectTree(ch);
    }
    while (slot.helperGroup.children.length > 0) {
      const ch = slot.helperGroup.children[0];
      slot.helperGroup.remove(ch);
      disposeObjectTree(ch);
    }
    slot.displayNormGroup.position.set(0, 0, 0);
    slot.displayNormGroup.scale.setScalar(1);
  }

  clearViewport(id: Exclude<ViewportId, "modal">): void {
    const slot = this.viewports.get(id);
    if (!slot) return;
    this.clearSlotContent(slot);
    slot.onPlaybackChange?.(this.getPlaybackState(id));
  }

  async loadHeroGLB(
    id: Exclude<ViewportId, "modal">,
    buffer: ArrayBuffer,
    options?: {
      autoPlay?: boolean;
      clipIndex?: number;
      normalizeDisplay?: boolean;
      tintHex?: number;
    }
  ): Promise<ViewportLoadResult> {
    const slot = this.viewports.get(id)!;
    const gltf = await this.parseGLB(buffer);
    if (this.disposed) {
      disposeObjectTree(gltf.scene);
      return { rawHeightM: 0, displayScale: 1, wasDisplayNormalized: false, isSkinless: false };
    }

    this.clearSlotContent(slot);
    slot.modelGroup.add(gltf.scene);
    slot.nodeMap = extractNodeMap(gltf);

    // Measure raw bounds cleanly across both meshes & bones (supports skinless & 150m rigs)
    const rawBox = computeObjectWorldBounds(gltf.scene);
    const rawSize = new THREE.Vector3();
    rawBox.getSize(rawSize);
    const rawHeightM = Math.max(rawSize.y, 1e-4);
    const maxDim = Math.max(rawSize.x, rawSize.y, rawSize.z, 1e-4);

    // SCALE-A visual display normalization for abnormal (<0.5m or >3.0m) rigs
    const shouldNormalize =
      options?.normalizeDisplay !== false && (rawHeightM > 3.0 || rawHeightM < 0.5 || maxDim > 3.8);
    const displayScale = shouldNormalize ? 1.75 / rawHeightM : 1.0;

    slot.displayNormGroup.scale.setScalar(displayScale);
    slot.displayNormGroup.updateMatrixWorld(true);

    // Recompute normalized bounds and ground character cleanly on Y = 0
    const scaledBox = computeObjectWorldBounds(slot.displayNormGroup);
    const scaledCenter = new THREE.Vector3();
    const scaledSize = new THREE.Vector3();
    scaledBox.getCenter(scaledCenter);
    scaledBox.getSize(scaledSize);

    slot.displayNormGroup.position.set(-scaledCenter.x, -scaledBox.min.y, -scaledCenter.z);
    slot.displayNormGroup.updateMatrixWorld(true);

    const frameH = Math.max(scaledSize.y, 0.8);
    const frameSpan = Math.max(scaledSize.x, scaledSize.y, scaledSize.z, 1.0);

    // Dynamic camera frustum + OrbitControls distance bounds prevent giant/tiny model clipping
    slot.camera.near = Math.max(0.01, frameSpan * 0.008);
    slot.camera.far = Math.max(160, frameSpan * 240);
    slot.camera.updateProjectionMatrix();

    slot.defaultTarget.set(0, frameH * 0.52, 0);
    slot.defaultCamPos.set(frameSpan * 0.62, frameH * 0.72, frameSpan * 1.55);
    slot.camera.position.copy(slot.defaultCamPos);

    if (slot.controls) {
      slot.controls.minDistance = Math.max(0.2, frameSpan * 0.25);
      slot.controls.maxDistance = Math.max(18, frameSpan * 14);
      slot.controls.target.copy(slot.defaultTarget);
      slot.controls.update();
    }

    // Skinless rigs automatically render stylized glowing joints so Mixamo clips never appear blank
    const skinlessColor =
      options?.tintHex ??
      (id === "source" ? SOURCE_AMBER_HEX : id === "target" ? TARGET_BLUE_HEX : MINT_HEX);
    const skinlessInfo = buildSkinlessJointHelpers(gltf.scene, skinlessColor);
    slot.isSkinless = !skinlessInfo.hasMeshes;

    if (gltf.animations.length > 0) {
      const mixer = new THREE.AnimationMixer(gltf.scene);
      slot.mixer = mixer;
      slot.clips = gltf.animations;
      slot.actions = gltf.animations.map((c) => {
        const act = mixer.clipAction(c);
        act.timeScale = this.playbackSpeed;
        return act;
      });
      const idx = Math.min(Math.max(options?.clipIndex ?? 0, 0), slot.actions.length - 1);
      slot.activeClipIndex = idx;
      slot.activeAction = slot.actions[idx];
      slot.activeAction.play();
      slot.playing = options?.autoPlay ?? gltf.animations.length > 0;
      slot.activeAction.paused = !slot.playing;
    } else {
      slot.playing = false;
    }

    this.rebuildSlotHelpers(slot);
    slot.onPlaybackChange?.(this.getPlaybackState(id));
    this.ensureLoopRunning();

    return {
      rawHeightM,
      displayScale,
      wasDisplayNormalized: shouldNormalize,
      isSkinless: slot.isSkinless,
    };
  }

  resetCamera(id?: ViewportId): void {
    const targets: ViewportId[] = id ? [id] : [...this.viewports.keys()];
    for (const vid of targets) {
      const slot = this.viewports.get(vid);
      if (!slot) continue;
      slot.camera.position.copy(slot.defaultCamPos);
      if (slot.controls) {
        slot.controls.target.copy(slot.defaultTarget);
        slot.controls.update();
      }
    }
  }

  setHeroHelpers(id: Exclude<ViewportId, "modal">, showSkeleton: boolean, showTriads: boolean): void {
    const slot = this.viewports.get(id)!;
    slot.showSkeleton = showSkeleton;
    slot.showTriads = showTriads;
    this.rebuildSlotHelpers(slot);
  }

  private rebuildSlotHelpers(slot: ViewportSlot): void {
    while (slot.helperGroup.children.length > 0) {
      const ch = slot.helperGroup.children[0];
      slot.helperGroup.remove(ch);
      disposeObjectTree(ch);
    }

    const root = slot.modelGroup.children[0];
    if (!root) return;

    // Remove previous triad helpers attached to bones
    const toRemove: THREE.Object3D[] = [];
    root.traverse((obj) => {
      if (obj.userData?.__boneSnapTriad) toRemove.push(obj);
    });
    for (const r of toRemove) r.parent?.remove(r);

    // Always render skeleton lines when showSkeleton is enabled OR rig is skinless
    if (slot.showSkeleton || slot.isSkinless) {
      const skelHelper = new THREE.SkeletonHelper(root);
      const mats = Array.isArray(skelHelper.material)
        ? skelHelper.material
        : [skelHelper.material];
      const lineColor =
        slot.id === "source"
          ? SOURCE_AMBER_HEX
          : slot.id === "target"
            ? TARGET_BLUE_HEX
            : MINT_HEX;
      for (const m of mats) {
        if ("color" in m) {
          (m as THREE.LineBasicMaterial).color.setHex(lineColor);
        }
        m.transparent = true;
        m.opacity = slot.showSkeleton ? 0.92 : 0.78;
        m.depthTest = false;
      }
      skelHelper.renderOrder = 10;
      slot.helperGroup.add(skelHelper);
    }

    if (slot.showTriads) {
      root.traverse((obj) => {
        if (obj instanceof THREE.Bone) {
          const ws = new THREE.Vector3();
          obj.getWorldScale(ws);
          const avgScale = Math.max((Math.abs(ws.x) + Math.abs(ws.y) + Math.abs(ws.z)) / 3, 1e-4);
          const triadSize = 0.095 / avgScale;
          const triad = new THREE.AxesHelper(triadSize);
          triad.userData.__boneSnapTriad = true;
          const mats = Array.isArray(triad.material) ? triad.material : [triad.material];
          for (const m of mats) {
            m.depthTest = false;
            m.transparent = true;
            m.opacity = 0.9;
          }
          triad.renderOrder = 12;
          obj.add(triad);
        }
      });
    }
  }

  getPlaybackState(id: Exclude<ViewportId, "modal">): PlaybackState {
    const slot = this.viewports.get(id)!;
    const clip = slot.clips[slot.activeClipIndex];
    return {
      playing: slot.playing,
      time: slot.activeAction?.time ?? 0,
      duration: clip?.duration ?? 0,
      hasAnimation: slot.clips.length > 0,
      clipNames: slot.clips.map((c, idx) => c.name || `Clip ${idx + 1}`),
      activeClipIndex: slot.activeClipIndex,
      speed: this.playbackSpeed,
    };
  }

  setPlaying(id: Exclude<ViewportId, "modal">, playing: boolean): void {
    const slot = this.viewports.get(id)!;
    slot.playing = playing;
    if (slot.activeAction) {
      slot.activeAction.paused = !playing;
    }
    slot.onPlaybackChange?.(this.getPlaybackState(id));
  }

  setPlaybackSpeed(speed: number): void {
    this.playbackSpeed = speed;
    for (const [id, slot] of this.viewports.entries()) {
      if (id === "modal") continue;
      for (const act of slot.actions) {
        act.timeScale = speed;
      }
      slot.onPlaybackChange?.(this.getPlaybackState(id));
    }
  }

  seekTime(id: Exclude<ViewportId, "modal">, timeSec: number): void {
    const slot = this.viewports.get(id);
    if (!slot || !slot.activeAction) return;
    const dur = Math.max(slot.activeAction.getClip().duration, 1e-6);
    const clamped = ((timeSec % dur) + dur) % dur;
    slot.activeAction.time = clamped;
    slot.mixer?.update(0);
    slot.onPlaybackChange?.(this.getPlaybackState(id));
  }

  selectClip(id: Exclude<ViewportId, "modal">, clipIndex: number): void {
    const slot = this.viewports.get(id)!;
    if (clipIndex < 0 || clipIndex >= slot.actions.length) return;
    slot.activeAction?.stop();
    slot.activeClipIndex = clipIndex;
    slot.activeAction = slot.actions[clipIndex];
    slot.activeAction.timeScale = this.playbackSpeed;
    slot.activeAction.reset().play();
    slot.activeAction.paused = !slot.playing;
    slot.onPlaybackChange?.(this.getPlaybackState(id));
  }

  async loadModalPair(
    sourceBuffer: ArrayBuffer,
    targetBuffer: ArrayBuffer,
    sourceInspection: SceneInspection,
    targetInspection: SceneInspection,
    entries: BoneMappingEntry[],
    selectedTargetNode: number | null,
    sourceClipIndex = 0
  ): Promise<void> {
    const [srcGltf, tgtGltf] = await Promise.all([
      this.parseGLB(sourceBuffer),
      this.parseGLB(targetBuffer),
    ]);
    if (this.disposed) return;

    this.clearModalModels();
    this.modalState.sourceInspection = sourceInspection;
    this.modalState.targetInspection = targetInspection;
    this.modalState.entries = entries;
    this.modalState.selectedTargetNode = selectedTargetNode;

    // Exact spec colors: Source Amber #FFB454, Target Blue #6AA8FF
    this.applyTranslucentMaterial(srcGltf.scene, SOURCE_AMBER_HEX);
    this.applyTranslucentMaterial(tgtGltf.scene, TARGET_BLUE_HEX);

    this.applyCanonicalMatrix(this.modalState.sourceNormGroup, sourceInspection.canonicalMatrix);
    this.applyCanonicalMatrix(this.modalState.targetNormGroup, targetInspection.canonicalMatrix);

    this.modalState.sourceNormGroup.add(srcGltf.scene);
    this.modalState.targetNormGroup.add(tgtGltf.scene);
    this.modalState.sourceModelScene = srcGltf.scene;
    this.modalState.targetModelScene = tgtGltf.scene;
    this.modalState.sourceNodeMap = extractNodeMap(srcGltf);
    this.modalState.targetNodeMap = extractNodeMap(tgtGltf);

    if (srcGltf.animations.length > 0) {
      this.modalState.sourceMixer = new THREE.AnimationMixer(srcGltf.scene);
      const safeIdx = Math.min(Math.max(sourceClipIndex, 0), srcGltf.animations.length - 1);
      const act = this.modalState.sourceMixer.clipAction(srcGltf.animations[safeIdx]);
      act.play();
      act.paused = !this.modalState.liveTestActive;
    }

    this.rebuildModalDotsAndSkeleton(sourceInspection, targetInspection);
    this.updateModalMappingVisuals(entries, selectedTargetNode);
    this.updateModalOffsets();
  }

  async setModalLivePreview(previewBuffer: ArrayBuffer | null, enabled: boolean): Promise<void> {
    this.modalState.liveTestActive = enabled;
    if (!enabled) {
      this.modalState.targetMixer?.stopAllAction();
      this.modalState.targetMixer = null;
      if (this.modalState.sourceMixer) {
        this.modalState.sourceMixer.setTime(0);
      }
      if (this.modalState.targetModelScene) {
        this.modalState.targetModelScene.traverse((obj) => {
          if (obj instanceof THREE.Bone) obj.updateMatrixWorld(true);
        });
      }
      this.syncDotsAndArcsToStaticCanonical();
      return;
    }

    if (previewBuffer) {
      const previewGltf = await this.parseGLB(previewBuffer);
      if (this.disposed) return;
      if (this.modalState.targetModelScene) {
        this.modalState.targetNormGroup.remove(this.modalState.targetModelScene);
        disposeObjectTree(this.modalState.targetModelScene);
      }
      this.applyTranslucentMaterial(previewGltf.scene, TARGET_BLUE_HEX);
      this.modalState.targetNormGroup.add(previewGltf.scene);
      this.modalState.targetModelScene = previewGltf.scene;
      this.modalState.targetNodeMap = extractNodeMap(previewGltf);
      if (previewGltf.animations.length > 0) {
        this.modalState.targetMixer = new THREE.AnimationMixer(previewGltf.scene);
        this.modalState.targetMixer.clipAction(previewGltf.animations[0]).play();
      }
      if (this.modalState.sourceMixer) {
        this.modalState.sourceMixer.setTime(0);
        const clip = (this.modalState.sourceMixer as unknown as { _actions?: THREE.AnimationAction[] })
          ._actions?.[0];
        if (clip) clip.paused = false;
      }
    }
  }

  setModalGhostOverlay(ghost: boolean): void {
    this.modalState.ghostOverlay = ghost;
    this.updateModalOffsets();
    const opacity = ghost ? 0.16 : 0.28;
    for (const grp of [this.modalState.targetNormGroup, this.modalState.sourceNormGroup]) {
      grp.traverse((obj) => {
        if (obj instanceof THREE.Mesh && obj.material instanceof THREE.MeshStandardMaterial) {
          obj.material.opacity = opacity;
        }
      });
    }
  }

  updateModalMappingVisuals(entries: BoneMappingEntry[], selectedTargetNode: number | null): void {
    this.modalState.entries = entries;
    this.modalState.selectedTargetNode = selectedTargetNode;

    const selectedEntry = entries.find((e) => e.targetNodeIndex === selectedTargetNode) ?? null;
    const mappedSourceNodes = new Set<number>();
    const targetByNode = new Map<number, BoneMappingEntry>();
    for (const e of entries) {
      targetByNode.set(e.targetNodeIndex, e);
      if (e.sourceNodeIndex !== null) mappedSourceNodes.add(e.sourceNodeIndex);
    }

    const candidateRank = new Map<number, number>();
    if (selectedEntry) {
      selectedEntry.candidates.slice(0, 3).forEach((c, idx) => candidateRank.set(c.sourceNodeIndex, idx));
    }

    // Target dots: #6AA8FF Blue base, White #FFFFFF selected with Mint ring, Rose if unmapped
    for (const [nodeIdx, mesh] of this.modalState.targetDotMeshes.entries()) {
      const mat = mesh.material as THREE.MeshBasicMaterial;
      const entry = targetByNode.get(nodeIdx);
      const isSelected = nodeIdx === selectedTargetNode;
      if (isSelected) {
        mat.color.setHex(0xffffff);
        mat.opacity = 1.0;
        mesh.scale.setScalar(1.42);
      } else if (entry && entry.sourceNodeIndex !== null) {
        mat.color.setHex(entry.confidence < 0.55 ? 0xfbbf24 : TARGET_BLUE_HEX);
        mat.opacity = 0.94;
        mesh.scale.setScalar(1.0);
      } else {
        mat.color.setHex(0xf43f5e);
        mat.opacity = 0.96;
        mesh.scale.setScalar(1.1);
      }
    }

    // Source dots: #FFB454 Amber base, #5EEAD4 Mint if mapped to selected, Top-3 Amber highlight rings
    for (const ring of this.candidateRings) ring.visible = false;
    for (const [nodeIdx, mesh] of this.modalState.sourceDotMeshes.entries()) {
      const mat = mesh.material as THREE.MeshBasicMaterial;
      const rank = candidateRank.get(nodeIdx);
      const isMappedToSelected = selectedEntry?.sourceNodeIndex === nodeIdx;
      if (isMappedToSelected) {
        mat.color.setHex(MINT_HEX);
        mat.opacity = 1.0;
        mesh.scale.setScalar(1.36);
      } else if (rank !== undefined) {
        mat.color.setHex(SOURCE_AMBER_HEX);
        mat.opacity = 0.98;
        mesh.scale.setScalar(1.26 - rank * 0.08);
        const ring = this.candidateRings[rank];
        if (ring) {
          ring.visible = true;
          ring.position.copy(mesh.position);
        }
      } else if (mappedSourceNodes.has(nodeIdx)) {
        mat.color.setHex(SOURCE_AMBER_HEX);
        mat.opacity = 0.74;
        mesh.scale.setScalar(0.95);
      } else {
        mat.color.setHex(SOURCE_AMBER_HEX);
        mat.opacity = 0.36;
        mesh.scale.setScalar(0.82);
      }
    }

    const selMesh =
      selectedTargetNode !== null ? this.modalState.targetDotMeshes.get(selectedTargetNode) : undefined;
    if (selMesh) {
      this.targetRingMesh.visible = true;
      this.targetRingMesh.position.copy(selMesh.position);
    } else {
      this.targetRingMesh.visible = false;
    }

    this.rebuildMappingArcs();
  }

  private clearModalModels(): void {
    this.modalState.targetMixer?.stopAllAction();
    this.modalState.sourceMixer?.stopAllAction();
    this.modalState.targetMixer = null;
    this.modalState.sourceMixer = null;
    this.modalState.targetModelScene = null;
    this.modalState.sourceModelScene = null;
    this.modalState.targetNodeMap.clear();
    this.modalState.sourceNodeMap.clear();
    for (const grp of [
      this.modalState.targetNormGroup,
      this.modalState.sourceNormGroup,
      this.modalState.targetDotsGroup,
      this.modalState.sourceDotsGroup,
      this.modalState.arcsGroup,
    ]) {
      while (grp.children.length > 0) {
        const child = grp.children[0];
        grp.remove(child);
        child.traverse((node) => {
          if (node instanceof THREE.Mesh && node.geometry !== this.sharedSphereGeo && node.geometry !== this.sharedRingGeo) {
            node.geometry.dispose();
          } else if (node instanceof THREE.Line && node.geometry) {
            node.geometry.dispose();
          }
          const m = (node as { material?: THREE.Material | THREE.Material[] }).material;
          if (m) {
            for (const mm of Array.isArray(m) ? m : [m]) mm.dispose();
          }
        });
      }
    }
    this.modalState.targetDotMeshes.clear();
    this.modalState.sourceDotMeshes.clear();
    this.modalState.pickableMeshes = [];
    this.modalState.targetLines = null;
    this.modalState.sourceLines = null;
    this.targetRingMesh.visible = false;
    for (const r of this.candidateRings) r.visible = false;
  }

  private applyCanonicalMatrix(group: THREE.Group, mat16: number[]): void {
    group.matrixAutoUpdate = false;
    if (Array.isArray(mat16) && mat16.length === 16) {
      group.matrix.fromArray(mat16);
    } else {
      group.matrix.identity();
    }
    group.updateMatrixWorld(true);
  }

  private applyTranslucentMaterial(root: THREE.Object3D, tintHex: number): void {
    const opacity = this.modalState.ghostOverlay ? 0.16 : 0.28;
    root.traverse((obj) => {
      if (obj instanceof THREE.Mesh) {
        const mat = new THREE.MeshStandardMaterial({
          color: tintHex,
          roughness: 0.45,
          metalness: 0.25,
          transparent: true,
          opacity,
          depthWrite: false,
          side: THREE.DoubleSide,
        });
        obj.material = mat;
      }
    });
  }

  private updateModalOffsets(): void {
    const xOff = this.modalState.ghostOverlay ? 0.0 : 0.82;
    this.modalState.targetOffsetGroup.position.set(-xOff, 0, 0);
    this.modalState.sourceOffsetGroup.position.set(xOff, 0, 0);
    this.syncDotsAndArcsToStaticCanonical();
  }

  private rebuildModalDotsAndSkeleton(src: SceneInspection, tgt: SceneInspection): void {
    const xOff = this.modalState.ghostOverlay ? 0.0 : 0.82;

    const buildSide = (
      side: "target" | "source",
      joints: JointDot[],
      group: THREE.Group,
      dotMap: Map<number, THREE.Mesh>,
      colorHex: number,
      baseOpacity: number,
      offsetSign: number
    ): THREE.LineSegments => {
      const byNode = new Map<number, JointDot>();
      for (const j of joints) byNode.set(j.nodeIndex, j);

      const segPositions: number[] = [];
      for (const j of joints) {
        const dotMat = new THREE.MeshBasicMaterial({
          color: colorHex,
          transparent: true,
          opacity: baseOpacity,
          depthTest: false,
        });
        const mesh = new THREE.Mesh(this.sharedSphereGeo, dotMat);
        mesh.position.set(
          j.canonicalPos[0] + offsetSign * xOff,
          j.canonicalPos[1],
          j.canonicalPos[2]
        );
        mesh.renderOrder = 25;
        mesh.userData = { side, nodeIndex: j.nodeIndex, name: j.name };
        group.add(mesh);
        dotMap.set(j.nodeIndex, mesh);
        this.modalState.pickableMeshes.push(mesh);

        if (j.parentIndex !== null && byNode.has(j.parentIndex)) {
          const p = byNode.get(j.parentIndex)!;
          segPositions.push(
            p.canonicalPos[0] + offsetSign * xOff,
            p.canonicalPos[1],
            p.canonicalPos[2],
            j.canonicalPos[0] + offsetSign * xOff,
            j.canonicalPos[1],
            j.canonicalPos[2]
          );
        }
      }

      const lineGeo = new THREE.BufferGeometry();
      lineGeo.setAttribute("position", new THREE.Float32BufferAttribute(segPositions, 3));
      const lineMat = new THREE.LineBasicMaterial({
        color: colorHex,
        transparent: true,
        opacity: 0.42,
        depthTest: false,
      });
      const lines = new THREE.LineSegments(lineGeo, lineMat);
      lines.renderOrder = 20;
      group.add(lines);
      return lines;
    };

    this.modalState.targetLines = buildSide(
      "target",
      tgt.joints,
      this.modalState.targetDotsGroup,
      this.modalState.targetDotMeshes,
      TARGET_BLUE_HEX,
      0.94,
      -1
    );
    this.modalState.sourceLines = buildSide(
      "source",
      src.joints,
      this.modalState.sourceDotsGroup,
      this.modalState.sourceDotMeshes,
      SOURCE_AMBER_HEX,
      0.55,
      1
    );
  }

  private syncDotsAndArcsToStaticCanonical(): void {
    const xOff = this.modalState.ghostOverlay ? 0.0 : 0.82;
    const syncSide = (
      joints: JointDot[] | undefined,
      dotMap: Map<number, THREE.Mesh>,
      lines: THREE.LineSegments | null,
      offsetSign: number
    ) => {
      if (!joints) return;
      const byNode = new Map<number, JointDot>();
      for (const j of joints) {
        byNode.set(j.nodeIndex, j);
        const mesh = dotMap.get(j.nodeIndex);
        if (mesh) {
          mesh.position.set(
            j.canonicalPos[0] + offsetSign * xOff,
            j.canonicalPos[1],
            j.canonicalPos[2]
          );
        }
      }
      if (lines) {
        const attr = lines.geometry.getAttribute("position") as THREE.BufferAttribute | undefined;
        if (attr) {
          let ptr = 0;
          for (const j of joints) {
            if (j.parentIndex !== null && byNode.has(j.parentIndex)) {
              const p = byNode.get(j.parentIndex)!;
              attr.setXYZ(ptr++, p.canonicalPos[0] + offsetSign * xOff, p.canonicalPos[1], p.canonicalPos[2]);
              attr.setXYZ(ptr++, j.canonicalPos[0] + offsetSign * xOff, j.canonicalPos[1], j.canonicalPos[2]);
            }
          }
          attr.needsUpdate = true;
        }
      }
    };

    syncSide(this.modalState.targetInspection?.joints, this.modalState.targetDotMeshes, this.modalState.targetLines, -1);
    syncSide(this.modalState.sourceInspection?.joints, this.modalState.sourceDotMeshes, this.modalState.sourceLines, 1);

    const sel = this.modalState.selectedTargetNode;
    if (sel !== null) {
      const m = this.modalState.targetDotMeshes.get(sel);
      if (m) this.targetRingMesh.position.copy(m.position);
    }
    const selectedEntry = this.modalState.entries.find((e) => e.targetNodeIndex === sel);
    selectedEntry?.candidates.slice(0, 3).forEach((c, idx) => {
      const ring = this.candidateRings[idx];
      const m = this.modalState.sourceDotMeshes.get(c.sourceNodeIndex);
      if (ring && m) ring.position.copy(m.position);
    });

    this.rebuildMappingArcs();
  }

  private syncDotsAndArcsLive(): void {
    const updateSide = (
      joints: JointDot[] | undefined,
      nodeMap: Map<number, THREE.Object3D>,
      dotMap: Map<number, THREE.Mesh>,
      lines: THREE.LineSegments | null
    ) => {
      if (!joints) return;
      const byNode = new Map<number, JointDot>();
      for (const j of joints) {
        byNode.set(j.nodeIndex, j);
        const obj = nodeMap.get(j.nodeIndex);
        const dot = dotMap.get(j.nodeIndex);
        if (obj && dot) {
          obj.getWorldPosition(this.tmpV1);
          dot.position.copy(this.tmpV1);
        }
      }
      if (lines) {
        const attr = lines.geometry.getAttribute("position") as THREE.BufferAttribute | undefined;
        if (attr) {
          let ptr = 0;
          for (const j of joints) {
            if (j.parentIndex !== null && byNode.has(j.parentIndex)) {
              const pDot = dotMap.get(j.parentIndex);
              const cDot = dotMap.get(j.nodeIndex);
              if (pDot && cDot) {
                attr.setXYZ(ptr++, pDot.position.x, pDot.position.y, pDot.position.z);
                attr.setXYZ(ptr++, cDot.position.x, cDot.position.y, cDot.position.z);
              }
            }
          }
          attr.needsUpdate = true;
        }
      }
    };

    updateSide(this.modalState.targetInspection?.joints, this.modalState.targetNodeMap, this.modalState.targetDotMeshes, this.modalState.targetLines);
    updateSide(this.modalState.sourceInspection?.joints, this.modalState.sourceNodeMap, this.modalState.sourceDotMeshes, this.modalState.sourceLines);

    for (const child of this.modalState.arcsGroup.children) {
      if (!(child instanceof THREE.Line)) continue;
      const { tNode, sNode } = child.userData as { tNode: number; sNode: number };
      const tMesh = this.modalState.targetDotMeshes.get(tNode);
      const sMesh = this.modalState.sourceDotMeshes.get(sNode);
      if (!tMesh || !sMesh) continue;
      this.writeArcPositions(child.geometry, tMesh.position, sMesh.position);
      child.computeLineDistances();
    }
  }

  private writeArcPositions(geo: THREE.BufferGeometry, start: THREE.Vector3, end: THREE.Vector3): void {
    this.tmpMid.addVectors(start, end).multiplyScalar(0.5);
    const span = start.distanceTo(end);
    this.tmpMid.y += Math.min(0.28, span * 0.18 + 0.04);
    this.tmpCurve.v0.copy(start);
    this.tmpCurve.v1.copy(this.tmpMid);
    this.tmpCurve.v2.copy(end);
    const pts = this.tmpCurve.getPoints(ARC_SEGMENTS);
    const attr = geo.getAttribute("position") as THREE.BufferAttribute | undefined;
    if (attr) {
      for (let i = 0; i < pts.length; i++) {
        attr.setXYZ(i, pts[i].x, pts[i].y, pts[i].z);
      }
      attr.needsUpdate = true;
    }
  }

  private rebuildMappingArcs(): void {
    while (this.modalState.arcsGroup.children.length > 0) {
      const child = this.modalState.arcsGroup.children[0] as THREE.Line;
      this.modalState.arcsGroup.remove(child);
      child.geometry.dispose();
      (child.material as THREE.Material).dispose();
    }

    const selected = this.modalState.selectedTargetNode;
    for (const entry of this.modalState.entries) {
      if (entry.sourceNodeIndex === null) continue;
      const tMesh = this.modalState.targetDotMeshes.get(entry.targetNodeIndex);
      const sMesh = this.modalState.sourceDotMeshes.get(entry.sourceNodeIndex);
      if (!tMesh || !sMesh) continue;

      const isSelected = entry.targetNodeIndex === selected;
      const colorHex = isSelected
        ? MINT_HEX
        : entry.confidence >= 0.72
          ? MINT_HEX
          : entry.confidence >= 0.45
            ? SOURCE_AMBER_HEX
            : 0xfb7185;

      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array((ARC_SEGMENTS + 1) * 3), 3));
      this.writeArcPositions(geo, tMesh.position, sMesh.position);
      const mat = new THREE.LineDashedMaterial({
        color: colorHex,
        dashSize: isSelected ? 0.045 : 0.032,
        gapSize: isSelected ? 0.018 : 0.024,
        transparent: true,
        opacity: isSelected ? 0.98 : 0.36,
        depthTest: false,
      });
      const line = new THREE.Line(geo, mat);
      line.computeLineDistances();
      line.renderOrder = isSelected ? 24 : 18;
      line.userData = { tNode: entry.targetNodeIndex, sNode: entry.sourceNodeIndex };
      this.modalState.arcsGroup.add(line);
    }
  }

  private syncRendererSize(): void {
    const cssW = Math.max(1, window.innerWidth);
    const cssH = Math.max(1, window.innerHeight);
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const needResize =
      this.renderer.getPixelRatio() !== dpr ||
      this.canvas.clientWidth !== Math.round(this.renderer.domElement.width / dpr) ||
      this.canvas.clientHeight !== Math.round(this.renderer.domElement.height / dpr);
    if (needResize) {
      this.renderer.setPixelRatio(dpr);
      this.renderer.setSize(cssW, cssH, false);
    }
  }

  setStagePaused(paused: boolean): void {
    this.stagePaused = paused;
    if (paused) {
      this.renderer.setScissorTest(false);
      this.renderer.clear();
    } else {
      this.clock.getDelta();
      this.ensureLoopRunning();
    }
  }

  private ensureLoopRunning(): void {
    if (this.disposed || this.rafId !== 0) return;
    if (this.docHidden || this.stagePaused) return;
    if (this.intersectionObs && this.intersectingEls.size === 0 && !this.modalOpen) return;
    this.startLoop();
  }

  private startLoop(): void {
    const tick = () => {
      if (this.disposed) {
        this.rafId = 0;
        return;
      }
      if (
        this.docHidden ||
        this.stagePaused ||
        (this.intersectionObs && this.intersectingEls.size === 0 && !this.modalOpen)
      ) {
        this.rafId = 0;
        return;
      }
      this.rafId = requestAnimationFrame(tick);

      const dt = Math.min(this.clock.getDelta(), 0.05);
      this.syncRendererSize();

      const canvasRect = this.canvas.getBoundingClientRect();
      this.renderer.setScissorTest(false);
      this.renderer.clear();
      this.renderer.setScissorTest(true);

      const activeIds: ViewportId[] = this.modalOpen ? ["modal"] : this.activeViewportIds;

      for (const id of activeIds) {
        const slot = this.viewports.get(id)!;
        if (id === "modal" && this.modalState.liveTestActive) {
          this.modalState.sourceMixer?.update(dt);
          this.modalState.targetMixer?.update(dt);
          this.modalState.targetOffsetGroup.updateMatrixWorld(true);
          this.modalState.sourceOffsetGroup.updateMatrixWorld(true);
          this.syncDotsAndArcsLive();
        } else if (slot.mixer && slot.playing) {
          slot.mixer.update(dt);
        }

        const el = slot.element;
        if (!el) continue;
        const rect = el.getBoundingClientRect();
        if (rect.width <= 1 || rect.height <= 1) continue;

        const left = rect.left - canvasRect.left;
        const bottom = canvasRect.bottom - rect.bottom;
        const width = rect.width;
        const height = rect.height;

        const sLeft = Math.max(0, left);
        const sBottom = Math.max(0, bottom);
        const sRight = Math.min(canvasRect.width, left + width);
        const sTop = Math.min(canvasRect.height, bottom + height);
        const sWidth = sRight - sLeft;
        const sHeight = sTop - sBottom;
        if (sWidth <= 1 || sHeight <= 1) continue;

        slot.controls?.update();
        if (Math.abs(slot.camera.aspect - width / height) > 1e-4) {
          slot.camera.aspect = width / height;
          slot.camera.updateProjectionMatrix();
        }

        if (id === "modal") {
          this.targetRingMesh.quaternion.copy(slot.camera.quaternion);
          for (const r of this.candidateRings) {
            if (r.visible) r.quaternion.copy(slot.camera.quaternion);
          }
        }

        this.renderer.setViewport(left, bottom, width, height);
        this.renderer.setScissor(sLeft, sBottom, sWidth, sHeight);
        this.renderer.render(slot.scene, slot.camera);
      }

      // Sync phase cleanly between Hero / Compare source & result tracks
      if (!this.modalOpen && this.syncSlots && this.syncSlots.length === 2) {
        const lead = this.viewports.get(this.syncSlots[0]);
        const follow = this.viewports.get(this.syncSlots[1]);
        if (lead?.activeAction && follow?.activeAction && lead.playing && follow.playing) {
          const d0 = Math.max(lead.activeAction.getClip().duration, 1e-4);
          const d1 = Math.max(follow.activeAction.getClip().duration, 1e-4);
          const phase = (lead.activeAction.time % d0) / d0;
          const desired = phase * d1;
          if (Math.abs(follow.activeAction.time - desired) > 0.04) {
            follow.activeAction.time = desired;
            follow.mixer?.update(0);
          }
        }
      }

      const now = performance.now();
      if (!this.modalOpen && now - this.lastUiSync > 90) {
        this.lastUiSync = now;
        for (const id of activeIds) {
          if (id === "modal") continue;
          const slot = this.viewports.get(id)!;
          if (slot.playing && slot.activeAction) {
            slot.onPlaybackChange?.(this.getPlaybackState(id));
          }
        }
      }
    };
    this.rafId = requestAnimationFrame(tick);
  }

  dispose(): void {
    this.disposed = true;
    cancelAnimationFrame(this.rafId);
    this.rafId = 0;
    this._unbindWindowListeners();
    if (typeof document !== "undefined") {
      document.removeEventListener("visibilitychange", this.onVisibilityChange);
    }
    this.intersectionObs?.disconnect();
    this.intersectionObs = null;
    for (const slot of this.viewports.values()) {
      slot.controls?.dispose();
      this.clearSlotContent(slot);
    }
    this.sharedSphereGeo.dispose();
    this.sharedRingGeo.dispose();
    (this.targetRingMesh.material as THREE.Material).dispose();
    for (const r of this.candidateRings) {
      (r.material as THREE.Material).dispose();
    }
    this.renderer.dispose();
  }
}
