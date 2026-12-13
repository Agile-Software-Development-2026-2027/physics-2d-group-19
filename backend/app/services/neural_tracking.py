"""Deep-learning U-Net + LAP tracking engine adapter (38.3)."""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from app.services.frame_reader import open_frames
from app.services.tracking import _stack_background
from core.link_lap import LapParams, run_lap
from core.tracking_core import TrackingConfig, save_outputs
from core.unet_detect import (
    CPU_WARNING,
    UNetDetector,
    model_dir_problem,
    resolve_model_dir,
    torch_problem,
)

logger = logging.getLogger(__name__)
BACKGROUND_REQUIRED = "The deep learning tracking engine requires background subtraction"


class NeuralTrackingEngine:
    """Adapter running the PO's GPU U-Net detector and LAP linker frame by frame."""

    def __init__(self, model_dir: str | Path | None = None) -> None:
        self._model_dir = model_dir

    def run(
        self, video_path: Path, out_dir: Path, cfg: TrackingConfig, um_per_px: float | None = None
    ) -> Path:
        if not cfg.background_subtraction:
            raise ValueError(BACKGROUND_REQUIRED)
        if problem := (torch_problem() or model_dir_problem(self._model_dir)):
            raise ValueError(problem)

        detector = UNetDetector(resolve_model_dir(self._model_dir))
        if detector.device == "cpu":
            logger.warning(CPU_WARNING)

        ctx, rows = detector.cfg.context, []
        with open_frames(video_path, channel=cfg.channel) as reader:
            n_frames, bg = len(reader), _stack_background(reader, cfg.background_method)
            cache: dict[int, np.ndarray] = {}
            for t in range(n_frames):
                for stale in [k for k in cache if k < t - ctx]:
                    del cache[stale]
                indices = np.clip(np.arange(t - ctx, t + ctx + 1), 0, n_frames - 1)
                for i in map(int, indices):
                    if i not in cache:
                        cache[i] = reader[i]
                window = np.stack([cache[int(idx)] for idx in indices])
                pts, _ = detector.detect_points(window, bg, um_per_px=um_per_px)
                rows.extend((t, float(y), float(x)) for y, x in pts)

        if not rows:
            raise ValueError("No cells found in the video")

        tracks, _ = run_lap(pd.DataFrame(rows, columns=["frame", "y", "x"]), LapParams())
        out_dir.mkdir(parents=True, exist_ok=True)
        out_base = out_dir / video_path.stem
        save_outputs(tracks, out_base, filter_stubs=cfg.filter_stubs)
        return out_base.with_suffix(".txt")


def run_neural_tracking(
    video_path: Path,
    out_dir: Path,
    cfg: TrackingConfig,
    um_per_px: float | None = None,
    model_dir: str | Path | None = None,
) -> Path:
    """Run U-Net + LAP tracking and return out_dir / f'{video_path.stem}.txt'."""
    return NeuralTrackingEngine(model_dir).run(video_path, out_dir, cfg, um_per_px=um_per_px)
