"""Unified single-frame media reader for .avi videos and .tif/.tiff stacks (US-36)."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol, Self

import numpy as np
import pims
import tifffile

UNREADABLE_MEDIA = "Cannot read the video"
SUPPORTED_MEDIA_EXTENSIONS = (".avi", ".tif", ".tiff")
_TIFF_EXTENSIONS = (".tif", ".tiff")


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


def _natural_key(path: Path) -> list[int | str]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)]


class _BaseFrameReader:
    @property
    def fps(self) -> float | None:
        return None

    def __len__(self) -> int:
        raise NotImplementedError

    def get_frame(self, index: int) -> np.ndarray:
        raise NotImplementedError

    def close(self) -> None:
        pass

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
        self._channel, self._video = channel, None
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
        self._fps, self._n_frames = fps, n_frames

    @property
    def fps(self) -> float | None:
        return self._fps

    def __len__(self) -> int:
        return self._n_frames

    def get_frame(self, index: int) -> np.ndarray:
        idx = self._check_index(index)
        try:
            return _extract_plane(self._video.get_frame(idx), self._channel)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(UNREADABLE_MEDIA) from exc

    def close(self) -> None:
        close_fn = getattr(self._video, "close", None)
        if callable(close_fn):
            close_fn()


class TiffStackReader(_BaseFrameReader):
    """Reads a multi-page .tif/.tiff file or folder of TIFFs one frame at a time."""

    def __init__(self, path: Path, channel: int = 0) -> None:
        self._channel, self._tif, self._files = channel, None, None
        try:
            if path.is_dir():
                files = [
                    p
                    for p in path.iterdir()
                    if p.is_file() and p.suffix.lower() in _TIFF_EXTENSIONS
                ]
                self._files = sorted(files, key=_natural_key)
                n_frames = len(self._files)
            else:
                self._tif = tifffile.TiffFile(str(path))
                n_frames = len(self._tif.pages)
        except Exception as exc:
            raise ValueError(UNREADABLE_MEDIA) from exc
        if n_frames <= 0:
            self.close()
            raise ValueError(UNREADABLE_MEDIA)
        self._n_frames = n_frames
        try:
            self.get_frame(0)
        except Exception:
            self.close()
            raise

    def __len__(self) -> int:
        return self._n_frames

    def get_frame(self, index: int) -> np.ndarray:
        idx = self._check_index(index)
        try:
            raw = (
                tifffile.imread(str(self._files[idx]))
                if self._files is not None
                else self._tif.pages[idx].asarray()
            )
        except Exception as exc:
            raise ValueError(UNREADABLE_MEDIA) from exc
        return _extract_plane(raw, self._channel)

    def close(self) -> None:
        if self._tif is not None:
            self._tif.close()


def open_frames(path: Path, channel: int = 0) -> FrameReader:
    """Open a supported .avi video or .tif/.tiff stack and return a lazy reader."""
    if path.is_dir():
        return TiffStackReader(path, channel=channel)
    suffix = path.suffix.lower()
    if suffix == ".avi":
        return AviFrameReader(path, channel=channel)
    if suffix in _TIFF_EXTENSIONS:
        return TiffStackReader(path, channel=channel)
    raise ValueError(f"Unsupported media format: {suffix or path.name}")
