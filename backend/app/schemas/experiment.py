from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.setup import SetupValues


class ExperimentSettings(BaseModel):
    # reject unknown fields
    model_config = ConfigDict(extra="forbid")

    # same order as the array "SETTINGS_COLUMNS " in backend\core\clam_pipeline\io.py
    exps: int = Field(ge=0, description="Experiment number")

    exp_type: Literal[0, 1, 2, 3, 4, 5] = Field(
        0,
        description="0=none , 1=normal , 2=gaussian , 3=outside , 4=single cell , 5=LED",
    )

    ill: int = Field(ge=0, description="Illumination image number")

    intensity: int = Field(ge=0, description="Illumination intensity")

    pix_arr: float = Field(gt=0, description="Pixel size")

    no_skip: bool = Field(True, description="Include the experiment in the analysis")

    ctr: Literal[-1, 0, 1] = Field(
        0, description="Illumination centre : 0 = centre , 1 = right , -1 = left"
    )

    fluo: Literal[0, 1, 2] = Field(0, description="Fluorescence image: 0=none, 1=ring, 2=gaussian")

    lin: Literal[0, 1] = Field(0, description="Linear illumination : 0=no , 1=yes")

    axis: Literal[0, 1] = Field(0, description="Axis of the linear gradient : 0=x , 1=y")


# several experiments with the same values: the 8 fields of a setup, no_skip and the numbers
class ExperimentBatchCreate(SetupValues):
    exp_ids: list[Annotated[int, Field(ge=0)]] = Field(
        min_length=1, max_length=100, description="Experiment numbers to create"
    )

    no_skip: bool = Field(True, description="Include the experiments in the analysis")

    @field_validator("exp_ids")
    @classmethod
    def no_duplicates(cls, exp_ids: list[int]) -> list[int]:
        if len(set(exp_ids)) != len(exp_ids):
            raise ValueError("exp_ids must not contain the same number twice")
        return exp_ids


class ExperimentBatchCreated(BaseModel):
    created: list[int] = Field(description="Experiment numbers that were created")


class ImportLineError(BaseModel):
    line: int = Field(description="Line number in the imported file, starting from 1")
    detail: str = Field(description="Why the line was not imported")


class ExperimentImportResult(BaseModel):
    created: int = Field(description="Experiments that were not registered before")
    updated: int = Field(description="Experiments that were already registered")
    skipped_empty: int = Field(description="Rows of zeros, not imported")
    errors: list[ImportLineError] = Field(description="Lines with invalid values")


class IlluminationUploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ill: int = Field(ge=0, description="Experiment's illumination image number")
    filename: str = Field(description="Canonical filename, e.g. illumination14.tiff")


class IlluminationRingResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ill: int = Field(ge=0, description="Experiment's illumination image number")
    width: int = Field(gt=0, description="Image width in pixels")
    height: int = Field(gt=0, description="Image height in pixels")
    center_x: float | None = Field(None, description="Ring centre, column")
    center_y: float | None = Field(None, description="Ring centre, row")
    radius: float | None = Field(None, description="Radius of the brightest circle")
    inner_radius: float | None = Field(None, description="Inner edge of the lit area")
    outer_radius: float | None = Field(None, description="Outer edge of the lit area")
    mask: str = Field(description="Transparent PNG of the lit area as a data URL")
