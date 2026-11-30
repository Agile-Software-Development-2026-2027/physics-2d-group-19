import gzip
import json
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pytest
from PIL import Image

from app.schemas.experiment import ExperimentSettings
from app.schemas.params import ProcessingParams
from app.services import aggregate, batches, pipeline, plots
from app.services.aggregate import aggregate_batch
from app.services.job_config import save_config
from app.services.jobs_store import create_job, job_dir, read_status, write_status
from app.services.plots import PLOT_NAMES, plot_input_names
from app.services.results import RESULT_NAMES
from core.analyses.load_results import load_settings

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "exp49"


@pytest.fixture
def batch_data(tmp_path):
    params = ProcessingParams()
    directories = []
    job_ids = []
    for exp_id in (49, 50, 51):
        jid = create_job(tmp_path, exp_id)
        job_ids.append(jid)
        directory = job_dir(tmp_path, jid)
        directories.append(directory)
        save_config(
            tmp_path,
            jid,
            ExperimentSettings(exps=exp_id, exp_type=1, ill=14, intensity=180, pix_arr=1.04),
            params,
            {},
        )
        write_status(tmp_path, jid, "error" if exp_id == 50 else "done")
        for name in RESULT_NAMES:
            (directory / "results" / f"{name}.csv").write_text(
                "value,time\n1.234567890123456789,0\n",
                encoding="utf-8",
            )
        for name in set(plot_input_names(exp_id, 350, 5).values()):
            (directory / "results" / name).write_text("header\n1 2 3\n", encoding="utf-8")
        shutil.copyfile(FIXTURES / "illumination14.tiff", directory / "input/illumination14.tiff")
    bid = "abcdef012345"
    root = tmp_path / "batches" / bid
    root.mkdir(parents=True)
    payload = {
        "batch_id": bid,
        "job_ids": job_ids,
        "exp_ids": [49, 50, 51],
        "params": params.model_dump(mode="json"),
        "aggregate": {"status": "pending", "error": None},
    }
    (root / "batch.json").write_text(json.dumps(payload), encoding="utf-8")
    return tmp_path, bid, root, directories


@pytest.fixture
def fast_plots(monkeypatch):
    seen = []

    def draw(*args, **kwargs):
        seen.append((args, kwargs))
        return plt.subplots()

    monkeypatch.setattr(plots, "JOBS", dict.fromkeys(PLOT_NAMES, draw))
    return seen


def update_batch(root, **fields):
    path = root / "batch.json"
    payload = json.loads(path.read_text())
    payload.update(fields)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_aggregates_only_done_jobs_preserving_csv_fields_and_snapshots(batch_data, fast_plots):
    data, bid, root, directories = batch_data
    before = [read_status(data, d.name) for d in directories]
    result = aggregate_batch(data, bid)
    assert result["status"] == "done"
    assert result["exp_ids"] == [49, 51]
    assert result["plots"] == dict.fromkeys(PLOT_NAMES)
    assert result["results"] == dict.fromkeys(RESULT_NAMES)
    for name in RESULT_NAMES:
        text = (root / "aggregate/results" / f"{name}.csv").read_text()
        assert text == ("exp_id,value,time\n49,1.234567890123456789,0\n51,1.234567890123456789,0\n")
    settings = load_settings(root / "aggregate/input/talgae_settings.txt")
    assert settings.exps.tolist() == [49, 51]
    assert settings.pix_arr.tolist() == [1.04, 1.04]
    assert all(args[3] == [49, 51] for args, _ in fast_plots)
    assert [read_status(data, d.name) for d in directories] == before
    assert json.loads((root / "batch.json").read_text())["aggregate"]["status"] == "pending"
    assert not list((root / "aggregate/input").glob("*.avi"))
    assert not list(root.glob(".aggregate-*"))


