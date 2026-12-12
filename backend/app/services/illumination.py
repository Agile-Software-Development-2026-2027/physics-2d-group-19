"""Illumination ring geometry for the preview viewer (35.2): centre, radius and lit mask."""

from io import BytesIO
from pathlib import Path

import numpy as np
import tifffile
from PIL import Image
from scipy.optimize import least_squares

# Lit = at least half of the brightest level; a high percentile ignores hot pixels.
MASK_LEVEL, PEAK_PERCENTILE = 0.5, 99.9
EDGE_PERCENTILES = (5, 95)  # inner and outer edge, without the faintest tails
MASK_RGBA = (255, 220, 0, 90)  # semi-transparent yellow over the grayscale frame
RING_FIELDS = ("center_x", "center_y", "radius", "inner_radius", "outer_radius")


def load_illumination(path: Path) -> np.ndarray:
    """Reads the TIFF at its own bit depth (Pillow cuts float TIFFs to 8 bits) as grayscale."""
    try:
        image = tifffile.imread(path).astype(float)
    except tifffile.TiffFileError as err:
        raise OSError("not a TIFF image") from err
    return image[..., :3].mean(axis=2) if image.ndim == 3 else image


def lit_mask(image: np.ndarray) -> np.ndarray:
    peak = float(np.percentile(image, PEAK_PERCENTILE))
    if peak <= 0:
        raise ValueError("The illumination image is completely dark")
    return image >= MASK_LEVEL * peak


def fit_ring(image: np.ndarray, mask: np.ndarray) -> dict[str, float]:
    """Least-squares circle on the lit pixels: right even for a ring cut by the frame."""
    ys, xs = np.nonzero(mask)
    # Capped at the peak level, so a hot pixel weighs no more than the ring.
    weights = np.sqrt(np.minimum(image[ys, xs], np.percentile(image, PEAK_PERCENTILE)))
    cx, cy = np.average(xs, weights=weights), np.average(ys, weights=weights)
    start = [cx, cy, np.average(np.hypot(xs - cx, ys - cy), weights=weights)]
    fit = least_squares(lambda c: weights * (np.hypot(xs - c[0], ys - c[1]) - c[2]), start)
    cx, cy, radius = fit.x
    inner, outer = np.percentile(np.hypot(xs - cx, ys - cy), EDGE_PERCENTILES)
    values = (round(float(v), 1) for v in (cx, cy, radius, inner, outer))
    return dict(zip(RING_FIELDS, values, strict=True))


def mask_png(mask: np.ndarray) -> bytes:
    rgba = np.zeros((*mask.shape, 4), dtype=np.uint8)
    rgba[mask] = MASK_RGBA
    buffer = BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
