# PLAN: Sim2Real-PartCheck

**Source of truth về flow dự án.** Luật làm việc: [AGENTS.md](AGENTS.md). Kiến trúc, quyết định, glossary: [HANDOFF.md](HANDOFF.md).

Cập nhật 2026-11-30. Trạng thái: chưa có code. Mọi con số về tốc độ và chi phí train là ước tính cho tới khi T08 đo.

## 1. Mục tiêu và scope

Chứng minh bằng số: detector train **không dùng ảnh real** chạy được tới đâu trên 4 điều kiện chụp thật; serve được qua API; định vị được linh kiện trong sim.

| Trong scope | Ngoài scope |
| --- | --- |
| 2D detection 32 class | Tự render ảnh synthetic, 6D pose, train với depth |
| Ablation 3 cấu hình data, 1 thí nghiệm độ phân giải | Architecture, loss hay model tự viết; foundation model |
| Harness đánh giá, export ONNX | Thiết bị vật lý, robot arm, MoveIt |
| FastAPI + Docker + CD bằng `make` | Node ROS tự viết, gRPC, web UI, cloud deploy |
| Gazebo + ROS 2 định vị linh kiện (XY) | GitHub Actions |

## 2. Tech stack đã chốt

| Lớp | Công nghệ |
| --- | --- |
| Training, evaluation | Ultralytics YOLO11 (`yolo11s.pt`; E5 dùng `yolo11m.pt`) |
| Inference | ONNX qua Ultralytics + ONNX Runtime |
| API | FastAPI, Pydantic, Uvicorn |
| Config | YAML + Pydantic |
| Compute | Modal (volume `kitvision-data`, `partcheck-runs`) |
| CI/CD | GNU Make, Docker, Docker Compose |
| Test, lint | pytest, ruff |
| Sim | ROS 2 Jazzy, Gazebo Harmonic, ros_gz, `mgonzs13/yolo_ros` commit `3fa2c094` |
| Tuỳ chọn (hỏi trước) | MLflow, FiftyOne |

Máy local giả định: RTX 3060 Laptop 6 GB, RAM 16 GB.

## 3. Data strategy

