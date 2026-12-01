# Sim2Real-PartCheck

Industrial part detection on RGB images and tabletop localization in Gazebo. A YOLO11s detector trained on synthetic I-AsSET images recognizes 32 mechanical part classes. The same E4 ONNX artifact runs on CPU in FastAPI for 2D inspection and in ROS 2 for simulated RGB-D localization.

## Tabletop demos

Each panel pairs the Gazebo camera's **RGB input** above the **RViz 3D view**. RViz shows the point cloud and live YOLO boxes in the `table` frame. Open a panel for the full-resolution pair.

| Demo 01 | Demo 02 |
| :---: | :---: |
| <a href="docs/images/demo-01.png"><img src="docs/images/demo-01.png" width="420" alt="Demo 01: Gazebo RGB above RViz 3D detections"></a> | <a href="docs/images/demo-02.png"><img src="docs/images/demo-02.png" width="420" alt="Demo 02: Gazebo RGB above RViz 3D detections"></a> |
| **Demo 03** | **Demo 04** |
| <a href="docs/images/demo-03.png"><img src="docs/images/demo-03.png" width="420" alt="Demo 03: Gazebo RGB above RViz 3D detections"></a> | <a href="docs/images/demo-04.png"><img src="docs/images/demo-04.png" width="420" alt="Demo 04: Gazebo RGB above RViz 3D detections"></a> |

Each world contains 30 distinct parts on a matte terracotta table. The table counts one correct class match per physical instance on the RGB frame at `conf=0.50`. The per-world target is 24/30. [Demo report](results/demo/tabletop_e4.json)

| World | Seed | Correct / total | Recall | Target |
| --- | ---: | ---: | ---: | --- |
| `demo_01` | 1 | 23/30 | 76.7% | Below target |
| `demo_02` | 2 | 26/30 | 86.7% | Pass |
| `demo_03` | 3 | 25/30 | 83.3% | Pass |
| `demo_04` | 4 | 27/30 | 90.0% | Pass |

## Quick start

From the repository root, use Git, GNU Make, uv, and Docker with Compose v2. Gazebo and RViz require Linux amd64 with a graphical session, or WSL2 with WSLg and Docker integration.

```bash
make setup
make check
```

**2D inspection API.** Put the authorized E4 ONNX artifact at `data/e4/best.onnx`. The checked-in E4 report provides the expected hash. Start the API and upload an image via Swagger at [localhost:8000/docs](http://127.0.0.1:8000/docs).

```bash
make deploy EXP=e4
curl -fsS http://127.0.0.1:8000/healthz
```

**RGB-D simulation.** The [demo runbook](docs/runbook.md) gives the exact retrieval commands for the authorized E4 and CAD files and the pinned Blender setup. Once those inputs are in place:

```bash
make demo-assets
make yolo-image
make sim-image
make demo DEMO=demo_01
```

Set `DEMO` to `demo_02`, `demo_03`, or `demo_04` to switch layouts. Run `make demo-samples` to save four PNGs to `data/demo/red-matte/` for HTTP requests. See the [runbook](docs/runbook.md) for the multipart request and shutdown commands.

## Detector evaluation

Values are **mAP50 / mAP50–95 (%)**. E0 checks the evaluation pipeline using the authors' checkpoints. Model selection used the 101-image `real_dev` split. The selected E4 ONNX model scored **95.56 / 82.14** on the held-out 407-image `real_test` split. [Dataset audit](results/data_audit.md)

| Run | Training data or role | `real_dev` or E0 `real_full` | `real_test` |
| --- | --- | --- | --- |
| E0 | Authors' checkpoints | [Material 94.85 / 82.77](results/e0_material/real_full_pt.json), [Physics 92.80 / 80.39](results/e0_physics/real_full_pt.json) | |
| E1 | Material | [82.93 / 70.41](results/e1/real_dev_pt.json) | [85.02 / 70.86](results/e1/real_test_pt.json) |
| E2 | Physics | [85.68 / 72.79](results/e2/real_dev_pt.json) | [84.12 / 69.30](results/e2/real_test_pt.json) |
| E3 | Combined, seed 0 | [89.36 / 77.05](results/e3/real_dev_pt.json) | [90.49 / 75.85](results/e3/real_test_pt.json) |
| R1 | E3 configuration, seed 1 | [89.31 / 76.97](results/r1/real_dev_pt.json) | |
| R2 | E3 configuration, seed 2 | [89.19 / 76.59](results/r2/real_dev_pt.json) | |
| E4 PT | Combined, 960 px input | [89.98 / 79.44](results/e4/real_dev_pt.json) | [95.47 / 82.15](results/e4/real_test_pt.json) |
| E4 ONNX | CPU deployment artifact | [90.22 / 79.51](results/e4/real_dev_onnx.json) | [95.56 / 82.14](results/e4/real_test_onnx.json) |

The [evaluation notes](docs/evaluation.md) contain the per-scene scores, seed variation, and separate Gazebo XY measurements. The tabletop results cover simulated scenes. Physical localization accuracy remains unmeasured.

## Project workflow

- **Serving:** FastAPI and ONNX Runtime expose `POST /v1/detect`, `GET /healthz`, and `GET /v1/model`.
- **Simulation:** Gazebo Harmonic publishes RGB-D through `ros_gz_bridge`. ROS 2 Jazzy runs `yolo_ros` and `tf2`, with RViz for inspection.
- **Development:** `make check` runs Ruff and offline tests. See the [development notes](docs/development.md) and [scene configuration](sim/demo/README.md).

## Data and licensing

I-AsSET is from Araya-Martínez et al., *SynthRender and I-AsSET*. The CAD sources include GlobalFastener.com, Festo SE & Co. KG (all rights reserved), McMaster-Carr, and FATH. Some source models were modified to better represent functional geometry. The dataset and CAD assets have separate terms. The YOLO weights use Ultralytics YOLO under AGPL-3.0. Training and evaluation cost **US$10.54 before credits**. [Paper](https://arxiv.org/abs/2602.21141v3) · [Data and CAD license audit](results/data_audit.md#license) · [Ultralytics license](https://www.ultralytics.com/license) · [Modal cost report](results/modal-cost.md)
