from pathlib import Path

import pytest

from app.config import Settings
from app.schemas.experiment import ExperimentSettings
from app.services.file_resolver import resolve_files
from app.services.paths_store import load_experiments_dir, save_experiments_dir


def test_save_and_load_experiments_dir(tmp_path: Path) -> None:
    exp_root = tmp_path / "lab_data"
    exp_root.mkdir()

    saved = save_experiments_dir(tmp_path, str(exp_root))
    assert saved == exp_root.resolve()
    assert load_experiments_dir(tmp_path) == exp_root.resolve()


def test_save_nonexistent_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        save_experiments_dir(tmp_path, str(tmp_path / "does_not_exist"))


def test_resolve_files_from_experiment_subfolder(tmp_path: Path) -> None:
    exp_root = tmp_path / "experiments_root"
    exp_folder = exp_root / "49"
    exp_folder.mkdir(parents=True)
    video_file = exp_folder / "tAlgae49.tif"
    ill_file = exp_folder / "illumination14.tiff"
    video_file.write_bytes(b"fake-tif")
    ill_file.write_bytes(b"fake-ill")

    save_experiments_dir(tmp_path, str(exp_root))
    exp = ExperimentSettings(
        exps=49,
        exp_type=1,
        ill=14,
        intensity=10.0,
        pix_arr=0.5,
        no_skip=True,
        ctr=0,
        fluo=0,
        lin=0,
        axis=0,
    )
    resolved = resolve_files(Settings(data_dir=tmp_path), tmp_path, exp)
    assert resolved.video == video_file.resolve()
    assert resolved.illumination == ill_file.resolve()
