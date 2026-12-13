import base64
import io
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.api import preview as preview_api
from app.config import get_settings
from app.security import create_access_token
from app.services import preview as preview_service
from app.services.file_resolver import ResolvedFiles
from app.services.uploads import save_upload


@pytest.fixture
def headers():
    return {"Authorization": f"Bearer {create_access_token('operator')}"}


@pytest.fixture
def video_id(client):
    # The content is never read: the service is replaced in every test.
    return save_upload(get_settings().data_dir, io.BytesIO(b"fake"), "clip.avi")


@pytest.fixture
def fake_service(monkeypatch):
    calls = {}

    def fake_detect(video_path, frame, params):
        calls["frame"] = frame
        calls["params"] = params
        return np.zeros((4, 6)), pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [1.0, 2.0, 3.0]})

    monkeypatch.setattr(preview_service, "detect_frame", fake_detect)
    monkeypatch.setattr(preview_service, "render_png", lambda frame, positions, diameter: b"png")
    return calls


def url(video_id, query=""):
    return f"/api/videos/{video_id}/preview{query}"


def test_preview_returns_frame_count_and_image(client, headers, video_id, fake_service):
    response = client.get(
        url(video_id, "?frame=5&diameter=7&minmass=100&background_method=median"),
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "frame": 5,
        "cell_count": 3,
        "image": "data:image/png;base64," + base64.b64encode(b"png").decode(),
    }
    # The query values reached the service.
    assert fake_service["frame"] == 5
    assert fake_service["params"].diameter == 7
    assert fake_service["params"].minmass == 100
    assert fake_service["params"].background_method == "median"


def test_missing_query_values_use_lab_defaults(client, headers, video_id, fake_service):
    response = client.get(url(video_id), headers=headers)

    assert response.status_code == 200
    assert fake_service["frame"] == 0
    assert fake_service["params"].diameter == 5
    assert fake_service["params"].minmass == 180
    assert fake_service["params"].background_method == "mean"


def test_preview_without_token(client, video_id, fake_service):
    response = client.get(url(video_id))

    assert response.status_code == 401


def test_unknown_video(client, headers, fake_service):
    response = client.get(url("000000000000"), headers=headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Video not found"


def test_even_diameter(client, headers, video_id, fake_service):
    response = client.get(url(video_id, "?diameter=6"), headers=headers)

    assert response.status_code == 422


def test_frame_outside_video(client, headers, video_id, monkeypatch):
    def out_of_range(video_path, frame, params):
        raise ValueError("Frame 999 is outside the video (0-28)")

    monkeypatch.setattr(preview_service, "detect_frame", out_of_range)

    response = client.get(url(video_id, "?frame=999"), headers=headers)

    assert response.status_code == 422
    assert response.json()["detail"] == "Frame 999 is outside the video (0-28)"


@pytest.fixture
def fake_frames(monkeypatch):
    calls = {}

    def fake_raw(video_path, frame, channel):
        calls["frame"] = frame
        return b"png"

    monkeypatch.setattr(preview_service, "frame_count", lambda video_path: 29)
    monkeypatch.setattr(preview_service, "raw_frame_png", fake_raw)
    return calls


def test_frame_count(client, headers, video_id, fake_frames):
    response = client.get(f"/api/videos/{video_id}/frames", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"frame_count": 29}


def test_raw_frame_is_a_png(client, headers, video_id, fake_frames):
    response = client.get(f"/api/videos/{video_id}/frames/3", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == b"png"
    assert fake_frames["frame"] == 3


@pytest.mark.parametrize("path", ["frames", "frames/0"])
def test_frames_of_unknown_video(client, headers, fake_frames, path):
    response = client.get(f"/api/videos/000000000000/{path}", headers=headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Video not found"


@pytest.mark.parametrize("path", ["frames", "frames/0"])
def test_frames_without_token(client, video_id, fake_frames, path):
    response = client.get(f"/api/videos/{video_id}/{path}")

    assert response.status_code == 401


def test_raw_frame_outside_video(client, headers, video_id, monkeypatch):
    def out_of_range(video_path, frame, channel):
        raise ValueError("Frame 999 is outside the video (0-28)")

    monkeypatch.setattr(preview_service, "raw_frame_png", out_of_range)

    response = client.get(f"/api/videos/{video_id}/frames/999", headers=headers)

    assert response.status_code == 422
    assert response.json()["detail"] == "Frame 999 is outside the video (0-28)"


# Experiment-resolved preview API tests


# Stub resolve_files to return a fake video path for experiment 49
@pytest.fixture
def resolved_exp49(monkeypatch):
    resolved = ResolvedFiles(video=Path("tAlgae49.avi"), trajectories=None, illumination=None)
    monkeypatch.setattr(preview_api, "resolve_files", lambda *a: resolved)
    return resolved


def test_experiment_frame_count(client, headers, resolved_exp49, fake_frames):
    # Returns the total frame count for a resolved experiment video
    response = client.get("/api/experiments/49/frames", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"frame_count": 29}


def test_experiment_raw_frame_is_a_png(client, headers, resolved_exp49, fake_frames):
    # Returns the requested raw frame as image/png
    response = client.get("/api/experiments/49/frames/3", headers=headers)

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == b"png"
    assert fake_frames["frame"] == 3


def test_experiment_preview_returns_frame_count_and_image(
    client, headers, resolved_exp49, fake_service
):
    # Runs detection preview with query parameters on the experiment's resolved video
    response = client.get(
        "/api/experiments/49/preview?frame=5&diameter=7&minmass=100&background_method=median",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json() == {
        "frame": 5,
        "cell_count": 3,
        "image": "data:image/png;base64," + base64.b64encode(b"png").decode(),
    }
    assert fake_service["frame"] == 5
    assert fake_service["params"].diameter == 7


@pytest.mark.parametrize("path", ["frames", "frames/0", "preview"])
def test_experiment_preview_unknown_experiment(client, headers, path):
    # Unknown experiment IDs return 404
    response = client.get(f"/api/experiments/999999/{path}", headers=headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Experiment not found"


@pytest.mark.parametrize("path", ["frames", "frames/0", "preview"])
def test_experiment_preview_missing_video(client, headers, monkeypatch, path):
    # Registered experiment without a resolved video returns 404
    empty = ResolvedFiles(video=None, trajectories=None, illumination=None)
    monkeypatch.setattr(preview_api, "resolve_files", lambda *a: empty)

    response = client.get(f"/api/experiments/49/{path}", headers=headers)

    assert response.status_code == 404
    assert response.json()["detail"] == "Video of experiment 49 not found"


@pytest.mark.parametrize("path", ["frames", "frames/0", "preview"])
def test_experiment_preview_without_token(client, resolved_exp49, path):
    # All experiment preview endpoints require authentication
    response = client.get(f"/api/experiments/49/{path}")

    assert response.status_code == 401
