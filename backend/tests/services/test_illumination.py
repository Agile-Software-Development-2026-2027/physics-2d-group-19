from io import BytesIO

import numpy as np
import pytest
import tifffile
from PIL import Image

from app.services import illumination as il


# Centred ring, and a ring shifted right (ctr = 1) with more than half outside the frame.
@pytest.mark.parametrize(("cx", "cy", "radius"), [(300, 200, 120), (580, 200, 150)])
def test_ring_is_found(cx, cy, radius):
    ys, xs = np.indices((400, 600))
    image = 255 * np.exp(-(((np.hypot(xs - cx, ys - cy) - radius) / 30) ** 2))
    image[0, 0] = 10_000  # a hot pixel must not raise the threshold
    ring = il.fit_ring(image, il.lit_mask(image))
    assert ring["center_x"] == pytest.approx(cx, abs=2)
    assert ring["center_y"] == pytest.approx(cy, abs=2)
    assert ring["radius"] == pytest.approx(radius, abs=2)
    assert ring["inner_radius"] < ring["radius"] < ring["outer_radius"]


def test_float_tiff_keeps_fractions_and_values_above_255(tmp_path):
    field = np.array([[0.25, 300.5], [1000.75, 42.0]], dtype=np.float32)
    tifffile.imwrite(tmp_path / "ill.tiff", field)
    np.testing.assert_array_equal(il.load_illumination(tmp_path / "ill.tiff"), field)


def test_mask_png_is_transparent_outside_the_lit_area():
    mask = np.zeros((4, 6), dtype=bool)
    mask[1, 2] = True
    png = Image.open(BytesIO(il.mask_png(mask)))
    assert (png.mode, png.size) == ("RGBA", (6, 4))
    assert png.getpixel((2, 1)) == il.MASK_RGBA and png.getpixel((0, 0))[3] == 0