@pytest.mark.parametrize("bad_csv", [None, "other\n1\n", "", "value,time\n1\n", 'value,time\n"bad'])
def test_csv_errors_do_not_publish_incomplete_results(batch_data, fast_plots, bad_csv):
    data, bid, root, directories = batch_data
    path = directories[2] / "results/theta.csv"
    if bad_csv is None:
        path.unlink()
    else:
        path.write_text(bad_csv)
    result = aggregate_batch(data, bid)
    assert result["status"] == "done"
    assert result["results"]["theta"]
    assert not (root / "aggregate/results/theta.csv").exists()
    assert (root / "aggregate/results/omega.csv").exists()


def test_header_only_csv_and_single_successful_experiment(batch_data, fast_plots):
    data, bid, root, directories = batch_data
    write_status(data, directories[2].name, "error")
    (directories[0] / "results/theta.csv").write_text("value,time\n")
    result = aggregate_batch(data, bid)
    assert result["exp_ids"] == [49]
    assert (root / "aggregate/results/theta.csv").read_text() == "exp_id,value,time\n"
    assert load_settings(root / "aggregate/input/talgae_settings.txt").exps.tolist() == [49]


def test_missing_plot_input_and_plot_failure_are_isolated(batch_data, fast_plots, monkeypatch):
    data, bid, root, directories = batch_data
    (directories[2] / "results/angle_exp51.txt").unlink()

    def broken(*args, **kwargs):
        plt.figure()
        raise RuntimeError("broken plot")

    monkeypatch.setitem(plots.JOBS, "flux", broken)
    previous = plt.get_fignums()
    result = aggregate_batch(data, bid)
    assert result["status"] == "done"
    assert result["plots"]["flux"]
    assert result["plots"]["angle_distribution"]
    assert not (root / "aggregate/plots/angle_distribution.png").exists()
    assert (root / "aggregate/plots/theta_distribution.png").is_file()
    assert plt.get_fignums() == previous


def test_retry_removes_stale_outputs_and_no_done_jobs_reports_error(batch_data, fast_plots):
    data, bid, root, directories = batch_data
    aggregate_batch(data, bid)
    for directory in directories:
        write_status(data, directory.name, "error")
    result = aggregate_batch(data, bid)
    assert result["status"] == "error"
    assert result["error"] == "No completed jobs to aggregate"
    assert not list((root / "aggregate").rglob("*.*"))


def test_retry_removes_only_failed_outputs(batch_data, fast_plots):
    data, bid, root, directories = batch_data
    aggregate_batch(data, bid)
    (directories[2] / "results/theta.csv").unlink()
    (directories[2] / "results/angle_exp51.txt").unlink()
    result = aggregate_batch(data, bid)
    assert result["status"] == "done"
    assert result["results"]["theta"]
    assert result["plots"]["angle_distribution"]
    assert not (root / "aggregate/results/theta.csv").exists()
    assert not (root / "aggregate/plots/angle_distribution.png").exists()
    assert (root / "aggregate/results/omega.csv").exists()


def test_no_outputs_is_error_without_changing_jobs(batch_data):
    data, bid, _, directories = batch_data
    for directory in directories:
        for path in (directory / "results").iterdir():
            path.unlink()
    before = [read_status(data, d.name) for d in directories]
    result = aggregate_batch(data, bid)
    assert result["status"] == "error"
    assert result["error"] == "No aggregate outputs were produced"
    assert result["exp_ids"] == [49, 51]
    assert all(result["plots"].values())
    assert all(result["results"].values())
    assert [read_status(data, d.name) for d in directories] == before


@pytest.mark.parametrize("ill", [0, 14])
def test_reference_illumination_is_staged_from_job_snapshot(batch_data, fast_plots, ill):
    data, bid, root, directories = batch_data
    path = directories[0] / "parameters/config.json"
    config = json.loads(path.read_text())
    config["experiment"]["ill"] = ill
    path.write_text(json.dumps(config))
    source = directories[0] / "input" / f"illumination{ill}.tiff"
    source.write_bytes(b"reference snapshot")
    result = aggregate_batch(data, bid)
    assert result["plots"]["density_vs_distance"] is None
    assert (
        root / "aggregate/input" / f"illumination{ill or 1}.tiff"
    ).read_bytes() == source.read_bytes()


