# bone-snap

Automatic 3D skeletal motion retargeting library, CLI, and WASM-powered web studio for **`.glb` (glTF 2.0)** and **`.fbx` (Binary 7.1–7.7 & ASCII)** characters.

- **Status:** V1.21 (Landing v2, Studio V1.21 Overhaul & Converting State, Production Release Gate)
- **Live Preview / Local CLI Studio:** `bone-snap studio` (or browser-only static SPA via Pyodide WASM + NumPy)
- **Specifications:**
  - [Math, glTF 2.0 & FBX Specification](docs/MATH_AND_SPEC.md)
  - [Public API & Worker Bridge Contract](docs/API_AND_BRIDGE_SPEC.md)

## Key Capabilities

- **4-Quadrant Cross-Format Retargeting:** Mix `.glb` and `.fbx` freely (`glb -> glb`, `fbx -> fbx`, `glb -> fbx`, `fbx -> glb`) with user-selectable `.glb` or `.fbx` export.
- **Cleanroom Pure-Python FBX Codec:** Parses Binary (7.1–7.7, 32/64-bit offsets, `zlib` arrays) and ASCII FBX natively inside desktop Python and browser Pyodide WASM—no native C++/Assimp dependencies or Blender required. Preserves `PreRotation`, `PostRotation`, all 6 `RotationOrder`s, `UnitScaleFactor`, embedded textures, and pass-through skinned meshes.
- **Axis- & Pose-Agnostic Solver:** Auto-detects `$+Y$/$+Z$` vs `$Z$-up`/`$-Z$` facing rigs, aligns T-pose/A-pose rest limbs, redistributes `$N \to M$` spine chains, splits swing/twist across forearm roll bones, and preserves secondary bones (hair, capes, props).
- **Foot-Contact 2-Bone IK & Scale Normalization (`SCALE-A`):** Detects stance feet proportionally to leg length, anchors planted feet analytically with Law-of-Cosines 2-bone IK, compresses curves with error-bounded SLERP RDP, and automatically normalizes abnormal rigs (`<0.5m` or `>3.0m`, such as `150m` unscaled exports) toward `1.75m` (configurable).
- **Two Web Studio Modes:**
  - **Production Studio (`/`, `/app`, `/app?demo=1`):** Outcome-focused Landing v2 (`/`), viewport-first dark Studio (`/app`) with single WebGL scissor canvas (`Result`, `Compare` with linked camera orbit, `Source`, `Target`), locked 3-step Converting overlay + inline error recovery, interactive 3D Bone Mapper modal, and slide-over `Metrics & Python` inspector.
  - **Debug UI (Dev-only `?ui=debug`):** Gated behind `import.meta.env.DEV` for local engineering inspection with 3 simultaneous viewports and 5-stage telemetry.

## Quick Start

### Python CLI & Library

```bash
pip install -e .

# Inspect any .glb or .fbx rig
bone-snap inspect Run_Forward.fbx

# Retarget across formats
bone-snap retarget Run_Forward.fbx Sentinel.glb -o Sentinel_snapped.fbx --format fbx

# Launch local studio server
bone-snap studio Run_Forward.fbx Sentinel.glb
```

```python
import bone_snap

result = bone_snap.retarget(
    "Run_Forward.fbx",
    "Sentinel.glb",
    "Sentinel_snapped.fbx",
    output_format="fbx",
    ik_foot_lock=True,
    normalize_scale=True,
)
print(result.report.summary())
```

### Web Frontend Development & Tests

```bash
# Run all 40 unit, validator, Three.js FBXLoader, and integration tests
python -m unittest discover -s tests -v

# Build Vite frontend (+ V1.21 release gate check) & run frontend DOM/state tests
npm --prefix frontend run build
node --test frontend/tests/v121_converting_ui.test.mjs

# Verify Python WASM wheel & sync UI into src/bone_snap/ui_dist
python tools/build_wheel.py --verify --sync-ui
```
