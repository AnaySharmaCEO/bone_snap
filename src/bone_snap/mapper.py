"""Multi-signal structural, geometric, lexical, and VRM humanoid auto-mapper."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from .codec import GLBDocument
from .errors import LowConfidenceMappingError
from .skeleton import inspect_glb_bytes
from .types import (
    REQUIRED_CORE_SLOTS,
    BoneMappingEntry,
    CanonicalBone,
    DiagnosticMessage,
    JointNode,
    MappingCandidate,
    MappingPlan,
    RetargetConfig,
    RetargetReport,
    Skeleton,
)

# Canonical anatomical region tags used to prevent cross-limb assignments
REGION_TORSO = "torso"
REGION_LEFT_ARM = "left_arm"
REGION_RIGHT_ARM = "right_arm"
REGION_LEFT_LEG = "left_leg"
REGION_RIGHT_LEG = "right_leg"
REGION_PROP = "prop"

_SLOT_REGION: dict[CanonicalBone, str] = {}
for _b in CanonicalBone:
    if _b.value.startswith("left_") and any(
        k in _b.value for k in ("clavicle", "arm", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky")
    ):
        _SLOT_REGION[_b] = REGION_LEFT_ARM
    elif _b.value.startswith("right_") and any(
        k in _b.value for k in ("clavicle", "arm", "forearm", "hand", "thumb", "index", "middle", "ring", "pinky")
    ):
        _SLOT_REGION[_b] = REGION_RIGHT_ARM
    elif _b.value.startswith("left_"):
        _SLOT_REGION[_b] = REGION_LEFT_LEG
    elif _b.value.startswith("right_"):
        _SLOT_REGION[_b] = REGION_RIGHT_LEG
    else:
        _SLOT_REGION[_b] = REGION_TORSO

_VRM_TO_CANONICAL: dict[str, CanonicalBone] = {
    "hips": CanonicalBone.HIPS,
    "spine": CanonicalBone.SPINE,
    "chest": CanonicalBone.CHEST,
    "upperchest": CanonicalBone.UPPER_CHEST,
    "neck": CanonicalBone.NECK,
    "head": CanonicalBone.HEAD,
    "leftshoulder": CanonicalBone.LEFT_CLAVICLE,
    "leftupperarm": CanonicalBone.LEFT_UPPER_ARM,
    "leftlowerarm": CanonicalBone.LEFT_FOREARM,
    "lefthand": CanonicalBone.LEFT_HAND,
    "rightshoulder": CanonicalBone.RIGHT_CLAVICLE,
    "rightupperarm": CanonicalBone.RIGHT_UPPER_ARM,
    "rightlowerarm": CanonicalBone.RIGHT_FOREARM,
    "righthand": CanonicalBone.RIGHT_HAND,
    "leftupperleg": CanonicalBone.LEFT_THIGH,
    "leftlowerleg": CanonicalBone.LEFT_SHIN,
    "leftfoot": CanonicalBone.LEFT_FOOT,
    "lefttoes": CanonicalBone.LEFT_TOES,
    "rightupperleg": CanonicalBone.RIGHT_THIGH,
    "rightlowerleg": CanonicalBone.RIGHT_SHIN,
    "rightfoot": CanonicalBone.RIGHT_FOOT,
    "righttoes": CanonicalBone.RIGHT_TOES,
}

for _side in ("left", "right"):
    for _finger in ("thumb", "index", "middle", "ring", "pinky"):
        _vrm_f = "little" if _finger == "pinky" else _finger
        for _idx, _vrm_seg in enumerate(("proximal", "intermediate", "distal"), start=1):
            _VRM_TO_CANONICAL[f"{_side}{_vrm_f}{_vrm_seg}"] = CanonicalBone(f"{_side}_{_finger}_{_idx}")


def linear_sum_assignment(cost_matrix: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Solve rectangular minimum-cost assignment in pure NumPy (O(n^3) Jonker-Volgenant).

    Returns ``(row_ind, col_ind)`` matching SciPy's ``linear_sum_assignment`` signature.
    """
    cost = np.asarray(cost_matrix, dtype=np.float64)
    if cost.ndim != 2:
        raise ValueError("cost_matrix must be 2D")
    n_rows, n_cols = cost.shape
    if n_rows == 0 or n_cols == 0:
        return np.empty(0, dtype=np.int64), np.empty(0, dtype=np.int64)

    transposed = n_rows > n_cols
    if transposed:
        cost = cost.T
        n_rows, n_cols = cost.shape

    # Replace non-finite entries with huge finite cost so dual updates stay bounded
    finite_mask = np.isfinite(cost)
    max_abs = float(np.max(np.abs(cost[finite_mask]))) if np.any(finite_mask) else 1.0
    big = max(1e9, max_abs * 1e4)
    work = np.where(finite_mask, cost, big)

    u = np.zeros(n_rows + 1, dtype=np.float64)
    v = np.zeros(n_cols + 1, dtype=np.float64)
    p = np.zeros(n_cols + 1, dtype=np.int64)
    way = np.zeros(n_cols + 1, dtype=np.int64)

    for i in range(1, n_rows + 1):
        p[0] = i
        j0 = 0
        minv = np.full(n_cols + 1, np.inf, dtype=np.float64)
        used = np.zeros(n_cols + 1, dtype=bool)
        while True:
            used[j0] = True
            i0 = int(p[j0])
            unused_idx = np.flatnonzero(~used[1:]) + 1
            cur = work[i0 - 1, unused_idx - 1] - u[i0] - v[unused_idx]
            better = cur < minv[unused_idx]
            if np.any(better):
                b_cols = unused_idx[better]
                minv[b_cols] = cur[better]
                way[b_cols] = j0

            best_pos = int(np.argmin(minv[unused_idx]))
            j1 = int(unused_idx[best_pos])
            delta = float(minv[j1])

            used_cols = np.flatnonzero(used)
            u[p[used_cols]] += delta
            v[used_cols] -= delta
            minv[unused_idx] -= delta
            j0 = j1
            if p[j0] == 0:
                break

        while True:
            j1 = int(way[j0])
            p[j0] = p[j1]
            j0 = j1
            if j0 == 0:
                break

    assigned_cols = np.empty(n_rows, dtype=np.int64)
    for j in range(1, n_cols + 1):
        if p[j] > 0:
            assigned_cols[p[j] - 1] = j - 1

    rows = np.arange(n_rows, dtype=np.int64)
    if transposed:
        order = np.argsort(assigned_cols)
        return assigned_cols[order], rows[order]
    return rows, assigned_cols


