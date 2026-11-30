"""Start several experiments as one batch and follow its progress."""

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.config import get_settings
from app.schemas.batches import BatchCreate, BatchCreated, BatchStatus, SkippedExperiment
from app.services.batches import create_batch, read_batch, run_batch
from app.services.job_factory import JobInputStorageError, JobInputValidationError
from app.services.precheck import precheck

router = APIRouter(prefix="/jobs", tags=["batches"])


@router.post("/batch", status_code=202, response_model=BatchCreated)
def start_batch(body: BatchCreate, background_tasks: BackgroundTasks) -> BatchCreated:
    """Start the ready experiments one after the other; the others are listed in skipped."""
    settings = get_settings()
    data_dir = settings.data_dir

    items = precheck(settings, data_dir, body.exp_ids)
    ready = [item.exp_id for item in items if item.ready]
    skipped = [
        SkippedExperiment(exp_id=item.exp_id, reason=item.reason or "not ready")
        for item in items
        if not item.ready
    ]
    if not ready:
        raise HTTPException(422, "No experiment is ready")

    try:
        batch_id, job_ids = create_batch(data_dir, settings, ready, body.params, body.make_gif)
    except JobInputValidationError as exc:
        raise HTTPException(422, str(exc)) from None
    except JobInputStorageError as exc:
        raise HTTPException(500, str(exc)) from exc

    background_tasks.add_task(run_batch, data_dir, batch_id)
    return BatchCreated(batch_id=batch_id, job_ids=job_ids, skipped=skipped)


@router.get("/batch/{batch_id}", response_model=BatchStatus)
def get_batch(batch_id: str) -> dict:
    """Overall status, counts and one row per job; 404 for unknown or invalid IDs."""
    try:
        return read_batch(get_settings().data_dir, batch_id)
    except KeyError:
        raise HTTPException(404, "Batch not found") from None
