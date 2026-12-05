# `bone-snap` Public API & Browser WASM Worker Bridge Contract (v1.2)

## 1. Dual-Surface Architecture

`bone-snap` ships a **single pure-Python + NumPy core** (`bone_snap-0.1.0-py3-none-any.whl`) serving two identical surfaces:
1. **Python Library & CLI (`import bone_snap` / `bone-snap`):** Runs natively in desktop/CI Python (`>=3.10`) for scripted asset pipelines, batch retargeting across `.glb` and `.fbx`, and launching the bundled studio UI (`bone_snap.launch_ui()`).
2. **Browser WASM Backend (Pyodide Web Worker):** Runs the exact same wheel inside `frontend/src/engine/pyodide.worker.ts` (`numpy` only—zero SciPy, Assimp, or Emscripten dependency) for static hosting (Cloudflare Pages). Pyodide WASM initializes lazily when entering `/app` or hovering/focusing **Open App / Try Demo** on the landing page.

---

## 2. Python Public API Surface

```python
def inspect_glb(glb: bytes | str | Path) -> SceneInspection: ...
inspect_rig = inspect_glb  # format-neutral alias accepting .glb or .fbx

def inspect_mapping(
    source: bytes | str | Path,
    target: bytes | str | Path,
    config: RetargetConfig | None = None,
) -> MappingPlan: ...

def retarget(
    source: str | Path | bytes,
    target: str | Path | bytes,
    output: str | Path | None = None,
    *,
    mapping: MappingPlan | dict[str, str] | None = None,
    config: RetargetConfig | None = None,
    ik_foot_lock: bool = True,
    preserve_root_motion: bool = True,
    root_motion_mode: str | None = None,  # "in_place" | "preserve" | "bake_to_root" | "none"
    rest_pose_align: bool = True,
    compress_tolerance: float = 1e-4,
    output_format: str = "auto",          # "auto" | "glb" | "fbx"
    normalize_scale: bool = True,
) -> RetargetResult: ...

def retarget_bytes(
    source_bytes: bytes,
    target_bytes: bytes,
    *,
    mapping: MappingPlan | dict[str, str] | None = None,
    config: RetargetConfig | None = None,
) -> RetargetResult: ...

def launch_ui(
    source: str | Path | None = None,
    target: str | Path | None = None,
    port: int = 8765,
    open_browser: bool = True,
) -> None: ...
```

### 2.1 Configuration, Result & Diagnostic Fields (V1.2)
- `SceneInspection.to_dict()` includes:
  - `sourceFormat`: `"glb"` | `"fbx"`
  - `scaleWarning`: `bool` (`True` when `heightM > 3.0` or `0 < heightM < 0.5`)
- `RetargetConfig` adds:
  - `output_format: str = "auto"` (`"auto"` inherits output container from target format or explicit `output` file suffix; `"glb"` / `"fbx"` forces format)
  - `normalize_scale: bool = True` (scales abnormal `<0.5m` or `>3.0m` rigs toward `1.75m` on export)
- `RetargetResult` includes:
  - `output_bytes: bytes`
  - `output_format: str` (`"glb"` | `"fbx"`)
  - `preview_glb_bytes: bytes | None` (populated when `output_format == "fbx"` so the browser Three.js stage previews retargeted FBX outputs with exact glTF node indices)
- Errors: `BoneSnapError`, `GLBFormatError`, `FBXFormatError`, `NoSkeletonError`, `NoAnimationError`, `LowConfidenceMappingError`.

### 2.2 CLI Options (`bone-snap`)
- `bone-snap inspect <file.glb|fbx> [--json]`
- `bone-snap retarget <source> <target> [-o OUT] [--format {auto,glb,fbx}] [--no-normalize-scale] [--root-motion MODE] [--no-ik] [--no-align] [--clavicle FLOAT] [--twist FLOAT] [--compress-tol FLOAT] [--clip INT] [--allow-low-confidence] [--json]`
- `bone-snap studio [source] [target] [--port 8765] [--no-browser]`

---

## 3. Pyodide Web Worker Message Protocol

To keep the main UI thread 60 FPS and support streaming stage telemetry without `SharedArrayBuffer` COOP/COEP complexity, the frontend communicates with `pyodide.worker.ts` using transferable `ArrayBuffer` payloads and JSON messages (plus worker termination/respawn via `EngineClient.cancelRetarget()`):

### 3.1 Worker Commands (Main Thread -> Worker)
1. `INIT`: Load Pyodide CDN runtime, load `numpy`, install bundled `bone_snap-*.whl` from `/py/`.
   - Emits `READY` (`{ pyodideVersion, numpyVersion, warmupMs }`).
2. `LOAD_PAIR`: `{ id, pairId, sourceBuffer: ArrayBuffer, targetBuffer: ArrayBuffer }`
   - Parses and caches `.glb` or `.fbx` Source + Target scenes in `WorkerBridge`, computes `SceneInspection`, `MappingPlan`, and decodes lightweight `.glb` preview buffers whenever either input is `.fbx`.
   - Emits `PAIR_LOADED` with `{ ok, pairId, sourceInspection, targetInspection, mapping, sourcePreviewBuffer?, targetPreviewBuffer? }` (transferring preview buffers zero-copy).
3. `RETARGET`: `{ id, pairId, sourceBuffer?, targetBuffer?, config: dict, mappingOverrides?: dict[str, str] }`
   - Reuses cached `pairId` scenes while streaming real solver stage events:
     - `STAGE`: `"scan" | "map" | "align" | "ik" | "pack"` (`"map"` payload includes `{ mappedCount, targetJoints }`)
     - `RETARGET_RESULT`:
       - Success: `{ ok: true, pairId, outputBuffer, outputFormat, outputPreviewBuffer?, mapping, report, telemetry, pythonCode }`
       - Low Confidence Gate: `{ ok: false, reason: "low_confidence", code, message, mapping, report, diagnostics }`
       - Structured Error: `{ ok: false, code, message, diagnostics }`

### 3.2 Canonical Humanoid Slots
Required core slots for high-confidence automatic playback:
- `hips`, `spine`, `neck`, `head`
- `left_upper_arm`, `left_forearm`, `left_hand`
- `right_upper_arm`, `right_forearm`, `right_hand`
- `left_thigh`, `left_shin`, `left_foot`
- `right_thigh`, `right_shin`, `right_foot`

Optional & chain-aware slots:
- `spine_1`, `spine_2`, `chest`, `upper_chest`
- `left_clavicle`, `right_clavicle`, `left_toes`, `right_toes`
- `left_upper_arm_twist`, `left_forearm_twist`, `right_upper_arm_twist`, `right_forearm_twist`
- `left_thigh_twist`, `left_shin_twist`, `right_thigh_twist`, `right_shin_twist`
- Finger chains (`{left|right}_{thumb|index|middle|ring|pinky}_{1|2|3}`)
- Secondary unmapped descendants (capes, hair, weapons, tails): preserved in rest pose relative to their mapped parent bone.
