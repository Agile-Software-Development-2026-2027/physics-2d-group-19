"""
link_lap.py
===========
Linking of 2D detections into trajectories with the LAP scheme of Jaqaman et al.
(Nat. Methods 2008), in two passes. It is the 2D port of ApKit4D/core/link.py (lightfield
repo): same logic, (y, x) coordinates in pixels.

  1. frame-to-frame: each active track is matched to the detections of the next frame
     by solving a minimum-cost 1-1 assignment. The cost is the squared distance from the
     PREDICTED position (last position + estimated velocity), not from the last observed one,
     within a search radius `max_dist`.
  2. gap closing: segments broken by missing detections are relinked with
     a second LAP, only for gaps up to `max_gap` frames and only if the start of the second
     segment is compatible with the velocity of the first.

Why not trackpy with a large `memory`: at 10 fps the cells move 5-10 px per frame, i.e.
as much as the search_range. Without motion prediction trackpy breaks the tracks, and with
memory = nFrames-1 it stitches them back to any detection that appears near the point where a
track was lost, even minutes later. Here a gap is closed only if it is short and consistent
with the motion.

Differences from the 3D version:
  - a frame without detections ends the active tracks (gap closing takes care of them later);
    in 3D volumes the case did not occur;
  - at a track's first link the velocity is the observed displacement, instead of
    the weighted average with the initial zero velocity, which is absence of information and
    not an estimate.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Optional

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import min_weight_full_bipartite_matching
from scipy.spatial import cKDTree

POS = ["y", "x"]


@dataclass(frozen=True)
class LapParams:
    max_dist: float = 20.0           # px: search radius around the predicted position
    max_gap: int = 3                 # missing frames that gap closing can bridge
    gap_dist: Optional[float] = None  # px per skipped frame; None -> 1.25 * max_dist
    vel_smooth: float = 0.5          # weight of the new velocity in the estimate (0 = never updated)
    n_resamples: int = 0             # reliability of each link (0 = not computed)
    seed: int = 0                    # for the resamplings

    def __post_init__(self):
        if not self.max_dist > 0:
            raise ValueError(f"max_dist must be > 0 (was {self.max_dist})")
        if self.max_gap < 0:
            raise ValueError(f"max_gap must be >= 0 (was {self.max_gap})")
        if self.gap_dist is not None and not self.gap_dist > 0:
            raise ValueError(f"gap_dist must be > 0 or null (was {self.gap_dist})")
        if not 0.0 <= self.vel_smooth <= 1.0:
            raise ValueError(f"vel_smooth must be in [0, 1] (was {self.vel_smooth})")
        if self.n_resamples < 0:
            raise ValueError(f"n_resamples must be >= 0 (was {self.n_resamples})")

    @property
    def gap_dist_eff(self) -> float:
        return float(self.gap_dist) if self.gap_dist is not None else 1.25 * float(self.max_dist)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Optional[dict]) -> "LapParams":
        d = dict(d or {})
        unknown = set(d) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"unknown LAP parameters: {sorted(unknown)}")
        types = {"max_dist": float, "max_gap": int, "vel_smooth": float,
                 "n_resamples": int, "seed": int}
        for k, t in types.items():
            if k in d:
                d[k] = t(d[k])
        if d.get("gap_dist") is not None:
            d["gap_dist"] = float(d["gap_dist"])
        return cls(**d)


# ---------------------------------------------------------------------------
# Recommended max_dist as a function of fps.
# Displacement between two frames of swimming cells (tracks >= 10 frames with median speed
# >= 30 um/s), 95th percentile, measured on 2026-11-24 on existing U-Net+LAP tracks
# subsampled to dt from 0.1 to 0.75 s. In that range it grows linearly with dt (residuals <= 3 %):
#   d95(dt) = a + v * dt
#   microscope2D (tAlgae), continuous-light rings, 10 fps:  a = 4.0 um, v = 170 um/s
#           (pulsed rings at 4 fps give 3.1 + 153: the faster one is kept)
#   photonicsLab (tPhot), Gaussian beams, 4 fps:           a = 5.3 um, v = 98 um/s
# It is the raw displacement, the one that matters for a track's first link, when the
# velocity is not estimated yet. At the native fps it matches the validated max_dist (rings at 10 fps: 20 px).
# Beyond 0.75 s the cells change direction between two frames: the growth slows down and the tracks
# become ambiguous; `max_dist_reliable` flags it.
DISPLACEMENT_95 = {"microscope2D": (4.0, 170.0), "photonicsLab": (5.3, 98.0)}   # (a um, v um/s)
DT_LINEAR_MAX = 0.75                                                            # s


def recommended_max_dist(fps: float, um_per_px: float, setup: str = "microscope2D") -> float:
    """Recommended max_dist (px) for the effective fps (fps / step) and the video scale (um/px):
    95th percentile of the displacement between two frames of swimming cells."""
    if not fps > 0 or not um_per_px > 0:
        raise ValueError(f"fps and um_per_px must be > 0 (were {fps}, {um_per_px})")
    a, v = DISPLACEMENT_95[setup]
    return (a + v / fps) / um_per_px


def max_dist_reliable(fps: float) -> bool:
    """False if dt exceeds the measured range: the cells turn between two frames."""
    return 1.0 / fps <= DT_LINEAR_MAX + 1e-9


# ---------------------------------------------------------------------------
ALT_COST = 0.5   # cost of leaving a node unlinked, in units of radius^2


def solve_lap(rows, cols, costs):
    """Minimum-cost 1-1 assignment on the candidates (rows, cols), with costs normalised
    to the search radius (0 = predicted position, 1 = edge of the radius).

    Formulation of Jaqaman et al. 2008: besides the links, each track can end and
    each detection can start a new track, at cost ALT_COST each. A
    link is therefore worth it if it costs less than 2 * ALT_COST = 1, i.e. if it is inside the
    radius; when two links compete for the same node the minimum-cost combination wins,
    even if it means ending a track instead of forcing it to continue
    on a distant candidate.

    The augmented matrix [[C, end], [start, C^T]] stays sparse and is solved with
    min_weight_full_bipartite_matching: memory grows with the number of candidates, not
    with the product rows x columns. (A dense matrix per connected component, as in the
    3D version, reached 52 000 x 53 000 = 22 GB on a video with many segments.)
    Returns a (k, 2) array of pairs (index_a, index_b) in the original indices.
    """
    if len(rows) == 0:
        return np.empty((0, 2), dtype=int)
    ur, ir = np.unique(rows, return_inverse=True)
    uc, ic = np.unique(cols, return_inverse=True)
    na, nb, ne = len(ur), len(uc), len(rows)
    off = 1.0     # all weights > 0: an explicit zero would not be seen as an edge
    r = np.concatenate([ir, np.arange(na), na + np.arange(nb), na + ic])
    c = np.concatenate([ic, nb + np.arange(na), np.arange(nb), nb + ir])
    w = np.concatenate([np.asarray(costs, float) + off, np.full(na + nb, ALT_COST + off),
                        np.full(ne, off)])
    m = csr_matrix((w, (r, c)), shape=(na + nb, nb + na))
    ri, ci = min_weight_full_bipartite_matching(m)
    match = np.empty(na + nb, dtype=int)
    match[ri] = ci
    match = match[:na]
    linked = match < nb
    return np.column_stack([ur[linked], uc[match[linked]]]).astype(int)


def _candidates(pred, cur, radius):
    """Pairs (track, detection) within `radius` of the predicted position, with their cost."""
    cand = cKDTree(cur).query_ball_point(pred, radius)
    lens = np.fromiter((len(c) for c in cand), dtype=int, count=len(cand))
    if lens.sum() == 0:
        return np.empty(0, int), np.empty(0, int), np.empty(0)
    rows = np.repeat(np.arange(len(cand)), lens)
    cols = np.concatenate([np.asarray(c, dtype=int) for c in cand if c])
    costs = ((pred[rows] - cur[cols]) ** 2).sum(axis=1)
    keep = costs <= radius ** 2
    return rows[keep], cols[keep], costs[keep]


# ---------------------------------------------------------------------------
def link_frame_to_frame(det: pd.DataFrame, p: LapParams):
    """Pass 1. `det` has index 0..n-1 and columns frame, y, x.

    Returns (labels, reliability, margin, n_candidates), one entry per row.

    Reliability (only if n_resamples > 0), as in u-track3D: the predicted position of each
    track is perturbed N times and the assignment is redone; the score is the
    fraction of times the link stays the same. The spread of the
    perturbation is estimated from the true residuals (observed - predicted) of the links already
    accepted, so if the motion model does not describe the data well the scores drop.

    Margin: distance of the best alternative minus that of the chosen one, in sigmas of the
    prediction. inf = no alternative within the search radius.
    """
    n = len(det)
    ndim = len(POS)
    labels = np.full(n, -1, dtype=np.int64)
    reliab = np.full(n, np.nan)
    margin = np.full(n, np.nan)
    n_cand = np.zeros(n, dtype=np.int16)

    xy = det[POS].to_numpy(dtype=float)
    frames = det["frame"].to_numpy()
    order = np.argsort(frames, kind="stable")
    uniq, starts = np.unique(frames[order], return_index=True)
    ends = np.append(starts[1:], n)
    rng = np.random.default_rng(p.seed)

    act_lab = np.empty(0, dtype=np.int64)
    act_pos = np.empty((0, ndim))
    act_vel = np.empty((0, ndim))
    act_n = np.empty(0, dtype=np.int64)       # points already in the track
    n_tracks = 0
    gate2 = float(p.max_dist) ** 2
    sigma = np.full(ndim, p.max_dist / 3)     # initial spread, then estimated from the data
    prev_f = None

    for f, s, e in zip(uniq, starts, ends):
        idx = order[s:e]
        cur = xy[idx]
        pairs = np.empty((0, 2), dtype=int)

        if prev_f is not None and f - prev_f != 1:
            # empty frames in between: the active tracks end here
            act_lab, act_pos, act_vel, act_n = act_lab[:0], act_pos[:0], act_vel[:0], act_n[:0]

        if len(act_lab):
            pred = act_pos + act_vel
            rows, cols, costs = _candidates(pred, cur, p.max_dist)
            pairs = solve_lap(rows, cols, costs / gate2)

            if p.n_resamples and len(pairs):
                chosen = {(int(a), int(b)): 0 for a, b in pairs}
                for _ in range(p.n_resamples):
                    shaken = pred + rng.normal(0.0, sigma, size=pred.shape)
                    c_p = ((shaken[rows] - cur[cols]) ** 2).sum(axis=1)
                    for a, b in solve_lap(rows, cols, c_p / gate2):
                        k = (int(a), int(b))
                        if k in chosen:
                            chosen[k] += 1
                for a, b in pairs:
                    reliab[idx[b]] = chosen[(int(a), int(b))] / p.n_resamples

            if len(pairs):
                sigma_eff = float(np.sqrt(np.mean(sigma ** 2)))
                d_edge = np.sqrt(costs)
                chosen_set = {(int(a), int(b)) for a, b in pairs}
                best_tr, best_det = {}, {}
                for k, (ia, ib) in enumerate(zip(rows.tolist(), cols.tolist())):
                    if (ia, ib) in chosen_set:
                        continue
                    best_tr[ia] = min(best_tr.get(ia, np.inf), d_edge[k])
                    best_det[ib] = min(best_det.get(ib, np.inf), d_edge[k])
                cand_per_track = np.bincount(rows, minlength=len(act_lab))
                for a, b in pairs.tolist():
                    d_ab = float(np.linalg.norm(pred[a] - cur[b]))
                    alt = min(best_tr.get(a, np.inf), best_det.get(b, np.inf))
                    margin[idx[b]] = (alt - d_ab) / sigma_eff if np.isfinite(alt) else np.inf
                    n_cand[idx[b]] = cand_per_track[a]

                res = np.abs(cur[pairs[:, 1]] - pred[pairs[:, 0]])
                new_sigma = np.maximum(1.4826 * np.median(res, axis=0), 1e-3)   # robust
                sigma = 0.8 * sigma + 0.2 * new_sigma

        # continued tracks
        matched = np.zeros(len(cur), dtype=bool)
        a, b = pairs[:, 0], pairs[:, 1]
        matched[b] = True
        labels[idx[b]] = act_lab[a]
        disp = cur[b] - act_pos[a]
        first_link = (act_n[a] == 1)[:, None]
        vel = np.where(first_link, disp, (1 - p.vel_smooth) * act_vel[a] + p.vel_smooth * disp)

        # new tracks: the detections left unmatched
        unm = np.flatnonzero(~matched)
        new_ids = n_tracks + np.arange(len(unm), dtype=np.int64)
        n_tracks += len(unm)
        labels[idx[unm]] = new_ids

        act_lab = np.concatenate([act_lab[a], new_ids])
        act_pos = np.concatenate([cur[b], cur[unm]])
        act_vel = np.concatenate([vel, np.zeros((len(unm), ndim))])
        act_n = np.concatenate([act_n[a] + 1, np.ones(len(unm), dtype=np.int64)])
        prev_f = f

    return labels, reliab, margin, n_cand


# ---------------------------------------------------------------------------
def close_gaps(det: pd.DataFrame, labels: np.ndarray, p: LapParams) -> np.ndarray:
    """Pass 2: relinks the end of a segment to the start of another that begins 1 to
    max_gap+1 frames later, if the start position of the second is compatible with the
    velocity of the first (radius gap_dist per skipped frame)."""
    if p.max_gap < 1 or len(det) == 0:
        return labels
    df = pd.DataFrame({"frame": det["frame"].to_numpy(), "y": det["y"].to_numpy(),
                       "x": det["x"].to_numpy(), "_lab": labels})
    df = df.sort_values(["_lab", "frame"], kind="stable")
    g = df.groupby("_lab", sort=True)
    first, last = g.first(), g.last()
    labs = last.index.to_numpy()
    lengths = g.size().to_numpy()

    end_pos, end_frame = last[POS].to_numpy(), last["frame"].to_numpy()
    start_pos, start_frame = first[POS].to_numpy(), first["frame"].to_numpy()

    # velocity at the end of the segment, from the last 3 points
    tail = df.groupby("_lab", sort=True).tail(3).groupby("_lab", sort=True)
    dpos = (tail[POS].last() - tail[POS].first()).to_numpy()
    dfr = np.maximum(1, (tail["frame"].last() - tail["frame"].first()).to_numpy())
    vel = np.where((lengths >= 2)[:, None], dpos / dfr[:, None], 0.0)

    # The spatial search runs only among the segments that start in the right frame: a single
    # tree over all the starts in the video would return, for radii of ~100 px, thousands of
    # candidates per segment end, to be discarded afterwards by time (8 GB on tAlgae332).
    s_order = np.argsort(start_frame, kind="stable")
    s_frames, s_lo = np.unique(start_frame[s_order], return_index=True)
    s_hi = np.append(s_lo[1:], len(s_order))
    starts_at = {f: s_order[a:b] for f, a, b in zip(s_frames, s_lo, s_hi)}
    trees = {}

    rows, cols, costs = [], [], []
    for gap in range(1, p.max_gap + 2):              # gap = 1: consecutive frames
        pred = end_pos + vel * gap
        radius = p.gap_dist_eff * gap
        target = end_frame + gap
        e_order = np.argsort(target, kind="stable")
        t_frames, t_lo = np.unique(target[e_order], return_index=True)
        t_hi = np.append(t_lo[1:], len(e_order))
        for f, a, b in zip(t_frames, t_lo, t_hi):
            js = starts_at.get(f)
            if js is None:
                continue
            if f not in trees:
                trees[f] = cKDTree(start_pos[js])
            ii = e_order[a:b]
            for i, loc in zip(ii, trees[f].query_ball_point(pred[ii], radius)):
                for k in loc:
                    j = js[k]
                    rows.append(i)
                    cols.append(j)
                    # normalised to the radius of that gap, as in pass 1
                    costs.append(float(((pred[i] - start_pos[j]) ** 2).sum()) / radius ** 2)
    pairs = solve_lap(np.array(rows, dtype=int), np.array(cols, dtype=int), np.array(costs))

    # union of the linked segments (chains A -> B -> C)
    parent = np.arange(len(labs))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in pairs:
        parent[find(j)] = find(i)
    root = np.array([find(i) for i in range(len(labs))])
    pos_of = np.searchsorted(labs, labels)
    return labs[root[pos_of]]


# ---------------------------------------------------------------------------
def run_lap(features: pd.DataFrame, p: LapParams):
    """Detections -> trajectories.

    `features` is the output of trackpy (or of another detector) with at least frame, y, x;
    any `particle` column is ignored. Returns (tracks, info): tracks has the
    input columns plus particle, reliability, margin_sigma, n_candidates, sorted by
    frame and then by particle like trackpy's output; particle is numbered by first frame.
    """
    missing = {"frame", "y", "x"} - set(features.columns)
    if missing:
        raise ValueError(f"columns {sorted(missing)} missing from the detections")
    det = features.drop(columns=["particle"], errors="ignore")
    det = det.sort_values("frame", kind="stable").reset_index(drop=True)
    info = {"n_detections": int(len(det)), "n_segments_pass1": 0, "n_tracks": 0, "gaps_closed": 0}
    if det.empty:
        out = det.assign(particle=pd.Series(dtype=np.int64), reliability=pd.Series(dtype=float),
                         margin_sigma=pd.Series(dtype=float), n_candidates=pd.Series(dtype=np.int16))
        return out, info

    lab1, reliab, margin, n_cand = link_frame_to_frame(det, p)
    lab2 = close_gaps(det, lab1, p)
    n1, n2 = len(np.unique(lab1)), len(np.unique(lab2))

    tracks = det.assign(particle=lab2, reliability=reliab, margin_sigma=margin, n_candidates=n_cand)
    first = tracks.groupby("particle")["frame"].min().sort_values(kind="stable")
    remap = pd.Series(np.arange(len(first), dtype=np.int64), index=first.index)
    tracks["particle"] = remap.loc[tracks["particle"].to_numpy()].to_numpy()
    tracks = tracks.sort_values(["frame", "particle"], kind="stable").reset_index(drop=True)

    info.update({"n_segments_pass1": int(n1), "n_tracks": int(n2), "gaps_closed": int(n1 - n2)})
    return tracks, info


# ---------------------------------------------------------------------------
def track_stats(tracks: pd.DataFrame) -> pd.DataFrame:
    """One row per track: length, gaps, median step and turning angle, reliability."""
    rows = []
    for pid, g in tracks.sort_values(["particle", "frame"]).groupby("particle"):
        xy = g[POS].to_numpy(dtype=float)
        fr = g["frame"].to_numpy()
        d = np.diff(xy, axis=0)
        step = np.linalg.norm(d, axis=1)
        ang = np.array([])
        if len(d) >= 2:
            u = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
            ang = np.degrees(np.arccos(np.clip((u[:-1] * u[1:]).sum(axis=1), -1, 1)))
        rel = g["reliability"].to_numpy() if "reliability" in g else np.array([np.nan])
        rel = rel[np.isfinite(rel)]
        marg = g["margin_sigma"].to_numpy() if "margin_sigma" in g else np.array([np.nan])
        marg = marg[~np.isnan(marg)]
        rows.append({
            "particle": pid, "n_points": len(g), "span_frames": int(fr[-1] - fr[0] + 1),
            "n_gaps": int((np.diff(fr) > 1).sum()),
            "median_step_px": float(np.median(step)) if len(step) else np.nan,
            "net_displacement_px": float(np.linalg.norm(xy[-1] - xy[0])),
            "median_turn_deg": float(np.median(ang)) if len(ang) else np.nan,
            "frac_turn_gt_120": float((ang > 120).mean()) if len(ang) else np.nan,
            "reliability_mean": float(rel.mean()) if len(rel) else np.nan,
            "reliability_min": float(rel.min()) if len(rel) else np.nan,
            "margin_min_sigma": float(marg.min()) if len(marg) else np.inf,
        })
    return pd.DataFrame(rows)


def direction_acf(tracks: pd.DataFrame, max_lag: int = 15, min_points: int = 20):
    """<cos> between swimming directions `lag` frames apart, on the long tracks.
    Random links flatten it to zero; helical swimming makes it oscillate."""
    out = {lag: [] for lag in range(1, max_lag + 1)}
    for _, g in tracks.sort_values(["particle", "frame"]).groupby("particle"):
        if len(g) < min_points:
            continue
        d = np.diff(g[POS].to_numpy(dtype=float), axis=0)
        u = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        for lag in out:
            if len(u) > lag:
                out[lag].append((u[:-lag] * u[lag:]).sum(axis=1))
    lags = [lag for lag in out if out[lag]]
    return np.array(lags), np.array([float(np.concatenate(out[lag]).mean()) for lag in lags])


def make_diagnostics(tracks: pd.DataFrame, stats: pd.DataFrame, info: dict, p: LapParams, name: str):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 3, figsize=(16, 8))
    fig.suptitle(f"{name} — LAP linking (max_dist {p.max_dist:g} px, max_gap {p.max_gap}, "
                 f"{info.get('n_tracks', len(stats))} tracks, {info.get('gaps_closed', 0)} gaps closed)",
                 fontsize=11)

    ax = axes[0, 0]
    if len(stats):
        ax.hist(stats["n_points"], bins=np.unique(np.geomspace(1, stats["n_points"].max() + 1, 40).astype(int)),
                color="#00838f")
        ax.set_xscale("log")
    ax.set(xlabel="points per track", ylabel="no. of tracks", yscale="log",
           title=f"A — track length (median {stats['n_points'].median() if len(stats) else 0:.0f})")
    ax.grid(alpha=0.3)

    ax = axes[0, 1]
    per_frame = tracks.groupby("frame")["particle"].nunique()
    ax.plot(per_frame.index, per_frame.values, lw=1, color="#1e88e5")
    ax.set(xlabel="frame", ylabel="active tracks", title="B — active tracks per frame")
    ax.grid(alpha=0.3)

    ax = axes[0, 2]
    lags, acf = direction_acf(tracks)
    if len(lags):
        ax.plot(lags, acf, "o-", color="#43a047")
        ax.axhline(0, color="gray", lw=0.8)
    ax.set(xlabel="lag (frames)", ylabel="⟨cos⟩",
           title="C — direction autocorrelation\n(tracks ≥ 20 points)")
    ax.grid(alpha=0.3)

    ax = axes[1, 0]
    step = stats["median_step_px"].dropna() if len(stats) else []
    ax.hist(step, bins=60, color="#8e24aa")
    ax.set(xlabel="median step per track (px/frame)", ylabel="no. of tracks", title="D — speed")
    ax.grid(alpha=0.3)

    ax = axes[1, 1]
    turn = stats["median_turn_deg"].dropna() if len(stats) else []
    ax.hist(turn, bins=36, range=(0, 180), color="#fb8c00")
    ax.axvline(120, color="red", ls="--", lw=1)
    frac = stats["frac_turn_gt_120"].mean() if len(stats) else np.nan
    ax.set(xlabel="median angle between consecutive steps (°)", ylabel="no. of tracks",
           title=f"E — direction changes (steps beyond 120°: {100 * frac:.1f}%)")
    ax.grid(alpha=0.3)

    ax = axes[1, 2]
    marg = stats["margin_min_sigma"].replace(np.inf, np.nan).dropna() if len(stats) else []
    if len(marg):
        ax.hist(np.clip(marg, 0, 40), bins=40, color="#5e35b1")
        ax.axvline(3, color="red", ls="--", lw=1)
        ax.set(title=f"F — contested links: {100 * (marg < 3).mean():.1f}% below 3σ\n"
                     f"never-contested tracks: {100 * (stats['margin_min_sigma'] == np.inf).mean():.0f}%")
    else:
        ax.set(title="F — no contested links")
    ax.set(xlabel="minimum margin over the second choice (σ of the prediction)", ylabel="no. of tracks")
    ax.grid(alpha=0.3)

    fig.tight_layout()
    return fig
