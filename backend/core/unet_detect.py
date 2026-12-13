"""
unet_detect.py
==============
Cell detection with a 2D U-Net (deeplay), trained on point annotations
(tracking_from_video/annotation).

The network receives the frame to analyse minus the video's mean background, plus `context` frames
before and after as extra channels (motion helps tell a cell from a still halo),
and returns, for every pixel, the probability of being at the centre of a cell: a
semantic cell/background segmentation in which each cell is a narrow Gaussian spot.
Detections are the local maxima of the map above a threshold, with sub-pixel position from
a parabola on the logarithm. Touching cells stay separate because each one has its own
peak.

Options saved in the config: `n_models` > 1 = average of the maps of several models trained
with different seeds (model_0.pt, model_1.pt, ...); `tta` = average over the 8 symmetries of the square
(4 rotations x mirror). In cross-validation on the first batch of crops, 3 models + TTA
gave F1 0.852 against 0.830-0.834 for a single model; they cost 3 x 8 passes per frame.

Preprocessing and threshold live in the config saved with the model: training and use must
do exactly the same operations. Input normalisation (`norm`, see preprocess): "mad" (older models)
or "contrast", whose fixed scale makes a training crop and the whole frame look the same to the network.

Scale: the network works at a fixed scale, `UNetConfig.um_per_px` (that of the microscope2D
tAlgae videos, 1/0.96 um/px, where a cell is ~10 px wide). A video from another
microscope (tPhot: 2.268 um/px in bin-4, 1.134 in bin-2) is analysed with the same model
by passing its scale to `UNetDetector.detect_points`: frames and background are resampled
to the model scale (bilinear), and the points come back in video pixels. Training crops
from the other microscopes are saved already resampled with the same functions
(`resample`, `map_points`), so training and use see the same images.

torch and deeplay are imported only when needed, so the rest of the pipeline does not
depend on them.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional

import numpy as np

PAD_MULTIPLE = 16      # the U-Net halves 4 times: side must be a multiple of 16
REF_UM_PER_PX = 1 / 0.96   # um per pixel of tAlgae (microscope2D, 1368x912): scale of the crops and models
SCALE_TOL = 1e-3       # relative scale difference below which no resampling is done
# The weights are not in the repository. A model given by name (or the default) is looked for in the
# folder named by this environment variable (the lab's shared copy), then in MODELS_DIR (local copies,
# ignored by git). Model card and where to get the models: tracking_from_video/models/README.md.
MODELS_ENV = "CHLAMY_UNET_MODELS"
MODELS_DIR = Path(__file__).resolve().parents[1] / "models"
DEFAULT_MODEL = "chlamy_unet_v1"   # used when the config gives no model_dir


@dataclass
class UNetConfig:
    context: int = 2                                  # context frames per side (0 = the frame only)
    channels: list = field(default_factory=lambda: [16, 32, 64, 128])
    sigma: float = 2.0                                # px: width of the target spots
    threshold: float = 0.5                            # peak threshold (chosen in validation)
    min_distance: int = 3                             # px between two peaks
    clip: float = 10.0                                # saturation of the normalised input
    tta: bool = False                                 # average over the 8 symmetries at inference
    n_models: int = 1                                 # averaged models (model.pt or model_<i>.pt)
    info: dict = field(default_factory=dict)          # provenance: data, metrics, date
    um_per_px: Optional[float] = None                 # scale of the training images;
                                                      # None (older models) = REF_UM_PER_PX
    norm: str = "mad"                                 # input normalisation, see preprocess: "mad"
                                                      # (older models) or "contrast"
    contrast_scale: Optional[float] = None            # norm "contrast": fixed factor on (frame - bg) / bg,
                                                      # set at training time

    @property
    def in_channels(self) -> int:
        return 2 * self.context + 1

    @property
    def scale_um_per_px(self) -> float:
        return REF_UM_PER_PX if self.um_per_px is None else float(self.um_per_px)

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls, path: Path) -> "UNetConfig":
        return cls(**json.loads(Path(path).read_text()))


# ---------------------------------------------------------------------------
def scaled_shape(shape: tuple[int, int], factor: float) -> tuple[int, int]:
    """Shape of the frame scaled by `factor` (rounded to the pixel)."""
    return max(1, int(round(shape[0] * factor))), max(1, int(round(shape[1] * factor)))


def resample(img: np.ndarray, out_shape: tuple[int, int]) -> np.ndarray:
    """(H, W) or (T, H, W) -> same number of frames with shape `out_shape`, bilinear, float32.
    Pixels are little squares and the frame edge stays the edge (grid_mode): the centre of
    pixel i ends up at (i + 0.5) * out / in - 0.5, the same relation as map_points.
    At the edges the last pixel is repeated."""
    from scipy import ndimage as ndi

    a = np.asarray(img, np.float32)
    H, W = a.shape[-2:]
    out_shape = (int(out_shape[0]), int(out_shape[1]))
    if (H, W) == out_shape:
        return a
    z = (out_shape[0] / H, out_shape[1] / W)

    def one(f):
        return ndi.zoom(f, z, order=1, grid_mode=True, mode="nearest")

    return one(a) if a.ndim == 2 else np.stack([one(f) for f in a])


def map_points(points: np.ndarray, from_shape: tuple[int, int], to_shape: tuple[int, int]) -> np.ndarray:
    """Points (y, x) from a grid of shape `from_shape` to the same image resampled to
    shape `to_shape` (resample's convention)."""
    p = np.asarray(points, float).reshape(-1, 2)
    s = np.array([to_shape[0] / from_shape[0], to_shape[1] / from_shape[1]])
    return (p + 0.5) * s - 0.5


NORMS = ("mad", "contrast")
BG_FLOOR = 0.3         # norm "contrast": the background divides from at least this fraction of its median


def preprocess(frames: np.ndarray, background: np.ndarray, clip: float = 10.0, norm: str = "mad",
               contrast_scale: Optional[float] = None) -> np.ndarray:
    """(T, H, W) raw frames + background (H, W) -> (T, H, W) normalised float32.

    norm "mad" (older models): the background is subtracted, then the result is centred and scaled
    with the median and MAD of the central frame. The MAD grows with the share of the image covered by
    cells, so the same cells get a weaker input in a crowded crop than in the whole frame.

    norm "contrast": relative contrast (frame - background) / background, pixel by pixel, centred on the
    median of the central frame (a global change of the lamp brightness) and multiplied by the fixed
    `contrast_scale` chosen at training time. The scale does not depend on the image content: a crop
    and the whole frame differ at most by a constant offset (the median), never by a factor. Dark
    background pixels (debris) divide from at least BG_FLOOR times the median of the background passed,
    so their noise is not blown up (on those few pixels a crop and the whole frame can differ a little)."""
    f = np.asarray(frames, np.float32)
    bg = np.asarray(background, np.float32)
    if norm == "mad":
        sub = f - bg[None]
        mid = sub[len(sub) // 2]
        med = float(np.median(mid))
        mad = float(np.median(np.abs(mid - med))) * 1.4826 + 1e-6
        return np.clip((sub - med) / mad, -clip, clip).astype(np.float32)
    if norm == "contrast":
        if not contrast_scale or contrast_scale <= 0:
            raise ValueError("norm 'contrast' needs a positive contrast_scale (saved in the model config)")
        den = np.maximum(bg, BG_FLOOR * max(float(np.median(bg)), 1e-6))
        rel = (f - bg[None]) / den[None]
        med = float(np.median(rel[len(rel) // 2]))
        return np.clip((rel - med) * float(contrast_scale), -clip, clip).astype(np.float32)
    raise ValueError(f"unknown norm {norm!r}: use one of {NORMS}")


def contrast_noise(frame: np.ndarray, background: np.ndarray) -> float:
    """Robust spread (1.4826 x MAD) of the relative contrast of one frame: train_unet takes
    contrast_scale = 1 / its median over the training crops, so that the typical noise is ~1 as with
    norm "mad"."""
    rel = preprocess(np.asarray(frame, np.float32)[None], background, clip=np.inf, norm="contrast",
                     contrast_scale=1.0)[0]
    return float(np.median(np.abs(rel))) * 1.4826


IGNORE_KEEP = 0.05     # inside an uncertain disc the cell cores stay positive (within ~2.5 sigma)


def heatmap_target(points: np.ndarray, shape: tuple[int, int], sigma: float,
                   ignore_points: Optional[np.ndarray] = None, ignore_radius=6.0) -> np.ndarray:
    """Target: maximum of the Gaussians (peak 1) centred on the cells; -1 = ignore
    (discs around the uncertain points, but not over the core of a nearby cell: a
    cell next to an uncertain cluster must still be found). ignore_radius: one number, or one
    per point to ignore."""
    H, W = shape
    t = np.zeros(shape, np.float32)
    yy, xx = np.mgrid[:H, :W]
    r = int(np.ceil(4 * sigma))
    for y, x in np.asarray(points, float).reshape(-1, 2):
        y0, y1 = max(0, int(y) - r), min(H, int(y) + r + 2)
        x0, x1 = max(0, int(x) - r), min(W, int(x) + r + 2)
        g = np.exp(-((yy[y0:y1, x0:x1] - y) ** 2 + (xx[y0:y1, x0:x1] - x) ** 2) / (2 * sigma ** 2))
        t[y0:y1, x0:x1] = np.maximum(t[y0:y1, x0:x1], g)
    if ignore_points is not None:
        ig = np.asarray(ignore_points, float).reshape(-1, 2)
        for (y, x), rad in zip(ig, np.broadcast_to(np.asarray(ignore_radius, float), (len(ig),))):
            t[((yy - y) ** 2 + (xx - x) ** 2 <= rad ** 2) & (t < IGNORE_KEEP)] = -1.0
    return t


def find_peaks(prob: np.ndarray, threshold: float, min_distance: int = 3) -> np.ndarray:
    """Local maxima above the threshold, with sub-pixel position from a parabola on the logarithm
    of the three values around the maximum, axis by axis: exact for a Gaussian spot like
    the network's target. (A 3x3 centroid on a spot of width sigma = 2 px pulls the
    position towards the pixel centre by ~0.4 px.) Returns (N, 2) in (y, x)."""
    from skimage.feature import peak_local_max

    pk = peak_local_max(prob, min_distance=min_distance, threshold_abs=threshold, exclude_border=False)
    if len(pk) == 0:
        return np.empty((0, 2))
    lp = np.log(np.clip(prob, 1e-12, None))
    H, W = prob.shape
    out = pk.astype(float)
    for k, (y, x) in enumerate(pk):
        for ax, (n, size) in enumerate(((y, H), (x, W))):
            if 0 < n < size - 1:
                a, b, c = ((lp[n - 1, x], lp[n, x], lp[n + 1, x]) if ax == 0
                           else (lp[y, n - 1], lp[y, n], lp[y, n + 1]))
                den = a - 2 * b + c
                if den < 0:
                    out[k, ax] += float(np.clip(0.5 * (a - c) / den, -0.5, 0.5))
    return out


# ---------------------------------------------------------------------------
def net_probability(models, t, tta: bool = False) -> np.ndarray:
    """Map (H, W) from a tensor (1, C, H, W) already on the device: sigmoid averaged over the models
    and, with tta, over the 8 symmetries (each output transformed back before averaging). H and W
    must be multiples of PAD_MULTIPLE; rotations swap them, which is fine."""
    import torch

    with torch.no_grad():
        acc = torch.zeros_like(t[:, :1])
        n = 0
        for m in models:
            for k in (range(4) if tta else (0,)):
                for flip in ((False, True) if tta else (False,)):
                    u = torch.rot90(t, k, dims=(2, 3))
                    u = torch.flip(u, dims=(3,)) if flip else u
                    q = torch.sigmoid(m(u))
                    q = torch.flip(q, dims=(3,)) if flip else q
                    acc += torch.rot90(q, -k, dims=(2, 3))
                    n += 1
        return (acc / n)[0, 0].cpu().numpy()


def model_files(model_dir: Path, cfg: UNetConfig) -> list[Path]:
    model_dir = Path(model_dir)
    if cfg.n_models == 1:
        return [model_dir / "model.pt"]
    return [model_dir / f"model_{i}.pt" for i in range(cfg.n_models)]


def model_search_dirs() -> list[Path]:
    """Folders where a model given by name is looked for, in order: $CHLAMY_UNET_MODELS, if set,
    then tracking_from_video/models/."""
    env = os.environ.get(MODELS_ENV, "").strip()
    return ([Path(env).expanduser()] if env else []) + [MODELS_DIR]


def _model_name(model_dir) -> Optional[str]:
    """The name to look up in model_search_dirs(), or None if model_dir is a path to use as it is.
    Empty or None = DEFAULT_MODEL; a bare name that is not a folder in the current directory = that name."""
    s = "" if model_dir is None else str(model_dir).strip()
    if not s:
        return DEFAULT_MODEL
    p = Path(s).expanduser()
    return s if len(p.parts) == 1 and not p.exists() else None


def resolve_model_dir(model_dir) -> Path:
    """Model folder. Empty or None = DEFAULT_MODEL; a bare name = the first folder with that name in
    model_search_dirs() (if there is none, the place it would have in the first one); otherwise the given path."""
    name = _model_name(model_dir)
    if name is None:
        return Path(str(model_dir).strip()).expanduser()
    dirs = model_search_dirs()
    return next((d / name for d in dirs if (d / name).is_dir()), dirs[0] / name)


def torch_problem() -> Optional[str]:
    """None if torch and deeplay are installed in this environment, otherwise how to install them."""
    import importlib.util
    import sys

    missing = [m for m in ("torch", "deeplay") if importlib.util.find_spec(m) is None]
    if missing:
        verb = "is" if len(missing) == 1 else "are"
        return (f"{' and '.join(missing)} {verb} missing from the Python environment in use (`{sys.executable}`), "
                "so the U-Net cannot run. Use the environment that has them, or install them in "
                "this one with `pip install -r requirements-unet.txt` (README, section 2.3)")
    return None


CPU_WARNING = ("U-Net on the CPU: about 6 s per frame, so a 1200-frame video takes hours instead of minutes. If the machine has an NVIDIA GPU, check `nvidia-smi`: after a driver update the machine must be rebooted.")


def model_dir_problem(model_dir) -> Optional[str]:
    """None if the folder holds a loadable model (single or ensemble), otherwise what is missing.
    Empty model_dir = DEFAULT_MODEL, looked up by name (see resolve_model_dir)."""
    name = _model_name(model_dir)
    d = resolve_model_dir(model_dir)
    if name is not None and not d.is_dir():
        where = " or ".join(str(x) for x in model_search_dirs())
        env = os.environ.get(MODELS_ENV, "").strip()
        if env and not Path(env).expanduser().is_dir():
            hint = f"{MODELS_ENV} is set to {env}, which is not a folder here (is the shared drive mounted?)"
        else:
            hint = (f"set the environment variable {MODELS_ENV} to the folder that holds the models "
                    f"(ask the lab manager for the path), or copy the model folder into {MODELS_DIR}")
        return f"model {name} not found in {where}. The weights are not in the repository: {hint}"
    if not (d / "unet_config.json").exists():
        return f"unet_config.json missing in {d}"
    missing = [f.name for f in model_files(d, UNetConfig.load(d / "unet_config.json")) if not f.exists()]
    return f"{', '.join(missing)} missing in {d}" if missing else None


_FINGERPRINTS: dict = {}


def model_fingerprint(model_dir) -> str:
    """md5 of what decides the detections: the weights and unet_config.json without `info` (name,
    provenance). Two copies of the same model (moved, renamed, on a shared drive) have the same
    fingerprint, so detections saved with one stay valid with the other."""
    d = resolve_model_dir(model_dir).resolve()
    files = [d / "unet_config.json"] + model_files(d, UNetConfig.load(d / "unet_config.json"))
    key = (str(d), tuple((f.stat().st_size, f.stat().st_mtime_ns) for f in files))
    if key not in _FINGERPRINTS:
        cfg = json.loads(files[0].read_text())
        cfg.pop("info", None)
        h = hashlib.md5(json.dumps(cfg, sort_keys=True).encode())
        for f in files[1:]:
            h.update(f.read_bytes())
        _FINGERPRINTS[key] = h.hexdigest()
    return _FINGERPRINTS[key]


def build_model(cfg: UNetConfig):
    import deeplay as dl

    return dl.UNet2d(in_channels=cfg.in_channels, channels=list(cfg.channels), out_channels=1).create()


class UNetDetector:
    """Trained model + config: from the images to the probability map and the points."""

    def __init__(self, model_dir: Path, device: Optional[str] = None):
        import torch

        model_dir = Path(model_dir)
        self.cfg = UNetConfig.load(model_dir / "unet_config.json")
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.models = []
        for f in model_files(model_dir, self.cfg):
            m = build_model(self.cfg)
            m.load_state_dict(torch.load(f, map_location="cpu"))
            self.models.append(m.to(self.device).eval())

    def probability(self, x: np.ndarray) -> np.ndarray:
        """x: (C, H, W) already preprocessed -> map (H, W) in [0, 1]. Any H, W: padded
        by reflection up to a multiple of 16 and cropped back."""
        import torch

        C, H, W = x.shape
        ph, pw = (-H) % PAD_MULTIPLE, (-W) % PAD_MULTIPLE
        xp = np.pad(x, ((0, 0), (0, ph), (0, pw)), mode="reflect")
        t = torch.from_numpy(np.ascontiguousarray(xp[None], np.float32)).to(self.device)
        return net_probability(self.models, t, self.cfg.tta)[:H, :W]

    def detect(self, frames: np.ndarray, background: np.ndarray,
               threshold: Optional[float] = None) -> tuple[np.ndarray, np.ndarray]:
        """frames: (2*context+1, H, W) with the frame to analyse in the middle. Returns (points, map)."""
        if len(frames) != self.cfg.in_channels:
            raise ValueError(f"{self.cfg.in_channels} frames needed (context={self.cfg.context}), "
                             f"not {len(frames)}")
        prob = self.probability(preprocess(frames, background, self.cfg.clip, self.cfg.norm,
                                           self.cfg.contrast_scale))
        thr = self.cfg.threshold if threshold is None else threshold
        return find_peaks(prob, thr, self.cfg.min_distance), prob

    def scale_factor(self, um_per_px: Optional[float]) -> float:
        """Magnification that brings frames from `um_per_px` to the model scale (1 if None)."""
        if um_per_px is None:
            return 1.0
        if not float(um_per_px) > 0:
            raise ValueError(f"um_per_px must be positive, not {um_per_px!r}")
        return float(um_per_px) / self.cfg.scale_um_per_px

    def detect_points(self, frames: np.ndarray, background: np.ndarray, threshold: Optional[float] = None,
                      um_per_px: Optional[float] = None, return_map: bool = False):
        """Like detect, for frames at any scale. If `um_per_px` (scale of the frames passed)
        differs from the model's, frames and background are resampled to the model scale,
        the network runs there and the points come back in pixels of the frames passed.
        Returns (points (N, 2) in (y, x), peak probability of each point (N,)) and, with
        return_map, also the map brought back to the pixels of the frames passed (for viewing only:
        resampled peaks are lower than the true ones)."""
        frames = np.asarray(frames, np.float32)
        in_shape = frames.shape[1:]
        f = self.scale_factor(um_per_px)
        out_shape = scaled_shape(in_shape, f) if abs(f - 1) > SCALE_TOL else in_shape
        if out_shape != in_shape:
            frames, background = resample(frames, out_shape), resample(background, out_shape)
        pts, prob = self.detect(frames, background, threshold)
        iy = np.clip(np.round(pts[:, 0]).astype(int), 0, prob.shape[0] - 1)
        ix = np.clip(np.round(pts[:, 1]).astype(int), 0, prob.shape[1] - 1)
        peak = prob[iy, ix].astype(np.float32) if len(pts) else np.empty(0, np.float32)
        pts = pts.reshape(-1, 2)
        if out_shape != in_shape:
            pts = map_points(pts, out_shape, in_shape)
        if return_map:
            return pts, peak, resample(prob, in_shape)
        return pts, peak
