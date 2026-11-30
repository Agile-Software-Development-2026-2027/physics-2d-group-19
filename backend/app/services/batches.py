"""Disk-backed batch job creation, sequential execution, and status aggregation."""

import json
import logging
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from app.config import Settings
from app.schemas.params import ProcessingParams
from app.services.job_factory import prepare_job
from app.services.jobs_store import read_status
from app.services.pipeline import run_job

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from app.services.aggregate import AggregateResult


def _save_batch(directory: Path, payload: dict) -> None:
    serialized = json.dumps(payload, indent=2)
    temporary = directory / "batch.json.tmp"
    temporary.write_text(serialized, encoding="utf-8")
    os.replace(temporary, directory / "batch.json")


def _load_batch_raw(data_dir: Path, batch_id: str) -> dict:
    directory = batch_dir(data_dir, batch_id)
    try:
        return json.loads((directory / "batch.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise KeyError(batch_id) from exc


def batch_dir(data_dir: Path, batch_id: str) -> Path:
    """Resolve an existing batch; invalid or unknown IDs raise KeyError."""
    if not isinstance(batch_id, str) or re.fullmatch(r"[0-9a-f]{12}", batch_id) is None:
        raise KeyError(batch_id)
    directory = data_dir / "batches" / batch_id
    if not directory.is_dir():
        raise KeyError(batch_id)
    return directory


def aggregate_batch(data_dir: Path, batch_id: str) -> "AggregateResult":
    """Load the service lazily to avoid a cycle with batch path resolution."""
    from app.services.aggregate import aggregate_batch as aggregate

    return aggregate(data_dir, batch_id)


def create_batch(
    data_dir: Path,
    settings: Settings,
    exp_ids: list[int],
    params: ProcessingParams | None,
    make_gif: bool = False,
) -> tuple[str, list[str]]:
    """Create a job for each experiment ID and persist batches/<batch_id>/batch.json."""
    resolved_params = params if params is not None else ProcessingParams()
    job_ids = [
        prepare_job(
            data_dir=data_dir,
            settings=settings,
            exp_id=exp_id,
            params=resolved_params,
            make_gif=make_gif,
        )
        for exp_id in exp_ids
    ]

    batches_root = data_dir / "batches"
    batches_root.mkdir(parents=True, exist_ok=True)
    while True:
        batch_id = uuid.uuid4().hex[:12]
        directory = batches_root / batch_id
        try:
            directory.mkdir()
        except FileExistsError:
            continue
        break

    _save_batch(
        directory,
        {
            "batch_id": batch_id,
            "created_at": datetime.now(UTC).isoformat(),
            "exp_ids": list(exp_ids),
            "job_ids": job_ids,
            "params": resolved_params.model_dump(mode="json"),
            "make_gif": make_gif,
            "aggregate": {"status": "pending", "error": None},
        },
    )
    return batch_id, job_ids


def run_batch(data_dir: Path, batch_id: str) -> None:
    """Run each job in order and trigger batch aggregation at the end."""
    payload = _load_batch_raw(data_dir, batch_id)
    # Invalidate the previous attempt's output map before a rerun starts.
    payload["aggregate"] = {"status": "pending", "error": None}
    _save_batch(batch_dir(data_dir, batch_id), payload)
    for job_id in payload["job_ids"]:
        try:
            run_job(data_dir, job_id)
        except Exception:
            logger.exception("Unexpected error running job %s in batch %s", job_id, batch_id)

    try:
        aggregate_state = aggregate_batch(data_dir, batch_id)
    except Exception as exc:
        logger.exception("Batch %s aggregation failed", batch_id)
        aggregate_state = {
            "status": "error",
            "error": str(exc),
            "exp_ids": [],
            "plots": {},
            "results": {},
        }

    latest = _load_batch_raw(data_dir, batch_id)
    latest["aggregate"] = aggregate_state
    _save_batch(batch_dir(data_dir, batch_id), latest)


def read_batch(data_dir: Path, batch_id: str) -> dict:
    """Read batch.json and compute overall status and counts from each job's status.json."""
    payload = _load_batch_raw(data_dir, batch_id)
    jobs: list[dict] = []
    done_count = 0
    failed_count = 0
    for exp_id, job_id in zip(payload["exp_ids"], payload["job_ids"], strict=True):
        job_status = read_status(data_dir, job_id)
        state = job_status["status"]
        if state == "done":
            done_count += 1
        elif state == "error":
            failed_count += 1
        jobs.append(
            {
                "exp_id": exp_id,
                "job_id": job_id,
                "status": state,
                "error": job_status.get("error"),
            }
        )

    total = len(jobs)
    if all(item["status"] == "queued" for item in jobs):
        batch_status = "queued"
    elif done_count + failed_count == total:
        batch_status = "done" if failed_count == 0 else "done_with_errors"
    else:
        batch_status = "running"

    return {
        "batch_id": payload["batch_id"],
        "status": batch_status,
        "total": total,
        "done": done_count,
        "failed": failed_count,
        "jobs": jobs,
        "aggregate": payload.get("aggregate", {"status": "pending", "error": None}),
    }
