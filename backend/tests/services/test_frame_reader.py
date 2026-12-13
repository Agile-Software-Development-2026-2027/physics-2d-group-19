import av
import numpy as np
import pytest
import tifffile

from app.services.frame_reader import UNREADABLE_MEDIA, open_frames


def test_avi_reader_single_frame_and_iteration(tmp_path):
    avi = tmp_path / "sample.avi"
    with av.open(str(avi), "w") as container:
        s = container.add_stream("ffv1", rate=10)
        s.width, s.height, s.pix_fmt = 32, 24, "bgr0"
        for i in range(6):
            img = np.stack([np.full((24, 32), i * 10 + c, dtype=np.uint8) for c in (0, 5, 0)], -1)
            container.mux(s.encode(av.VideoFrame.from_ndarray(img, format="rgb24")))
        container.mux(s.encode())
    with open_frames(avi, channel=1) as reader:
        assert (len(reader), reader.fps) == (5, 10.0)
        assert reader[2].shape == (24, 32) and reader[2].dtype == np.float32
        assert float(reader.get_frame(2)[0, 0]) == 25.0 and len(list(reader)) == 5
        pytest.raises(IndexError, reader.get_frame, -1)
        pytest.raises(IndexError, reader.get_frame, 5)


def test_tiff_multipage_reads_lazily_and_supports_rgb(tmp_path, monkeypatch):
    tif_path = tmp_path / "stack.tif"
    tifffile.imwrite(
        tif_path, np.stack([np.full((16, 20), i * 100, np.uint16) for i in range(8)]), imagej=True
    )
    read_pages, real_asarray = [], tifffile.TiffPage.asarray
    monkeypatch.setattr(
        tifffile.TiffPage,
        "asarray",
        lambda p, *a, **k: (read_pages.append(p.index), real_asarray(p, *a, **k))[1],
    )
    with open_frames(tif_path) as reader:
        assert (len(reader), reader.fps) == (8, None) and read_pages == [0]
        f5 = reader[5]
        assert f5.shape == (16, 20) and f5.dtype == np.float32 and float(f5[0, 0]) == 500.0
        assert read_pages == [0, 5]
    rgb_path = tmp_path / "rgb.tiff"
    tifffile.imwrite(
        rgb_path, np.full((3, 12, 14, 3), [0, 1, 2], dtype=np.uint8), photometric="rgb"
    )
    with open_frames(rgb_path, channel=2) as rgb_reader:
        assert float(rgb_reader[1][0, 0]) == 2.0
    pytest.raises(ValueError, open_frames, rgb_path, 5)


def test_tiff_folder_natural_order_and_errors(tmp_path):
    folder = tmp_path / "frames"
    folder.mkdir()
    for idx in (2, 10, 1):
        tifffile.imwrite(folder / f"img_{idx}.tif", np.full((8, 8), idx, dtype=np.uint8))
    with open_frames(folder) as reader:
        assert [float(f[0, 0]) for f in reader] == [1.0, 2.0, 10.0]
    (tmp_path / "empty").mkdir()
    for target in (tmp_path / "bad.avi", tmp_path / "bad.tif", tmp_path / "empty"):
        if target.suffix:
            target.write_bytes(b"corrupted")
        with pytest.raises(ValueError, match=UNREADABLE_MEDIA):
            open_frames(target)
    (tmp_path / "notes.txt").write_text("hello", encoding="utf-8")
    pytest.raises(ValueError, open_frames, tmp_path / "notes.txt")
