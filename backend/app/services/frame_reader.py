"""Unified single-frame media reader for .avi videos and .tif/.tiff stacks (US-36)."""

from collections.abc import Iterator
from pathlib import Path
from typing import Protocol, Self

import numpy as np
import pims

UNREADABLE_MEDIA = "Cannot read the video"


class FrameReader(Protocol):
    """Common video/stack reader interface loading one 2D float32 frame at a time."""

    @property
    def fps(self) -> float | None: ...

    def __len__(self) -> int: ...

    def __getitem__(self, index: int) -> np.ndarray: ...

    def get_frame(self, index: int) -> np.ndarray: ...

    def __iter__(self) -> Iterator[np.ndarray]: ...

    def close(self) -> None: ...

    def __enter__(self) -> Self: ...

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None: ...


def _extract_plane(frame: np.ndarray, channel: int) -> np.ndarray:
    if frame.ndim == 2:
        return np.asarray(frame, dtype=np.float32)
    if frame.ndim == 3:
        if channel < 0 or channel >= frame.shape[2]:
            raise ValueError(f"Channel {channel} out of range for shape {frame.shape}")
        return np.asarray(frame[:, :, channel], dtype=np.float32)
    raise ValueError(UNREADABLE_MEDIA)


class _BaseFrameReader:
    def __len__(self) -> int:
        raise NotImplementedError

    def get_frame(self, index: int) -> np.ndarray:
        raise NotImplementedError

    def close(self) -> None:
        raise NotImplementedError

    def _check_index(self, index: int) -> int:
        n = len(self)
        if index < 0 or index >= n:
            raise IndexError(f"Frame {index} is outside the media (0-{n - 1})")
        return index

    def __getitem__(self, index: int) -> np.ndarray:
        return self.get_frame(index)

    def __iter__(self) -> Iterator[np.ndarray]:
        for i in range(len(self)):
            yield self.get_frame(i)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()


class AviFrameReader(_BaseFrameReader):
    """Reads .avi frames lazily through PIMS with the lab's frame count formula."""

    def __init__(self, path: Path, channel: int = 0) -> None:
        self._channel = channel
        self._video = None
        try:
            self._video = pims.Video(str(path))
            fps = float(self._video.frame_rate)
            n_frames = int(fps * float(self._video.duration) - 1)
            first = self._video.get_frame(0)
        except Exception as exc:
            raise ValueError(UNREADABLE_MEDIA) from exc
        if n_frames <= 0 or fps <= 0:
            self.close()
            raise ValueError(UNREADABLE_MEDIA)
        try:
            _extract_plane(first, channel)
        except Exception:
            self.close()
            raise
        self._fps = fps
        self._n_frames = n_frames

    @property
    def fps(self) -> float | None:
        return self._fps

    def __len__(self) -> int:
        return self._n_frames

    def get_frame(self, index: int) -> np.ndarray:
        idx = self._check_index(index)
        try:
            raw = self._video.get_frame(idx)
        except Exception as exc:
            raise ValueError(UNREADABLE_MEDIA) from exc
        return _extract_plane(raw, self._channel)

    def close(self) -> None:
        close_fn = getattr(self._video, "close", None)
        if callable(close_fn):
            close_fn()


def open_frames(path: Path, channel: int = 0) -> FrameReader:
    """Open a supported media path and return a lazy single-frame reader."""
    suffix = path.suffix.lower()
    if suffix == ".avi":
        return AviFrameReader(path, channel=channel)
    raise ValueError(f"Unsupported media format: {suffix or path.name}")
