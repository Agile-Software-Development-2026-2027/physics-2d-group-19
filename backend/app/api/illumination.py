import base64

from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.schemas.experiment import IlluminationRingResponse
from app.services import illumination as service
from app.services.experiments_store import get_experiment
from app.services.file_resolver import resolve_files

router = APIRouter(prefix="/experiments", tags=["illumination"])


@router.get("/{exp_id}/illumination/ring")
def read_illumination_ring(exp_id: int) -> IlluminationRingResponse:
    """Ring geometry and lit mask of the experiment's illumination, for the preview."""
    settings = get_settings()
    try:
        experiment = get_experiment(settings.data_dir, exp_id)
    except KeyError:
        raise HTTPException(404, "Experiment not found") from None
    # Same lookup as the job: lab folder first, then the images uploaded through the app.
    path = resolve_files(settings, settings.data_dir, experiment).illumination
    if path is None:
        raise HTTPException(404, f"Illumination image illumination{experiment.ill} not found")
    try:
        image = service.load_illumination(path)
        mask = service.lit_mask(image)
    except ValueError as err:  # completely dark
        raise HTTPException(422, str(err)) from None
    except OSError:  # not an image
        raise HTTPException(422, "The illumination image cannot be read") from None

    # A linear illumination (lin = 1) is a gradient, not a ring: only the mask makes sense.
    ring = {} if experiment.lin == 1 else service.fit_ring(image, mask)
    mask_url = "data:image/png;base64," + base64.b64encode(service.mask_png(mask)).decode()
    size = dict(zip(("height", "width"), mask.shape, strict=True))
    return IlluminationRingResponse(ill=experiment.ill, mask=mask_url, **size, **ring)
