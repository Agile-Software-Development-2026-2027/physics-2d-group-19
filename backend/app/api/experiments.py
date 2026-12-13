import logging
import os
import shutil
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.config import get_settings
from app.schemas.experiment import (
    ExperimentBatchCreate,
    ExperimentBatchCreated,
    ExperimentImportResult,
    ExperimentSettings,
    IlluminationUploadResponse,
)
from app.services.experiments_store import (
    find_existing,
    get_experiment,
    list_experiments,
    save_experiment,
    save_experiments,
)
from app.services.paths_store import load_experiments_dir, save_experiments_dir
from app.services.settings_io import BadSettingsLine, export_settings, import_settings
from app.services.uploads import save_upload, upload_path

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/experiments", tags=["experiments"])

MAX_IMPORT_BYTES = 5 * 1024 * 1024


@router.get("")
def read_experiments() -> list[ExperimentSettings]:
    data_dir = get_settings().data_dir
    return list_experiments(data_dir)


# this must stay before GET /{exp_id}, otherwise "export" is read as an experiment number
@router.get("/export")
def export_experiments() -> Response:
    data_dir = get_settings().data_dir
    return Response(
        content=export_settings(data_dir),
        media_type="text/plain",
        headers={"Content-Disposition": 'attachment; filename="Clamidomoni_settings.txt"'},
    )


@router.post("/import")
def import_experiments(
    file: Annotated[UploadFile, File(description="Clamidomoni_settings.txt of the PO")],
) -> ExperimentImportResult:
    content = file.file.read(MAX_IMPORT_BYTES + 1)
    if len(content) > MAX_IMPORT_BYTES:
        raise HTTPException(413, "The file is larger than 5 MB")
    # utf-8-sig drops the Notepad BOM; a file that is not text fails the 10 numbers check
    text = content.decode("utf-8-sig", errors="replace")

    data_dir = get_settings().data_dir
    try:
        return import_settings(data_dir, text)
    except BadSettingsLine as exc:
        raise HTTPException(422, str(exc)) from None


class StoragePathsPayload(BaseModel):
    experiments_dir: str | None = None


@router.get("/paths", response_model=StoragePathsPayload)
def get_storage_paths() -> StoragePathsPayload:
    settings = get_settings()
    current = load_experiments_dir(settings.data_dir)
    return StoragePathsPayload(experiments_dir=str(current) if current else None)


@router.put("/paths", response_model=StoragePathsPayload)
def update_storage_paths(body: StoragePathsPayload) -> StoragePathsPayload:
    settings = get_settings()
    try:
        saved = save_experiments_dir(settings.data_dir, body.experiments_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return StoragePathsPayload(experiments_dir=str(saved) if saved else None)


@router.get("/{exp_id}")
def read_experiment(exp_id: int) -> ExperimentSettings:
    data_dir = get_settings().data_dir
    try:
        return get_experiment(data_dir, exp_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Experiment not found") from None


@router.post(
    "/{exp_id}/illumination",
    status_code=201,
    responses={400: {"description": "Empty file"}, 404: {"description": "Experiment not found"}},
)
def upload_illumination(
    exp_id: int,
    file: Annotated[UploadFile, File(description="Illumination image (.tif or .tiff)")],
) -> IlluminationUploadResponse:
    """Save unchanged bytes under the experiment's illumination number; replace atomically."""
    data_dir = get_settings().data_dir
    try:
        experiment = get_experiment(data_dir, exp_id)
    except KeyError:
        raise HTTPException(404, "Experiment not found") from None
    if Path(file.filename or "").suffix.lower() not in {".tif", ".tiff"}:
        raise HTTPException(422, "Only .tif and .tiff files are supported")
    if file.size == 0:
        raise HTTPException(400, "Empty file.")

    filename = f"illumination{experiment.ill}.tiff"
    directory = data_dir / "experiments" / "illumination"
    temporary = None
    try:
        upload_id = save_upload(data_dir, file.file, file.filename)
        content = upload_path(data_dir, upload_id)
        directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            dir=directory, prefix=".illumination-", delete=False
        ) as destination:
            temporary = Path(destination.name)
            with content.open("rb") as source:
                shutil.copyfileobj(source, destination, length=1024 * 1024)
        os.replace(temporary, directory / filename)
    except Exception as exc:
        logger.exception("Could not save illumination for experiment %s", exp_id)
        raise HTTPException(500, "Could not save illumination") from exc
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                logger.exception(
                    "Could not clean up illumination temporary for experiment %s", exp_id
                )
    return IlluminationUploadResponse(ill=experiment.ill, filename=filename)


@router.put("/{exp_id}")
def write_experiment(exp_id: int, experiment: ExperimentSettings) -> ExperimentSettings:
    if experiment.exps != exp_id:
        raise HTTPException(
            status_code=422,
            detail=[
                {
                    "loc": ["body", "exps"],
                    "msg": "exps must match the experiment number in the URL",
                    "type": "value_error",
                }
            ],
        )
    data_dir = get_settings().data_dir
    save_experiment(data_dir, experiment)
    return experiment


@router.post("/batch", status_code=201)
def create_experiments(batch: ExperimentBatchCreate) -> ExperimentBatchCreated:
    data_dir = get_settings().data_dir

    # all or nothing: if one number is already used, nothing is written
    existing = find_existing(data_dir, batch.exp_ids)
    if existing:
        return JSONResponse(
            status_code=409,
            content={"detail": "Some experiments are already registered", "existing": existing},
        )

    values = batch.model_dump(exclude={"exp_ids"})
    experiments = []
    for exp_id in batch.exp_ids:
        experiments.append(ExperimentSettings(exps=exp_id, **values))

    save_experiments(data_dir, experiments)
    return ExperimentBatchCreated(created=batch.exp_ids)
