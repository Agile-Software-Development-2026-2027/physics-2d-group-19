"""Aggregate completed batch jobs without rerunning tracking or analysis."""

import csv
import json
import logging
import os
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, TypedDict

from app.schemas.experiment import ExperimentSettings
from app.schemas.params import ProcessingParams
from app.services.experiment_settings import to_settings_line
from app.services.job_config import load_config
from app.services.jobs_store import job_dir, read_status
from app.services.pipeline import _PIPELINE_LOCK
from app.services.plots import generate_batch_plots, plot_input_names
from app.services.results import RESULT_NAMES

logger = logging.getLogger(__name__)
FOLDERS = ("input", "results", "plots")


class AggregateResult(TypedDict):
    status: Literal["done", "error"]
    error: str | None
    exp_ids: list[int]
    plots: dict[str, str | None]
    results: dict[str, str | None]


def _error(message: str) -> AggregateResult:
    return {"status": "error", "error": message, "exp_ids": [], "plots": {}, "results": {}}


def _completed_jobs(
    data_dir: Path,
    payload: dict,
    params: ProcessingParams,
) -> list[tuple[Path, ExperimentSettings]]:
    exp_ids, job_ids = payload["exp_ids"], payload["job_ids"]
    if (
        not isinstance(exp_ids, list)
        or not isinstance(job_ids, list)
        or any(type(e) is not int or e < 0 for e in exp_ids)
        or any(not isinstance(j, str) for j in job_ids)
        or len(set(exp_ids)) != len(exp_ids)
        or len(set(job_ids)) != len(job_ids)
    ):
        raise ValueError("Invalid or duplicate batch IDs")
    selected = []
    for exp_id, job_id in zip(exp_ids, job_ids, strict=True):
        status = read_status(data_dir, job_id)
        if status["job_id"] != job_id or status["exp_id"] != exp_id:
            raise ValueError("Job identity does not match the batch")
        if status["status"] != "done":
            continue
        config = load_config(data_dir, job_id)
        experiment = ExperimentSettings.model_validate(config["experiment"])
        if experiment.exps != exp_id or ProcessingParams.model_validate(config["params"]) != params:
            raise ValueError("Job configuration does not match the batch")
        selected.append((job_dir(data_dir, job_id), experiment))
    return selected


def _merge_csv(jobs: list[tuple[Path, ExperimentSettings]], name: str, target: Path) -> None:
    """Stream fields unchanged: no float conversion, rounding, or dropped rows."""
    expected = None
    with target.open("w", encoding="utf-8", newline="") as destination:
        writer = csv.writer(destination, lineterminator="\n")
        for directory, experiment in jobs:
            with (directory / "results" / f"{name}.csv").open(
                encoding="utf-8",
                newline="",
            ) as source:
                reader = csv.reader(source, strict=True)
                header = next(reader)
                if (
                    not header
                    or not all(header)
                    or len(set(header)) != len(header)
                    or "exp_id" in header
                ):
                    raise ValueError("Invalid CSV header")
                if expected is None:
                    expected = header
                    writer.writerow(["exp_id", *header])
                elif header != expected:
                    raise ValueError("Incompatible CSV columns")
                for row in reader:
                    if len(row) != len(header):
                        raise ValueError("CSV row does not match its header")
                    writer.writerow([experiment.exps, *row])


def _copy_input(source: Path, destination: Path) -> None:
    # Missing/unreadable inputs affect their plots, not unrelated CSVs or plots.
    try:
        shutil.copyfile(source, destination)
    except OSError:
        destination.unlink(missing_ok=True)
        logger.exception("Could not stage aggregate input %s", source)


def _build(data_dir: Path, payload: dict, stage: Path) -> AggregateResult:
    params = ProcessingParams.model_validate(payload["params"])
    jobs = _completed_jobs(data_dir, payload, params)
    if not jobs:
        return _error("No completed jobs to aggregate")

    analysis = params.analysis
    input_dir = stage / "input"
    (input_dir / "talgae_settings.txt").write_text(
        "\n".join(to_settings_line(exp) for _, exp in jobs) + "\n",
        encoding="utf-8",
    )
    for directory, experiment in jobs:
        names = plot_input_names(experiment.exps, analysis.disc_radius, analysis.tumbling_threshold)
        for name in set(names.values()):
            _copy_input(directory / "results" / name, input_dir / name)

    reference_dir, reference_exp = jobs[0]
    # The core's legacy convention maps illumination zero to image one.
    illumination_name = f"illumination{reference_exp.ill or 1}.tiff"
    _copy_input(
        reference_dir / "input" / f"illumination{reference_exp.ill}.tiff",
        input_dir / illumination_name,
    )

    errors: dict[str, str | None] = {}
    for name in RESULT_NAMES:
        target = stage / "results" / f"{name}.csv"
        try:
            _merge_csv(jobs, name, target)
            errors[name] = None
        except Exception:
            logger.exception("Batch CSV %s failed", name)
            target.unlink(missing_ok=True)
            errors[name] = "CSV aggregation failed; see server logs"

    exp_ids = [exp.exps for _, exp in jobs]
    plots = generate_batch_plots(
        input_dir,
        exp_ids,
        stage / "plots",
        disc_radius=analysis.disc_radius,
        dt=analysis.dt,
        tumbling_threshold=analysis.tumbling_threshold,
        reference={
            "illum_id_for_normalization": reference_exp.ill,
            "pix_for_normalization": reference_exp.pix_arr,
            "ctr_for_normalization": reference_exp.ctr,
        },
    )
    produced = any(error is None for error in [*errors.values(), *plots.values()])
    return {
        "status": "done" if produced else "error",
        "error": None if produced else "No aggregate outputs were produced",
        "exp_ids": exp_ids,
        "plots": plots,
        "results": errors,
    }


def _publish(stage: Path, destination: Path) -> None:
    """Publish only closed files and remove artifacts absent from the new attempt."""
    for folder in FOLDERS:
        target = destination / folder
        target.mkdir(parents=True, exist_ok=True)
        source = stage / folder
        for old in target.iterdir():
            if old.is_file() and not (source / old.name).exists():
                old.unlink()
        for new in source.iterdir():
            os.replace(new, target / new.name)


def aggregate_batch(data_dir: Path, batch_id: str) -> AggregateResult:
    """Return artifact errors; only the batch runner persists this result.

    Invalid/unknown batch IDs raise KeyError. Other preparation failures return
    an error result and invalidate old outputs. Publication I/O failures propagate.
    The shared lock also protects direct calls from concurrent pipeline plotting.
    """
    from app.services.batches import batch_dir

    directory = batch_dir(data_dir, batch_id)
    with _PIPELINE_LOCK, TemporaryDirectory(prefix=".aggregate-", dir=directory) as temporary:
        stage = Path(temporary)
        for folder in FOLDERS:
            (stage / folder).mkdir()
        try:
            payload = json.loads((directory / "batch.json").read_text(encoding="utf-8"))
            if payload["batch_id"] != batch_id:
                raise ValueError("Batch identity mismatch")
            result = _build(data_dir, payload, stage)
        except Exception:
            logger.exception("Could not prepare aggregate for batch %s", batch_id)
            result = _error("Could not aggregate batch; see server logs")
            for folder in FOLDERS:
                shutil.rmtree(stage / folder)
                (stage / folder).mkdir()
        _publish(stage, directory / "aggregate")
        return result