@dataclass
class _AnalyzedSkeleton:
    skeleton: Skeleton
    joints_by_node: dict[int, JointNode]
    parent_j: dict[int, int | None]
    children_j: dict[int, list[int]]
    slot_scores: dict[int, dict[CanonicalBone, float]]
    slot_to_node: dict[CanonicalBone, int]
    region_of: dict[int, str]
    is_humanoid_valid: bool
    anchors: dict[str, int | None] = field(default_factory=dict)


def _extract_vrm_human_bones(doc: GLBDocument) -> dict[int, CanonicalBone]:
    """Extract official VRM 1.0 (`VRMC_vrm`) or VRM 0.x (`VRM`) humanoid bone table."""
    ext = doc.json_doc.get("extensions", {})
    out: dict[int, CanonicalBone] = {}

    vrm1 = ext.get("VRMC_vrm", {}).get("humanoid", {}).get("humanBones", {})
    if isinstance(vrm1, dict):
        for vrm_name, info in vrm1.items():
            if isinstance(info, dict) and "node" in info:
                slot = _VRM_TO_CANONICAL.get(vrm_name.lower())
                if slot is not None:
                    out[int(info["node"])] = slot

    vrm0 = ext.get("VRM", {}).get("humanoid", {}).get("humanBones", [])
    if isinstance(vrm0, list):
        for item in vrm0:
            if isinstance(item, dict) and "bone" in item and "node" in item:
                slot = _VRM_TO_CANONICAL.get(str(item["bone"]).lower())
                if slot is not None:
                    out[int(item["node"])] = slot
    return out


_PREFIX_RE = re.compile(
    r"^(mixamorig\d*:|bip\d+\s+|def-|org-|mch-|j_bip_[clr]_|cc_base_|valvebiped\.|character\d*_?)",
    re.IGNORECASE,
)


def _tokenize_bone_name(name: str) -> tuple[str, str | None, list[str]]:
    """Return (cleaned_lower, side 'left'|'right'|None, tokens)."""
    cleaned = _PREFIX_RE.sub("", name.strip())
    low = cleaned.lower()
    raw_low = name.lower()

    side: str | None = None
    if (
        re.search(r"(^|[_\-.\s:])l($|[_\-.\s:])", raw_low)
        or "left" in raw_low
        or "_l_" in raw_low
        or raw_low.endswith((".l", "_l", "-l"))
    ):
        side = "left"
    elif (
        re.search(r"(^|[_\-.\s:])r($|[_\-.\s:])", raw_low)
        or "right" in raw_low
        or "_r_" in raw_low
        or raw_low.endswith((".r", "_r", "-r"))
    ):
        side = "right"

    # Split camelCase + separators
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", cleaned)
    tokens = [t for t in re.split(r"[^a-zA-Z0-9]+", spaced.lower()) if t]
    tokens = [
        t
        for t in tokens
        if t not in ("l", "r", "left", "right", "j", "bip", "c", "mixamorig", "def", "org")
    ]
    return low, side, tokens


def _lexical_slot_scores(name: str) -> dict[CanonicalBone, float]:
    """Score how strongly a joint name matches CanonicalBone slots (0..1)."""
    low, side, tokens = _tokenize_bone_name(name)
    joined = "".join(tokens)
    scores: dict[CanonicalBone, float] = {}

    if not tokens or re.fullmatch(r"(bone|joint|node)\d*", joined):
        return scores

    is_twist = any(tok in tokens for tok in ("twist", "roll"))

    # Torso & head
    if joined in ("hips", "pelvis", "hip", "rootmotion", "cog") or ("pelvis" in tokens or "hips" in tokens):
        scores[CanonicalBone.HIPS] = 1.0
    elif "neck" in tokens:
        scores[CanonicalBone.NECK] = 1.0
    elif "head" in tokens and not any(x in tokens for x in ("top", "end", "eye", "jaw")):
        scores[CanonicalBone.HEAD] = 1.0
    elif "upperchest" in joined or ("upper" in tokens and "chest" in tokens):
        scores[CanonicalBone.UPPER_CHEST] = 0.98
        scores[CanonicalBone.SPINE_2] = 0.75
    elif "chest" in tokens:
        scores[CanonicalBone.CHEST] = 0.95
        scores[CanonicalBone.SPINE_2] = 0.85
        scores[CanonicalBone.SPINE_1] = 0.6
    elif "spine" in tokens:
        if "2" in tokens or "03" in tokens or "3" in tokens:
            scores[CanonicalBone.SPINE_2] = 0.96
            scores[CanonicalBone.CHEST] = 0.7
        elif "1" in tokens or "02" in tokens:
            scores[CanonicalBone.SPINE_1] = 0.96
        else:
            scores[CanonicalBone.SPINE] = 0.96

    if side is None:
        return scores

    def s_bone(suffix: str) -> CanonicalBone:
        return CanonicalBone(f"{side}_{suffix}")

    # Clavicle / Arm / Hand
    if any(k in tokens for k in ("clavicle", "collar")) or (
        "shoulder" in tokens and "upper" not in tokens and "arm" not in tokens
    ):
        scores[s_bone("clavicle")] = 0.98
    elif any(k in joined for k in ("upperarm", "uparm")) or (
        "arm" in tokens and not any(k in tokens for k in ("fore", "lower", "low", "hand"))
    ):
        scores[s_bone("upper_arm_twist" if is_twist else "upper_arm")] = 0.98
    elif any(k in joined for k in ("forearm", "lowerarm", "lowarm")):
        scores[s_bone("forearm_twist" if is_twist else "forearm")] = 0.98
    elif "hand" in tokens or "wrist" in tokens:
        if not any(f in tokens for f in ("thumb", "index", "middle", "ring", "pinky", "little")):
            scores[s_bone("hand")] = 0.96

    # Legs
    elif any(k in joined for k in ("upleg", "upperleg", "thigh")):
        scores[s_bone("thigh_twist" if is_twist else "thigh")] = 0.98
    elif any(k in joined for k in ("lowerleg", "lowleg", "shin", "calf")) or (
        "leg" in tokens and "up" not in tokens and "upper" not in tokens
    ):
        scores[s_bone("shin_twist" if is_twist else "shin")] = 0.98
    elif "foot" in tokens or "ankle" in tokens:
        scores[s_bone("foot")] = 0.98
    elif "toe" in tokens or "toes" in tokens or "toebase" in joined or "ball" in tokens:
        scores[s_bone("toes")] = 0.96

    # Fingers
    for finger_name, aliases in (
        ("thumb", ("thumb",)),
        ("index", ("index",)),
        ("middle", ("middle",)),
        ("ring", ("ring",)),
        ("pinky", ("pinky", "little")),
    ):
        if any(a in tokens for a in aliases):
            seg = 1
            if "2" in tokens or "02" in tokens or "intermediate" in tokens:
                seg = 2
            elif "3" in tokens or "03" in tokens or "distal" in tokens:
                seg = 3
            scores[s_bone(f"{finger_name}_{seg}")] = 0.92
            break

    _ = low
    return scores


