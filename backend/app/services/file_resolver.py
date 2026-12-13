"""Find an experiment's video, trajectories and illumination in the lab folders (US-30)."""

from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.schemas.experiment import ExperimentSettings
from app.services.frame_reader import SUPPORTED_MEDIA_EXTENSIONS
from app.services.paths_store import load_experiments_dir

# Same order as legacy-code/clam_pipeline/cli.py: microscope2D, photonicsLab, other.
FILE_PREFIXES = ("tAlgae", "tPhot", "td")
# For each prefix .avi, then the TIF stacks (US-36): the same list the upload accepts.
VIDEO_SUFFIXES = SUPPORTED_MEDIA_EXTENSIONS
ILLUMINATION_SUFFIXES = (".tiff", ".tif")


@dataclass(frozen=True)
class ResolvedFiles:
    """Absolute paths of the files found; None when a file is missing."""

    video: Path | None
    trajectories: Path | None
    illumination: Path | None


def _find_in(directory: Path | None, names: list[str]) -> Path | None:
    """Return the first existing regular file among names inside directory.

    Names are built by the backend from numbers only. The resolved path must stay
    inside the folder, so a symlink pointing elsewhere is ignored.
    """
    if directory is None:
        return None
    try:
        root = directory.resolve(strict=True)
    except OSError:
        return None
    if not root.is_dir():
        return None
    for name in names:
        try:
            candidate = (root / name).resolve(strict=True)
        except OSError:
            continue
        if candidate.is_relative_to(root) and candidate.is_file():
            return candidate
    return None


def _candidate_dirs(experiments_dir: Path | None, exp_id: int) -> list[Path]:
    """Return per-experiment subfolders and root directory to search."""
    if experiments_dir is None:
        return []
    return [
        experiments_dir / str(exp_id),
        experiments_dir / f"exp{exp_id}",
        experiments_dir / f"tAlgae{exp_id}",
        experiments_dir,
    ]


def _find_in_dirs(directories: list[Path], names: list[str]) -> Path | None:
    """Return the first matching file found across directories in order."""
    for directory in directories:
        found = _find_in(directory, names)
        if found is not None:
            return found
    return None


def resolve_files(settings: Settings, data_dir: Path, exp: ExperimentSettings) -> ResolvedFiles:
    """Look up the files of exp without reading or copying them."""
    exp_root = load_experiments_dir(data_dir)
    search_dirs = _candidate_dirs(exp_root, exp.exps)

    # Prefix order first, as in the lab code; for each prefix .avi, then the TIF stacks (US-36).
    video_names = [f"{prefix}{exp.exps}{ext}" for prefix in FILE_PREFIXES for ext in VIDEO_SUFFIXES]
    traj_names = [f"{prefix}{exp.exps}.txt" for prefix in FILE_PREFIXES]
    illumination_names = [f"illumination{exp.ill}{suffix}" for suffix in ILLUMINATION_SUFFIXES]

    video = _find_in_dirs(search_dirs, video_names) or _find_in(settings.video_dir, video_names)
    trajectories = _find_in_dirs(search_dirs, traj_names) or _find_in(
        settings.trajectories_dir, traj_names
    )
    # Per-experiment folder -> experiments root -> .env folder -> uploaded images (#75).
    illumination = (
        _find_in_dirs(search_dirs, illumination_names)
        or _find_in(settings.illumination_dir, illumination_names)
        or _find_in(data_dir / "experiments" / "illumination", illumination_names)
    )
    return ResolvedFiles(video=video, trajectories=trajectories, illumination=illumination)
