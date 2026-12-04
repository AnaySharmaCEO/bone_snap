"""Error-bounded Ramer-Douglas-Peucker (RDP) curve compression for quaternions & vectors."""

from __future__ import annotations

import numpy as np

from .math3d import quat_normalize, quat_slerp, unwrap_quat_hemisphere


def _rdp_indices_quat(times: np.ndarray, quats: np.ndarray, start: int, end: int, tol_rad: float, keep: np.ndarray) -> None:
    if end - start <= 1:
        return
    t0 = times[start]
    td = times[end] - t0
    if td <= 1e-12:
        return

    seg_t = times[start + 1 : end]
    u = (seg_t - t0) / td
    q0 = np.broadcast_to(quats[start], (len(u), 4))
    q1 = np.broadcast_to(quats[end], (len(u), 4))
    interp = quat_slerp(q0, q1, u)
    dots = np.clip(np.abs(np.sum(quats[start + 1 : end] * interp, axis=-1)), 0.0, 1.0)
    errs = 2.0 * np.arccos(dots)

    best_rel = int(np.argmax(errs))
    if float(errs[best_rel]) > tol_rad:
        split = start + 1 + best_rel
        keep[split] = True
        _rdp_indices_quat(times, quats, start, split, tol_rad, keep)
        _rdp_indices_quat(times, quats, split, end, tol_rad, keep)


def _rdp_indices_vec3(times: np.ndarray, vecs: np.ndarray, start: int, end: int, tol_m: float, keep: np.ndarray) -> None:
    if end - start <= 1:
        return
    t0 = times[start]
    td = times[end] - t0
    if td <= 1e-12:
        return

    u = ((times[start + 1 : end] - t0) / td)[:, None]
    interp = (1.0 - u) * vecs[start][None, :] + u * vecs[end][None, :]
    errs = np.linalg.norm(vecs[start + 1 : end] - interp, axis=-1)

    best_rel = int(np.argmax(errs))
    if float(errs[best_rel]) > tol_m:
        split = start + 1 + best_rel
        keep[split] = True
        _rdp_indices_vec3(times, vecs, start, split, tol_m, keep)
        _rdp_indices_vec3(times, vecs, split, end, tol_m, keep)


def decimate_quat_curve(
    times: np.ndarray,
    quats: np.ndarray,
    tol_rad: float = 1e-4,
) -> tuple[np.ndarray, np.ndarray]:
    """Prune redundant quaternion keyframes while keeping geodesic SLERP error <= ``tol_rad``."""
    ts = np.asarray(times, dtype=np.float64)
    qs = unwrap_quat_hemisphere(quat_normalize(quats))
    n = len(ts)
    if n <= 2 or tol_rad <= 0.0:
        return ts.copy(), qs
    keep = np.zeros(n, dtype=bool)
    keep[0] = True
    keep[-1] = True
    _rdp_indices_quat(ts, qs, 0, n - 1, float(tol_rad), keep)
    return ts[keep], qs[keep]


def decimate_vec3_curve(
    times: np.ndarray,
    vecs: np.ndarray,
    tol_m: float = 1e-4,
) -> tuple[np.ndarray, np.ndarray]:
    """Prune redundant 3D translation keyframes while keeping linear chord error <= ``tol_m``."""
    ts = np.asarray(times, dtype=np.float64)
    vs = np.asarray(vecs, dtype=np.float64)
    n = len(ts)
    if n <= 2 or tol_m <= 0.0:
        return ts.copy(), vs.copy()
    keep = np.zeros(n, dtype=bool)
    keep[0] = True
    keep[-1] = True
    _rdp_indices_vec3(ts, vs, 0, n - 1, float(tol_m), keep)
    return ts[keep], vs[keep]


def compress_tracks(
    times: np.ndarray,
    rot_tracks: dict[int, np.ndarray],
    trans_tracks: dict[int, np.ndarray],
    tol: float = 1e-4,
    *,
    vec_tol_scale: float = 1.0,
) -> tuple[
    dict[int, tuple[np.ndarray, np.ndarray]],
    dict[int, tuple[np.ndarray, np.ndarray]],
    int,
    int,
]:
    """Compress all rotation and translation tracks with RDP and return keyframe counts."""
    n_t = len(times)
    before_count = (len(rot_tracks) + len(trans_tracks)) * n_t
    after_count = 0

    dec_rots: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for node_idx, q_arr in rot_tracks.items():
        dt, dq = decimate_quat_curve(times, q_arr, tol_rad=tol)
        dec_rots[node_idx] = (dt, dq)
        after_count += len(dt)

    vec_tol = float(tol) * max(1.0, float(vec_tol_scale))
    dec_trans: dict[int, tuple[np.ndarray, np.ndarray]] = {}
    for node_idx, v_arr in trans_tracks.items():
        dt, dv = decimate_vec3_curve(times, v_arr, tol_m=vec_tol)
        dec_trans[node_idx] = (dt, dv)
        after_count += len(dt)

    return dec_rots, dec_trans, before_count, after_count
