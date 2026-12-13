"""Tracking service: turns a video into cell trajectories, like the lab's tracking_algae.py."""

from pathlib import Path
from typing import Protocol

import numpy as np
import pims
import trackpy as tp

from app.services.frame_reader import UNREADABLE_MEDIA, FrameReader, open_frames
from app.services.preview import BACKGROUND_SAMPLE_SIZE
from core.tracking_core import (
    TrackingConfig,
    load_linked_df,
    load_video_to_ram,
    run_link_in_h5,
    run_locate_to_h5,
    save_outputs,
    subtract_background,
)

# Shown to the operator, in the job status and by the upload endpoint (17.1).
VIDEO_UNREADABLE = UNREADABLE_MEDIA
# Frames of a TIF stack located together: bounds the RAM to one block, not the whole stack.
LOCATE_CHUNK_SIZE = 200


class TrackingEngine(Protocol):
    """Produce out_dir / f"{video_path.stem}.txt" with frame,y,x,particle columns."""

    def run(self, video_path: Path, out_dir: Path, cfg: TrackingConfig) -> Path: ...


def check_video(video_path: Path) -> tuple[int, float | None]:
    """Returns (frames, fps) without loading the media; ValueError if it can't be read.

    The frame count matches the frames the tracking will process. fps is None for TIF stacks.
    """
    with open_frames(video_path) as reader:
        return len(reader), reader.fps


def _is_stack(path: Path) -> bool:
    return path.is_dir() or path.suffix.lower() in (".tif", ".tiff")


def _stack_background(reader: FrameReader, method: str) -> np.ndarray:
    """Background of a TIF stack, reading one frame at a time."""
    if method == "mean":
        total = np.zeros(reader[0].shape, dtype=np.float64)
        for frame in reader:
            total += frame
        return (total / len(reader)).astype(np.float32)
    if method == "median":
        # An exact median needs every frame in RAM: use an even sample, as the preview does.
        n = len(reader)
        sample = np.unique(np.linspace(0, n - 1, num=min(BACKGROUND_SAMPLE_SIZE, n), dtype=int))
        return np.median(np.stack([reader[i] for i in sample]), axis=0)
    raise ValueError("background method must be 'mean' or 'median'")


def _locate_stack(path: Path, h5_path: Path, cfg: TrackingConfig) -> int:
    """Locates the cells of a TIF stack block by block; returns the number of frames."""
    with open_frames(path, channel=cfg.channel) as reader:
        n_frames = len(reader)
        bg = _stack_background(reader, cfg.background_method) if cfg.background_subtraction else 0
        for start in range(0, n_frames, LOCATE_CHUNK_SIZE):
            stop = min(start + LOCATE_CHUNK_SIZE, n_frames)
            # frame_no keeps trackpy's frame numbers right across the blocks.
            block = [pims.Frame(reader[i] - bg, frame_no=i) for i in range(start, stop)]
            run_locate_to_h5(block, h5_path, cfg)
    return n_frames


class TrackpyTrackingEngine:
    """Adapter for the existing Trackpy tracking process."""

    def run(self, video_path: Path, out_dir: Path, cfg: TrackingConfig) -> Path:
        """Returns out_dir / f"{video_path.stem}.txt"."""
        out_dir.mkdir(parents=True, exist_ok=True)
        out_base = out_dir / video_path.stem
        h5_path = out_base.with_suffix(".h5")
        # Every job starts from scratch: a stale store would mix old and new positions.
        h5_path.unlink(missing_ok=True)

        # Stops a broken file before allocating the whole video in RAM.
        check_video(video_path)
        if _is_stack(video_path):
            n_frames = _locate_stack(video_path, h5_path, cfg)
        else:
            try:
                frames, _fps, _duration = load_video_to_ram(video_path, cfg.channel)
            except MemoryError:  # the video is fine, the machine is short of RAM
                raise
            except Exception as exc:  # a file that opens but is corrupted further on
                raise ValueError(VIDEO_UNREADABLE) from exc
            n_frames = frames.shape[0]
            if cfg.background_subtraction:
                frames = subtract_background(frames, cfg.background_method)

            run_locate_to_h5(frames, h5_path, cfg)
            del frames  # the whole video is in RAM

        # Linking an empty store fails with an unclear StopIteration, so check before it.
        with tp.PandasHDFStoreBig(str(h5_path)) as store:
            if not store.frames:
                raise ValueError("No cells found in the video")

        run_link_in_h5(h5_path, cfg, nFrames=n_frames)
        save_outputs(load_linked_df(h5_path), out_base, filter_stubs=cfg.filter_stubs)
        return out_base.with_suffix(".txt")


DEFAULT_TRACKING_ENGINE: TrackingEngine = TrackpyTrackingEngine()


def run_tracking(video_path: Path, out_dir: Path, cfg: TrackingConfig) -> Path:
    """Returns out_dir / f"{video_path.stem}.txt"."""
    return DEFAULT_TRACKING_ENGINE.run(video_path, out_dir, cfg)