def _build_joint_tree(skeleton: Skeleton) -> tuple[dict[int, int | None], dict[int, list[int]]]:
    """Restrict full scene graph down to Skeleton's joint subset."""
    joint_set = set(skeleton.joint_by_node.keys())
    parent_j: dict[int, int | None] = {}
    children_j: dict[int, list[int]] = {j.node_index: [] for j in skeleton.joints}

    for j in skeleton.joints:
        curr = j.parent_index
        while curr is not None and curr not in joint_set:
            # Walk up through unskinned inline spacers if needed
            curr_j = skeleton.joint_by_node.get(curr)
            curr = curr_j.parent_index if curr_j else None
        parent_j[j.node_index] = curr
        if curr is not None:
            children_j[curr].append(j.node_index)
    return parent_j, children_j


def _collect_subtree(root: int, children_j: dict[int, list[int]]) -> list[int]:
    out: list[int] = []
    stack = [root]
    while stack:
        curr = stack.pop()
        out.append(curr)
        stack.extend(reversed(children_j[curr]))
    return out


def _structural_anchor_analysis(
    skeleton: Skeleton,
    parent_j: dict[int, int | None],
    children_j: dict[int, list[int]],
) -> tuple[dict[int, dict[CanonicalBone, float]], dict[int, str], dict[str, int | None], bool]:
    """Analyze skeletal topology & canonical geometry without relying on bone names."""
    by_idx = skeleton.joint_by_node
    slot_scores: dict[int, dict[CanonicalBone, float]] = {j.node_index: {} for j in skeleton.joints}
    region_of: dict[int, str] = {j.node_index: REGION_PROP for j in skeleton.joints}

    def add_score(node: int, slot: CanonicalBone, val: float) -> None:
        slot_scores[node][slot] = max(slot_scores[node].get(slot, 0.0), float(val))

    if len(skeleton.joints) < 10 or skeleton.height_m < 0.05:
        return slot_scores, region_of, {"hips": None, "chest": None}, False

    # 1. Locate Hips (lowest fork having 2 downward leg branches and 1 upward spine branch)
    hips_node: int | None = None
    best_hips_score = -1.0

    for j in skeleton.joints:
        ch = children_j[j.node_index]
        if len(ch) < 3:
            continue
        down_left: list[int] = []
        down_right: list[int] = []
        up_spine: list[int] = []

        for c in ch:
            sub = _collect_subtree(c, children_j)
            pts = np.array([by_idx[n].canonical_pos for n in sub], dtype=np.float64)
            min_y = float(np.min(pts[:, 1]))
            max_y = float(np.max(pts[:, 1]))
            mean_x = float(np.mean(pts[:, 0]))
            # Leg subtree reaches floor (min_y < 0.45m) and stays below torso chest (max_y < 1.25m)
            if min_y < 0.48 and max_y < float(j.canonical_pos[1]) + 0.15:
                if mean_x > 0.02:
                    down_left.append(c)
                elif mean_x < -0.02:
                    down_right.append(c)
            # Spine subtree rises significantly upward toward head
            elif max_y > float(j.canonical_pos[1]) + 0.45:
                up_spine.append(c)

        if len(down_left) >= 1 and len(down_right) >= 1 and len(up_spine) >= 1:
            # Prefer the lowest centered pelvic fork around 0.6..1.2m canonical height
            y_c = float(j.canonical_pos[1])
            center_pen = abs(float(j.canonical_pos[0]))
            score = 2.0 - 0.5 * abs(y_c - 0.95) - center_pen
            if score > best_hips_score:
                best_hips_score = score
                hips_node = j.node_index

    if hips_node is None:
        return slot_scores, region_of, {"hips": None, "chest": None}, False

    add_score(hips_node, CanonicalBone.HIPS, 0.95)
    region_of[hips_node] = REGION_TORSO

    # Mark any ancestor above Hips (e.g., outer Root) as torso root helper (unmapped to Hips!)
    anc = parent_j.get(hips_node)
    while anc is not None:
        region_of[anc] = REGION_TORSO
        anc = parent_j.get(anc)

    # 2. Classify the 3 primary branches out of Hips: Left Leg, Right Leg, Spine Trunk
    hips_children = children_j[hips_node]
    leg_roots: dict[str, int] = {}
    spine_root: int | None = None
    best_spine_max_y = -1.0

    for c in hips_children:
        sub = _collect_subtree(c, children_j)
        pts = np.array([by_idx[n].canonical_pos for n in sub], dtype=np.float64)
        min_y = float(np.min(pts[:, 1]))
        max_y = float(np.max(pts[:, 1]))
        mean_x = float(np.mean(pts[:, 0]))
        if min_y < 0.48 and max_y < float(by_idx[hips_node].canonical_pos[1]) + 0.15:
            if mean_x > 0.02 and REGION_LEFT_LEG not in leg_roots:
                leg_roots[REGION_LEFT_LEG] = c
            elif mean_x < -0.02 and REGION_RIGHT_LEG not in leg_roots:
                leg_roots[REGION_RIGHT_LEG] = c
        elif max_y > best_spine_max_y:
            best_spine_max_y = max_y
            spine_root = c

    if REGION_LEFT_LEG not in leg_roots or REGION_RIGHT_LEG not in leg_roots or spine_root is None:
        return slot_scores, region_of, {"hips": hips_node, "chest": None}, False

    # 3. Walk each leg chain down its primary path to floor
    def walk_primary_chain(start: int, goal_fn) -> list[int]:
        chain = [start]
        curr = start
        while children_j[curr]:
            best_c = max(
                children_j[curr],
                key=lambda ch_i: goal_fn(_collect_subtree(ch_i, children_j)),
            )
            chain.append(best_c)
            curr = best_c
        return chain

    for side, reg in (("left", REGION_LEFT_LEG), ("right", REGION_RIGHT_LEG)):
        leg_sub = _collect_subtree(leg_roots[reg], children_j)
        for n in leg_sub:
            region_of[n] = reg

        chain = walk_primary_chain(
            leg_roots[reg],
            lambda sub: (-min(float(by_idx[n].canonical_pos[1]) for n in sub), len(sub)),
        )
        # Assign Thigh -> Shin -> Foot -> Toes (with optional twist detection if >4 segments)
        if len(chain) >= 3:
            add_score(chain[0], CanonicalBone(f"{side}_thigh"), 0.90)
            # If 5+ bones, check for mid-segment collinear twist helpers; otherwise standard 3..4
            if len(chain) == 3:
                add_score(chain[1], CanonicalBone(f"{side}_shin"), 0.90)
                add_score(chain[2], CanonicalBone(f"{side}_foot"), 0.90)
            elif len(chain) == 4:
                add_score(chain[1], CanonicalBone(f"{side}_shin"), 0.90)
                add_score(chain[2], CanonicalBone(f"{side}_foot"), 0.90)
                add_score(chain[3], CanonicalBone(f"{side}_toes"), 0.88)
            else:
                # Pick ankle/foot as node closest to floor bend before forward toe tip
                ys = [float(by_idx[n].canonical_pos[1]) for n in chain]
                foot_pos_idx = min(range(2, len(chain) - 1), key=lambda k: ys[k])
                add_score(chain[foot_pos_idx], CanonicalBone(f"{side}_foot"), 0.85)
                add_score(chain[-1], CanonicalBone(f"{side}_toes"), 0.80)
                add_score(chain[1], CanonicalBone(f"{side}_shin"), 0.82)

    # 4. Walk upward along Spine Trunk to locate Chest Fork (branching into L arm + R arm + Neck/Head)
    spine_chain: list[int] = []
    chest_node: int | None = None
    left_arm_root: int | None = None
    right_arm_root: int | None = None
    neck_head_root: int | None = None

    curr: int | None = spine_root
    while curr is not None:
        spine_chain.append(curr)
        region_of[curr] = REGION_TORSO
        ch = children_j[curr]
        if len(ch) >= 3:
            cand_l: list[tuple[float, int]] = []
            cand_r: list[tuple[float, int]] = []
            cand_up: list[tuple[float, int]] = []
            for c in ch:
                sub = _collect_subtree(c, children_j)
                pts = np.array([by_idx[n].canonical_pos for n in sub], dtype=np.float64)
                max_x = float(np.max(pts[:, 0]))
                min_x = float(np.min(pts[:, 0]))
                max_y = float(np.max(pts[:, 1]))
                span_x = max_x - min_x
                mean_x = float(np.mean(pts[:, 0]))
                if mean_x > 0.12 and max_x > 0.25 and span_x > 0.15:
                    cand_l.append((max_x, c))
                elif mean_x < -0.12 and min_x < -0.25 and span_x > 0.15:
                    cand_r.append((-min_x, c))
                elif abs(mean_x) < 0.12 and max_y > float(by_idx[curr].canonical_pos[1]) + 0.12:
                    cand_up.append((max_y, c))

            if cand_l and cand_r and cand_up:
                chest_node = curr
                left_arm_root = max(cand_l)[1]
                right_arm_root = max(cand_r)[1]
                neck_head_root = max(cand_up)[1]
                break

        # Continue upward along central highest child
        if not ch:
            break
        curr = max(
            ch,
            key=lambda c: max(float(by_idx[n].canonical_pos[1]) for n in _collect_subtree(c, children_j)),
        )

    if chest_node is None or left_arm_root is None or right_arm_root is None or neck_head_root is None:
        return slot_scores, region_of, {"hips": hips_node, "chest": chest_node}, False

    # Assign spine slots along spine_chain (1, 2, or 3+ nodes)
    if len(spine_chain) == 1:
        add_score(spine_chain[0], CanonicalBone.SPINE, 0.90)
        add_score(spine_chain[0], CanonicalBone.CHEST, 0.65)
    elif len(spine_chain) == 2:
        add_score(spine_chain[0], CanonicalBone.SPINE, 0.92)
        add_score(spine_chain[1], CanonicalBone.SPINE_1, 0.88)
        add_score(spine_chain[1], CanonicalBone.CHEST, 0.80)
    else:
        add_score(spine_chain[0], CanonicalBone.SPINE, 0.92)
        add_score(spine_chain[1], CanonicalBone.SPINE_1, 0.90)
        add_score(spine_chain[-1], CanonicalBone.SPINE_2, 0.88)
        add_score(spine_chain[-1], CanonicalBone.CHEST, 0.85)
        if len(spine_chain) >= 4:
            add_score(spine_chain[-1], CanonicalBone.UPPER_CHEST, 0.82)

    # 5. Walk Neck/Head chain above Chest
    head_chain = walk_primary_chain(
        neck_head_root,
        lambda sub: (max(float(by_idx[n].canonical_pos[1]) for n in sub), -len(sub)),
    )
    # Trim decorative hair/ponytail nodes that drop back down or extend strongly in Z after peak height
    peak_idx = int(np.argmax([float(by_idx[n].canonical_pos[1]) for n in head_chain]))
    head_chain = head_chain[: peak_idx + 1]
    for n in _collect_subtree(neck_head_root, children_j):
        if n in head_chain:
            region_of[n] = REGION_TORSO
        else:
            region_of[n] = REGION_PROP

    if len(head_chain) == 1:
        add_score(head_chain[0], CanonicalBone.HEAD, 0.90)
    else:
        add_score(head_chain[0], CanonicalBone.NECK, 0.92)
        add_score(head_chain[-1], CanonicalBone.HEAD, 0.94)

    # 6. Walk Left & Right Arm chains (distinguishing Clavicle vs Inline Twist Bone by geometry!)
    for side, arm_root, reg in (
        ("left", left_arm_root, REGION_LEFT_ARM),
        ("right", right_arm_root, REGION_RIGHT_ARM),
    ):
        arm_sub = _collect_subtree(arm_root, children_j)
        for n in arm_sub:
            region_of[n] = reg

        # Primary arm trunk picks longest outward segment chain, ignoring short finger leaves at wrist
        def _arm_branch_score(sub: list[int]) -> tuple[float, int]:
            pts = np.array([by_idx[n].canonical_pos for n in sub], dtype=np.float64)
            reach = float(np.max(np.abs(pts[:, 0]))) if side == "left" else float(np.max(-pts[:, 0]))
            return (reach, len(sub))

        arm_chain = walk_primary_chain(arm_root, _arm_branch_score)

        # Arm ends once outward |x| stops advancing (catches perpendicular props/weapons off hand)
        hand_end_idx = len(arm_chain) - 1
        while hand_end_idx >= 3:
            p_prev = by_idx[arm_chain[hand_end_idx - 1]].canonical_pos
            p_curr = by_idx[arm_chain[hand_end_idx]].canonical_pos
            dx_out = (p_curr[0] - p_prev[0]) if side == "left" else (p_prev[0] - p_curr[0])
            seg_len = float(np.linalg.norm(p_curr - p_prev))
            prev_seg = float(np.linalg.norm(p_prev - by_idx[arm_chain[hand_end_idx - 2]].canonical_pos))
            is_finger = seg_len < 0.095 and prev_seg < 0.095
            is_perp_prop = dx_out < 0.02 and seg_len > 0.15
            if is_finger or is_perp_prop:
                hand_end_idx -= 1
            else:
                break

        arm_body = arm_chain[: hand_end_idx + 1]
        for prop_n in arm_chain[hand_end_idx + 1 :]:
            region_of[prop_n] = REGION_PROP
        arm_segs = [
            float(np.linalg.norm(by_idx[arm_body[k + 1]].canonical_pos - by_idx[arm_body[k]].canonical_pos))
            for k in range(len(arm_body) - 1)
        ]

        # Check whether arm_body[0] is a clavicle inside the chest (|x| < 0.13) vs direct shoulder (>= 0.13)
        root_x = abs(float(by_idx[arm_body[0]].canonical_pos[0]))
        has_clavicle = len(arm_body) >= 4 and root_x < 0.135 and arm_segs[0] < 0.18

        idx_cursor = 0
        if has_clavicle:
            add_score(arm_body[0], CanonicalBone(f"{side}_clavicle"), 0.90)
            idx_cursor = 1

        rem = arm_body[idx_cursor:]
        rem_segs = arm_segs[idx_cursor:]
        if len(rem) == 3:
            add_score(rem[0], CanonicalBone(f"{side}_upper_arm"), 0.92)
            add_score(rem[1], CanonicalBone(f"{side}_forearm"), 0.92)
            add_score(rem[2], CanonicalBone(f"{side}_hand"), 0.92)
        elif len(rem) == 4:
            # 4 remaining nodes without clavicle -> inline twist helper!
            # Check whether upper arm (seg0 vs seg1) or forearm (seg1 vs seg2) is split into ~equal halves
            add_score(rem[0], CanonicalBone(f"{side}_upper_arm"), 0.90)
            add_score(rem[-1], CanonicalBone(f"{side}_hand"), 0.90)
            if len(rem_segs) >= 3 and rem_segs[0] > (rem_segs[1] + rem_segs[2]) * 0.75:
                # Forearm split into forearm -> forearm_twist -> hand
                add_score(rem[1], CanonicalBone(f"{side}_forearm"), 0.88)
                add_score(rem[2], CanonicalBone(f"{side}_forearm_twist"), 0.86)
            else:
                add_score(rem[1], CanonicalBone(f"{side}_upper_arm_twist"), 0.84)
                add_score(rem[2], CanonicalBone(f"{side}_forearm"), 0.86)
        elif len(rem) >= 2:
            add_score(rem[0], CanonicalBone(f"{side}_upper_arm"), 0.85)
            add_score(rem[1], CanonicalBone(f"{side}_forearm"), 0.82)
            if len(rem) >= 3:
                add_score(rem[-1], CanonicalBone(f"{side}_hand"), 0.82)

        # Also detect sibling-leaf twist helpers off upper_arm or forearm
        for node_i in arm_body[:-1]:
            for ch_i in children_j[node_i]:
                if ch_i not in arm_body and not children_j[ch_i]:
                    dist = float(np.linalg.norm(by_idx[ch_i].canonical_pos - by_idx[node_i].canonical_pos))
                    if dist < 0.22:
                        if slot_scores[node_i].get(CanonicalBone(f"{side}_forearm"), 0.0) > 0.7:
                            add_score(ch_i, CanonicalBone(f"{side}_forearm_twist"), 0.80)
                        elif slot_scores[node_i].get(CanonicalBone(f"{side}_upper_arm"), 0.0) > 0.7:
                            add_score(ch_i, CanonicalBone(f"{side}_upper_arm_twist"), 0.80)

    return slot_scores, region_of, {"hips": hips_node, "chest": chest_node}, True


