"""Vectorized [x, y, z, w] quaternion algebra, matrix decomposition, and glTF curve sampling."""

from __future__ import annotations

import numpy as np

from .types import AnimationSamplerData


def quat_identity(batch_shape: tuple[int, ...] = ()) -> np.ndarray:
    """Return [x, y, z, w] identity quaternion(s) with optional leading batch dimensions."""
    out = np.zeros((*batch_shape, 4), dtype=np.float64)
    out[..., 3] = 1.0
    return out


def quat_normalize(q: np.ndarray, eps: float = 1e-12) -> np.ndarray:
    """Normalize [x, y, z, w] quaternion(s), falling back to identity when near-zero."""
    arr = np.asarray(q, dtype=np.float64)
    norms = np.linalg.norm(arr, axis=-1, keepdims=True)
    safe = norms > eps
    out = np.where(safe, arr / np.where(safe, norms, 1.0), 0.0)
    if not np.all(safe):
        mask = ~safe[..., 0]
        out = out.copy()
        out[mask] = np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)
    return out


def quat_conjugate(q: np.ndarray) -> np.ndarray:
    """Conjugate (inverse for unit quaternions) of [x, y, z, w] quaternion(s)."""
    arr = np.asarray(q, dtype=np.float64)
    out = arr.copy()
    out[..., :3] *= -1.0
    return out


