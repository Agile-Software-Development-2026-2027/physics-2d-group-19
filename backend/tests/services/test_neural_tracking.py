import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest
import tifffile

from app.services import neural_tracking
from app.services.neural_tracking import BACKGROUND_REQUIRED, run_neural_tracking
from core.clam_pipeline.io import load_trajectories_txt
from core.unet_detect import CPU_WARNING, find_peaks
from tests.core.test_smoke import SIZE, START_POSITIONS, TRACKING_CONFIG


def test_neural_tracking_links_tif_stack_to_legacy_txt(tmp_path, monkeypatch, caplog):
    n_frames = 6
    yy, xx = np.mgrid[:SIZE, :SIZE]
    stack = np.zeros((n_frames, SIZE, SIZE), dtype=np.float32)
    for t in range(n_frames):
        for y0, x0 in START_POSITIONS:
            stack[t] += 200 * np.exp(-((yy - y0) ** 2 + (xx - x0 - t) ** 2) / (2 * 1.5**2))
    tif_path = tmp_path / "tAlgae49.tif"
    tifffile.imwrite(tif_path, stack)
    seen_scales: list[float | None] = []

    class FakeDetector:
        device, cfg = "cpu", SimpleNamespace(context=1)

        def __init__(self, model_dir):
            assert model_dir == tmp_path

        def detect_points(self, frames, background, um_per_px=None):
            seen_scales.append(um_per_px)
            pts = find_peaks((frames[1] - background) / 200.0, threshold=0.4)
            return pts, np.ones(len(pts), dtype=np.float32)

    monkeypatch.setattr(neural_tracking, "torch_problem", lambda: None)
    monkeypatch.setattr(neural_tracking, "model_dir_problem", lambda _: None)
    monkeypatch.setattr(neural_tracking, "resolve_model_dir", lambda _: tmp_path)
    monkeypatch.setattr(neural_tracking, "UNetDetector", FakeDetector)
    with caplog.at_level("WARNING"):
        txt = run_neural_tracking(tif_path, tmp_path / "out", TRACKING_CONFIG, um_per_px=2.268)
    df = load_trajectories_txt(txt)
    assert df["tag"].nunique() == len(START_POSITIONS) and len(df) == n_frames * len(
        START_POSITIONS
    )
    assert set(seen_scales) == {2.268} and CPU_WARNING in caplog.text


def test_neural_tracking_prerequisite_and_empty_errors(tmp_path, monkeypatch):
    tif = tmp_path / "tAlgae49.tif"
    tifffile.imwrite(tif, np.zeros((4, 16, 16), dtype=np.float32))
    no_bg = dataclasses.replace(TRACKING_CONFIG, background_subtraction=False)
    with pytest.raises(ValueError, match=BACKGROUND_REQUIRED):
        run_neural_tracking(tif, tmp_path / "out", no_bg)
    monkeypatch.setattr(neural_tracking, "torch_problem", lambda: "torch missing")
    pytest.raises(ValueError, run_neural_tracking, tif, tmp_path / "out", TRACKING_CONFIG)
    monkeypatch.setattr(neural_tracking, "torch_problem", lambda: None)
    monkeypatch.setattr(neural_tracking, "model_dir_problem", lambda _: "model missing")
    pytest.raises(ValueError, run_neural_tracking, tif, tmp_path / "out", TRACKING_CONFIG)

    class EmptyDetector:
        device, cfg = "cuda", SimpleNamespace(context=0)

        def __init__(self, _):
            pass

        def detect_points(self, *_a, **_kw):
            return np.empty((0, 2)), np.empty(0)

    monkeypatch.setattr(neural_tracking, "model_dir_problem", lambda _: None)
    monkeypatch.setattr(neural_tracking, "resolve_model_dir", lambda _: tmp_path)
    monkeypatch.setattr(neural_tracking, "UNetDetector", EmptyDetector)
    with pytest.raises(ValueError, match="No cells found in the video"):
        run_neural_tracking(tif, tmp_path / "out", TRACKING_CONFIG)