def _analyze_skeleton(doc: GLBDocument, skeleton: Skeleton) -> _AnalyzedSkeleton:
    parent_j, children_j = _build_joint_tree(skeleton)
    vrm_map = _extract_vrm_human_bones(doc)
    struct_scores, region_of, anchors, is_humanoid_valid = _structural_anchor_analysis(
        skeleton, parent_j, children_j
    )

    combined: dict[int, dict[CanonicalBone, float]] = {}
    slot_to_node: dict[CanonicalBone, int] = {}

    for j in skeleton.joints:
        idx = j.node_index
        lex = _lexical_slot_scores(j.name)
        st = struct_scores.get(idx, {})
        merged: dict[CanonicalBone, float] = {}

        if idx in vrm_map:
            merged[vrm_map[idx]] = 1.0
            region_of[idx] = _SLOT_REGION[vrm_map[idx]]

        all_slots = set(lex.keys()) | set(st.keys())
        for slot in all_slots:
            l_val = lex.get(slot, 0.0)
            s_val = st.get(slot, 0.0)
            if lex:
                # Blend lexical + structural when names exist (with structural safety weighting)
                val = 0.62 * l_val + 0.38 * s_val if s_val > 0.0 else 0.78 * l_val
                if l_val > 0.8 and s_val > 0.7:
                    val = min(1.0, 0.6 * l_val + 0.4 * s_val + 0.05)
            else:
                val = s_val
            merged[slot] = max(merged.get(slot, 0.0), val)

        # Refine region using high-confidence lexical/VRM signal if structural marked prop
        if region_of.get(idx, REGION_PROP) == REGION_PROP and merged:
            best_slot, best_val = max(merged.items(), key=lambda kv: kv[1])
            if best_val >= 0.75:
                region_of[idx] = _SLOT_REGION[best_slot]

        combined[idx] = merged

    # Pick unique top-scoring node per CanonicalBone slot for direct canonical anchors
    for slot in CanonicalBone:
        best_n = None
        best_v = 0.45
        for j in skeleton.joints:
            v = combined[j.node_index].get(slot, 0.0)
            if v > best_v:
                best_v = v
                best_n = j.node_index
        if best_n is not None:
            slot_to_node[slot] = best_n

    return _AnalyzedSkeleton(
        skeleton=skeleton,
        joints_by_node=skeleton.joint_by_node,
        parent_j=parent_j,
        children_j=children_j,
        slot_scores=combined,
        slot_to_node=slot_to_node,
        region_of=region_of,
        is_humanoid_valid=is_humanoid_valid or (
            sum(1 for s in REQUIRED_CORE_SLOTS if s in slot_to_node) >= 12
        ),
        anchors=anchors,
    )


