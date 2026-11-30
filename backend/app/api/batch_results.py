"""Aggregated plots and merged CSVs of a finished batch (US-32, 32.2).

Same shape and checks as api/plots.py and api/results.py, but the files are read
from batches/<batch_id>/aggregate/, written by services/aggregate.py (32.1).
"""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import get_settings
from app.schemas import ResultFileItem
from app.services.batches import batch_dir, read_batch
from app.services.plots import PLOT_NAMES
from app.services.results import RESULT_NAMES

router = APIRouter(prefix="/jobs/batch", tags=["batch-results"])

# Batch states in which every job has finished (see read_batch).
FINISHED = ("done", "done_with_errors")


def _aggregate_dir(batch_id: str) -> tuple[Path, dict]:
    """Return the aggregate folder and state of a finished batch.

    404 if the ID is invalid or unknown, 409 if the jobs or the aggregation
    are not finished, or the aggregation failed.
    """
    data_dir = get_settings().data_dir
    try:
        batch = read_batch(data_dir, batch_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found") from None

    aggregate = batch["aggregate"]
    if batch["status"] not in FINISHED or aggregate.get("status") != "done":
        raise HTTPException(status_code=409, detail="Batch aggregate not available")

    return batch_dir(data_dir, batch_id) / "aggregate", aggregate


@router.get("/{batch_id}/plots")
def list_batch_plots(batch_id: str) -> list[dict[str, str | None]]:
    directory, aggregate = _aggregate_dir(batch_id)
    plots_dir = directory / "plots"
    errors = aggregate.get("plots") or {}
    items = []
    for name in PLOT_NAMES:
        error = errors.get(name)
        exists = (plots_dir / f"{name}.png").is_file()
        url = f"/api/jobs/batch/{batch_id}/plots/{name}.png" if error is None and exists else None
        items.append({"name": name, "url": url, "error": error})
    return items


@router.get("/{batch_id}/plots/{filename}")
def get_batch_plot(batch_id: str, filename: str) -> FileResponse:
    # Check the name against the known plots before building any path,
    # so a request like ../batch.json can never read other files.
    if filename.removesuffix(".png") not in PLOT_NAMES or not filename.endswith(".png"):
        raise HTTPException(status_code=404, detail="Plot not found")

    directory, _ = _aggregate_dir(batch_id)
    path = directory / "plots" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Plot not found")
    return FileResponse(path, media_type="image/png")


@router.get("/{batch_id}/results")
def list_batch_results(batch_id: str) -> list[ResultFileItem]:
    directory, aggregate = _aggregate_dir(batch_id)
    results_dir = directory / "results"
    errors = aggregate.get("results") or {}

    # Only the merged CSVs that were produced (ResultFileItem.url can't be None).
    items = []
    for name in RESULT_NAMES:
        if errors.get(name) is None and (results_dir / f"{name}.csv").is_file():
            url = f"/api/jobs/batch/{batch_id}/results/{name}.csv"
            items.append(ResultFileItem(name=name, url=url))
    return items


@router.get("/{batch_id}/results/{filename}")
def get_batch_result(batch_id: str, filename: str) -> FileResponse:
    # Same whitelist check as the plots, against the known CSV names.
    if filename.removesuffix(".csv") not in RESULT_NAMES or not filename.endswith(".csv"):
        raise HTTPException(status_code=404, detail="Result not found")

    directory, _ = _aggregate_dir(batch_id)
    path = directory / "results" / filename
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Result not found")
    return FileResponse(path, media_type="text/csv", filename=filename)
