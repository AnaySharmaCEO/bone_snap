# `bone-snap` Formal Mathematical, glTF 2.0 & FBX Specification (v1.2)

This document defines the exact coordinate conventions, binary glTF 2.0 & Autodesk FBX codec rules, kinematic equations, scale normalization, and mathematical invariants that govern `bone-snap`. Every module in `src/bone_snap` must conform to this specification and pass its corresponding invariance tests.

---

## 1. Binary glTF 2.0 (`.glb`) Codec Rules

### 1.1 Container & Chunk Alignment
A valid `.glb` file consists of:
1. **12-byte header (little-endian `uint32`):**
   - `magic = 0x46546C67` (`b"glTF"`)
   - `version = 2`
   - `length = total_file_bytes` (must be a multiple of 4)
2. **Chunk 0 — JSON (`chunkType = 0x4E4F534A`):**
   - UTF-8 JSON payload padded to a 4-byte boundary using ASCII spaces (`0x20`).
3. **Chunk 1 — BIN (`chunkType = 0x004E4942`, optional):**
   - Binary buffer payload padded to a 4-byte boundary using zero bytes (`0x00`).

### 1.2 Lossless Pass-Through Policy (`P5A`)
When writing a retargeted `.glb`, `bone-snap` preserves the target asset's meshes, PBR materials, textures/images, morph targets, extensions (including `KHR_draco_mesh_compression` and `EXT_meshopt_compression`), and non-skeletal nodes verbatim at their **exact original `bufferView` byte offsets**. New animation `accessors` and `bufferViews` are appended cleanly to the BIN chunk; by default (`replace_animations=True`), `doc["animations"]` is replaced with the retargeted clip.

### 1.3 Accessor Decoding & Normalized Integers
Accessors are decoded with full support for:
- `bufferView.byteOffset` + `accessor.byteOffset` (both default to `0`).
- `bufferView.byteStride` (when set, step across elements starting at `bufferView.byteOffset + accessor.byteOffset` by `byteStride` rather than packed element size).
- Embedded `data:application/octet-stream;base64,...` buffer URIs when present alongside or instead of a BIN chunk (external relative `.bin` URIs raise `GLBFormatError`).
- `accessor.sparse` (initialize dense array from `bufferView` + `accessor.byteOffset`, or zeros if `bufferView` is omitted, then scatter-overwrite `sparse.values` at `sparse.indices`).
- `accessor.normalized == True` (glTF 2.0 §3.6.2.2):
  - `UNSIGNED_BYTE (5121)`: $f = c / 255.0$
  - `BYTE (5120)`: $f = \max(c / 127.0, -1.0)$
  - `UNSIGNED_SHORT (5123)`: $f = c / 65535.0$
  - `SHORT (5122)`: $f = \max(c / 32767.0, -1.0)$

---

## 2. Linear Algebra & Coordinate Conventions

