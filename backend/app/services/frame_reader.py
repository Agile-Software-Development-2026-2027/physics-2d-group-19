"""Unified single-frame media reader for .avi videos and .tif/.tiff stacks (US-36)."""

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Self

import numpy as np
import pims
import tifffile

UNREADABLE_MEDIA = "Cannot read the video"
SUPPORTED_MEDIA_EXTENSIONS = (".avi", ".tif", ".tiff")
_TIFF_EXTS = (".tif", ".tiff")
# First bytes of a TIFF (little/big endian) and of a BigTIFF.
_TIFF_MAGIC = (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+")


def _extract_plane(frame: np.ndarray, channel: int) -> np.ndarray:
    if frame.ndim == 2:
        return np.asarray(frame, dtype=np.float32)
    if frame.ndim == 3 and 0 <= channel < frame.shape[2]:
        return np.asarray(frame[:, :, channel], dtype=np.float32)
    raise ValueError(f"Channel {channel} out of range" if frame.ndim == 3 else UNREADABLE_MEDIA)


def _natural_key(path: Path) -> list[int | str]:
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r"(\d+)", path.name)]


def _looks_like_tiff(path: Path) -> bool:
    try:
        with path.open("rb") as file:
            return file.read(4) in _TIFF_MAGIC
    except OSError as exc:
        raise ValueError(UNREADABLE_MEDIA) from exc


class FrameReader:
    """Common video/stack reader interface loading one 2D float32 frame at a time."""

    fps: float | None = None
    _n_frames = _channel = 0

    def __len__(self) -> int:
        return self._n_frames

    def _read_raw(self, index: int) -> np.ndarray:
        raise NotImplementedError

    def close(self) -> None:
        pass

    def _validate_open(self) -> None:
        if self._n_frames <= 0 or (self.fps is not None and self.fps <= 0):
            self.close()
            raise ValueError(UNREADABLE_MEDIA)
        try:
            self.get_frame(0)
        except Exception:
            self.close()
            raise

    def get_frame(self, index: int) -> np.ndarray:
        """Read and return a single 2D float32 frame by index."""
        if not 0 <= index < self._n_frames:
            raise IndexError(f"Frame {index} is outside the media (0-{self._n_frames - 1})")
        try:
            return _extract_plane(self._read_raw(index), self._channel)
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(UNREADABLE_MEDIA) from exc

    __getitem__ = get_frame

    def __iter__(self) -> Iterator[np.ndarray]:
        return (self.get_frame(i) for i in range(self._n_frames))

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


class AviFrameReader(FrameReader):
    """Reads .avi frames lazily through PIMS with the lab's frame count formula."""

    def __init__(self, path: Path, channel: int = 0) -> None:
        self._channel, self._video = channel, None
        try:
            self._video = pims.Video(str(path))
            self.fps = float(self._video.frame_rate)
            self._n_frames = int(self.fps * float(self._video.duration) - 1)
        except Exception as exc:
            raise ValueError(UNREADABLE_MEDIA) from exc
        self._validate_open()

    def _read_raw(self, index: int) -> np.ndarray:
        return self._video.get_frame(index)

    def close(self) -> None:
        if callable(getattr(self._video, "close", None)):
            self._video.close()


class TiffStackReader(FrameReader):
    """Reads a multi-page .tif/.tiff file or folder of TIFFs one frame at a time."""

    def __init__(self, path: Path, channel: int = 0) -> None:
        self._channel, self._tif, self._files = channel, None, None
        try:
            if path.is_dir():
                tiffs = (
                    p for p in path.iterdir() if p.is_file() and p.suffix.lower() in _TIFF_EXTS
                )
                self._files = sorted(tiffs, key=_natural_key)
                self._n_frames = len(self._files)
            else:
                self._tif = tifffile.TiffFile(str(path))
                self._n_frames = len(self._tif.pages)
        except Exception as exc:
            raise ValueError(UNREADABLE_MEDIA) from exc
        self._validate_open()

    def _read_raw(self, index: int) -> np.ndarray:
        if self._files is not None:
            return tifffile.imread(str(self._files[index]))
        return self._tif.pages[index].asarray()

    def close(self) -> None:
        if self._tif is not None:
            self._tif.close()


def open_frames(path: Path, channel: int = 0) -> FrameReader:
    """Open a supported .avi video or .tif/.tiff stack and return a lazy reader."""
    suffix = path.suffix.lower()
    if not suffix and not path.is_dir():
        # Uploads are stored as "content", without extension: tell the format from the bytes.
        suffix = ".tif" if _looks_like_tiff(path) else ".avi"
    if path.is_dir() or suffix in _TIFF_EXTS:
        return TiffStackReader(path, channel=channel)
    if suffix == ".avi":
        return AviFrameReader(path, channel=channel)
    raise ValueError(f"Unsupported media format: {suffix or path.name}")