def test_missing_illumination_fails_only_density_plot(batch_data, fast_plots):
    data, bid, _, directories = batch_data
    (directories[0] / "input/illumination14.tiff").unlink()
    result = aggregate_batch(data, bid)
    assert result["plots"]["density_vs_distance"]
    assert result["plots"]["omega_distribution"] is None
    assert result["results"] == dict.fromkeys(RESULT_NAMES)


@pytest.mark.parametrize("change", ["duplicate", "length", "identity", "params", "corrupt"])
def test_invalid_metadata_invalidates_old_outputs(batch_data, fast_plots, change):
    data, bid, root, directories = batch_data
    aggregate_batch(data, bid)
    if change == "duplicate":
        update_batch(root, exp_ids=[49, 49, 51])
    elif change == "length":
        update_batch(root, exp_ids=[49])
    elif change == "identity":
        config_path = directories[0] / "parameters/config.json"
        config = json.loads(config_path.read_text())
        config["experiment"]["exps"] = 999
        config_path.write_text(json.dumps(config))
    elif change == "params":
        params = ProcessingParams()
        params.analysis.dt = 0.5
        update_batch(root, params=params.model_dump(mode="json"))
    else:
        (root / "batch.json").write_text("{")
    result = aggregate_batch(data, bid)
    assert result["status"] == "error"
    assert not list((root / "aggregate/results").iterdir())


@pytest.mark.parametrize("bid", ["../x", "invalid", "000000000000"])
def test_invalid_or_unknown_batch_raises_key_error(tmp_path, bid):
    with pytest.raises(KeyError):
        aggregate_batch(tmp_path, bid)


def test_batch_runner_persists_real_aggregate_result(batch_data, fast_plots, monkeypatch):
    data, bid, root, _ = batch_data
    monkeypatch.setattr(batches, "run_job", lambda *args: None)
    batches.run_batch(data, bid)
    result = batches.read_batch(data, bid)
    assert result["status"] == "done_with_errors"
    assert result["aggregate"]["status"] == "done"
    assert result["aggregate"]["exp_ids"] == [49, 51]
    assert result["aggregate"]["results"] == dict.fromkeys(RESULT_NAMES)
    assert (root / "aggregate/results/theta.csv").is_file()


def test_batch_runner_with_real_analysis_and_aggregation(batch_data):
    data, bid, root, directories = batch_data
    directory = directories[0]
    update_batch(root, exp_ids=[49], job_ids=[directory.name])
    for path in (directory / "results").iterdir():
        path.unlink()
    shutil.copyfile(FIXTURES / "tAlgae49.txt", directory / "input/tAlgae49.txt")
    shutil.copyfile(FIXTURES / "talgae_settings.txt", directory / "input/talgae_settings.txt")
    write_status(data, directory.name, "queued")
    batches.run_batch(data, bid)
    info = batches.read_batch(data, bid)
    assert info["status"] == "done"
    assert info["aggregate"]["exp_ids"] == [49]
    assert info["aggregate"]["results"] == dict.fromkeys(RESULT_NAMES)
    assert info["aggregate"]["plots"] == dict.fromkeys(PLOT_NAMES)
    assert not (directory / "tracking/tAlgae49.txt").exists()
    assert (root / "aggregate/results/theta.csv").is_file()


def test_aggregation_and_pipeline_share_execution_lock(batch_data, fast_plots, monkeypatch):
    data, bid, _, directories = batch_data
    entered = threading.Event()
    release = threading.Event()
    job_started = threading.Event()
    real_build = aggregate._build

    def blocked_build(*args):
        entered.set()
        assert release.wait(10)
        return real_build(*args)

    monkeypatch.setattr(aggregate, "_build", blocked_build)
    monkeypatch.setattr(pipeline, "_run_job_unlocked", lambda *args: job_started.set())
    with ThreadPoolExecutor(max_workers=2) as pool:
        aggregation = pool.submit(aggregate_batch, data, bid)
        assert entered.wait(10)
        job = pool.submit(pipeline.run_job, data, directories[0].name)
        try:
            assert not job_started.wait(0.1)
        finally:
            release.set()
        assert aggregation.result(timeout=20)["status"] == "done"
        job.result(timeout=10)
    assert job_started.is_set()


