import logging
from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt

# ruff: noqa: I001 Because ruff does not like this import style but i do :P
from core.analyses import (
    plot_angle_distribution as angle_mod,
    plot_density_vs_distance as density_mod,
    plot_flux as flux_mod,
    plot_nt_stats as nt_mod,
    plot_omega_distribution as omega_mod,
    plot_theta_distribution as theta_mod,
    plot_tumbling as tumbling_mod,
)

logger = logging.getLogger(__name__)

JOBS = {
    "theta_distribution": lambda r, s, i, e, ic, dr, **kw: theta_mod.plot_theta_distribution(
        results_dir=r, settings_path=s, exp_ids=e, inner_circle=ic
    ),
    "flux": lambda r, s, i, e, ic, dr, **kw: flux_mod.plot_flux(
        results_dir=r, settings_path=s, exp_ids=e, disc_radius=dr
    ),
    "density_vs_distance": lambda r, s, i, e, ic, dr, **kw: density_mod.plot_density_vs_distance(
        results_dir=r, settings_path=s, illum_dir=i, exp_ids=e, **kw.get("reference", {})
    ),
    "angle_distribution": lambda r, s, i, e, ic, dr, **kw: angle_mod.plot_angle_distribution(
        results_dir=r, exp_ids=e
    ),
    "omega_distribution": lambda r, s, i, e, ic, dr, **kw: omega_mod.plot_omega_distribution(
        results_dir=r, exp_ids=e
    ),
    "nt_stats": lambda r, s, i, e, ic, dr, **kw: nt_mod.plot_nt_stats(
        results_dir=r, exp_ids=e, disc_radius=dr, dt=kw.get("dt", 0.1)
    ),
    "tumbling_vs_gradient": lambda r, s, i, e, ic, dr, **kw: tumbling_mod.plot_tumbling_vs_gradient(
        results_dir=r, exp_ids=e, tumbling_threshold=kw.get("tumbling_threshold", 5.0)
    ),
    "tumbling_duration_vs_distance": lambda r, s, i, e, ic, dr, **kw: (
        tumbling_mod.plot_tumbling_duration_vs_distance(
            results_dir=r, exp_ids=e, tumbling_threshold=kw.get("tumbling_threshold", 5.0)
        )
    ),
}
matplotlib.use("Agg")
INNER_CIRCLE = 300
DISC_RADIUS = 350
PLOT_NAMES = list(JOBS)


def generate_plots(
    results_dir: Path,
    settings_txt: Path,
    illum_dir: Path,
    exp_id: int,
    out_dir: Path,
    disc_radius: float | None = None,
) -> dict[str, str | None]:
    if not results_dir.exists():
        raise FileNotFoundError(f"results_dir not found: {results_dir}")

    active_disc = int(disc_radius) if disc_radius is not None else DISC_RADIUS
    active_inner = int(disc_radius) if disc_radius is not None else INNER_CIRCLE

    out_dir.mkdir(parents=True, exist_ok=True)
    results: dict[str, str | None] = {}
    for name in JOBS.keys():
        try:
            JOBS[name](
                results_dir,
                settings_txt,
                illum_dir,
                [exp_id],
                active_inner,
                active_disc,
            )
            file_path = out_dir / f"{name}.png"

            plt.savefig(file_path, bbox_inches="tight", dpi=300)
            logger.info("Saved plot in %s", file_path)
            results[name] = str(file_path)
        except Exception:
            logger.exception("plot %s failed", name)
            results[name] = None
        finally:
            plt.close()

    return results


def plot_input_names(exp_id: int, disc_radius: float, tumbling_threshold: float) -> dict[str, str]:
    """Required legacy table for each plot; shared by staging and preflight checks."""
    return {
        "theta_distribution": f"Theta_exp{exp_id}_FluoRadialised.txt",
        "flux": f"Flux_exp{exp_id}_disc{int(disc_radius)}.txt",
        "density_vs_distance": f"omega_exp{exp_id}.txt",
        "angle_distribution": f"angle_exp{exp_id}.txt",
        "omega_distribution": f"omega_exp{exp_id}.txt",
        "nt_stats": f"N_dist_exp{exp_id}_disc{int(disc_radius)}.txt",
        "tumbling_vs_gradient": f"tumb_exp{exp_id}_tthres{tumbling_threshold:.1f}.txt",
        "tumbling_duration_vs_distance": f"tumb_dur_exp{exp_id}_tthres{tumbling_threshold:.1f}.txt",
    }


def generate_batch_plots(
    input_dir: Path,
    exp_ids: list[int],
    out_dir: Path,
    *,
    disc_radius: float,
    dt: float,
    tumbling_threshold: float,
    reference: dict,
) -> dict[str, str | None]:
    """Draw all selected experiments. Return per-plot errors, None for a saved PNG.

    The caller serializes this with the pipeline's Matplotlib use. Missing tables
    fail only the affected plot, rather than letting core loaders omit a replicate.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    errors: dict[str, str | None] = {}
    for name in PLOT_NAMES:
        previous_figures = set(plt.get_fignums())
        target = out_dir / f"{name}.png"
        try:
            for exp_id in exp_ids:
                required = plot_input_names(exp_id, disc_radius, tumbling_threshold)[name]
                if not (input_dir / required).is_file():
                    raise FileNotFoundError(f"Missing input: {required}")
            if name == "density_vs_distance":
                ill_id = reference["illum_id_for_normalization"] or 1
                if not (input_dir / f"illumination{ill_id}.tiff").is_file():
                    raise FileNotFoundError(f"Missing input: illumination{ill_id}.tiff")
            fig, _ = JOBS[name](
                input_dir,
                input_dir / "talgae_settings.txt",
                input_dir,
                exp_ids,
                int(disc_radius),
                int(disc_radius),
                dt=dt,
                tumbling_threshold=tumbling_threshold,
                reference=reference,
            )
            fig.savefig(target, bbox_inches="tight", dpi=300)
            errors[name] = None
        except Exception:
            logger.exception("Batch plot %s failed", name)
            target.unlink(missing_ok=True)
            errors[name] = "Plot generation failed; see server logs"
        finally:
            for number in set(plt.get_fignums()) - previous_figures:
                plt.close(number)
    return errors
