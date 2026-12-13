"""Classic vs deep learning tracking on the same video, for the comparison of 38.4."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.spatial import KDTree

from core.clam_pipeline.io import load_trajectories_txt

# Two detections closer than this are the same cell (the U-Net localisation error is ~0.8 px).
MATCH_RADIUS_PX = 3.0


@dataclass(frozen=True)
class EngineSummary:
    engine: str
    seconds: float
    frames: int
    cells_per_frame: float
    trajectories: int
    mean_track_length: float


def summarize(engine: str, seconds: float, tracks: pd.DataFrame) -> EngineSummary:
    """Counts of one engine's trajectory file (columns snap, y_px, x_px, tag)."""
    lengths = tracks.groupby("tag").size()
    return EngineSummary(
        engine=engine,
        seconds=seconds,
        frames=tracks["snap"].nunique(),
        cells_per_frame=float(tracks.groupby("snap").size().mean()),
        trajectories=len(lengths),
        mean_track_length=float(lengths.mean()),
    )


def agreement(reference: pd.DataFrame, other: pd.DataFrame) -> float:
    """Share of the reference detections the other engine also finds, frame by frame."""
    matched = 0
    for snap, ref in reference.groupby("snap"):
        found = other[other["snap"] == snap]
        if found.empty:
            continue
        tree = KDTree(found[["y_px", "x_px"]].to_numpy())
        distances, _ = tree.query(
            ref[["y_px", "x_px"]].to_numpy(), distance_upper_bound=MATCH_RADIUS_PX
        )
        matched += int(np.isfinite(distances).sum())
    return matched / len(reference)


def run_engine(
    name: str, run: Callable[[Path], Path], out_dir: Path
) -> tuple[EngineSummary, pd.DataFrame]:
    """Runs one engine into out_dir/name and times it; returns its summary and trajectories."""
    start = time.perf_counter()
    txt = run(out_dir / name)
    seconds = time.perf_counter() - start
    tracks = load_trajectories_txt(txt)
    return summarize(name, seconds, tracks), tracks


def to_markdown(summaries: list[EngineSummary], agreement_share: float) -> str:
    lines = [
        "| Engine | Time (s) | Frames | Cells per frame | Trajectories | Mean track length |",
        "|---|---|---|---|---|---|",
    ]
    for s in summaries:
        lines.append(
            f"| {s.engine} | {s.seconds:.0f} | {s.frames} | {s.cells_per_frame:.1f} "
            f"| {s.trajectories} | {s.mean_track_length:.1f} |"
        )
    lines += [
        "",
        f"Classic detections also found by deep learning (within {MATCH_RADIUS_PX:g} px): "
        f"{agreement_share:.1%}",
    ]
    return "\n".join(lines) + "\n"