def _best_slot_for_joint(scores: dict[CanonicalBone, float]) -> CanonicalBone | None:
    if not scores:
        return None
    best_s, best_v = max(scores.items(), key=lambda kv: kv[1])
    return best_s if best_v >= 0.40 else None


def _pair_similarity(
    t_joint: JointNode,
    s_joint: JointNode,
    t_ana: _AnalyzedSkeleton,
    s_ana: _AnalyzedSkeleton,
) -> float:
    """Compute multi-signal correspondence score in [0, 1] between target and source joint."""
    t_reg = t_ana.region_of.get(t_joint.node_index, REGION_PROP)
    s_reg = s_ana.region_of.get(s_joint.node_index, REGION_PROP)
    if t_reg != s_reg or t_reg == REGION_PROP:
        return 0.0

    t_sc = t_ana.slot_scores.get(t_joint.node_index, {})
    s_sc = s_ana.slot_scores.get(s_joint.node_index, {})
    common_slots = set(t_sc.keys()) & set(s_sc.keys())
    slot_sim = max((min(t_sc[sl], s_sc[sl]) for sl in common_slots), default=0.0)

    # Prevent confident mismatched canonical roles (e.g. upper_arm vs clavicle) from pairing via geometry
    t_best = _best_slot_for_joint(t_sc)
    s_best = _best_slot_for_joint(s_sc)
    if (
        t_best is not None
        and s_best is not None
        and t_best != s_best
        and t_sc[t_best] >= 0.70
        and s_sc[s_best] >= 0.70
        and slot_sim < 0.45
    ):
        return 0.05

    # Canonical body space spatial proximity (both rigs normalized to 1.8m upright +Z forward)
    dist = float(np.linalg.norm(t_joint.canonical_pos - s_joint.canonical_pos))
    geom_sim = float(np.exp(-(dist * dist) / 0.14))

    # Normalized token overlap bonus
    _, t_side, t_tok = _tokenize_bone_name(t_joint.name)
    _, s_side, s_tok = _tokenize_bone_name(s_joint.name)
    lex_bonus = 0.0
    if t_tok and s_tok and (t_side == s_side):
        inter = len(set(t_tok) & set(s_tok))
        union = len(set(t_tok) | set(s_tok))
        if union > 0:
            lex_bonus = inter / union

    if slot_sim > 0.0:
        blended = 0.80 * slot_sim + 0.12 * geom_sim + 0.08 * lex_bonus
        return float(np.clip(max(blended, 0.90 * slot_sim), 0.0, 1.0))
    return float(np.clip(0.55 * geom_sim + 0.35 * lex_bonus, 0.0, 0.65))


