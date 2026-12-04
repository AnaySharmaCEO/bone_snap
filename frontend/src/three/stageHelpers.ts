import * as THREE from "three";
import { type GLTF } from "three/examples/jsm/loaders/GLTFLoader.js";

export type StudioAppearance = "production" | "debug";

export function disposeObjectTree(root: THREE.Object3D): void {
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

function createCircleLoop(radius: number, colorHex: number, opacity: number): THREE.LineLoop {
  const segs = 72;
  const pts = new Float32Array(segs * 3);
  for (let i = 0; i < segs; i++) {
    const th = (i / segs) * Math.PI * 2;
    pts[i * 3] = Math.cos(th) * radius;
    pts[i * 3 + 1] = 0.002;
    pts[i * 3 + 2] = Math.sin(th) * radius;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.BufferAttribute(pts, 3));
  const mat = new THREE.LineBasicMaterial({
    color: colorHex,
    transparent: true,
    opacity,
  });
  return new THREE.LineLoop(geo, mat);
}

export function buildStudioLights(
  scene: THREE.Scene,
  groundMode: "production" | "debug" | "none" = "production"
): { prodGround: THREE.Group; debugGround: THREE.Group } {
  const hemi = new THREE.HemisphereLight(0xdbeafe, 0x0a0c11, 1.45);
  scene.add(hemi);

  const key = new THREE.DirectionalLight(0xfffbeb, 2.25);
  key.position.set(2.8, 4.6, 3.6);
  scene.add(key);

  const rim = new THREE.DirectionalLight(0x5eead4, 0.95);
  rim.position.set(-3.2, 2.6, -3.4);
  scene.add(rim);

  const prodGround = new THREE.Group();
  prodGround.add(createCircleLoop(0.55, 0x5eead4, 0.24));
  prodGround.add(createCircleLoop(1.05, 0x64748b, 0.18));
  prodGround.add(createCircleLoop(1.65, 0x334155, 0.14));
  const subtleDiscGeo = new THREE.CircleGeometry(1.65, 64);
  subtleDiscGeo.rotateX(-Math.PI / 2);
  const subtleDiscMat = new THREE.MeshBasicMaterial({
    color: 0x0f141e,
    transparent: true,
    opacity: 0.42,
    depthWrite: false,
  });
  prodGround.add(new THREE.Mesh(subtleDiscGeo, subtleDiscMat));
  scene.add(prodGround);

  const debugGround = new THREE.Group();
  const grid = new THREE.GridHelper(4.4, 16, 0x334155, 0x182234);
  grid.position.y = 0.001;
  debugGround.add(grid);
  const discGeo = new THREE.CircleGeometry(1.15, 48);
  discGeo.rotateX(-Math.PI / 2);
  const discMat = new THREE.MeshStandardMaterial({
    color: 0x0f172a,
    roughness: 0.9,
    metalness: 0.1,
    transparent: true,
    opacity: 0.55,
  });
  debugGround.add(new THREE.Mesh(discGeo, discMat));
  scene.add(debugGround);

  prodGround.visible = groundMode === "production";
  debugGround.visible = groundMode === "debug";
  return { prodGround, debugGround };
}

export function extractNodeMap(gltf: GLTF): Map<number, THREE.Object3D> {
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

export function computeObjectWorldBounds(root: THREE.Object3D): THREE.Box3 {
  root.updateMatrixWorld(true);
  const box = new THREE.Box3();
  const pos = new THREE.Vector3();
  let meshCount = 0;

  root.traverse((obj) => {
    if (obj instanceof THREE.Mesh && obj.geometry) {
      meshCount += 1;
      obj.geometry.computeBoundingBox();
      if (obj.geometry.boundingBox && !obj.geometry.boundingBox.isEmpty()) {
        const tmp = obj.geometry.boundingBox.clone().applyMatrix4(obj.matrixWorld);
        box.union(tmp);
      }
    }
  });

  // Always include Bone/Object3D joint positions so skinless clips (e.g. Mixamo FBX) frame properly
  root.traverse((obj) => {
    if (obj instanceof THREE.Bone || (meshCount === 0 && obj !== root)) {
      obj.getWorldPosition(pos);
      box.expandByPoint(pos);
    }
  });

  if (box.isEmpty()) {
    box.set(new THREE.Vector3(-0.5, 0, -0.5), new THREE.Vector3(0.5, 1.75, 0.5));
  }
  return box;
}

export function buildSkinlessJointHelpers(
  root: THREE.Object3D,
  colorHex: number
): { group: THREE.Group; hasMeshes: boolean } {
  let hasMeshes = false;
  let boneCount = 0;
  root.traverse((obj) => {
    if (obj instanceof THREE.Mesh) hasMeshes = true;
    if (obj instanceof THREE.Bone) boneCount += 1;
  });

  const group = new THREE.Group();
  if (hasMeshes) {
    return { group, hasMeshes: true };
  }

  // Skinless animation clip: attach lightweight joint markers onto every bone/transform node
  const sphereGeo = new THREE.SphereGeometry(0.028, 12, 12);
  const mat = new THREE.MeshStandardMaterial({
    color: colorHex,
    emissive: colorHex,
    emissiveIntensity: 0.45,
    roughness: 0.35,
    metalness: 0.2,
  });

  const targets: THREE.Object3D[] = [];
  root.traverse((obj) => {
    if (obj === root) return;
    if (obj instanceof THREE.Bone || boneCount === 0) {
      targets.push(obj);
    }
  });

  const ws = new THREE.Vector3();
  for (const node of targets) {
    node.getWorldScale(ws);
    const invS = 1 / Math.max((Math.abs(ws.x) + Math.abs(ws.y) + Math.abs(ws.z)) / 3, 1e-4);
    const marker = new THREE.Mesh(sphereGeo, mat);
    marker.scale.setScalar(invS);
    marker.userData.__boneSnapSkinlessHelper = true;
    node.add(marker);
  }
  return { group, hasMeshes: false };
}
