# Evaluation notes

## Real-image detection by scene

Values are mAP50 / mAP50–95 (%). Scene 01 is the 101-image development split. Scenes 02–04 are the 407-image held-out test split. The model was selected on `real_dev` before scoring the held-out split. [Dataset audit](../results/data_audit.md)

| Scene | E1 PT | E2 PT | E3 PT | E4 PT | E4 ONNX |
| --- | --- | --- | --- | --- | --- |
| 01 · Controlled lighting | [82.93 / 70.41](../results/e1/scene_01_pt.json) | [85.68 / 72.79](../results/e2/scene_01_pt.json) | [89.36 / 77.05](../results/e3/scene_01_pt.json) | [89.98 / 79.44](../results/e4/scene_01_pt.json) | [90.22 / 79.51](../results/e4/scene_01_onnx.json) |
| 02 · Sunlit window | [90.90 / 79.21](../results/e1/scene_02_pt.json) | [87.96 / 75.16](../results/e2/scene_02_pt.json) | [93.60 / 81.80](../results/e3/scene_02_pt.json) | [96.89 / 87.64](../results/e4/scene_02_pt.json) | [97.39 / 88.02](../results/e4/scene_02_onnx.json) |
| 03 · Floor backgrounds | [82.43 / 68.62](../results/e1/scene_03_pt.json) | [81.85 / 66.94](../results/e2/scene_03_pt.json) | [89.48 / 75.25](../results/e3/scene_03_pt.json) | [94.47 / 81.45](../results/e4/scene_03_pt.json) | [94.13 / 81.04](../results/e4/scene_03_onnx.json) |
| 04 · Robot scene | [85.96 / 71.27](../results/e1/scene_04_pt.json) | [85.34 / 70.13](../results/e2/scene_04_pt.json) | [91.09 / 75.92](../results/e3/scene_04_pt.json) | [96.27 / 82.27](../results/e4/scene_04_pt.json) | [96.33 / 82.31](../results/e4/scene_04_onnx.json) |

The three E3 seeds averaged 89.29% mAP50 (89.19–89.36%) and 76.87% mAP50–95 (76.59–77.05%) on `real_dev`. E3 used twice as many training iterations as E1 or E2. [E3](../results/e3/real_dev_pt.json) · [R1](../results/r1/real_dev_pt.json) · [R2](../results/r2/real_dev_pt.json) · [Experiment record](../PLAN.md#4-thí-nghiệm)

## Simulated XY localization

The earlier localization fixtures compare one ROS detection message against SDF positions in the `table` frame. XY errors are simulated measurements in millimeters. The four current tabletop demos are scored separately on correct 2D detections. [Tabletop report](../results/demo/tabletop_e4.json)

| Fixture | Found / expected | Median XY (mm) | Max XY (mm) | False positives |
| --- | ---: | ---: | ---: | ---: |
| [layout00](../results/sim/layout00.json) | 0/0 | N/A | N/A | 0 |
| [layout01](../results/sim/layout01.json) | 6/6 | 0.602 | 1.473 | 0 |
| [layout02](../results/sim/layout02.json) | 6/6 | 1.233 | 5.056 | 0 |
| [layout03](../results/sim/layout03.json) | 6/6 | 1.253 | 6.642 | 1 |
