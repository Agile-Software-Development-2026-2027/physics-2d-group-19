import threading
import time
from pathlib import Path

import pytest

from app.config import Settings
from app.schemas.experiment import ExperimentSettings
from app.schemas.params import ProcessingParams
from app.services import batches, pipeline
from app.services.batches import batch_dir, create_batch, read_batch, run_batch
from app.services.experiments_store import save_experiment
from app.services.jobs_store import create_job, read_status, write_status


def _setup_lab_experiments(tmp_path, exp_ids: list[int]) -> tuple[Settings, Path]:
    data_dir = tmp_path / "data"
    traj_dir = tmp_path / "lab_traj"
    illum_dir = tmp_path / "lab_illum"
    traj_dir.mkdir()
    illum_dir.mkdir()
    (illum_dir / "illumination14.tiff").write_bytes(b"illum")

    for exp_id in exp_ids:
        save_experiment(
            data_dir,
            ExperimentSettings(exps=exp_id, exp_type=1, ill=14, intensity=180, pix_arr=1.041667),
        )
        (traj_dir / f"tAlgae{exp_id}.txt").write_text("frame,y,x,particle\n", encoding="utf-8")

    settings = Settings(
        data_dir=data_dir,
        trajectories_dir=traj_dir,
        illumination_dir=illum_dir,
    )
    return settings, data_dir


def test_create_and_read_batch_queued(tmp_path):
    settings, data_dir = _setup_lab_experiments(tmp_path, [49, 50, 51])
    batch_id, job_ids = create_batch(
        data_dir=data_dir,
        settings=settings,
        exp_ids=[49, 50, 51],
        params=ProcessingParams(),
        make_gif=False,
    )

    assert len(job_ids) == 3
    assert batch_dir(data_dir, batch_id).is_dir()

    info = read_batch(data_dir, batch_id)
    assert info["batch_id"] == batch_id
    assert info["status"] == "queued"
    assert info["total"] == 3
    assert info["done"] == 0
    assert info["failed"] == 0
    assert info["aggregate"] == {"status": "pending", "error": None}
    assert [j["exp_id"] for j in info["jobs"]] == [49, 50, 51]
    assert [j["job_id"] for j in info["jobs"]] == job_ids
    assert all(j["status"] == "queued" for j in info["jobs"])


def test_run_batch_continues_after_error_and_reports_done_with_errors(tmp_path, monkeypatch):
    settings, data_dir = _setup_lab_experiments(tmp_path, [49, 50, 51])
    batch_id, job_ids = create_batch(
        data_dir=data_dir,
        settings=settings,
        exp_ids=[49, 50, 51],
        params=None,
        make_gif=False,
    )

    executed: list[str] = []

    def fake_run_job(d, jid):
        executed.append(jid)
        if jid == job_ids[1]:
            write_status(d, jid, "error", error="tracking boom")
            raise RuntimeError("unexpected")
        write_status(d, jid, "done")

    monkeypatch.setattr(batches, "run_job", fake_run_job)

    run_batch(data_dir, batch_id)

    assert executed == job_ids
    assert read_status(data_dir, job_ids[0])["status"] == "done"
    assert read_status(data_dir, job_ids[1])["status"] == "error"
    assert read_status(data_dir, job_ids[2])["status"] == "done"

    info = read_batch(data_dir, batch_id)
    assert info["status"] == "done_with_errors"
    assert info["total"] == 3
    assert info["done"] == 2
    assert info["failed"] == 1
    # These fake jobs have no scientific outputs; aggregation must report that
    # instead of the former placeholder's unconditional success.
    assert info["aggregate"]["status"] == "error"
    assert info["aggregate"]["exp_ids"] == [49, 51]
    assert all(info["aggregate"]["results"].values())


def test_run_batch_all_done_and_aggregate_error_isolated(tmp_path, monkeypatch):
    settings, data_dir = _setup_lab_experiments(tmp_path, [49, 50])
    batch_id, _ = create_batch(
        data_dir=data_dir,
        settings=settings,
        exp_ids=[49, 50],
        params=ProcessingParams(),
        make_gif=True,
    )

    monkeypatch.setattr(batches, "run_job", lambda d, jid: write_status(d, jid, "done"))

    def failing_aggregate(d, bid):
        raise RuntimeError("plot error")

    monkeypatch.setattr(batches, "aggregate_batch", failing_aggregate)

    run_batch(data_dir, batch_id)

    info = read_batch(data_dir, batch_id)
    assert info["status"] == "done"
    assert info["done"] == 2
    assert info["failed"] == 0
    assert info["aggregate"] == {
        "status": "error",
        "error": "plot error",
        "exp_ids": [],
        "plots": {},
        "results": {},
    }


@pytest.mark.parametrize("bad_id", ["../x", "invalid", "000000000000"])
def test_batch_dir_and_read_batch_reject_invalid_or_unknown_id(tmp_path, bad_id):
    with pytest.raises(KeyError):
        batch_dir(tmp_path, bad_id)
    with pytest.raises(KeyError):
        read_batch(tmp_path, bad_id)


def test_pipeline_runs_one_job_at_a_time(tmp_path, monkeypatch):
    j1 = create_job(tmp_path, 49)
    j2 = create_job(tmp_path, 49)

    active = 0
    max_active = 0
    guard = threading.Lock()

    def slow_run(d, jid):
        nonlocal active, max_active
        with guard:
            active += 1
            max_active = max(max_active, active)
        time.sleep(0.05)
        with guard:
            active -= 1
        write_status(d, jid, "done")

    monkeypatch.setattr(pipeline, "_run_job_unlocked", slow_run)

    t1 = threading.Thread(target=pipeline.run_job, args=(tmp_path, j1))
    t2 = threading.Thread(target=pipeline.run_job, args=(tmp_path, j2))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert max_active == 1