Nguồn: [moiaraya/I-AsSET](https://huggingface.co/datasets/moiaraya/I-AsSET) trên Hugging Face.

### 3.1 Volume `kitvision-data` hiện có

Ảnh gốc ở `/iris_raw`. Dữ liệu Physics đã được đối chiếu với cây file trong cache của revision `95198878473cd9178edd27f93a0a2a6309017f34`. Chi tiết kiểm tra ở [results/data_audit.md](results/data_audit.md).

| Nhóm (phần raw) | Ảnh | File nhãn | Dung lượng ảnh | Dùng? |
| --- | --- | --- | --- | --- |
| `Real_Test_Set`, scene `01_control_lighting` | 101 | 101 | 156 MB | Có, sau T03 |
| `Real_Test_Set`, scene `02_sunlight_window` | 67 | 67 | 106 MB | Có, sau T03 |
| `Real_Test_Set`, scene `03_floor_backgrounds` | 100 | 100 | 192 MB | Có, sau T03 |
| `Real_Test_Set`, scene `04_robot_scene` | 240 | 240 | 386 MB | Có, sau T03 |
| `Synthetic_Train_Sets/4K_Physics_Intrinsics_RGB_Exp` | 3.999 | 3.999 | 5.78 GB | Dùng lại split 3.199 train + 800 val đã duyệt |
| `Synthetic_Train_Sets/4K_Baseline` | 3.999 | 4.001 | 6.95 GB | **Không dùng** |
| `Checkpoints` | 2 file | | 81 MB | Có, cho E0 |
| `4k_Material_Randomized` | **thiếu** | | | Tải ở T04 |
| `Assets/CADs` | **thiếu** | | | Tải ở T04 |

Phần prepared ở `/iris_small` do dự án `kitvision` cũ tạo. PartCheck sinh data YAML trỏ vào ảnh gốc ở `/iris_raw`.

### 3.2 Split

| Split | Nguồn | Số ảnh kỳ vọng | Dùng để |
| --- | --- | --- | --- |
| train `material` | `4k_Material_Randomized` train | 3.200 | E1 |
| train `physics` | `4K_Physics_Intrinsics_RGB_Exp` train | 3.199 | E2 |
| train `combined` | cả hai | 6.399 | E3 |
| `val-syn` | val của bộ đang train | 800 mỗi bộ | Early stopping |
| `real_dev` | scene 01 | 101 | Chọn data và model |
| `real_test` | scene 02, 03, 04 | 407 | Chỉ báo cáo |
| `real_full` | scene 01–04 | 508 | E0 |

Cây file của revision đã duyệt có 3.199 train và 800 val cho Physics, 3.200 train và 800 val cho Material. T04 kiểm lại Material sau khi tải.

### 3.3 Luật data

1. Ảnh real không bao giờ vào train.
2. `real_test` và scene 02–04 chỉ được chấm cho model của mình ở T17, sau khi mọi lựa chọn đã chốt bằng `real_dev` và ghi lại. Ngoại lệ: E0 chấm checkpoint tác giả trên `real_full` để kiểm harness, không dùng để chọn config.
3. Ghi revision (commit hash) của dataset trong `configs/modal.yaml` và trong mọi report.
4. Data cũ trong volume chỉ đọc. Data mới nằm dưới `partcheck/`.
5. Không resize, augment offline hay sửa nhãn. Augmentation dùng mặc định của Ultralytics.

## 4. Thí nghiệm

Cố định cho E1–E5, R1, R2: `epochs=50`, `patience=15`, `optimizer=SGD`, `lr0=0.01`, seed 0 (trừ R1, R2); batch 32 ở imgsz 640, batch 16 ở 960. E1–E3 cùng loại GPU. Smoke chạy 1 epoch với `fraction` nhỏ; M0 chạy 3 epoch.

| ID | Model, data | imgsz | Trả lời câu hỏi | Task |
| --- | --- | --- | --- | --- |
| E0 | 2 checkpoint YOLO11m của tác giả | 1024 | Harness đúng không? | T07 |
| M0 | Cấu hình E1, 3 epoch | 640 | Tốn bao nhiêu mỗi epoch? | T08 |
| E1 | YOLO11s, `material` | 640 | Baseline | T10 |
| E2 | YOLO11s, `physics` | 640 | Bộ nào chuyển sang real tốt hơn? | T10 |
| E3 | YOLO11s, `combined` | 640 | Thêm biến thiên có lợi không? | T10 |
| E4 | YOLO11s, data thắng | 960 | Độ phân giải giúp bao nhiêu? | T15 |
| R1, R2 | Config thắng ở 640, seed 1 và 2 | 640 | Dao động giữa seed? | T17 |
| E5 | YOLO11m, data thắng (tuỳ chọn) | 960 | Model lớn có đáng không? | T21 |

Metric: `mAP50`, `mAP50-95`, AP từng class, kết quả từng scene, speed của `.pt` và `.onnx`. Tiêu chí chọn: `mAP50-95` trên `real_dev`.

## 5. Ngân sách Modal: khoảng $40 ($30 credit + $10)

Giá tra ngày 29/11/2026: L4 với 8 core và 24 GiB khoảng $1.37 mỗi giờ, T4 khoảng $1.16. Bảng dưới là dự toán cập nhật từ M0.

M0 (30/11/2026, `material`, imgsz 640, batch 32) dùng epoch 2 và 3 để ước tính chi phí train ổn định:

| GPU | Epoch 2 (giây) | Epoch 3 (giây) | Trung bình (giây) | USD/epoch ước tính | Usage cả lượt |
| --- | ---: | ---: | ---: | ---: | ---: |
| [L4](https://modal.com/apps/dinhthanh21052003/main/ap-2nOb7ifJcjWsDcwpHs6TQO) | 31.55 | 30.61 | 31.08 | $0.01181 | $0.13958 |
| [T4](https://modal.com/apps/dinhthanh21052003/main/ap-jf3TSjhWl9e11ryA0mic8u) | 41.13 | 40.22 | 40.68 | $0.01310 | $0.06525 |

Chọn L4 cho các run 640 theo chi phí mỗi epoch. Lượt T4 quét val trong 6.9 giây, lượt L4 mất 200 giây. Tính E1 từ 363.05 giây thực thi L4, trừ 100.50 giây train 3 epoch đã ghi, rồi cộng epoch đầu 38.33 giây và 49 × 31.08 giây. E2 giả định cùng tốc độ, E3 lấy gấp đôi theo số ảnh. R1/R2 dự trù cả hai run theo trường hợp data combined. Giữ dự toán các run 960 cho tới khi có số đo ở kích thước đó.

Chi phí M0 đã đối soát theo App ID là khoảng $0.48, gồm $0.17208 từ lượt L4 dừng trước epoch 1 và khoảng $0.10 cho hai lượt thử ngắt, resume trên T4. Lượt thử xác nhận `last.pt` đã nằm trên Volume sau epoch 1 và lượt gọi mới train tiếp từ epoch 2 đến 3. Lượt E0 chưa tính vào số thực chi này.

| Ưu tiên | Run | Giờ | Chi phí | Timeout |
| --- | --- | --- | --- | --- |
| P0 | M0 (gồm E0, thử resume) | 0.5 | $0.68 | 0.8 h |
| P0 | E1 | 0.51 | $0.69 | 1.4 h |
| P0 | E2 | 0.51 | $0.69 | 1.4 h |
| P0 | E3 | 1.01 | $1.39 | 2.6 h |
| P1 | E4 | 3.4 | $4.67 | 5.1 h |
| P2 | R1, R2 | 2.03 | $2.77 | 2.6 h mỗi run |
| P3 | E5 | 5.6 | $7.72 | 8.5 h |
| | **P0–P2** | 7.96 | **$10.89** | |
| | **Tổng** | 13.56 | **$18.61** | |
| | Dự phòng | | $21.39 | |

Smoke run, đánh giá và tải data chưa tính trong bảng; ghi chi phí thật khi chạy.

**Guardrail (T03, trước lần chạy đầu):** workspace budget $40, spend limit $10, xem ngày đổi billing cycle (nếu đổi giữa dự án, tự cộng số đã chi). Trần xấu nhất của một run = timeout × 2 × giá mỗi giờ.

| Dấu hiệu | Hành động (hỏi trước khi áp dụng) |
| --- | --- |
| Sau M0, dự toán P0–P2 trên $34 | Bỏ E5 và R2; E4 hạ xuống 768 |
| Một run tốn hơn dự toán 30% | Dừng mở run mới, tính lại |
| Ngân sách còn dưới $8 | Không mở run 960; giữ tiền chạy lại run lỗi |
| Hết credit hoặc chạm limit | Tải checkpoint; chạy phần thiếu của E1–E3 trên RTX 3060 hoặc Colab |
| Phải đổi máy giữa một nhóm so sánh | Chạy lại cả nhóm cùng batch, hoặc ghi rõ khác cấu hình |

### Kết quả và thực chi T10 (2026-11-30)

Cả ba run dùng T4, YOLO11s, imgsz 640, batch 32, seed 0 và hoàn tất 50 epoch. Chấm `best.pt` trên cùng 101 ảnh `real_dev`. Tổng phí pipeline gồm data, train và eval theo Modal Billing.

| Run | Data | Batch mỗi epoch | mAP50 (%) | mAP50-95 (%) | Train (USD) | Cả pipeline (USD) |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| [E1](results/e1/real_dev_pt.json) | `material` | 100 | 82,93 | 70,41 | [0,72032](https://modal.com/apps/dinhthanh21052003/main/ap-UhvpYnp60v7virQev1Xa5B) | 0,72414 |
| [E2](results/e2/real_dev_pt.json) | `physics` | 100 | 85,68 | 72,79 | [0,77860](https://modal.com/apps/dinhthanh21052003/main/ap-LwxtpPQebVJOSMGTjc0mwB) | 0,78176 |
| [E3](results/e3/real_dev_pt.json) | `combined` | 200 | 89,36 | **77,05** | [2,11560](https://modal.com/apps/dinhthanh21052003/main/ap-vJaSoQGKzD5dq2Byt3s7Qn) | 2,12006 |
| **Tổng** | | | | | **3,61452** | **3,62596** |

E3 có 10.000 batch train, gấp đôi 5.000 của mỗi run E1/E2. E3 thắng trên `real_dev` và đạt gate `mAP50` 80%. Cả ba run đạt `mAP50-95` synthetic validation cao nhất quan sát được ở epoch 50.

E3 mất 17:54 quét train và 3:44 quét validation trong container. Chi phí train E3 trên T4 cao hơn 52,2% so với dự toán gốc $1,39 trong bảng trên dành cho L4. Tính lại ngân sách trước khi mở run mới theo guardrail.

### Kết quả và thực chi T15 (2026-12-01)

E4 dùng YOLO11s, data `combined` và seed 0 như E3. Kích thước đầu vào và batch train đổi từ 640/32 sang 960/16 theo thiết kế ở mục 4.

Kiểm tra cạnh dài theo cách lấy mẫu của [T03](results/data_audit.md). Sáu ảnh Physics gốc đã kiểm đều là 1024×1024. Sáu ảnh Material tại revision đã pin cũng là 1024×1024. Mẫu Material gồm ID 0, 1600 và 3199 ở train, ID 0, 400 và 799 ở val. Ba mẫu ảnh gốc scene 01 của T03 là 1224×1024.

Lệnh đã duyệt là `make pipeline EXP=e4 GPU=T4 TIMEOUT=18360`. Chủ repo xác nhận $30 credit khi bắt đầu kỳ mới. Dự toán cập nhật $5–6 dựa trên chi phí T4 thực tế của E3 và mức tăng số pixel đầu vào. Trần dự phòng của train khoảng $12 theo timeout và một lần retry.

E4 hoàn tất 50 epoch trong 2,636 giờ theo log train. SHA-256 của `e4/weights/best.pt` trên `partcheck-runs` khớp report. Hai report chấm cùng 101 ảnh `real_dev`, cùng revision dữ liệu và Ultralytics 8.4.221, với checkpoint `.pt` chạy trên CPU Modal, batch chấm 1.

| Run | imgsz | mAP50 (%) | mAP50-95 (%) | Preprocess (ms/ảnh) | Inference (ms/ảnh) | Postprocess (ms/ảnh) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [E3](results/e3/real_dev_pt.json) | 640 | 89,36 | 77,05 | 0,96 | 160,12 | 1,79 |
| [E4](results/e4/real_dev_pt.json) | 960 | 89,98 | 79,44 | 2,10 | 183,40 | 1,79 |
| **E4 − E3** | | **+0,62 điểm %** | **+2,39 điểm %** | +1,14 | **+23,29** | +0,01 |

Mức tăng thời gian inference ghi nhận là 14,54%. Hai lần chấm chạy ở hai App riêng, report chỉ ghi thiết bị CPU. AP của các class hậu tố `_S` thay đổi theo từng class. `GF_Split_Pin_S` tăng 24,08 điểm phần trăm, `C_Steel_Ball_S` tăng 7,10 điểm và `C_Plastic_Washer_S` giảm 8,73 điểm. Phép so sánh bao gồm cả thay đổi batch train và chỉ dùng scene 01.

Modal Billing ghi nhận **$3,12646123** cho cả pipeline, gồm [chuẩn bị data $0,00066152](https://modal.com/apps/dinhthanh21052003/main/ap-0cWMxaF1iVKdlR64ay3nrY), [train $3,12162072](https://modal.com/apps/dinhthanh21052003/main/ap-JymOHbSY9s58mhgz133cDs) và [chấm $0,00417899](https://modal.com/apps/dinhthanh21052003/main/ap-JKkfSOPA4qA947Ucl6vDqL).

## 6. CI/CD (bắt buộc, chạy bằng `make`, không GitHub Actions)

| Target | Làm gì | Có từ |
| --- | --- | --- |
| `make setup` | Tạo venv, cài đúng lock | T01 |
| `make check` | **CI**: ruff + 3 file test | T01 |
| `make fetch-data` | Tải data vào volume | T04 |
| `make data` | Sinh data YAML, kiểm tra toàn vẹn | T05 |
| `make eval EXP= SPLIT= FORMAT=` | Report JSON | T06 |
| `make train EXP=` | `check` rồi train trên Modal | T08, T09 |
| `make pipeline EXP=` | **CD core**: check → data → train → eval `real_dev` | T09 |
| `make sim`, `make sim-eval` | Chạy sim, đo lỗi | T11, T19 |
| `make export EXP=` | ONNX | T14 |
| `make deploy EXP=` | **CD API**: check → kiểm report khớp model → build → up → smoke | T14 |
| `make smoke`, `make rollback TAG=` | Kiểm và quay lại | T14 |

Quy tắc: mọi target dừng ngay khi lỗi; chạy `make check` trước khi merge; không deploy model chưa có report `real_dev`.

## 7. API contract

| Endpoint | Request | Response 200 |
| --- | --- | --- |
| `POST /v1/detect` | multipart: `image` (bắt buộc), `conf` (0–1, mặc định 0.25) | `{model_version, latency_ms, detections: [{class_id, class_name, confidence, bbox_xyxy}]}` |
| `GET /healthz` | | `{status: "ok"}` khi model đã load |
| `GET /v1/model` | | `{model_version, dataset_revision, metrics: {split, map50, map50_95}}` |

`bbox_xyxy` tính bằng pixel của ảnh gửi lên. File không phải ảnh: 400. Request sai schema: 422. Đổi contract phải hỏi trước.

## 8. Milestones và timeline

| Milestone | Thời gian | Nội dung | Tasks | Gate để đi tiếp |
| --- | --- | --- | --- | --- |
| S1 | 30/11–6/12 | Core: data, E0, E1–E3, pipeline, API, CD; khung sim | T01–T14 | E0 khớp; `make pipeline` và `make deploy` chạy; sim publish topic |
| S2 | 7–13/12 | E4; CAD vào sim | T15, T16 | Detector nhận đúng ít nhất 80% linh kiện trong từng world |
| S3 | 14–20/12 | Seed, model cuối; sim dùng model cuối | T17, T18 | Vật lệch tâm có XY đúng dấu và gần pose SDF |
| S4 | 21–27/12 | Đo sim, README, video; E5 tuỳ chọn | T19–T21 | Clone sạch chạy được; report đủ bảng |

**S1 đang quá tải.** Core ban đầu ước tính một đêm khoảng 12 giờ, cộng khung sim, vượt mức 8–10 giờ mỗi tuần; tuần này còn trùng TeachCell. Nếu trượt, chuyển T12–T14 sang S2 và lùi lịch, không cắt gate.

## 9. Tasks và dependency

Mỗi task ứng với đúng một GitHub issue, số issue bằng số task. Làm theo thứ tự số; task chỉ bắt đầu khi mọi phụ thuộc đã đóng.

```mermaid
flowchart LR
  subgraph S1
    T01
    T02
    T03
    T04
    T05
    T06
    T07
    T08
    T09
    T10
    T11
    T12
    T13
    T14
  end
  subgraph S2
    T15
    T16
  end
  subgraph S3
    T17
    T18
  end
  subgraph S4
    T19
    T20
    T21
  end
  T01 --> T02
  T01 --> T03
  T03 --> T04
  T02 --> T05
  T04 --> T05
  T05 --> T06
  T06 --> T07
  T05 --> T08
  T06 --> T09
  T08 --> T09
  T07 --> T10
  T09 --> T10
  T01 --> T11
  T11 --> T12
  T02 --> T13
  T06 --> T13
  T10 --> T14
  T13 --> T14
  T10 --> T15
  T04 --> T16
  T10 --> T16
  T11 --> T16
  T14 --> T17
  T15 --> T17
  T12 --> T18
  T16 --> T18
  T17 --> T18
  T18 --> T19
  T14 --> T20
  T17 --> T20
  T19 --> T20
  T17 --> T21
```

| Task | Issue | Nội dung | Tuần | Phụ thuộc | Ai làm |
| --- | --- | --- | --- | --- | --- |
| T01 | [#1](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/1) | Khung repo, tooling và `make check` | S1 | — | Codex nháp |
| T02 | [#2](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/2) | Schema config và validation (critical path) | S1 | T01 | Chủ repo |
| T03 | [#3](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/3) | Guardrail Modal và audit volume `kitvision-data` | S1 | T01 | Chủ repo |
| T04 | [#4](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/4) | Tải `4k_Material_Randomized` và CAD vào volume | S1 | T03 | Codex nháp |
| T05 | [#5](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/5) | `prepare.py`: data YAML, kiểm tra toàn vẹn và test data loading | S1 | T02, T04 | Chủ repo |
| T06 | [#6](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/6) | `evaluate.py`: report JSON cho mọi model và split | S1 | T05 | Chủ repo |
| T07 | [#7](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/7) | Gate E0: chấm checkpoint tác giả | S1 | T06 | Chủ repo |
| T08 | [#8](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/8) | `train_modal.py` và hiệu chuẩn M0 | S1 | T05 | Chủ repo; Codex nháp decorator |
| T09 | [#9](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/9) | `make pipeline`: data → train → evaluate (CI/CD của core) | S1 | T06, T08 | Codex nháp |
| T10 | [#10](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/10) | Ablation E1–E3 và chốt data theo `real_dev` | S1 | T07, T09 | Chủ repo |
| T11 | [#11](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/11) | Sim: Docker, world, camera RGB-D, bridge, static TF | S1 | T01 | Codex nháp |
| T12 | [#12](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/12) | Sim: nối `yolo_ros` bằng ONNX COCO | S1 | T11 | Codex nháp |
| T13 | [#13](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/13) | API serving và test API contract (critical path) | S1 | T02, T06 | Chủ repo |
| T14 | [#14](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/14) | CD cho API: export, Docker, deploy, smoke, rollback | S1 | T10, T13 | Codex nháp |
| T15 | [#15](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/15) | E4: data thắng ở imgsz 960 | S2 | T10 | Chủ repo |
| T16 | [#16](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/16) | Sim: CAD → SDF, 3–5 world và gate detector trên ảnh sim | S2 | T04, T10, T11 | Codex nháp |
| T17 | [#17](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/17) | Seed R1, R2, chốt model cuối và báo cáo `real_test` | S3 | T14, T15 | Chủ repo |
| T18 | [#18](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/18) | Sim: chạy model cuối và kiểm toạ độ | S3 | T12, T16, T17 | Codex nháp |
| T19 | [#19](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/19) | `eval_sim.py`: đo lỗi trong Gazebo | S4 | T18 | Chủ repo |
| T20 | [#20](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/20) | README, video demo và release v1.0 | S4 | T14, T17, T19 | Codex nháp |
| T21 | [#21](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/21) | (Tuỳ chọn) E5: YOLO11m ở imgsz 960 | S4 | T17 | Chủ repo |

## 10. Gate và fallback

| Gate | Không đạt thì |
| --- | --- |
| E0 lệch quá khoảng 2 điểm (T07) | Kiểm class order, layout nhãn, imgsz, cách tính mAP. Không train trước khi giải thích được |
| `mAP50` trên `real_dev` dưới 80 (T10) | Xem từng scene và ảnh dự đoán; thử E4. Nếu vẫn dưới: hỏi giữa fine-tune vài ảnh `real_dev` (ghi rõ không còn zero-shot) hoặc init từ checkpoint tác giả (khai báo) |
| Gazebo không render (T11) | Headless hoặc Ubuntu trực tiếp; sau đó Webots |
| `yolo_ros` không build (T11, T12) | Thử release khác; sau một ngày vẫn lỗi thì hỏi về phương án một node tự viết |
| Detector dưới 80% ở bất kỳ world nào (T16) | Ghi điểm từng world và hỏi chủ repo trước khi chỉnh ánh sáng hoặc material. Nếu vẫn hụt gate, đo XY trên vật detect được và demo detector bằng ảnh real qua API. Không train trên ảnh Gazebo |
| Hết VRAM | Giảm batch cho cả nhóm run so sánh, giữ imgsz |

Các ngưỡng E0, mAP50 trên `real_dev` và 80% riêng từng world là ngưỡng tự đặt, chốt trước khi đo.

## 11. Mặc định do Claude đặt (đổi được trước khi chạy task liên quan)

- Chọn theo `mAP50-95` trên `real_dev`.
- Không dùng phần `prepared` của dự án cũ.
- `conf` mặc định của API là 0.25 (mặc định Ultralytics); sim dùng 0.5 trong `yolo.yaml`.
- Deploy không đặt ngưỡng mAP; chỉ yêu cầu `check` pass, report khớp model và smoke pass.
- Weight được copy vào image API để mỗi tag là một model.
