"""Compare the classic (Trackpy) and deep learning tracking engines on one video.

Usage, from backend/ on a machine with the GPU and the U-Net model:
    python scripts/compare_engines.py VIDEO OUT_DIR [--model-dir DIR] [--um-per-px X]
"""

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from app.schemas.params import ProcessingParams  # noqa: E402
from app.services.engine_comparison import agreement, run_engine, to_markdown  # noqa: E402
from app.services.neural_tracking import run_neural_tracking  # noqa: E402
from app.services.params_mapping import to_core  # noqa: E402
from app.services.tracking import run_tracking  # noqa: E402


def main() -> None:
    assert __doc__ is not None
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("video", type=Path, help=".avi video or .tif stack of one experiment")
    parser.add_argument("out_dir", type=Path, help="folder for the trajectories and the report")
    parser.add_argument("--model-dir", help="U-Net model folder (default: chlamy_unet_v1)")
    parser.add_argument("--um-per-px", type=float, help="video scale, if not 1/0.96")
    args = parser.parse_args()

    # Same lab defaults for both engines, as a job with no parameter changed.
    cfg, _, _ = to_core(ProcessingParams())

    classic, classic_tracks = run_engine(
        "classic", lambda out: run_tracking(args.video, out, cfg), args.out_dir
    )
    neural, neural_tracks = run_engine(
        "deep_learning",
        lambda out: run_neural_tracking(
            args.video, out, cfg, um_per_px=args.um_per_px, model_dir=args.model_dir
        ),
        args.out_dir,
    )

    report = to_markdown([classic, neural], agreement(classic_tracks, neural_tracks))
    (args.out_dir / "comparison.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
