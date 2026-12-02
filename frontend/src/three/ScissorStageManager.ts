import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader, type GLTF } from "three/examples/jsm/loaders/GLTFLoader.js";
import type { BoneMappingEntry, JointDot, SceneInspection } from "../types/boneSnap";

export type ViewportId = "source" | "target" | "result" | "modal";

export interface PlaybackState {
  playing: boolean;
  time: number;
  duration: number;
  hasAnimation: boolean;
  clipNames: string[];
  activeClipIndex: number;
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

const ARC_SEGMENTS = 20;

function disposeObjectTree(root: THREE.Object3D): void {
  root.traverse((obj) => {
    const asAny = obj as {
      geometry?: THREE.BufferGeometry;
      material?: THREE.Material | THREE.Material[];
    };
    if (asAny.geometry) {
      asAny.geometry.dispose();
    }
    if (asAny.material) {
      const mats = Array.isArray(asAny.material) ? asAny.material : [asAny.material];
      for (const m of mats) {
        const texKeys = ["map", "normalMap", "roughnessMap", "metalnessMap", "emissiveMap"] as const;
        for (const k of texKeys) {
          const maybeTex = (m as unknown as Record<string, unknown>)[k];
          if (maybeTex instanceof THREE.Texture) {
            maybeTex.dispose();
          }
        }
        m.dispose();
      }
    }
  });
}

function buildStudioLights(scene: THREE.Scene, withGrid = true): void {
  const hemi = new THREE.HemisphereLight(0xdbeafe, 0x0f172a, 1.35);
  scene.add(hemi);

  const key = new THREE.DirectionalLight(0xfffbeb, 2.2);
  key.position.set(2.8, 4.4, 3.6);
  scene.add(key);

  const rim = new THREE.DirectionalLight(0x38bdf8, 1.05);
  rim.position.set(-3.2, 2.6, -3.4);
  scene.add(rim);

  if (withGrid) {
    const grid = new THREE.GridHelper(4.4, 16, 0x334155, 0x182234);
    grid.position.y = 0.001;
    scene.add(grid);

    const discGeo = new THREE.CircleGeometry(1.15, 48);
    discGeo.rotateX(-Math.PI / 2);
    const discMat = new THREE.MeshStandardMaterial({
      color: 0x0f172a,
      roughness: 0.9,
      metalness: 0.1,
      transparent: true,
      opacity: 0.55,
    });
    const disc = new THREE.Mesh(discGeo, discMat);
    scene.add(disc);
  }
}

function extractNodeMap(gltf: GLTF): Map<number, THREE.Object3D> {
  const map = new Map<number, THREE.Object3D>();
  const parserAny = gltf.parser as unknown as {
    associations?: Map<THREE.Object3D, { nodes?: number }>;
  };
  if (parserAny?.associations) {
    for (const [obj, assoc] of parserAny.associations.entries()) {
      if (typeof assoc?.nodes === "number" && obj instanceof THREE.Object3D) {
        if (!map.has(assoc.nodes)) {
          map.set(assoc.nodes, obj);
        }
      }
    }
  }
  return map;
}

export class ScissorStageManager {
  readonly canvas: HTMLCanvasElement;
  private renderer: THREE.WebGLRenderer;
  private loader = new GLTFLoader();
  private viewports = new Map<ViewportId, ViewportSlot>();
  private modalOpen = false;
  private modalState: ModalState;
  private rafId = 0;
  private clock = new THREE.Clock();
  private raycaster = new THREE.Raycaster();
  private pointerDownPos = new THREE.Vector2();
  private sharedSphereGeo = new THREE.SphereGeometry(0.024, 14, 14);
  private sharedRingGeo = new THREE.TorusGeometry(0.04, 0.0045, 8, 24);
  private targetRingMesh: THREE.Mesh;
  private candidateRings: THREE.Mesh[] = [];
  private tmpV1 = new THREE.Vector3();
  private tmpMid = new THREE.Vector3();
  private tmpCurve = new THREE.QuadraticBezierCurve3();
  private disposed = false;

