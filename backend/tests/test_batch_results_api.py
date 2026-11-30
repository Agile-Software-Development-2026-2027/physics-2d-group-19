import json

import pytest

from app.api.deps import get_current_user
from app.config import get_settings
from app.services.jobs_store import create_job, write_status
from app.services.plots import PLOT_NAMES
from app.services.results import RESULT_NAMES

FAKE_PNG = b"\x89PNG\r\n\x1a\nfake"
FAKE_CSV = "exp_id,value\n49,1.0\n50,2.0\n"
BATCH_ID = "abcdef123456"


@pytest.fixture
def auth_client(client):
    client.app.dependency_overrides[get_current_user] = lambda: "operator"
    return client


def _make_batch(job_states=("done", "done"), aggregate=None) -> str:
    """Write a batch by hand, as run_batch and aggregate_batch would leave it."""
    data_dir = get_settings().data_dir
    exp_ids = [49 + i for i in range(len(job_states))]
    job_ids = []
    for exp_id, state in zip(exp_ids, job_states, strict=True):
        job_id = create_job(data_dir, exp_id)
        if state != "queued":
            write_status(data_dir, job_id, state)
        job_ids.append(job_id)

    directory = data_dir / "batches" / BATCH_ID
    (directory / "aggregate" / "plots").mkdir(parents=True)
    (directory / "aggregate" / "results").mkdir()
    (directory / "aggregate" / "plots" / "flux.png").write_bytes(FAKE_PNG)
    (directory / "aggregate" / "results" / "flux.csv").write_text(FAKE_CSV, encoding="utf-8")
    if aggregate is None:
        aggregate = {
            "status": "done",
            "error": None,
            "exp_ids": exp_ids,
            "plots": {},
            "results": {},
        }
    batch = {"batch_id": BATCH_ID, "exp_ids": exp_ids, "job_ids": job_ids, "aggregate": aggregate}
    (directory / "batch.json").write_text(json.dumps(batch), encoding="utf-8")
    return BATCH_ID


def test_list_plots_has_one_item_per_plot(auth_client):
    batch_id = _make_batch()

    response = auth_client.get(f"/api/jobs/batch/{batch_id}/plots")

    assert response.status_code == 200
    items = {item["name"]: item for item in response.json()}
    assert list(items) == PLOT_NAMES
    assert items["flux"] == {
        "name": "flux",
        "url": f"/api/jobs/batch/{batch_id}/plots/flux.png",
        "error": None,
    }
    # only flux.png was written, so the other plots have no url
    assert items["angle_distribution"]["url"] is None


def test_failed_plot_has_no_url(auth_client):
    aggregate = {"status": "done", "error": None, "plots": {"flux": "boom"}, "results": {}}
    batch_id = _make_batch(aggregate=aggregate)

    items = {i["name"]: i for i in auth_client.get(f"/api/jobs/batch/{batch_id}/plots").json()}

    assert items["flux"] == {"name": "flux", "url": None, "error": "boom"}


def test_download_plot(auth_client):
    batch_id = _make_batch()

    response = auth_client.get(f"/api/jobs/batch/{batch_id}/plots/flux.png")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == FAKE_PNG


def test_list_results_only_produced_csvs(auth_client):
    batch_id = _make_batch()

    response = auth_client.get(f"/api/jobs/batch/{batch_id}/results")

    assert response.status_code == 200
    assert response.json() == [
        {"name": "flux", "url": f"/api/jobs/batch/{batch_id}/results/flux.csv"}
    ]


def test_failed_csv_is_not_listed(auth_client):
    aggregate = {"status": "done", "error": None, "plots": {}, "results": {"flux": "boom"}}
    batch_id = _make_batch(aggregate=aggregate)

    assert auth_client.get(f"/api/jobs/batch/{batch_id}/results").json() == []


def test_download_merged_csv(auth_client):
    batch_id = _make_batch()

    response = auth_client.get(f"/api/jobs/batch/{batch_id}/results/flux.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.content.decode().splitlines() == FAKE_CSV.splitlines()


def test_batch_with_a_failed_job_is_still_available(auth_client):
    batch_id = _make_batch(job_states=("done", "error"))

    assert auth_client.get(f"/api/jobs/batch/{batch_id}/plots").status_code == 200


@pytest.mark.parametrize("path", ["plots", "plots/flux.png", "results", "results/flux.csv"])
def test_batch_still_running(auth_client, path):
    batch_id = _make_batch(job_states=("done", "queued"))

    response = auth_client.get(f"/api/jobs/batch/{batch_id}/{path}")

    assert response.status_code == 409


@pytest.mark.parametrize("status", ["pending", "error"])
def test_aggregate_not_done(auth_client, status):
    aggregate = {"status": status, "error": None}
    batch_id = _make_batch(aggregate=aggregate)

    assert auth_client.get(f"/api/jobs/batch/{batch_id}/plots").status_code == 409
    assert auth_client.get(f"/api/jobs/batch/{batch_id}/results/flux.csv").status_code == 409


@pytest.mark.parametrize("batch_id", ["000000000000", "not-a-batch", "ABCDEF123456"])
@pytest.mark.parametrize("path", ["plots", "plots/flux.png", "results", "results/flux.csv"])
def test_unknown_or_invalid_batch(auth_client, batch_id, path):
    response = auth_client.get(f"/api/jobs/batch/{batch_id}/{path}")

    assert response.status_code == 404


@pytest.mark.parametrize(
    "path",
    [
        "plots/unknown.png",
        "plots/flux.csv",
        "plots/batch.json",
        "plots/..%2Fbatch.json",
        "results/unknown.csv",
        "results/flux.png",
        "results/..%2F..%2Fbatch.json",
    ],
)
def test_unknown_file_name(auth_client, path):
    batch_id = _make_batch()

    response = auth_client.get(f"/api/jobs/batch/{batch_id}/{path}")

    assert response.status_code == 404


def test_known_csv_not_produced(auth_client):
    batch_id = _make_batch()
    missing = next(name for name in RESULT_NAMES if name != "flux")

    response = auth_client.get(f"/api/jobs/batch/{batch_id}/results/{missing}.csv")

    assert response.status_code == 404


def test_requires_token(client):
    batch_id = _make_batch()

    assert client.get(f"/api/jobs/batch/{batch_id}/plots").status_code == 401
