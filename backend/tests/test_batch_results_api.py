import json

import pytest

from app.api.deps import get_current_user
from app.config import get_settings
from app.services.jobs_store import create_job, write_status
from app.services.plots import PLOT_NAMES

FAKE_PNG = b"\x89PNG\r\n\x1a\nfake"
FAKE_CSV = "exp_id,value\n49,1.0\n50,2.0\n"
BATCH_ID = "abcdef123456"
PATHS = ["plots", "plots/flux.png", "results", "results/flux.csv"]
DONE = {"status": "done", "error": None, "plots": {}, "results": {}}


@pytest.fixture
def auth_client(client):
    client.app.dependency_overrides[get_current_user] = lambda: "operator"
    return client


def _make_batch(job_states=("done", "done"), aggregate=DONE) -> str:
    """Write a batch by hand, as run_batch and aggregate_batch would leave it."""
    data_dir = get_settings().data_dir
    exp_ids = [49 + i for i in range(len(job_states))]
    job_ids = [create_job(data_dir, exp_id) for exp_id in exp_ids]
    for job_id, state in zip(job_ids, job_states, strict=True):
        if state != "queued":
            write_status(data_dir, job_id, state)

    out = data_dir / "batches" / BATCH_ID / "aggregate"
    (out / "plots").mkdir(parents=True)
    (out / "results").mkdir()
    (out / "plots" / "flux.png").write_bytes(FAKE_PNG)
    (out / "plots" / "angle_distribution.png").write_bytes(FAKE_PNG)
    (out / "results" / "flux.csv").write_text(FAKE_CSV, encoding="utf-8")
    (out / "results" / "omega.csv").write_text(FAKE_CSV, encoding="utf-8")
    batch = {"batch_id": BATCH_ID, "exp_ids": exp_ids, "job_ids": job_ids, "aggregate": aggregate}
    (out.parent / "batch.json").write_text(json.dumps(batch), encoding="utf-8")
    return BATCH_ID


def test_lists_skip_failed_outputs(auth_client):
    # A failed job is only excluded from the aggregate: the batch is still served.
    aggregate = {**DONE, "plots": {"angle_distribution": "boom"}, "results": {"omega": "boom"}}
    batch_id = _make_batch(job_states=("done", "error"), aggregate=aggregate)
    base = f"/api/jobs/batch/{batch_id}"

    plots = {item["name"]: item for item in auth_client.get(f"{base}/plots").json()}
    assert list(plots) == PLOT_NAMES
    assert plots["flux"] == {"name": "flux", "url": f"{base}/plots/flux.png", "error": None}
    assert plots["angle_distribution"]["error"] == "boom"
    # angle_distribution failed and the others were never written: no url
    assert all(item["url"] is None for name, item in plots.items() if name != "flux")

    results = auth_client.get(f"{base}/results").json()
    assert results == [{"name": "flux", "url": f"{base}/results/flux.csv"}]


def test_downloads(auth_client):
    base = f"/api/jobs/batch/{_make_batch()}"

    plot = auth_client.get(f"{base}/plots/flux.png")
    assert plot.status_code == 200
    assert plot.headers["content-type"] == "image/png"
    assert plot.content == FAKE_PNG

    csv = auth_client.get(f"{base}/results/flux.csv")
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    assert "attachment" in csv.headers["content-disposition"]
    assert csv.content.decode().splitlines() == FAKE_CSV.splitlines()


@pytest.mark.parametrize(
    ("job_states", "aggregate"),
    [
        (("done", "queued"), DONE),
        (("done", "done"), {"status": "pending", "error": None}),
        (("done", "done"), {"status": "error", "error": "boom"}),
    ],
)
def test_not_available_yet(auth_client, job_states, aggregate):
    batch_id = _make_batch(job_states, aggregate)

    for path in PATHS:
        assert auth_client.get(f"/api/jobs/batch/{batch_id}/{path}").status_code == 409


@pytest.mark.parametrize("batch_id", ["000000000000", "not-a-batch", "ABCDEF123456"])
def test_unknown_or_invalid_batch(auth_client, batch_id):
    for path in PATHS:
        assert auth_client.get(f"/api/jobs/batch/{batch_id}/{path}").status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "plots/unknown.png",
        "plots/flux.csv",
        "plots/..%2Fbatch.json",
        "results/flux.png",
        "results/..%2F..%2Fbatch.json",
        "results/theta.csv",  # known name, but not produced
    ],
)
def test_unknown_or_missing_file(auth_client, path):
    batch_id = _make_batch()

    assert auth_client.get(f"/api/jobs/batch/{batch_id}/{path}").status_code == 404