  constructor(canvas: HTMLCanvasElement) {
    this.canvas = canvas;
    this.renderer = new THREE.WebGLRenderer({
      canvas,
      antialias: true,
      alpha: true,
      powerPreference: "high-performance",
    });
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
    this.renderer.toneMappingExposure = 1.1;
    this.renderer.setClearColor(0x000000, 0);

    for (const id of ["source", "target", "result", "modal"] as ViewportId[]) {
      const scene = new THREE.Scene();
      scene.background = new THREE.Color(id === "modal" ? 0x070b13 : 0x0b101b);
      buildStudioLights(scene, true);
      if (id === "modal") {
        // Wider subtle floor grid for side-by-side canonical inspection
        const wideGrid = new THREE.GridHelper(6.4, 24, 0x2a384e, 0x131b2b);
        wideGrid.position.y = 0.002;
        scene.add(wideGrid);
      }

      const camera = new THREE.PerspectiveCamera(40, 1, 0.04, 80);
      const defaultTarget = new THREE.Vector3(0, 0.85, 0);
      const defaultCamPos =
        id === "modal" ? new THREE.Vector3(0, 1.35, 3.65) : new THREE.Vector3(0.95, 1.28, 2.55);
      camera.position.copy(defaultCamPos);
      camera.lookAt(defaultTarget);

      const modelGroup = new THREE.Group();
      const helperGroup = new THREE.Group();
      scene.add(modelGroup);
      scene.add(helperGroup);

      this.viewports.set(id, {
        id,
        element: null,
        scene,
        camera,
        controls: null,
        modelGroup,
        helperGroup,
        mixer: null,
        actions: [],
        activeAction: null,
        clips: [],
        activeClipIndex: 0,
        playing: id !== "target",
        showSkeleton: false,
        showTriads: false,
        nodeMap: new Map(),
        defaultCamPos,
        defaultTarget,
      });
    }

    const modalSlot = this.viewports.get("modal")!;
    const targetOffsetGroup = new THREE.Group();
    const sourceOffsetGroup = new THREE.Group();
    const targetNormGroup = new THREE.Group();
    const sourceNormGroup = new THREE.Group();
    targetOffsetGroup.position.set(-0.82, 0, 0);
    sourceOffsetGroup.position.set(0.82, 0, 0);
    targetOffsetGroup.add(targetNormGroup);
    sourceOffsetGroup.add(sourceNormGroup);
    modalSlot.modelGroup.add(targetOffsetGroup);
    modalSlot.modelGroup.add(sourceOffsetGroup);

    const targetDotsGroup = new THREE.Group();
    const sourceDotsGroup = new THREE.Group();
    const arcsGroup = new THREE.Group();
    modalSlot.helperGroup.add(targetDotsGroup);
    modalSlot.helperGroup.add(sourceDotsGroup);
    modalSlot.helperGroup.add(arcsGroup);

    this.targetRingMesh = new THREE.Mesh(
      this.sharedRingGeo,
      new THREE.MeshBasicMaterial({ color: 0x34d399, depthTest: false, transparent: true, opacity: 0.95 })
    );
    this.targetRingMesh.visible = false;
    modalSlot.helperGroup.add(this.targetRingMesh);

    for (let i = 0; i < 3; i++) {
      const ring = new THREE.Mesh(
        this.sharedRingGeo,
        new THREE.MeshBasicMaterial({ color: 0xfde047, depthTest: false, transparent: true, opacity: 0.85 })
      );
      ring.visible = false;
      modalSlot.helperGroup.add(ring);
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

    this.clock.start();
    this.startLoop();
  }

  setModalOpen(open: boolean): void {
    this.modalOpen = open;
    if (!open && this.modalState.liveTestActive) {
      this.modalState.liveTestActive = false;
      this.modalState.targetMixer?.stopAllAction();
      this.modalState.sourceMixer?.stopAllAction();
    }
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
    if (slot.controls) {
      slot.controls.dispose();
      slot.controls = null;
    }
    slot.element = element;
    slot.onPlaybackChange = callbacks?.onPlaybackChange;

    if (id === "modal") {
      this.modalState.onSelectDot = callbacks?.onSelectDot;
      this.modalState.onHoverDot = callbacks?.onHoverDot;
    }

    if (!element) return () => {};

    const controls = new OrbitControls(slot.camera, element);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.target.copy(slot.defaultTarget);
    controls.minDistance = 0.4;
    controls.maxDistance = 12;
    controls.update();
    slot.controls = controls;

    const cleanupListeners: Array<() => void> = [];
    if (id === "modal") {
      const onDown = (ev: PointerEvent) => {
        this.pointerDownPos.set(ev.clientX, ev.clientY);
      };
      const onMove = (ev: PointerEvent) => {
        if (!this.modalOpen) return;
        const hit = this.pickModalDot(ev, element);
        this.modalState.hoverDot = hit;
        element.style.cursor = hit ? "pointer" : "grab";
        this.modalState.onHoverDot?.(hit);
      };
      const onUp = (ev: PointerEvent) => {
        if (!this.modalOpen) return;
        const dist = Math.hypot(ev.clientX - this.pointerDownPos.x, ev.clientY - this.pointerDownPos.y);
        if (dist > 6) return;
        const hit = this.pickModalDot(ev, element);
        if (hit) {
          this.modalState.onSelectDot?.(hit.side, hit.nodeIndex);
        }
      };
      element.addEventListener("pointerdown", onDown);
      element.addEventListener("pointermove", onMove);
      element.addEventListener("pointerup", onUp);
      cleanupListeners.push(() => {
        element.removeEventListener("pointerdown", onDown);
        element.removeEventListener("pointermove", onMove);
        element.removeEventListener("pointerup", onUp);
      });
    }

    return () => {
      for (const fn of cleanupListeners) fn();
      if (slot.element === element) {
        slot.controls?.dispose();
        slot.controls = null;
        slot.element = null;
      }
    };
  }

  private pickModalDot(ev: PointerEvent, element: HTMLElement): ModalHoverInfo | null {
    const slot = this.viewports.get("modal")!;
    const rect = element.getBoundingClientRect();
    if (rect.width <= 1 || rect.height <= 1) return null;
    const ndc = new THREE.Vector2(
      ((ev.clientX - rect.left) / rect.width) * 2 - 1,
      -(((ev.clientY - rect.top) / rect.height) * 2 - 1)
    );
    this.raycaster.setFromCamera(ndc, slot.camera);
    const hits = this.raycaster.intersectObjects(this.modalState.pickableMeshes, false);
    if (hits.length === 0) return null;
    const data = hits[0].object.userData as Partial<ModalHoverInfo>;
    if ((data.side === "target" || data.side === "source") && typeof data.nodeIndex === "number") {
      return {
        side: data.side,
        nodeIndex: data.nodeIndex,
        name: data.name ?? `Joint #${data.nodeIndex}`,
      };
    }
    return null;
  }

  private parseGLB(buffer: ArrayBuffer): Promise<GLTF> {
    return new Promise((resolve, reject) => {
      this.loader.parse(buffer, "", resolve, (err) => reject(err));
    });
  }

  private clearSlotContent(slot: ViewportSlot): void {
    slot.mixer?.stopAllAction();
    slot.mixer = null;
    slot.actions = [];
    slot.activeAction = null;
    slot.clips = [];
    slot.nodeMap.clear();
    while (slot.modelGroup.children.length > 0) {
      const child = slot.modelGroup.children[0];
      slot.modelGroup.remove(child);
      disposeObjectTree(child);
    }
    while (slot.helperGroup.children.length > 0) {
      const child = slot.helperGroup.children[0];
      slot.helperGroup.remove(child);
      disposeObjectTree(child);
    }
  }

  async loadHeroGLB(
    id: Exclude<ViewportId, "modal">,
    buffer: ArrayBuffer,
    options?: { autoPlay?: boolean; clipIndex?: number }
  ): Promise<PlaybackState> {
    const slot = this.viewports.get(id)!;
    const gltf = await this.parseGLB(buffer);
    if (this.disposed) return this.getPlaybackState(id);

    this.clearSlotContent(slot);
    slot.modelGroup.add(gltf.scene);
    slot.nodeMap = extractNodeMap(gltf);
    slot.clips = gltf.animations ?? [];
    slot.activeClipIndex = Math.min(options?.clipIndex ?? 0, Math.max(0, slot.clips.length - 1));
    slot.playing = options?.autoPlay ?? id !== "target";

    if (slot.clips.length > 0) {
      slot.mixer = new THREE.AnimationMixer(gltf.scene);
      slot.actions = slot.clips.map((clip) => slot.mixer!.clipAction(clip));
      const action = slot.actions[slot.activeClipIndex];
      if (action) {
        action.reset().play();
        slot.activeAction = action;
        if (!slot.playing) {
          action.paused = true;
          slot.mixer.update(0);
        }
      }
    }

    this.frameObject(slot, gltf.scene);
    this.rebuildHeroHelpers(slot);
    const pb = this.getPlaybackState(id);
    slot.onPlaybackChange?.(pb);
    return pb;
  }

  private frameObject(slot: ViewportSlot, root: THREE.Object3D): void {
    root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(root);
    if (box.isEmpty()) {
      slot.defaultTarget.set(0, 0.85, 0);
      slot.defaultCamPos.set(0.95, 1.28, 2.55);
    } else {
      const size = box.getSize(new THREE.Vector3());
      const center = box.getCenter(new THREE.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z, 0.4);
      const dist = maxDim * 1.85;
      slot.defaultTarget.copy(center);
      slot.defaultCamPos.set(
        center.x + dist * 0.42,
        center.y + maxDim * 0.18,
        center.z + dist * 0.92
      );
    }
    slot.camera.position.copy(slot.defaultCamPos);
    if (slot.controls) {
      slot.controls.target.copy(slot.defaultTarget);
      slot.controls.update();
    } else {
      slot.camera.lookAt(slot.defaultTarget);
    }
  }

  resetCamera(id: ViewportId): void {
    const slot = this.viewports.get(id)!;
    slot.camera.position.copy(slot.defaultCamPos);
    if (slot.controls) {
      slot.controls.target.copy(slot.defaultTarget);
      slot.controls.update();
    } else {
      slot.camera.lookAt(slot.defaultTarget);
    }
  }

  setHeroHelpers(id: Exclude<ViewportId, "modal">, showSkeleton: boolean, showTriads: boolean): void {
    const slot = this.viewports.get(id)!;
    slot.showSkeleton = showSkeleton;
    slot.showTriads = showTriads;
    this.rebuildHeroHelpers(slot);
  }

  private rebuildHeroHelpers(slot: ViewportSlot): void {
    // Remove previous bone-attached AxesHelpers safely
    const toRemove: THREE.Object3D[] = [];
    slot.modelGroup.traverse((obj) => {
      if (obj.userData.__boneSnapTriad) toRemove.push(obj);
    });
    for (const obj of toRemove) {
      obj.parent?.remove(obj);
      disposeObjectTree(obj);
    }
    while (slot.helperGroup.children.length > 0) {
      const child = slot.helperGroup.children[0];
      slot.helperGroup.remove(child);
      disposeObjectTree(child);
    }

    const root = slot.modelGroup.children[0];
    if (!root) return;

    root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(root);
    const h = Math.max(box.isEmpty() ? 1.5 : box.getSize(new THREE.Vector3()).y, 0.4);

    if (slot.showSkeleton) {
      const skelHelper = new THREE.SkeletonHelper(root);
      const mats = Array.isArray(skelHelper.material) ? skelHelper.material : [skelHelper.material];
      for (const m of mats) {
        if (m instanceof THREE.LineBasicMaterial) {
          m.color.setHex(slot.id === "source" ? 0xfbbf24 : slot.id === "target" ? 0x34d399 : 0x22d3ee);
          m.depthTest = false;
          m.transparent = true;
          m.opacity = 0.85;
        }
      }
      skelHelper.renderOrder = 10;
      slot.helperGroup.add(skelHelper);
    }

    if (slot.showTriads) {
      root.traverse((obj) => {
        if (obj instanceof THREE.Bone) {
          // Compensate for ancestor armature scaling (e.g. 0.01 wrapper)
          const ws = new THREE.Vector3();
          obj.getWorldScale(ws);
          const avgScale = Math.max((Math.abs(ws.x) + Math.abs(ws.y) + Math.abs(ws.z)) / 3, 1e-4);
          const triadSize = (h * 0.055) / avgScale;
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

  selectClip(id: Exclude<ViewportId, "modal">, clipIndex: number): void {
    const slot = this.viewports.get(id)!;
    if (clipIndex < 0 || clipIndex >= slot.actions.length) return;
    slot.activeAction?.stop();
    slot.activeClipIndex = clipIndex;
    slot.activeAction = slot.actions[clipIndex];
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

    this.applyTranslucentMaterial(srcGltf.scene, 0xf59e0b);
    this.applyTranslucentMaterial(tgtGltf.scene, 0x38bdf8);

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
      this.applyTranslucentMaterial(previewGltf.scene, 0x10b981);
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
    const opacity = ghost ? 0.16 : 0.26;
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

    // Update target dot colors + selection ring
    for (const [nodeIdx, mesh] of this.modalState.targetDotMeshes.entries()) {
      const mat = mesh.material as THREE.MeshBasicMaterial;
      const entry = targetByNode.get(nodeIdx);
      const isSelected = nodeIdx === selectedTargetNode;
      if (isSelected) {
        mat.color.setHex(0xffffff);
        mesh.scale.setScalar(1.38);
      } else if (entry && entry.sourceNodeIndex !== null) {
        mat.color.setHex(entry.confidence < 0.55 ? 0xfbbf24 : 0x10b981);
        mesh.scale.setScalar(1.0);
      } else {
        mat.color.setHex(0xf43f5e);
        mesh.scale.setScalar(1.08);
      }
    }

    // Update source dot colors + Top-3 candidate rings
    for (const ring of this.candidateRings) ring.visible = false;
    for (const [nodeIdx, mesh] of this.modalState.sourceDotMeshes.entries()) {
      const mat = mesh.material as THREE.MeshBasicMaterial;
      const rank = candidateRank.get(nodeIdx);
      const isMappedToSelected = selectedEntry?.sourceNodeIndex === nodeIdx;
      if (isMappedToSelected) {
        mat.color.setHex(0x22d3ee);
        mat.opacity = 1.0;
        mesh.scale.setScalar(1.32);
      } else if (rank !== undefined) {
        mat.color.setHex(0xfde047);
        mat.opacity = 0.96;
        mesh.scale.setScalar(1.24 - rank * 0.08);
        const ring = this.candidateRings[rank];
        if (ring) {
          ring.visible = true;
          ring.position.copy(mesh.position);
        }
      } else if (mappedSourceNodes.has(nodeIdx)) {
        mat.color.setHex(0xf59e0b);
        mat.opacity = 0.72;
        mesh.scale.setScalar(0.95);
      } else {
        mat.color.setHex(0xf59e0b);
        mat.opacity = 0.35;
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
    const opacity = this.modalState.ghostOverlay ? 0.16 : 0.26;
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
        opacity: 0.35,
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
      0x10b981,
      0.92,
      -1
    );
    this.modalState.sourceLines = buildSide(
      "source",
      src.joints,
      this.modalState.sourceDotsGroup,
      this.modalState.sourceDotMeshes,
      0xf59e0b,
      0.45,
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
        ? 0x67e8f9
        : entry.confidence >= 0.72
          ? 0x22d3ee
          : entry.confidence >= 0.45
            ? 0xfbbf24
            : 0xfb7185;

      const geo = new THREE.BufferGeometry();
      geo.setAttribute("position", new THREE.Float32BufferAttribute(new Float32Array((ARC_SEGMENTS + 1) * 3), 3));
      this.writeArcPositions(geo, tMesh.position, sMesh.position);
      const mat = new THREE.LineBasicMaterial({
        color: colorHex,
        transparent: true,
        opacity: isSelected ? 0.98 : 0.36,
        depthTest: false,
      });
      const line = new THREE.Line(geo, mat);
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

  private startLoop(): void {
    const tick = () => {
      if (this.disposed) return;
      this.rafId = requestAnimationFrame(tick);

      const dt = Math.min(this.clock.getDelta(), 0.05);
      this.syncRendererSize();

      const canvasRect = this.canvas.getBoundingClientRect();
      this.renderer.setScissorTest(false);
      this.renderer.clear();
      this.renderer.setScissorTest(true);

      const activeIds: ViewportId[] = this.modalOpen
        ? ["modal"]
        : ["source", "target", "result"];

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

        // Orient selection rings gently toward camera inside modal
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
    };
    this.rafId = requestAnimationFrame(tick);
  }

  dispose(): void {
    this.disposed = true;
    cancelAnimationFrame(this.rafId);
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
