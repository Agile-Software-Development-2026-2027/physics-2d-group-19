# U-Net models

The weights of the U-Net cell detectors are not stored in this repository. This page says where the pipeline looks for them and describes the default model, `chlamy_unet_v1`.

## Where the pipeline finds a model

With `locate.method: unet`, the config field `locate.unet.model_dir` (the model field in the tracking app) can be:

- **empty or absent:** the default model, `chlamy_unet_v1`;
- **a bare name**, such as `chlamy_unet_v1`: looked up first in the folder named by the environment variable `CHLAMY_UNET_MODELS`, then in this folder (`tracking_from_video/models/<name>/`);
- **the path of a model folder**, used as it is.

In the lab the models sit in a shared folder on the NAS, and the variable is set for every user of the workstation (section 2.3 of the main README). Elsewhere, set it yourself:

```
echo 'export CHLAMY_UNET_MODELS=/path/to/unet-2d_detection' >> ~/.bashrc
```

On a machine without the shared folder, copy the model folder here. Git ignores everything in this folder except this page.

A model folder holds:

| File | Content |
|---|---|
| `unet_config.json` | Preprocessing, threshold, scale, number of models, provenance (`info`) |
| `model.pt`, or `model_0.pt`, `model_1.pt`, … for an ensemble | Weights (PyTorch `state_dict`) |
| `test_report.csv` | Test metrics by setup and by video |
| `README.md` | Model card |

The code in `src/unet_detect.py` rebuilds the network from `unet_config.json` and loads the weights into it. Changing the architecture in the code breaks existing weights. A retrained model goes into a new folder (`chlamy_unet_v2`), and the default changes in `DEFAULT_MODEL` in `unet_detect.py`.

The tracking identifies a model by its **fingerprint**, not by its folder. The fingerprint is the md5 of the weights together with `unet_config.json` minus `info`, and it is saved in `<video>.h5.json` and `<video>_tracking.json`. A copy of the same model in another place counts as the same model, so its detections are reused. A different model saved under the same name does not count as the same.

## chlamy_unet_v1 (default)

U-Net cell detector for 2D videos of *Chlamydomonas*.

- **Original name** in the training folder: `unet_c0_e40_ens3tta_141f`, created 2026-11-17. Tracking configs written before the rename point to that folder and used these same weights.
- **Fingerprint:** `f66e9590878e166a373347c184fd84d1`.
- **Weights md5:**
  - `model_0.pt`: `d868c98dd4160f8cec94082d686ce845`
  - `model_1.pt`: `094d924869ef88d69feaf21765d832d7`
  - `model_2.pt`: `3df422ab2a8de545a495a9b32852d97b`

### What it does

- **Input:** one frame minus the mean background of the video, normalised with the median and MAD of the frame and clipped at 10. No neighbouring frames are used (`context` 0).
- **Output:** a per-pixel probability of being at a cell centre. The model was trained to reproduce a Gaussian spot (σ = 2 px) on each annotated centre, not the cell outline.
- **Detections:** local maxima above the threshold (0.50), at least 3 px apart, with sub-pixel position from a parabola on the log of the map. Two touching cells stay separate because each has its own peak. Cells that overlap in the image (centres less than about 9 px apart) are often found as one.
- **Architecture:** deeplay `UNet2d`, channels 16-32-64-128. Three models trained with different seeds are averaged, each over the 8 symmetries of the square (TTA). That makes 24 forward passes per frame.
- **Scale:** 1/0.96 µm/px, the scale of the microscope2D tAlgae videos, where a cell is about 10 px wide. For another microscope, set `locate.unet.um_per_px` to the video scale, and the frames are resampled to the model scale. For tPhot that is 2.268 in bin-4 and 1.134 in bin-2.

### Training

The training set is 141 annotated crops: 111 from tAlgae videos and 30 from tPhot videos. The tPhot crops are photonicsLab brightfield, stored resampled to the model scale.

Still cells are ignored in training (6 px ignore disk) and counted apart in the test. These are cells visible in the raw frame but almost identical to the mean background.

| Setting | Value |
|---|---|
| Epochs | 40 |
| Patch size | 128 px |
| Patches per epoch | 512 |
| Batch | 16 |
| Learning rate | 1e-3 |
| Positive weight | 10 |

The threshold of 0.50 was chosen by cross-validation before the test. The full settings and the list of training crops are in `unet_config.json` (`info`). The annotations themselves are not in the repository; `info.annotations` gives only the name of their folder.

### Test

The test set is 74 held-out crops, from videos or days not used for training. The full table is in `test_report.csv`.

| Setup | F1 | Precision | Recall | Localisation error |
|---|---|---|---|---|
| All | 0.958 | 0.956 | 0.961 | 0.81 px |
| tAlgae (59 crops) | 0.968 | 0.972 | 0.964 | 0.70 px |
| tPhot (15 crops) | 0.927 | 0.905 | 0.950 | 1.19 px |

None of the 63 still cells in the test is found. Any detector that works on background-subtracted frames misses them.

On tPhot, a model trained on tPhot only scores higher (0.963), with the same true positives and fewer false ones. The joint model was kept so that one model serves both microscopes.
