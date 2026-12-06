import base64
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from app.security import create_access_token
from app.services.experiments_store import get_experiment, save_experiment

EXP49 = (Path(__file__).parent / "fixtures" / "exp49" / "illumination14.tiff").read_bytes()
URL = "/api/experiments/49/illumination/ring"
DARK_TIFF = (Path(__file__).parent / "fixtures" / "dark.tiff").read_bytes()


@pytest.fixture
def get(client, tmp_path):
    """Stores illumination14.tiff where the app keeps uploaded images, then calls the API."""

    def call(content=None, url=URL):
        if content is not None:
            folder = tmp_path / "experiments" / "illumination"
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "illumination14.tiff").write_bytes(content)
        token = create_access_token("operator")
        return client.get(url, headers={"Authorization": f"Bearer {token}"})

    return call


def test_ring_of_experiment_49(get):
    body = get(EXP49).json()
    # ctr = 0: the ring sits in the middle of the 1368 x 912 frame.
    assert (body["ill"], body["width"], body["height"]) == (14, 1368, 912)
    assert body["center_x"] == pytest.approx(684, abs=10)
    assert body["center_y"] == pytest.approx(456, abs=10)
    assert 150 < body["inner_radius"] < body["radius"] < body["outer_radius"] < 300
    png = base64.b64decode(body["mask"].removeprefix("data:image/png;base64,"))
    assert Image.open(BytesIO(png)).size == (1368, 912)


def test_linear_illumination_has_only_the_mask(get, tmp_path):
    save_experiment(tmp_path, get_experiment(tmp_path, 49).model_copy(update={"lin": 1}))
    body = get(EXP49).json()
    assert body["center_x"] is None and body["radius"] is None and body["mask"]


@pytest.mark.parametrize(
    ("content", "url", "status", "detail"),
    [
        (None, URL, 404, "Illumination image illumination14 not found"),
        (None, "/api/experiments/999999/illumination/ring", 404, "Experiment not found"),
        (DARK_TIFF, URL, 422, "The illumination image is completely dark"),
        (b"not an image", URL, 422, "The illumination image cannot be read"),
    ],
)
def test_errors(get, client, content, url, status, detail):
    response = get(content, url)
    assert (response.status_code, response.json()) == (status, {"detail": detail})
    assert client.get(URL).status_code == 401  # login required
