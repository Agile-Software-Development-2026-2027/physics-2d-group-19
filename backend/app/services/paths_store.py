"""Persist and load the workstation experiments root folder configured from the UI."""

import json
from pathlib import Path


def _paths_file(data_dir: Path) -> Path:
    return data_dir / "storage_paths.json"


def load_experiments_dir(data_dir: Path) -> Path | None:
    """Return the configured experiments root directory, or None if unset."""
    path = _paths_file(data_dir)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    raw = data.get("experiments_dir")
    if not isinstance(raw, str) or not raw.strip():
        return None
    return Path(raw.strip()).expanduser()


def save_experiments_dir(data_dir: Path, experiments_dir: str | None) -> Path | None:
    """Validate and save the workstation experiments root directory."""
    cleaned = (experiments_dir or "").strip()
    if cleaned:
        resolved = Path(cleaned).expanduser().resolve()
        if not resolved.is_dir():
            raise ValueError(f"Directory does not exist: {resolved}")
        payload: dict[str, str | None] = {"experiments_dir": str(resolved)}
    else:
        resolved = None
        payload = {"experiments_dir": None}

    data_dir.mkdir(parents=True, exist_ok=True)
    _paths_file(data_dir).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return resolved
