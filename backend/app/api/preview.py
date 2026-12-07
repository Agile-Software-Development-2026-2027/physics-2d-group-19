import base64
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError

from app.config import get_settings
from app.schemas.params import TrackingParams
from app.schemas.preview import FrameCountResponse, PreviewResponse
from app.services import preview as preview_service
from app.services.uploads import upload_path

router = APIRouter(prefix="/videos", tags=["preview"])

# Missing query values fall back to the lab defaults, kept in one place (3.2).
_DEFAULTS = TrackingParams()


@router.get("/{video_id}/preview", response_model=PreviewResponse)
def get_preview(
    video_id: str,
    frame: int = Query(0, ge=0),
    diameter: int = Query(_DEFAULTS.diameter),
    minmass: int = Query(_DEFAULTS.minmass),
    background_method: str = Query(_DEFAULTS.background_method),
) -> PreviewResponse:
    try:
        params = TrackingParams(
            diameter=diameter, minmass=minmass, background_method=background_method
        )
    except ValidationError as err:
        detail = jsonable_encoder(err.errors(include_url=False, include_context=False))
        raise HTTPException(status_code=422, detail=detail) from None

    try:
        video_path = upload_path(get_settings().data_dir, video_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Video not found") from None

    try:
        image, features = preview_service.detect_frame(video_path, frame, params)
    except ValueError as err:  # frame past the end of the video
        raise HTTPException(status_code=422, detail=str(err)) from None

    png = preview_service.render_png(image, features, params.diameter)
    data_url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return PreviewResponse(frame=frame, cell_count=len(features), image=data_url)


def _video_path(video_id: str) -> Path:
    """Path of the uploaded video; 404 if the id is unknown."""
    try:
        return upload_path(get_settings().data_dir, video_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Video not found") from None


@router.get("/{video_id}/frames", response_model=FrameCountResponse)
def get_frame_count(video_id: str) -> FrameCountResponse:
    return FrameCountResponse(frame_count=preview_service.frame_count(_video_path(video_id)))


@router.get("/{video_id}/frames/{frame}", response_class=Response)
def get_raw_frame(video_id: str, frame: int) -> Response:
    try:
        png = preview_service.raw_frame_png(_video_path(video_id), frame, _DEFAULTS.channel)
    except ValueError as err:  # frame outside the video
        raise HTTPException(status_code=422, detail=str(err)) from None
    return Response(content=png, media_type="image/png")