def compute_mapping_plan(
    src_doc: GLBDocument,
    src_skel: Skeleton,
    tgt_doc: GLBDocument,
    tgt_skel: Skeleton,
    config: RetargetConfig | None = None,
) -> MappingPlan:
    """Compute full automated bone MappingPlan between parsed Source and Target skeletons."""
    cfg = config or RetargetConfig()
    s_ana = _analyze_skeleton(src_doc, src_skel)
    t_ana = _analyze_skeleton(tgt_doc, tgt_skel)

    t_joints = tgt_skel.joints
    s_joints = src_skel.joints
    n_t, n_s = len(t_joints), len(s_joints)

    sim_matrix = np.zeros((n_t, n_s), dtype=np.float64)
    for ti, tj in enumerate(t_joints):
        for si, sj in enumerate(s_joints):
            sim_matrix[ti, si] = _pair_similarity(tj, sj, t_ana, s_ana)

    # Solve region-by-region open-set Hungarian assignment (dummy slack lets unmatched
    # twist/clavicle joints remain unmapped instead of shifting neighboring chain bones)
    min_accept_sim = 0.30
    unmapped_slack_cost = 1.0 - min_accept_sim
    assigned_src_for_tgt: dict[int, int] = {}
    for region in (REGION_TORSO, REGION_LEFT_ARM, REGION_RIGHT_ARM, REGION_LEFT_LEG, REGION_RIGHT_LEG):
        t_indices = [ti for ti, tj in enumerate(t_joints) if t_ana.region_of.get(tj.node_index) == region]
        s_indices = [si for si, sj in enumerate(s_joints) if s_ana.region_of.get(sj.node_index) == region]
        if not t_indices or not s_indices:
            continue
        sub_sim = sim_matrix[np.ix_(t_indices, s_indices)]
        n_rt, n_rs = sub_sim.shape
        real_cost = np.where(sub_sim >= min_accept_sim, 1.0 - sub_sim, 1e5)
        slack_cost = np.full((n_rt, n_rt), unmapped_slack_cost, dtype=np.float64)
        padded_cost = np.hstack([real_cost, slack_cost])
        r_ind, c_ind = linear_sum_assignment(padded_cost)
        for r, c in zip(r_ind, c_ind):
            if c < n_rs and sub_sim[r, c] >= min_accept_sim:
                assigned_src_for_tgt[t_indices[r]] = s_indices[c]

    entries: list[BoneMappingEntry] = []
    mapped_src_nodes: set[int] = set()
    source_name_to_node = {sj.name: sj.node_index for sj in s_joints}

    for ti, tj in enumerate(t_joints):
        row_sims = sim_matrix[ti]
        top_order = np.argsort(-row_sims)[:5]
        candidates = [
            MappingCandidate(
                source_node_index=s_joints[si].node_index,
                source_name=s_joints[si].name,
                score=float(row_sims[si]),
            )
            for si in top_order
            if row_sims[si] > 0.05
        ]
        # Ensure at least fallback closest geometric candidates exist for modal dropdown
        if not candidates and n_s > 0:
            dists = [float(np.linalg.norm(tj.canonical_pos - sj.canonical_pos)) for sj in s_joints]
            for si in np.argsort(dists)[:5]:
                candidates.append(
                    MappingCandidate(
                        source_node_index=s_joints[int(si)].node_index,
                        source_name=s_joints[int(si)].name,
                        score=float(np.exp(-dists[int(si)] ** 2)),
                    )
                )

        slot = _best_slot_for_joint(t_ana.slot_scores.get(tj.node_index, {}))
        si = assigned_src_for_tgt.get(ti)
        if si is not None:
            sj = s_joints[si]
            conf = float(sim_matrix[ti, si])
            mapped_src_nodes.add(sj.node_index)
            if slot is None:
                slot = _best_slot_for_joint(s_ana.slot_scores.get(sj.node_index, {}))
            lex_hit = bool(_lexical_slot_scores(tj.name) and _lexical_slot_scores(sj.name))
            strategy = "lexical" if lex_hit else ("topology" if conf >= 0.70 else "geometry")
            rationale = (
                f"Matched via {strategy}"
                + (f" ({slot.value})" if slot else "")
                + f" · score={conf:.2f}"
            )
            entries.append(
                BoneMappingEntry(
                    target_node_index=tj.node_index,
                    target_name=tj.name,
                    source_node_index=sj.node_index,
                    source_name=sj.name,
                    canonical_slot=slot,
                    confidence=conf,
                    strategy=strategy,
                    rationale=rationale,
                    candidates=candidates,
                )
            )
        else:
            entries.append(
                BoneMappingEntry(
                    target_node_index=tj.node_index,
                    target_name=tj.name,
                    source_node_index=None,
                    source_name=None,
                    canonical_slot=slot,
                    confidence=0.0,
                    strategy="unmapped",
                    rationale="No high-confidence structural/lexical counterpart",
                    candidates=candidates,
                )
            )

    # Sanity & Confidence Gate
    review_reasons: list[str] = []
    if not s_ana.is_humanoid_valid:
        review_reasons.append("Source rig lacks recognizable bipedal pelvic/chest structure.")
    if not t_ana.is_humanoid_valid:
        review_reasons.append("Target rig lacks recognizable bipedal pelvic/chest structure.")

    mapped_slots = {e.canonical_slot: e for e in entries if e.source_node_index is not None and e.canonical_slot is not None}
    missing_core = sorted(s.value for s in REQUIRED_CORE_SLOTS if s not in mapped_slots)
    if missing_core:
        review_reasons.append(f"Missing core humanoid bones: {', '.join(missing_core[:6])}.")

    # Check Left/Right crossing invariant in canonical body space
    for l_slot, r_slot in (
        (CanonicalBone.LEFT_UPPER_ARM, CanonicalBone.RIGHT_UPPER_ARM),
        (CanonicalBone.LEFT_THIGH, CanonicalBone.RIGHT_THIGH),
    ):
        el = mapped_slots.get(l_slot)
        er = mapped_slots.get(r_slot)
        if el and er and el.source_node_index is not None and er.source_node_index is not None:
            sl_x = float(src_skel.joint_by_node[el.source_node_index].canonical_pos[0])
            sr_x = float(src_skel.joint_by_node[er.source_node_index].canonical_pos[0])
            if sl_x < sr_x:
                review_reasons.append(f"Left/Right crossing detected between {l_slot.value} and {r_slot.value}.")

    # Overall confidence summarizes required core slots (penalizing missing core slots cleanly)
    core_confs = [
        mapped_slots[s].confidence if s in mapped_slots else 0.0
        for s in REQUIRED_CORE_SLOTS
    ]
    overall_conf = float(np.mean(core_confs)) if core_confs else 0.0
    if overall_conf < cfg.confidence_threshold:
        review_reasons.append(
            f"Core mapping confidence {overall_conf:.0%} below threshold {cfg.confidence_threshold:.0%}."
        )

    unmapped_tgt = [e.target_name for e in entries if e.source_node_index is None]
    unmapped_src = [sj.name for sj in s_joints if sj.node_index not in mapped_src_nodes]

    return MappingPlan(
        entries=entries,
        unmapped_target_nodes=unmapped_tgt,
        unmapped_source_nodes=unmapped_src,
        overall_confidence=overall_conf,
        requires_manual_review=bool(review_reasons),
        review_reasons=review_reasons,
        source_name_to_node=source_name_to_node,
        source_slot_to_node=dict(s_ana.slot_to_node),
        target_slot_to_node=dict(t_ana.slot_to_node),
    )


