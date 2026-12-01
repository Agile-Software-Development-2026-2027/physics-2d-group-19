"""Request and response bodies of the batch endpoints."""

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.params import ProcessingParams
from app.schemas.precheck import PrecheckRequest


class BatchCreate(PrecheckRequest):
    """Experiments to process together; exp_ids rules come from PrecheckRequest."""

    params: ProcessingParams | None = Field(
        None, description="Tracking and analysis parameters; defaults when omitted"
    )
    make_gif: bool = Field(False, description="Also render the GIF of each job")


class SkippedExperiment(BaseModel):
    exp_id: int
    reason: str = Field(description="Why the experiment was not started")


class BatchCreated(BaseModel):
    batch_id: str
    job_ids: list[str] = Field(description="One job per ready experiment, in order")
    skipped: list[SkippedExperiment]


class BatchJobStatus(BaseModel):
    exp_id: int
    job_id: str
    status: str = Field(description="queued, tracking, analysis, plots, done or error")
    error: str | None


class AggregateStatus(BaseModel):
    # No extra="forbid": batch.json also stores exp_ids, plots and results here.
    status: Literal["pending", "done", "error"]
    error: str | None


class BatchStatus(BaseModel):
    batch_id: str
    status: Literal["queued", "running", "done", "done_with_errors"]
    total: int
    done: int
    failed: int
    jobs: list[BatchJobStatus]
    aggregate: AggregateStatus