| Quantity | Convention in `bone-snap` | Notes |
| :--- | :--- | :--- |
| **World Coordinate System** | Right-handed, $+Y$ Up, $+X$ Left, $+Z$ Forward | Auto-detected when an asset uses $Z$-up or $-Z$-forward. |
| **Quaternions** | `[x, y, z, w]` unit vector (`float64` internal, `float32` on GLB export) | Matches glTF 2.0 `rotation` directly; zero `wxyz` transpose mistakes. |
| **4×4 Matrices** | Row-major NumPy `(4, 4)` acting on **column vectors** ($p' = M p$) | Translation lives in `M[:3, 3]`. glTF flat 16-float column-major arrays are transposed on read/write (`arr.reshape(4, 4).T`). |
| **Local TRS Composition** | $M_{\text{local}} = T \cdot R \cdot S$ | Matches glTF 2.0 §3.5. |

### 2.1 Node `matrix` Decomposition
If a glTF node supplies `matrix` instead of `translation`/`rotation`/`scale`:
1. $t = M[:3, 3]$.
2. Extract upper-left linear block $A = M[:3, :3]$.
3. Scale magnitudes $s_x = \|A[:, 0]\|, s_y = \|A[:, 1]\|, s_z = \|A[:, 2]\|$. If $\det(A) < 0$, negate $s_x$.
4. Orthonormalize $R_0 = [A[:, 0]/s_x, A[:, 1]/s_y, A[:, 2]/s_z]$ via SVD polar decomposition $U \Sigma V^T \implies R = U V^T$ (adjusting sign if $\det < 0$) to strip shear cleanly, then convert $R \to q = [x, y, z, w]$.

---

## 3. Skinning, `inverseBindMatrices`, and Bind-Pose Reconstruction

Per glTF 2.0 §3.7.3, the runtime vertex skinning matrix for joint $i$ is:

$$\text{JointMatrix}_i = W_{\text{mesh}}^{-1} \cdot W_{\text{joint}_i} \cdot \text{IBM}_i$$

where:
- $W_{\text{mesh}}$ is the world transform of the node holding `mesh` and `skin`.
- $W_{\text{joint}_i}$ is the world transform of joint node $i$.
- $\text{IBM}_i$ maps from **mesh-local bind space** into **joint-local bind space**.

### 3.1 True Bind-Pose World Matrix vs. Default Node TRS (Multi-Skin & Skinless)
In real-world `.glb` exports (especially Blender/Maya/AI generators), default node TRS transforms may represent frame 0 of an idle pose rather than the true skin bind pose.
- **Skinned rigs (single or multi-skin):** For each skin $k$ on mesh node $M_k$, reconstruct $B_{\text{joint}_i}^{\text{world}} = W_{\text{mesh}, k} \cdot \text{IBM}_{k, i}^{-1}$, unifying shared joints across multiple skins (e.g., body + armor).
- **Skinless animation-only `.glb`s (e.g., Mixamo "Without Skin"):** When `skins` is empty, extract the joint tree from the connected animated node hierarchy (`animations[].channels`) and fall back to node-tree world matrices.
- Any discrepancy between `node.TRS` and `IBM^{-1}` is recorded in `RetargetReport.diagnostics`. When `bake_dirty_rest_poses=True`, dirty unanimated/unmapped target skeleton joints have clean `IBM^{-1}` rest orientations baked or restored so limbs never stay frozen in an idle offset.

### 3.2 Canonical Body Frame & Non-Joint Ancestor Normalization
Exporters frequently wrap joint hierarchies under an `Armature` parent node (`scale = 0.01`, `rotation_x = -90°`) or orient characters facing $-Z$ instead of $+Z$.
- All kinematic inference and bone-length estimation run in **scene metric world space** (inheriting all ancestor transforms naturally).
- Each skeleton computes a pure $SO(3)$ **Canonical Body Frame** rotation $R_{\text{canon}}$ (detected from spine up-vector and hip/shoulder lateral vector + toe/chest forward cue) aligning the rig upright ($+Y$ up, $+Z$ forward, $+X$ left).
- Because final target local rotations are solved top-down against **all scene nodes in topological order** using the animated parent world matrix $W_{\text{parent}}(t)$ (and SVD polar extraction handling negative scale determinants cleanly), inline unmapped intermediate nodes, `0.01` Armature wrappers, and mirrored scales are handled without distortion.

---

## 4. Animation Sampling & Quaternion Continuity

### 4.1 Hemisphere Unwrapping
Because $q$ and $-q$ represent identical $SO(3)$ orientations, raw keyframes frequently flip sign across frames, causing violent $360^\circ$ limb spins under SLERP or Hermite interpolation. Before sampling:
- For `LINEAR` / `STEP`: if $q_{k-1} \cdot q_k < 0$, set $q_k \leftarrow -q_k$.
- For `CUBICSPLINE`: if $v_{k-1} \cdot v_k < 0$, negate the entire triplet $(a_k, v_k, b_k) \leftarrow (-a_k, -v_k, -b_k)$ together so tangents remain consistent.

### 4.2 Interpolation Modes (glTF 2.0 Appendix C)
Let $t \in [t_k, t_{k+1}]$, duration $t_d = t_{k+1} - t_k$, and normalized $u = (t - t_k)/t_d \in [0, 1]$:
- **`STEP`:** return $v_k$.
- **`LINEAR`:** return $\text{SLERP}(v_k, v_{k+1}, u)$ for rotations (falling back to normalized LERP when $\cos\theta > 1 - 10^{-6}$); return $(1 - u)v_k + u v_{k+1}$ for translation/scale.
- **`CUBICSPLINE`:**
  $$p(u) = (2u^3 - 3u^2 + 1)v_k + (u^3 - 2u^2 + u)(t_d b_k) + (-2u^3 + 3u^2)v_{k+1} + (u^3 - u^2)(t_d a_{k+1})$$
  For rotation channels, **always normalize**: $q(t) = p(u) / \|p(u)\|$.

---

## 5. Axis-Agnostic World-Space Retargeting & Chain Solver

### 5.1 Canonical-Frame Rotational Delta (`P3A` Vectorized Tensor Kernel)
All quaternion/matrix evaluations execute in vectorized NumPy batches shaped `(T, J, 4)` / `(T, J, 4, 4)` so Pyodide WASM solves full clips in `<30 ms`.

Let $Q_{\text{src, canon}}$ and $Q_{\text{tgt, canon}}$ map Source and Target scene worlds into the shared canonical body frame ($+Y$ up, $+Z$ forward). For mapped source joint $s$ at frame $t$:

$$\Delta R_{\text{src, world}, s}(t) = R_{\text{src, world}, s}(t) \cdot R_{\text{src, bind}, s}^{-1}$$
$$\Delta R_{\text{canon}, s}(t) = Q_{\text{src, canon}} \cdot \Delta R_{\text{src, world}, s}(t) \cdot Q_{\text{src, canon}}^{-1}$$
$$\Delta R_{\text{tgt, world}, j}(t) = Q_{\text{tgt, canon}}^{-1} \cdot \Delta R_{\text{canon}, s}(t) \cdot Q_{\text{tgt, canon}}$$

*(When both rigs share $+Y$ up and $+Z$ forward, $Q_{\text{src, canon}} = Q_{\text{tgt, canon}} = I$, reducing identically to $\Delta R_{\text{world}, s}(t)$; when Target faces $-Z$ and Source faces $+Z$, rotating the delta through canonical body space prevents backward knees and inverted elbows!)*

Let $R_{\text{tgt, aligned}, j}$ be the target joint's bind-pose world rotation after optional **Rest-Pose Alignment** (Section 5.2). Then the desired target world orientation is:

$$R_{\text{tgt, world}, j}(t) = \Delta R_{\text{tgt, world}, j}(t) \cdot R_{\text{tgt, aligned}, j}$$

Walking top-down across **all scene nodes** in topological order (including unmapped inline parents like `Armature` or inline twist nodes), we recover the exact target local rotation relative to the animated parent world matrix $W_{\text{parent}(j)}(t)$:

$$R_{\text{tgt, local}, j}(t) = R_{\text{parent}(j)}^{\text{pure}}(t)^{-1} \cdot R_{\text{tgt, world}, j}(t)$$

where $R_{\text{parent}(j)}^{\text{pure}}(t)$ is extracted from $W_{\text{parent}(j)}(t)[:3, :3]$ via SVD polar decomposition (preserving $\det = +1$ so negative/mirrored scales never invert child rotations).

*(Invariance Check: When `source == target` and alignment is identity, $R_{\text{tgt, aligned}} = R_{\text{src, bind}}$, giving $R_{\text{tgt, world}}(t) = R_{\text{src, world}}(t)$ and exact recovery of original local keyframes up to floating-point epsilon $\le 10^{-5}$.)*

### 5.2 Automatic T-Pose / A-Pose Bind Alignment
When Source and Target have different rest stances (e.g., T-pose vs. $45^\circ$ A-pose), segment vectors $\hat{d}_{\text{src}, j}, \hat{d}_{\text{tgt}, j}$ are measured in canonical body space.
- For major limb segments (`UpperArm`, `Forearm`, `Thigh`, `Shin`, `Clavicle`), compute $Q_{\text{pose\_align}, j} = \text{shortest\_arc}(\hat{d}_{\text{tgt}, j}, \hat{d}_{\text{src}, j})$ in canonical space (then map back to target world space) so $R_{\text{tgt, aligned}, j} = Q_{\text{pose\_align}, j} \cdot R_{\text{tgt, bind}, j}$.
- **Terminal & Secondary Children (`Hand`, `Foot`, `Head`, Fingers, Unmapped Descendants):** Because terminal joints have no single child bone direction, they **inherit their anatomical parent's $Q_{\text{pose\_align}}$** so wrists, ankles, and heads never bend backward relative to aligned arms/legs!
- **Dirty Node Sanitization:** When a target joint's default `node.rotation` diverges from `IBM^{-1}` and receives no animation delta, its clean `IBM^{-1}` local bind rotation is baked/restored on export.

### 5.3 N-to-M Chain Mapping & Swing-Twist Decomposition
- **Multi-bone Spine / Neck Chains:** For a source chain $(s_1, \dots, s_N)$ and target chain $(t_1, \dots, t_M)$:
  1. Compute total world delta across the source chain: $\Delta R_{\text{chain}}(t) = R_{\text{src}, s_N}(t) R_{\text{src}, s_N, \text{bind}}^{-1} \cdot (R_{\text{src}, \text{parent}(s_1)}(t) R_{\text{src}, \text{parent}(s_1), \text{bind}}^{-1})^{-1}$.
  2. Distribute total delta rotation across target joints $t_m$ via geodesic SLERP powers $w_m$ ($\sum w_m = 1$, proportional to segment length or uniform).
- **Missing Clavicles:** When source has a `Clavicle` and target does not, blend a configurable fraction (default `0.4`) of the clavicle's world swing into target `UpperArm`.
- **Twist / Roll Bones (Swing-Twist Factorization):** Given bone axis $\hat{u}$ and rotation quaternion $q = (\vec{v}, w)$:
  $$\vec{p} = (\vec{v} \cdot \hat{u})\hat{u}, \quad q_{\text{twist}} = \text{normalize}([\vec{p}, w]), \quad q_{\text{swing}} = q \cdot q_{\text{twist}}^{-1}$$
  If target has a `ForearmTwist` / `UpperArmTwist` child, assign fraction $\beta \in [0, 1]$ of longitudinal twist $q_{\text{twist}}$ to the twist helper and keep $(1 - \beta)$ + $q_{\text{swing}}$ on the parent joint.

---

## 6. Root Normalization, Contact-Aware 2-Bone IK & Curve Compression

### 6.1 Leg-Length Proportional Root Scaling & 3-Mode Root Motion (`P2A`)
Given source and target effective leg lengths $L_{\text{src}}, L_{\text{tgt}}$ (sum of Thigh + Shin segment lengths in metric world space), define $\alpha = L_{\text{tgt}} / L_{\text{src}}$ and canonical displacement $\Delta\vec{p}_{\text{canon}}(t) = Q_{\text{src, canon}} (\vec{p}_{\text{src, hips}}(t) - \vec{p}_{\text{src, hips, bind}})$:
- **`preserve`** *(default Python API)*: transfer scaled `XYZ` displacement $\alpha \cdot \Delta\vec{p}_{\text{canon}}(t)$ into target hips' parent frame.
- **`in_place`** *(default Web Studio loop preview)*: zero out horizontal `XZ` travel (`\Delta p_x = \Delta p_z = 0`) while keeping natural vertical `Y` hip bounce ($\alpha \cdot \Delta p_y(t)$) and standing ground alignment ($y_{\text{min, foot}} = 0$).
- **`bake_to_root`**: extract horizontal `XZ` displacement onto an outer `Root` node (when present) and keep `Y` bounce + sway on `Hips`.

### 6.2 Foot Contact Detection & Analytical 2-Bone IK
1. **Contact Signal:** On each source foot (ankle/toe), detect stance intervals where height $y(t) \le y_{\text{min}} + \epsilon_h$ and horizontal speed $\|\dot{\vec{p}}_{xz}(t)\| \le \epsilon_v$, smoothed with hysteresis and Hermite ease-in/out weights $w_c(t) \in [0, 1]$.
2. **Anchor Projection:** Capture target world ankle position at contact entry $t_{\text{enter}}$, clamp $y_{\text{anchor}} = \max(y_{\text{anchor}}, y_{\text{tgt, ankle, rest}})$ (no floor sinking), and blend smoothly between FK ankle position $\vec{p}_{\text{FK}}(t)$ and locked anchor $\vec{p}_{\text{anchor}}$ via $w_c(t)$.
3. **Analytical Law-of-Cosines Solver:** For Hip $H$, Knee $K$, Ankle $A$, limb lengths $l_1 = \|K - H\|, l_2 = \|A - K\|$, and target goal $G$:
   - Soft-clamp reach distance $d = \min(\|G - H\|, 0.999(l_1 + l_2))$ to avoid sudden straight-leg popping.
   - Compute interior hip/knee bend angles via Law of Cosines while preserving the original FK knee pole plane normal $(K - H) \times (A - K)$.

### 6.3 Error-Bounded SLERP Decimation (Ramer-Douglas-Peucker)
After resampling/baking IK at sample rate $f_s$ (e.g., 30 Hz or source native timestamps), prune redundant keyframes recursively using geodesic quaternion chord error:

$$\theta_{\text{err}}(t_i) = 2 \arccos\left( \min\left(1.0, |q(t_i) \cdot \text{SLERP}(q(t_a), q(t_b), u_i)|\right) \right)$$

Drop intermediate keyframe $t_i$ whenever $\max \theta_{\text{err}} \le \tau$ (default $\tau = 10^{-4}\text{ rad}$), keeping output `.glb` files compact and smooth.

---

## 7. Mandatory Stage 2 Mathematical Invariance Gates

No UI or release code ships until these automated proofs pass:
1. **GLB Round-Trip Integrity:** Loaded & repacked `.glb` passes strict schema/alignment checks (and Khronos validator) with `0` errors.
2. **Identity Invariance:** `retarget(A, A)` reproduces every joint's world transform across all frames within $\le 10^{-5}$ Frobenius norm.
3. **Local-Axis Permutation Invariance:** Applying arbitrary random $SO(3)$ rotations to every target bone's local coordinate frame (updating its `IBM` and child local transforms consistently) produces identical world-space animated vertex/joint motion!
4. **Scale Invariance:** Wrapping Source or Target in a `0.01` or `100.0` `Armature` parent node produces identical metric world-space motion.

---

## 8. Cleanroom Autodesk FBX Codec & `SCALE-A` Normalization (V1.2)

### 8.1 Binary (`7100–7700`) & ASCII (`7000+`) Container Support
`fbx_bin.py` decodes Binary FBX (32-bit `<III` record headers for `<7500` and 64-bit `<QQQ` record headers for `>=7500`, including `zlib`-compressed typed arrays) as well as ASCII FBX (including legacy ID-less `Model::Name` connection keys) into a uniform `FBXNode` AST, and serializes Binary FBX 7.4 with aligned 16-byte EOF footers.

### 8.2 FBX Transform Composition, `PreRotation` & Euler Order Unwrapping
Following the Autodesk FBX transform chain implemented in `fbx_reader.py` and `math3d.py`:
$$M_{\text{local}} = T \cdot R_{\text{off}} \cdot R_{\text{piv}} \cdot R_{\text{pre}} \cdot R_{\text{lcl}} \cdot R_{\text{post}}^{-1} \cdot R_{\text{piv}}^{-1} \cdot S_{\text{off}} \cdot S_{\text{piv}} \cdot S \cdot S_{\text{piv}}^{-1}$$
- Metric length factor: `unit_scale_m = UnitScaleFactor * 0.01` (`UnitScaleFactor = 1.0` default cm $\implies 0.01\,\text{m}$).
- All 6 FBX extrinsic Euler orders (`0=XYZ`, `1=XZY`, `2=YZX`, `3=YXZ`, `4=ZXY`, `5=ZYX`) convert cleanly between matrices/quaternions and unwrapped Euler curves (`mat3_to_euler_deg(..., unwrap=True)`).
- On pass-through FBX export (`pack_retargeted_fbx_passthrough`), solved world-space local bone rotations $R_{\text{full}}$ compensate original `PreRotation` and `PostRotation` via:
  $$R_{\text{curve}} = R_{\text{pre}}^T \cdot R_{\text{full}} \cdot R_{\text{post}}$$
- On cross-format `.glb -> .fbx` synthesis (`pack_glb_as_fbx`), glTF meters convert cleanly to FBX centimeters with valid `LimbNode` hierarchies, `Geometry`, `Material`, `Video`/`Texture`, `Skin`/`Cluster`, `BindPose`, and `AnimationCurveNode` tracks verified against Three.js `FBXLoader`.

### 8.3 Proportional IK & Export Height Normalization (`SCALE-A`)
When `normalize_scale=True` and target skeleton height lies outside `[0.5m, 3.0m]` (e.g., `150m` unscaled characters or `0.15m` miniature rigs), export scale multiplier $s = 1.75 / h_{\text{tgt}}$ normalizes output geometry, IBMs, rest translations, and hip translation curves to `1.75m`. Foot-contact velocity floors scale with `leg_length_m` (`0.06 * leg_length_m`) and RDP translation chord tolerances scale with `max(1.0, height_m / 1.75)` regardless of whether export normalization is enabled or disabled.