def apply_user_mapping_overrides(
    plan: MappingPlan,
    mapping: MappingPlan | dict[str, str] | None,
    src_skel: Skeleton,
    tgt_skel: Skeleton,
) -> MappingPlan:
    """Apply explicit user MappingPlan or {target_name: source_name} overrides cleanly."""
    if mapping is None:
        return plan
    if isinstance(mapping, MappingPlan):
        return mapping

    resolved = MappingPlan(
        entries=[
            BoneMappingEntry(
                target_node_index=e.target_node_index,
                target_name=e.target_name,
                source_node_index=e.source_node_index,
                source_name=e.source_name,
                canonical_slot=e.canonical_slot,
                confidence=e.confidence,
                strategy=e.strategy,
                rationale=e.rationale,
                candidates=list(e.candidates),
            )
            for e in plan.entries
        ],
        unmapped_target_nodes=list(plan.unmapped_target_nodes),
        unmapped_source_nodes=list(plan.unmapped_source_nodes),
        overall_confidence=plan.overall_confidence,
        requires_manual_review=plan.requires_manual_review,
        review_reasons=list(plan.review_reasons),
        source_name_to_node={j.name: j.node_index for j in src_skel.joints},
        source_slot_to_node=dict(plan.source_slot_to_node),
        target_slot_to_node=dict(plan.target_slot_to_node),
    )
    for tgt_name, src_name in mapping.items():
        resolved.override(tgt_name, src_name)

    # Recompute core coverage after manual overrides
    by_slot = {
        e.canonical_slot: e
        for e in resolved.entries
        if e.source_node_index is not None and e.canonical_slot is not None
    }
    if all(s in by_slot for s in REQUIRED_CORE_SLOTS):
        resolved.overall_confidence = float(np.mean([by_slot[s].confidence for s in REQUIRED_CORE_SLOTS]))
        resolved.requires_manual_review = False
        resolved.review_reasons = []
    _ = tgt_skel
    return resolved


