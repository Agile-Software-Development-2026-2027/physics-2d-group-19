"""Detection preview: finds the cells on one frame with the same functions as the tracking."""

from io import BytesIO
from pathlib import Path

import numpy as np
import pandas as pd
import trackpy as tp
from PIL import Image, ImageDraw

from app.schemas.params import TrackingParams
from app.services.frame_reader import open_frames
from core.tracking_core import subtract_background

# Enough frames to estimate the background without reading the whole video.
BACKGROUND_SAMPLE_SIZE = 50
# Red stands out on a grayscale frame, as in tp.annotate of the lab app.
CIRCLE_COLOR = (255, 0, 0)


def frame_count(video_path: Path) -> int:
    """Returns how many frames the tracking reads, using only the video metadata."""
    with open_frames(video_path) as reader:
        return len(reader)


def _read_frames(video_path: Path, indices: list[int], channel: int) -> np.ndarray:
    # One frame at a time: a .tif stack is never decoded whole.
    with open_frames(video_path, channel=channel) as reader:
        return np.stack([reader[i] for i in indices])


def detect_frame(
    video_path: Path, frame: int, params: TrackingParams
) -> tuple[np.ndarray, pd.DataFrame]:
    """Finds the cells on one frame; returns the frame and the positions found by trackpy."""
    n = frame_count(video_path)

    if frame < 0 or frame >= n:
        raise ValueError(f"Frame {frame} is outside the video (0-{n - 1})")

    if params.background_subtraction:
        sample = np.linspace(0, n - 1, num=min(BACKGROUND_SAMPLE_SIZE, n), dtype=int)
        # Include the chosen frame: the full tracking also estimates the background with it.
        with_frame = np.append(sample, frame)
        indices = np.unique(with_frame)
    else:
        indices = np.array([frame])

    frames = _read_frames(video_path, indices.tolist(), params.channel)
    # frames holds only the frames read, so look up where the chosen one is.
    position = int(np.searchsorted(indices, frame))
    image = frames[position]

    if params.background_subtraction:
        cleaned = subtract_background(frames, params.background_method)[position]
    else:
        cleaned = image

    tp.quiet()
    features = tp.locate(
        cleaned, params.diameter, minmass=params.minmass, invert=params.invert, engine="numba"
    )

    return image, features


def _to_rgb(frame: np.ndarray) -> Image.Image:
    # The frame comes from the video, so its values are already 0-255.
    gray = np.clip(frame, 0, 255).astype(np.uint8)
    return Image.fromarray(gray).convert("RGB")


def _png_bytes(image: Image.Image) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def render_png(frame: np.ndarray, positions: pd.DataFrame, diameter: int) -> bytes:
    """Draws a circle around each cell found on the frame; returns the image as PNG."""
    image = _to_rgb(frame)
    draw = ImageDraw.Draw(image)

    # Radius equal to the diameter: the circle surrounds the cell instead of covering its edge.
    radius = diameter
    # trackpy's x is the column and y the row, the same order Pillow expects.
    for x, y in zip(positions["x"], positions["y"], strict=True):
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), outline=CIRCLE_COLOR)

    return _png_bytes(image)


def raw_frame_png(video_path: Path, frame: int, channel: int) -> bytes:
    """Returns one frame as PNG, without detection; reads only that frame."""
    n = frame_count(video_path)
    if frame < 0 or frame >= n:
        raise ValueError(f"Frame {frame} is outside the video (0-{n - 1})")
    image = _read_frames(video_path, [frame], channel)[0]
    return _png_bytes(_to_rgb(image))