def test_real_plots_from_two_fixture_experiments(batch_data, monkeypatch):
    data, bid, root, directories = batch_data
    # Reuse laboratory output tables; ID 51 is synthetic, not a second lab replicate.
    for directory, exp_id in ((directories[0], 49), (directories[2], 51)):
        for name in set(plot_input_names(49, 350, 5).values()):
            source = FIXTURES / name
            target = directory / "results" / name.replace("exp49", f"exp{exp_id}")
            if source.exists():
                shutil.copyfile(source, target)
            else:
                target.write_bytes(
                    gzip.decompress((FIXTURES / "reference" / f"{name}.gz").read_bytes())
                )

    # Verify the actual flux average (second replicate doubled), not just PNG existence.
    flux_file = directories[2] / "results/Flux_exp51_disc350.txt"
    flux = np.loadtxt(flux_file, skiprows=1)
    original_flux = flux[:, 1].copy()
    flux[:, 1] *= 2
    np.savetxt(flux_file, flux, header="time flux", comments="")
    real_flux = plots.flux_mod.plot_flux
    plotted_flux = []

    def capture_flux(**kwargs):
        fig, ax = real_flux(**kwargs)
        plotted_flux.append(np.asarray(ax.collections[0].get_offsets())[:, 1])
        return fig, ax

    monkeypatch.setattr(plots.flux_mod, "plot_flux", capture_flux)
    result = aggregate_batch(data, bid)
    assert result["plots"] == dict.fromkeys(PLOT_NAMES)
    np.testing.assert_allclose(plotted_flux[0], original_flux * 1.5)
    for name in PLOT_NAMES:
        with Image.open(root / "aggregate/plots" / f"{name}.png") as image:
            image.verify()
            assert image.format == "PNG"


def test_non_default_plot_parameters_reach_core(batch_data, monkeypatch):
    data, bid, root, directories = batch_data
    params = ProcessingParams()
    params.analysis.disc_radius = 150
    params.analysis.dt = 0.25
    params.analysis.tumbling_threshold = 7.5
    update_batch(root, params=params.model_dump(mode="json"))
    for directory in (directories[0], directories[2]):
        config_path = directory / "parameters/config.json"
        config = json.loads(config_path.read_text())
        config["params"] = params.model_dump(mode="json")
        config["experiment"]["pix_arr"] = 2.5
        config["experiment"]["ctr"] = -1
        config_path.write_text(json.dumps(config))
        for file in (directory / "results").glob("*.txt"):
            file.rename(
                file.with_name(file.name.replace("disc350", "disc150").replace("5.0", "7.5"))
            )
    seen = {}

    def draw(name):
        def record(**kwargs):
            seen[name] = kwargs
            return plt.subplots()

        return record

    for module, function in (
        (plots.theta_mod, "plot_theta_distribution"),
        (plots.flux_mod, "plot_flux"),
        (plots.density_mod, "plot_density_vs_distance"),
        (plots.angle_mod, "plot_angle_distribution"),
        (plots.omega_mod, "plot_omega_distribution"),
        (plots.nt_mod, "plot_nt_stats"),
        (plots.tumbling_mod, "plot_tumbling_vs_gradient"),
        (plots.tumbling_mod, "plot_tumbling_duration_vs_distance"),
    ):
        monkeypatch.setattr(module, function, draw(function))
    assert aggregate_batch(data, bid)["plots"] == dict.fromkeys(PLOT_NAMES)
    assert all(item["exp_ids"] == [49, 51] for item in seen.values())
    assert seen["plot_nt_stats"]["dt"] == 0.25
    assert seen["plot_flux"]["disc_radius"] == 150
    assert seen["plot_theta_distribution"]["inner_circle"] == 150
    assert seen["plot_tumbling_vs_gradient"]["tumbling_threshold"] == 7.5
    assert seen["plot_tumbling_duration_vs_distance"]["tumbling_threshold"] == 7.5
    density = seen["plot_density_vs_distance"]
    assert density["illum_id_for_normalization"] == 14
    assert density["pix_for_normalization"] == 2.5
    assert density["ctr_for_normalization"] == -1
