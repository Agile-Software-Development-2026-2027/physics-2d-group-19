import pandas as pd
import pytest

from app.services.engine_comparison import agreement, summarize, to_markdown


def _tracks(rows):
    return pd.DataFrame(rows, columns=["snap", "y_px", "x_px", "tag"])


# Two cells seen in two frames each.
CLASSIC = _tracks([(0, 10, 10, 1), (1, 10, 11, 1), (0, 30, 30, 2), (1, 30, 31, 2)])


def test_summary_counts_frames_cells_and_tracks():
    s = summarize("classic", 3.0, CLASSIC)

    assert (s.frames, s.cells_per_frame, s.trajectories, s.mean_track_length) == (2, 2.0, 2, 2.0)


def test_agreement_counts_detections_within_the_radius():
    # Finds the first cell in both frames (1 px off in frame 0), misses the second.
    neural = _tracks([(0, 11, 10, 7), (1, 10, 11, 7), (0, 50, 50, 8)])

    assert agreement(CLASSIC, neural) == pytest.approx(0.5)


def test_agreement_with_a_frame_the_other_engine_missed():
    neural = _tracks([(0, 10, 10, 1)])

    assert agreement(CLASSIC, neural) == pytest.approx(0.25)


def test_report_has_one_row_per_engine():
    rows = [summarize("classic", 3.0, CLASSIC), summarize("deep_learning", 1.0, CLASSIC)]

    report = to_markdown(rows, 0.5)

    assert "| classic | 3 | 2 | 2.0 | 2 | 2.0 |" in report
    assert "| deep_learning | 1 | 2 | 2.0 | 2 | 2.0 |" in report
    assert "50.0%" in report