def enforce_confidence_gate(
    plan: MappingPlan,
    src_skel: Skeleton,
    tgt_skel: Skeleton,
    config: RetargetConfig,
) -> None:
    """Raise ``LowConfidenceMappingError`` with partial plan if manual review is needed."""
    if not plan.requires_manual_review or config.allow_low_confidence:
        return
    report = RetargetReport(
        overall_confidence=plan.overall_confidence,
        mapped_bone_count=sum(1 for e in plan.entries if e.source_node_index is not None),
        source_bone_count=len(src_skel.joints),
        target_bone_count=len(tgt_skel.joints),
        source_armature_scale=src_skel.armature_scale,
        target_armature_scale=tgt_skel.armature_scale,
        leg_scale_ratio=(tgt_skel.leg_length_m / src_skel.leg_length_m) if src_skel.leg_length_m > 1e-4 else 1.0,
        max_rest_alignment_deg=0.0,
        foot_slide_before_cm_s=0.0,
        foot_slide_after_cm_s=0.0,
        ik_saturation_pct=0.0,
        keyframe_count_before=0,
        keyframe_count_after=0,
        diagnostics=[
            DiagnosticMessage("warning", "LOW_CONFIDENCE", reason) for reason in plan.review_reasons
        ],
    )
    raise LowConfidenceMappingError(
        "Auto-mapping could not safely lock all required humanoid bones.",
        mapping=plan,
        report=report,
        diagnostics=list(plan.review_reasons),
    )


def inspect_mapping_bytes(
    source_bytes: bytes,
    target_bytes: bytes,
    config: RetargetConfig | None = None,
) -> MappingPlan:
    """Inspect and compute a MappingPlan from raw source and target .glb or .fbx bytes."""
    from .fbx_bin import is_fbx_bytes
    from .fbx_reader import inspect_fbx_bytes

    if is_fbx_bytes(source_bytes):
        src_doc, _, _, src_insp, _, _ = inspect_fbx_bytes(source_bytes)
    else:
        src_doc, _, _, src_insp = inspect_glb_bytes(source_bytes)
    if is_fbx_bytes(target_bytes):
        tgt_doc, _, _, tgt_insp, _, _ = inspect_fbx_bytes(target_bytes)
    else:
        tgt_doc, _, _, tgt_insp = inspect_glb_bytes(target_bytes)
    return compute_mapping_plan(src_doc, src_insp.skeleton, tgt_doc, tgt_insp.skeleton, config)
