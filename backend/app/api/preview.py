import base64
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError

from app.config import get_settings
from app.schemas.params import TrackingParams
from app.schemas.preview import FrameCountResponse, PreviewResponse
from app.services import preview as preview_service
from app.services.experiments_store import get_experiment
from app.services.file_resolver import resolve_files
from app.services.uploads import upload_path

# Preview endpoints for uploaded videos (/videos/{video_id}/...)
router = APIRouter(prefix="/videos", tags=["preview"])
# Preview endpoints for workstation videos resolved by experiment ID (/experiments/{exp_id}/...)
experiments_router = APIRouter(prefix="/experiments", tags=["preview"])

# Missing query values fall back to the lab defaults, kept in one place (3.2).
_DEFAULTS = TrackingParams()


# Resolve the path of an uploaded video; raise 404 if unknown
def _video_path(video_id: str) -> Path:
    try:
        return upload_path(get_settings().data_dir, video_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Video not found") from None


# Resolve the video path of a registered experiment; raise 404 if missing
def _experiment_video_path(exp_id: int) -> Path:
    settings = get_settings()
    try:
        experiment = get_experiment(settings.data_dir, exp_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Experiment not found") from None
    # Look up the video using the same resolver as jobs and illumination ring
    path = resolve_files(settings, settings.data_dir, experiment).video
    if path is None:
        raise HTTPException(status_code=404, detail=f"Video of experiment {exp_id} not found")
    return path


# Validate tracking params, detect cells on one frame, and return the overlay PNG
def _preview_for_path(
    video_path: Path,
    frame: int,
    diameter: int,
    minmass: int,
    background_method: str,
) -> PreviewResponse:
    try:
        params = TrackingParams(
            diameter=diameter, minmass=minmass, background_method=background_method
        )
    except ValidationError as err:
        detail = jsonable_encoder(err.errors(include_url=False, include_context=False))
        raise HTTPException(status_code=422, detail=detail) from None

    try:
        image, features = preview_service.detect_frame(video_path, frame, params)
    except ValueError as err:  # frame past the end of the video
        raise HTTPException(status_code=422, detail=str(err)) from None

    # Encode the rendered detection PNG as a base64 data URL
    png = preview_service.render_png(image, features, params.diameter)
    data_url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return PreviewResponse(frame=frame, cell_count=len(features), image=data_url)


# Return total frame count without loading the video into RAM
def _frame_count_for_path(video_path: Path) -> FrameCountResponse:
    return FrameCountResponse(frame_count=preview_service.frame_count(video_path))


# Return a single raw frame as image/png without running detection
def _raw_frame_for_path(video_path: Path, frame: int) -> Response:
    try:
        png = preview_service.raw_frame_png(video_path, frame, _DEFAULTS.channel)
    except ValueError as err:  # frame outside the video
        raise HTTPException(status_code=422, detail=str(err)) from None
    return Response(content=png, media_type="image/png")


# Uploaded video preview routes (/api/videos/{video_id}/...)


@router.get("/{video_id}/preview", response_model=PreviewResponse)
def get_preview(
    video_id: str,
    frame: int = Query(0, ge=0),
    diameter: int = Query(_DEFAULTS.diameter),
    minmass: int = Query(_DEFAULTS.minmass),
    background_method: str = Query(_DEFAULTS.background_method),
) -> PreviewResponse:
    return _preview_for_path(_video_path(video_id), frame, diameter, minmass, background_method)


@router.get("/{video_id}/frames", response_model=FrameCountResponse)
def get_frame_count(video_id: str) -> FrameCountResponse:
    return _frame_count_for_path(_video_path(video_id))


@router.get("/{video_id}/frames/{frame}", response_class=Response)
def get_raw_frame(video_id: str, frame: int) -> Response:
    return _raw_frame_for_path(_video_path(video_id), frame)


# Experiment-resolved video preview routes (/api/experiments/{exp_id}/...)


@experiments_router.get("/{exp_id}/preview", response_model=PreviewResponse)
def get_experiment_preview(
    exp_id: int,
    frame: int = Query(0, ge=0),
    diameter: int = Query(_DEFAULTS.diameter),
    minmass: int = Query(_DEFAULTS.minmass),
    background_method: str = Query(_DEFAULTS.background_method),
) -> PreviewResponse:
    return _preview_for_path(
        _experiment_video_path(exp_id), frame, diameter, minmass, background_method
    )


@experiments_router.get("/{exp_id}/frames", response_model=FrameCountResponse)
def get_experiment_frame_count(exp_id: int) -> FrameCountResponse:
    return _frame_count_for_path(_experiment_video_path(exp_id))


@experiments_router.get("/{exp_id}/frames/{frame}", response_class=Response)
def get_experiment_raw_frame(exp_id: int, frame: int) -> Response:
    return _raw_frame_for_path(_experiment_video_path(exp_id), frame)
