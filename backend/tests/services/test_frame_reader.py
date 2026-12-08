import av
import numpy as np
import pytest

from app.services.frame_reader import UNREADABLE_MEDIA, open_frames


def _write_avi(path, n_frames=10, fps=10):
    with av.open(str(path), "w") as container:
        stream = container.add_stream("ffv1", rate=fps)
        stream.width, stream.height, stream.pix_fmt = 32, 24, "bgr0"
        for i in range(n_frames):
            img = np.zeros((24, 32, 3), dtype=np.uint8)
            img[:, :, 0] = i * 10
            img[:, :, 1] = i * 10 + 5
            container.mux(stream.encode(av.VideoFrame.from_ndarray(img, format="rgb24")))
        container.mux(stream.encode())
    return path


def test_avi_reader_single_frame_and_iteration(tmp_path):
    avi = _write_avi(tmp_path / "sample.avi", n_frames=6, fps=10)
    with open_frames(avi, channel=1) as reader:
        assert len(reader) == 5
        assert reader.fps == 10.0
        frame2 = reader[2]
        assert frame2.shape == (24, 32)
        assert frame2.dtype == np.float32
        assert float(frame2[0, 0]) == 25.0
        assert len(list(reader)) == 5
        with pytest.raises(IndexError):
            _ = reader[5]
        with pytest.raises(IndexError):
            _ = reader[-1]


def test_avi_reader_rejects_corrupt_or_unsupported(tmp_path):
    bad = tmp_path / "bad.avi"
    bad.write_bytes(b"not a video")
    with pytest.raises(ValueError, match=UNREADABLE_MEDIA):
        open_frames(bad)

    other = tmp_path / "notes.txt"
    other.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported media format"):
        open_frames(other)
