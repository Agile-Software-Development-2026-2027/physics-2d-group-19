import json

import pytest

from app.api import batches
from app.config import get_settings
from app.schemas.params import ProcessingParams
from app.schemas.precheck import PrecheckItem
from app.security import create_access_token
from app.services.job_factory import JobInputValidationError
from app.services.jobs_store import create_job, write_status

BATCH_ID = "abcdef012345"


@pytest.fixture
def headers():
    return {"Authorization": f"Bearer {create_access_token('operator')}"}


def item(exp_id, reason=None):
    return PrecheckItem(
        exp_id=exp_id,
        registered=True,
        no_skip=True,
        video=None,
        trajectories=f"tAlgae{exp_id}.txt",
        illumination="illumination14.tiff",
        ready=reason is None,
        reason=reason,
    )


@pytest.fixture
def calls(monkeypatch):
    """Replace precheck, create_batch and run_batch: no files, no pipeline."""
    recorded = {"create": [], "run": []}
    rows = {49: item(49), 50: item(50, "not registered")}
    monkeypatch.setattr(batches, "precheck", lambda _s, _d, ids: [rows[i] for i in ids])

    def fake_create(_data_dir, _settings, exp_ids, params, make_gif):
        recorded["create"].append((exp_ids, params, make_gif))
        return BATCH_ID, [f"{n:012x}" for n in range(1, len(exp_ids) + 1)]

    monkeypatch.setattr(batches, "create_batch", fake_create)
    monkeypatch.setattr(batches, "run_batch", lambda *args: recorded["run"].append(args))
    return recorded


def test_start_batch_runs_ready_and_skips_the_others(client, headers, calls):
    response = client.post("/api/jobs/batch", json={"exp_ids": [49, 50]}, headers=headers)
    assert response.status_code == 202
    assert response.json() == {
        "batch_id": BATCH_ID,
        "job_ids": ["000000000001"],
        "skipped": [{"exp_id": 50, "reason": "not registered"}],
    }
    assert calls["create"] == [([49], None, False)]
    assert calls["run"] == [(get_settings().data_dir, BATCH_ID)]


def test_params_and_gif_reach_create_batch(client, headers, calls):
    body = {"exp_ids": [49], "params": {}, "make_gif": True}
    assert client.post("/api/jobs/batch", json=body, headers=headers).status_code == 202
    assert calls["create"] == [([49], ProcessingParams(), True)]


def test_no_ready_experiment_returns_422(client, headers, calls):
    response = client.post("/api/jobs/batch", json={"exp_ids": [50]}, headers=headers)
    assert response.status_code == 422
    assert calls == {"create": [], "run": []}


@pytest.mark.parametrize(
    "body",
    [
        {"exp_ids": []},
        {"exp_ids": list(range(51))},
        {"exp_ids": [49, 49]},
        {"exp_ids": [-1]},
        {"exp_ids": [49], "unknown": 1},
    ],
)
def test_invalid_body_returns_422(client, headers, calls, body):
    assert client.post("/api/jobs/batch", json=body, headers=headers).status_code == 422
    assert calls == {"create": [], "run": []}


def test_missing_file_at_creation_returns_422(client, headers, calls, monkeypatch):
    def failing_create(*_args):
        raise JobInputValidationError("Missing illumination illumination14.tiff")

    monkeypatch.setattr(batches, "create_batch", failing_create)
    response = client.post("/api/jobs/batch", json={"exp_ids": [49]}, headers=headers)
    assert response.status_code == 422
    assert response.json()["detail"] == "Missing illumination illumination14.tiff"
    assert calls["run"] == []


def test_get_batch_counts_job_states(client, headers):
    data_dir = get_settings().data_dir
    job_ids = [create_job(data_dir, exp_id) for exp_id in (49, 50, 51)]
    write_status(data_dir, job_ids[0], "done")
    write_status(data_dir, job_ids[1], "error", error="boom")
    write_status(data_dir, job_ids[2], "tracking")
    directory = data_dir / "batches" / BATCH_ID
    directory.mkdir(parents=True)
    batch = {
        "batch_id": BATCH_ID,
        "exp_ids": [49, 50, 51],
        "job_ids": job_ids,
        "aggregate": {"status": "pending", "error": None, "plots": {}, "results": {}},
    }
    (directory / "batch.json").write_text(json.dumps(batch), encoding="utf-8")

    response = client.get(f"/api/jobs/batch/{BATCH_ID}", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["total"], body["done"], body["failed"]) == ("running", 3, 1, 1)
    assert body["jobs"][1] == {
        "exp_id": 50,
        "job_id": job_ids[1],
        "status": "error",
        "error": "boom",
    }
    assert body["aggregate"] == {"status": "pending", "error": None}


@pytest.mark.parametrize("batch_id", ["000000000000", "ABCDEF012345", "not-a-batch"])
def test_get_unknown_or_invalid_batch_returns_404(client, headers, batch_id):
    assert client.get(f"/api/jobs/batch/{batch_id}", headers=headers).status_code == 404