def quat_mul(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Hamilton product a * b for broadcasted (..., 4) [x, y, z, w] quaternions."""
    qa = np.asarray(a, dtype=np.float64)
    qb = np.asarray(b, dtype=np.float64)
    ax, ay, az, aw = qa[..., 0], qa[..., 1], qa[..., 2], qa[..., 3]
    bx, by, bz, bw = qb[..., 0], qb[..., 1], qb[..., 2], qb[..., 3]
    return np.stack(
        [
            aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz,
        ],
        axis=-1,
    )


def quat_rotate_vec(q: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Rotate 3D vector(s) v by unit [x, y, z, w] quaternion(s) q."""
    qn = quat_normalize(q)
    vec = np.asarray(v, dtype=np.float64)
    qv = qn[..., :3]
    qw = qn[..., 3:4]
    t = 2.0 * np.cross(qv, vec)
    return vec + qw * t + np.cross(qv, t)


def quat_from_axis_angle(axis: np.ndarray, angle_rad: np.ndarray | float) -> np.ndarray:
    """Construct unit [x, y, z, w] quaternion(s) from axis and angle in radians."""
    ax = np.asarray(axis, dtype=np.float64)
    norm = np.linalg.norm(ax, axis=-1, keepdims=True)
    safe = norm > 1e-12
    unit_ax = np.where(safe, ax / np.where(safe, norm, 1.0), 0.0)
    half = 0.5 * np.asarray(angle_rad, dtype=np.float64)
    s = np.sin(half)[..., None]
    c = np.cos(half)[..., None]
    xyz = unit_ax * s
    q = np.concatenate([xyz, c], axis=-1)
    return quat_normalize(q)


def quat_shortest_arc(v_from: np.ndarray, v_to: np.ndarray) -> np.ndarray:
    """Compute minimal-arc unit quaternion rotating direction v_from to v_to."""
    a = np.asarray(v_from, dtype=np.float64)
    b = np.asarray(v_to, dtype=np.float64)
    a_norm = np.linalg.norm(a, axis=-1, keepdims=True)
    b_norm = np.linalg.norm(b, axis=-1, keepdims=True)
    if np.any(a_norm < 1e-12) or np.any(b_norm < 1e-12):
        shape = np.broadcast_shapes(a.shape[:-1], b.shape[:-1])
        return quat_identity(shape)
    a = a / a_norm
    b = b / b_norm
    dot = np.sum(a * b, axis=-1)
    cross = np.cross(a, b)

    # Fallback orthogonal axis for 180-degree opposite vectors
    ortho_cand_x = np.cross(a, np.broadcast_to(np.array([1.0, 0.0, 0.0]), a.shape))
    ortho_cand_z = np.cross(a, np.broadcast_to(np.array([0.0, 0.0, 1.0]), a.shape))
    use_x = np.linalg.norm(ortho_cand_x, axis=-1, keepdims=True) > 1e-3
    ortho = np.where(use_x, ortho_cand_x, ortho_cand_z)
    ortho = ortho / np.maximum(np.linalg.norm(ortho, axis=-1, keepdims=True), 1e-12)

    q_std = np.concatenate([cross, (1.0 + dot)[..., None]], axis=-1)
    q_pi = np.concatenate([ortho, np.zeros((*dot.shape, 1), dtype=np.float64)], axis=-1)
    q = np.where((dot < -1.0 + 1e-9)[..., None], q_pi, q_std)
    return quat_normalize(q)


def quat_to_mat3(q: np.ndarray) -> np.ndarray:
    """Convert unit [x, y, z, w] quaternion(s) (..., 4) to rotation matrix (..., 3, 3)."""
    qn = quat_normalize(q)
    x, y, z, w = qn[..., 0], qn[..., 1], qn[..., 2], qn[..., 3]
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    xw, yw, zw = x * w, y * w, z * w
    r0 = np.stack([1.0 - 2.0 * (yy + zz), 2.0 * (xy - zw), 2.0 * (xz + yw)], axis=-1)
    r1 = np.stack([2.0 * (xy + zw), 1.0 - 2.0 * (xx + zz), 2.0 * (yz - xw)], axis=-1)
    r2 = np.stack([2.0 * (xz - yw), 2.0 * (yz + xw), 1.0 - 2.0 * (xx + yy)], axis=-1)
    return np.stack([r0, r1, r2], axis=-2)


def mat3_to_quat(m: np.ndarray) -> np.ndarray:
    """Vectorized Shepperd conversion from (..., 3, 3) SO(3) matrices to [x, y, z, w]."""
    mat = np.asarray(m, dtype=np.float64)
    m00, m01, m02 = mat[..., 0, 0], mat[..., 0, 1], mat[..., 0, 2]
    m10, m11, m12 = mat[..., 1, 0], mat[..., 1, 1], mat[..., 1, 2]
    m20, m21, m22 = mat[..., 2, 0], mat[..., 2, 1], mat[..., 2, 2]
    tr = m00 + m11 + m22

    # Compute all 4 Shepperd branches safely with positive radicand clamping, then select max trace
    s0 = np.sqrt(np.maximum(1.0 + tr, 1e-16)) * 2.0
    q0 = np.stack([(m21 - m12) / s0, (m02 - m20) / s0, (m10 - m01) / s0, 0.25 * s0], axis=-1)

    s1 = np.sqrt(np.maximum(1.0 + m00 - m11 - m22, 1e-16)) * 2.0
    q1 = np.stack([0.25 * s1, (m01 + m10) / s1, (m02 + m20) / s1, (m21 - m12) / s1], axis=-1)

    s2 = np.sqrt(np.maximum(1.0 + m11 - m00 - m22, 1e-16)) * 2.0
    q2 = np.stack([(m01 + m10) / s2, 0.25 * s2, (m12 + m21) / s2, (m02 - m20) / s2], axis=-1)

    s3 = np.sqrt(np.maximum(1.0 + m22 - m00 - m11, 1e-16)) * 2.0
    q3 = np.stack([(m02 + m20) / s3, (m12 + m21) / s3, 0.25 * s3, (m10 - m01) / s3], axis=-1)

    cond0 = tr > 0.0
    cond1 = (m00 >= m11) & (m00 >= m22)
    cond2 = m11 >= m22

    out = np.where(cond2[..., None], q2, q3)
    out = np.where(cond1[..., None], q1, out)
    out = np.where(cond0[..., None], q0, out)
    return quat_normalize(out)


def polar_pure_rotation(m3: np.ndarray) -> np.ndarray:
    """Extract nearest proper SO(3) rotation (det=+1) from (..., 3, 3) linear matrix via SVD."""
    mat = np.asarray(m3, dtype=np.float64)
    batch_shape = mat.shape[:-2]
    flat = mat.reshape(-1, 3, 3)
    u, _, vt = np.linalg.svd(flat)
    r = u @ vt
    dets = np.linalg.det(r)
    if np.any(dets < 0.0):
        u_fix = u.copy()
        neg_mask = dets < 0.0
        u_fix[neg_mask, :, -1] *= -1.0
        r = u_fix @ vt
    return r.reshape(*batch_shape, 3, 3)


def trs_to_mat4(
    t: np.ndarray | None = None,
    q: np.ndarray | None = None,
    s: np.ndarray | None = None,
) -> np.ndarray:
    """Compose T * R * S into (..., 4, 4) column-vector transformation matrix."""
    shapes = [np.asarray(x, dtype=np.float64).shape[:-1] for x in (t, q, s) if x is not None]
    batch_shape = np.broadcast_shapes(*shapes) if shapes else ()
    m = np.zeros((*batch_shape, 4, 4), dtype=np.float64)
    m[..., 3, 3] = 1.0

    r = quat_to_mat3(q) if q is not None else np.broadcast_to(np.eye(3, dtype=np.float64), (*batch_shape, 3, 3))
    if s is not None:
        sv = np.asarray(s, dtype=np.float64)
        r = r * sv[..., None, :]
    m[..., :3, :3] = r
    if t is not None:
        m[..., :3, 3] = np.asarray(t, dtype=np.float64)
    return m


def decompose_mat4(m: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, bool]:
    """Decompose a (4, 4) column-vector affine matrix into (translation, quat, scale, has_neg_det)."""
    mat = np.asarray(m, dtype=np.float64)
    t = mat[:3, 3].copy()
    a = mat[:3, :3]
    has_neg = float(np.linalg.det(a)) < 0.0
    sx, sy, sz = (float(np.linalg.norm(a[:, c])) for c in range(3))
    if has_neg:
        sx = -sx
    scale = np.array([sx, sy, sz], dtype=np.float64)

    lin = np.column_stack(
        [
            a[:, 0] / sx if abs(sx) > 1e-12 else np.array([1.0, 0.0, 0.0]),
            a[:, 1] / sy if abs(sy) > 1e-12 else np.array([0.0, 1.0, 0.0]),
            a[:, 2] / sz if abs(sz) > 1e-12 else np.array([0.0, 0.0, 1.0]),
        ]
    )
    rot = polar_pure_rotation(lin)
    return t, mat3_to_quat(rot), scale, has_neg


def quat_angle_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Geodesic angular difference in degrees between two unit quaternions."""
    qa = quat_normalize(a)
    qb = quat_normalize(b)
    dots = np.abs(np.sum(qa * qb, axis=-1))
    dots = np.clip(dots, 0.0, 1.0)
    return np.rad2deg(2.0 * np.arccos(dots))


def unwrap_quat_hemisphere(quats: np.ndarray) -> np.ndarray:
    """Ensure consecutive keyframes along axis 0 stay in the same quaternion hemisphere."""
    arr = quat_normalize(quats).copy()
    if arr.shape[0] <= 1:
        return arr
    dots = np.sum(arr[:-1] * arr[1:], axis=-1)
    # Flip sign parity cumulatively whenever consecutive dot < 0
    flips = np.cumprod(np.where(dots < 0.0, -1.0, 1.0))
    arr[1:] *= flips[:, None]
    return arr


def unwrap_cubic_quat_hemisphere(triplets: np.ndarray) -> np.ndarray:
    """Unwrap (K, 3, 4) CUBICSPLINE quaternion triplets, flipping (a, v, b) together."""
    arr = np.asarray(triplets, dtype=np.float64).copy()
    if arr.shape[0] <= 1:
        return arr
    vals = quat_normalize(arr[:, 1, :])
    arr[:, 1, :] = vals
    dots = np.sum(vals[:-1] * vals[1:], axis=-1)
    flips = np.cumprod(np.where(dots < 0.0, -1.0, 1.0))
    arr[1:] *= flips[:, None, None]
    return arr


def quat_slerp(q0: np.ndarray, q1: np.ndarray, u: np.ndarray | float) -> np.ndarray:
    """Shortest-path SLERP between (..., 4) unit quaternions with scalar/array factor u."""
    a = quat_normalize(q0)
    b = quat_normalize(q1)
    t = np.asarray(u, dtype=np.float64)
    if t.ndim == a.ndim - 1:
        t = t[..., None]

    dot = np.sum(a * b, axis=-1, keepdims=True)
    b = np.where(dot < 0.0, -b, b)
    dot = np.abs(dot)
    dot_c = np.clip(dot, 0.0, 1.0)

    close = dot_c > 1.0 - 1e-6
    theta_0 = np.arccos(dot_c)
    sin_theta_0 = np.sin(theta_0)
    theta = theta_0 * t
    sin_theta = np.sin(theta)
    s0 = np.cos(theta) - dot_c * sin_theta / np.where(close, 1.0, sin_theta_0)
    s1 = sin_theta / np.where(close, 1.0, sin_theta_0)

    slerped = s0 * a + s1 * b
    lerped = quat_normalize((1.0 - t) * a + t * b)
    return quat_normalize(np.where(close, lerped, slerped))


def quat_geodesic_power(q: np.ndarray, weight: float) -> np.ndarray:
    """Compute shortest-arc geodesic fractional power q^weight."""
    return quat_slerp(quat_identity(np.asarray(q).shape[:-1]), q, float(weight))


def swing_twist_decompose(q: np.ndarray, axis: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Decompose unit quaternion q into (q_swing, q_twist) such that q == q_swing * q_twist."""
    qn = quat_normalize(q)
    ax = np.asarray(axis, dtype=np.float64)
    ax = ax / np.maximum(np.linalg.norm(ax, axis=-1, keepdims=True), 1e-12)
    proj = np.sum(qn[..., :3] * ax, axis=-1, keepdims=True) * ax
    q_twist = quat_normalize(np.concatenate([proj, qn[..., 3:4]], axis=-1))
    q_swing = quat_mul(qn, quat_conjugate(q_twist))
    return quat_normalize(q_swing), q_twist


def sample_channel(
    sampler: AnimationSamplerData,
    query_times: np.ndarray,
    path: str,
) -> np.ndarray:
    """Sample a decoded animation sampler at vectorized timestamps (T,).

    Implements glTF 2.0 §3.7.2 & Appendix C for ``STEP``, ``LINEAR`` (SLERP for
    rotation), and ``CUBICSPLINE`` (Hermite spline + quaternion normalization).
    """
    ts = np.asarray(sampler.timestamps, dtype=np.float64)
    vals = np.asarray(sampler.values, dtype=np.float64)
    q_t = np.asarray(query_times, dtype=np.float64)
    mode = sampler.interpolation.upper()

    if len(ts) == 0:
        raise ValueError("Animation sampler has zero keyframes.")
    if len(ts) == 1:
        base = vals[0, 1] if mode == "CUBICSPLINE" else vals[0]
        if path == "rotation":
            base = quat_normalize(base)
        return np.broadcast_to(base, (len(q_t), *base.shape)).copy()

    if mode == "CUBICSPLINE":
        if vals.ndim != 3 or vals.shape[1] != 3:
            raise ValueError(f"CUBICSPLINE values must have shape (K, 3, C), got {vals.shape}.")
        if path == "rotation":
            vals = unwrap_cubic_quat_hemisphere(vals)
    elif path == "rotation":
        vals = unwrap_quat_hemisphere(vals)

    idx = np.searchsorted(ts, q_t, side="right") - 1
    idx = np.clip(idx, 0, len(ts) - 2)
    t_k = ts[idx]
    t_n = ts[idx + 1]
    t_d = t_n - t_k
    safe_td = np.where(t_d > 1e-12, t_d, 1.0)
    u = np.clip((q_t - t_k) / safe_td, 0.0, 1.0)
    u = np.where(t_d > 1e-12, u, 0.0)

    # Clamp boundary samples strictly to endpoint keyframe values
    before_start = q_t <= ts[0]
    after_end = q_t >= ts[-1]

    if mode == "STEP":
        out = vals[idx].copy()
        if np.any(after_end):
            out[after_end] = vals[-1]
        return quat_normalize(out) if path == "rotation" else out

    if mode == "LINEAR":
        v0 = vals[idx]
        v1 = vals[idx + 1]
        if path == "rotation":
            out = quat_slerp(v0, v1, u)
        else:
            out = (1.0 - u[:, None]) * v0 + u[:, None] * v1
        if np.any(before_start):
            out[before_start] = vals[0]
        if np.any(after_end):
            out[after_end] = vals[-1]
        return quat_normalize(out) if path == "rotation" else out

    if mode == "CUBICSPLINE":
        v_k = vals[idx, 1, :]
        b_k = vals[idx, 2, :]
        a_n = vals[idx + 1, 0, :]
        v_n = vals[idx + 1, 1, :]

        u2 = u * u
        u3 = u2 * u
        h00 = (2.0 * u3 - 3.0 * u2 + 1.0)[:, None]
        h10 = (u3 - 2.0 * u2 + u)[:, None]
        h01 = (-2.0 * u3 + 3.0 * u2)[:, None]
        h11 = (u3 - u2)[:, None]
        td_col = t_d[:, None]
        out = h00 * v_k + h10 * (td_col * b_k) + h01 * v_n + h11 * (td_col * a_n)
        if np.any(before_start):
            out[before_start] = vals[0, 1, :]
        if np.any(after_end):
            out[after_end] = vals[-1, 1, :]
        return quat_normalize(out) if path == "rotation" else out

    raise ValueError(f"Unsupported glTF interpolation mode: {sampler.interpolation!r}")


# Autodesk FBX extrinsic rotation orders: order[i] -> intrinsic axis application tuple (a0, a1, a2)
# Ref: FBX SDK ERotationOrder (0=XYZ extrinsic -> Rz @ Ry @ Rx acting on column vectors)
_FBX_AXIS_ORDER: tuple[tuple[int, int, int], ...] = (
    (0, 1, 2),  # 0: XYZ extrinsic
    (0, 2, 1),  # 1: XZY extrinsic
    (1, 2, 0),  # 2: YZX extrinsic
    (1, 0, 2),  # 3: YXZ extrinsic
    (2, 0, 1),  # 4: ZXY extrinsic
    (2, 1, 0),  # 5: ZYX extrinsic
)

_CARDAN_GIMBAL_SIGN: dict[tuple[int, int, int], float] = {
    (0, 1, 2): -1.0,  # Rz * Ry * Rx => m[2, 0] = -sin(y)
    (0, 2, 1): 1.0,   # Ry * Rz * Rx => m[1, 0] = +sin(z)
    (1, 2, 0): -1.0,  # Rx * Rz * Ry => m[0, 1] = -sin(z)
    (1, 0, 2): 1.0,   # Rz * Rx * Ry => m[2, 1] = +sin(x)
    (2, 0, 1): -1.0,  # Ry * Rx * Rz => m[1, 2] = -sin(x)
    (2, 1, 0): 1.0,   # Rx * Ry * Rz => m[0, 2] = +sin(y)
}


def _elem_rot_mat(axis: int, rad: np.ndarray) -> np.ndarray:
    c = np.cos(rad)
    s = np.sin(rad)
    m = np.broadcast_to(np.eye(3, dtype=np.float64), (*rad.shape, 3, 3)).copy()
    if axis == 0:
        m[..., 1, 1] = c
        m[..., 1, 2] = -s
        m[..., 2, 1] = s
        m[..., 2, 2] = c
    elif axis == 1:
        m[..., 0, 0] = c
        m[..., 0, 2] = s
        m[..., 2, 0] = -s
        m[..., 2, 2] = c
    else:
        m[..., 0, 0] = c
        m[..., 0, 1] = -s
        m[..., 1, 0] = s
        m[..., 1, 1] = c
    return m


def euler_deg_to_mat3(euler_deg: np.ndarray, order: int = 0) -> np.ndarray:
    """Convert (..., 3) Euler [rx, ry, rz] degrees in FBX RotationOrder to (..., 3, 3) SO(3)."""
    arr = np.asarray(euler_deg, dtype=np.float64)
    rad = np.deg2rad(arr)
    ord_idx = order if 0 <= order < len(_FBX_AXIS_ORDER) else 0
    a0, a1, a2 = _FBX_AXIS_ORDER[ord_idx]
    return _elem_rot_mat(a2, rad[..., a2]) @ _elem_rot_mat(a1, rad[..., a1]) @ _elem_rot_mat(a0, rad[..., a0])


def euler_deg_to_quat(euler_deg: np.ndarray, order: int = 0) -> np.ndarray:
    """Convert (..., 3) FBX Euler degrees to [x, y, z, w] quaternions."""
    return mat3_to_quat(euler_deg_to_mat3(euler_deg, order=order))


def mat3_to_euler_deg(mat3: np.ndarray, order: int = 0, unwrap: bool = True) -> np.ndarray:
    """Convert (..., 3, 3) SO(3) matrices into FBX Euler [rx, ry, rz] degrees.

    Supports all 6 Tait-Bryan FBX rotation orders and optionally unwraps Euler branches
    (both antipodal flip `(pi + a0, pi - a1, pi + a2)` and `2*pi` period shifts)
    sequentially along axis 0 so animation curves never snap across +/-180 deg.
    """
    mat = polar_pure_rotation(np.asarray(mat3, dtype=np.float64))
    ord_idx = order if 0 <= order < len(_FBX_AXIS_ORDER) else 0
    a0, a1, a2 = _FBX_AXIS_ORDER[ord_idx]
    g_sign = _CARDAN_GIMBAL_SIGN[(a0, a1, a2)]

    # Recall R = R(a2) @ R(a1) @ R(a0)
    # Middle angle a1 sits at entry (a2, a0) with sign g_sign: sin(a1) = g_sign * R[a2, a0]
    s1 = np.clip(g_sign * mat[..., a2, a0], -1.0, 1.0)
    t1 = np.arcsin(s1)
    c1 = np.cos(t1)
    non_gimbal = np.abs(c1) > 1e-5

    # Standard off-diagonal formulas depend on cyclic parity of (a0, a1, a2)
    even_perm = (a1 - a0) % 3 == 1
    if even_perm:
        t0 = np.where(non_gimbal, np.arctan2(mat[..., a2, a1], mat[..., a2, a2]), 0.0)
        t2 = np.where(non_gimbal, np.arctan2(mat[..., a1, a0], mat[..., a0, a0]), np.arctan2(-mat[..., a0, a1], mat[..., a1, a1]))
    else:
        t0 = np.where(non_gimbal, np.arctan2(-mat[..., a2, a1], mat[..., a2, a2]), 0.0)
        t2 = np.where(non_gimbal, np.arctan2(-mat[..., a1, a0], mat[..., a0, a0]), np.arctan2(mat[..., a0, a1], mat[..., a1, a1]))

    eul = np.zeros((*mat.shape[:-2], 3), dtype=np.float64)
    eul[..., a0] = t0
    eul[..., a1] = t1
    eul[..., a2] = t2
    deg = np.rad2deg(eul)

    if not unwrap or deg.ndim < 2 or deg.shape[0] <= 1:
        return deg

    out = deg.copy()
    for t in range(1, out.shape[0]):
        prev = out[t - 1]
        cand_a = out[t].copy()
        cand_b = np.empty(3, dtype=np.float64)
        cand_b[a0] = cand_a[a0] + 180.0
        cand_b[a1] = 180.0 - cand_a[a1]
        cand_b[a2] = cand_a[a2] + 180.0

        # Shift both branches independently per channel to nearest multiple of 360 around prev
        for ax in range(3):
            cand_a[ax] += 360.0 * np.round((prev[ax] - cand_a[ax]) / 360.0)
            cand_b[ax] += 360.0 * np.round((prev[ax] - cand_b[ax]) / 360.0)

        err_a = float(np.sum((cand_a - prev) ** 2))
        err_b = float(np.sum((cand_b - prev) ** 2))
        out[t] = cand_a if err_a <= err_b else cand_b
    return out


def quat_to_euler_deg(quats: np.ndarray, order: int = 0, unwrap: bool = True) -> np.ndarray:
    """Convert (..., 4) [x, y, z, w] quaternions into continuous FBX Euler degrees."""
    return mat3_to_euler_deg(quat_to_mat3(quats), order=order, unwrap=unwrap)
