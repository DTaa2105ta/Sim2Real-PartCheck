# HANDOFF: Sim2Real-PartCheck

File này giúp một session mới (người hoặc Codex) nắm lại dự án. Luật làm việc: [AGENTS.md](AGENTS.md). Flow, task, ngân sách: [PLAN.md](PLAN.md).

## 1. Dự án trong 5 dòng

- Train YOLO11 phát hiện 32 linh kiện cơ khí **chỉ bằng ảnh synthetic** (dataset I-AsSET).
- Đo khoảng cách sim-to-real trên 508 ảnh real, tách theo 4 scene.
- Serve model qua FastAPI; pipeline và deploy chạy bằng `make`.
- Demo định vị linh kiện trong Gazebo + ROS 2 bằng package có sẵn. Không dùng thiết bị vật lý nào.
- Mục tiêu: portfolio cho vị trí AI/Computer Vision Engineer (Junior) tại Denso.

## 2. Kiến trúc

```mermaid
flowchart LR
  HF["I-AsSET trên Hugging Face"] --> VOL[("Modal volume kitvision-data")]
  VOL --> PREP["prepare.py: data YAML + kiểm tra"]
  PREP --> TRAIN["train_modal.py: Ultralytics trên GPU"]
  TRAIN --> RUNS[("volume partcheck-runs")]
  RUNS --> EVAL["evaluate.py: report JSON"]
  RUNS --> ONNX["best.onnx"]
  ONNX --> API["api.py: FastAPI trong Docker"]
  ONNX --> YR["yolo_ros trong container sim"]
  GZ["Gazebo: bàn, linh kiện, camera RGB-D"] --> BR["ros_gz_bridge"]
  BR --> YR
  YR --> D3["topic /yolo/cam0/detections_3d"]
  D3 --> ES["eval_sim.py"]
  GZ -. "pose trong world SDF" .-> ES
```

Hai đường dùng chung một file `best.onnx`: API và sim. **API không nằm trong vòng lặp sim.**

## 3. Cấu trúc repo

```
Sim2Real-PartCheck/
  AGENTS.md  PLAN.md  HANDOFF.md  README.md
  Makefile  pyproject.toml  uv.lock  .gitignore
  Dockerfile  Dockerfile.sim  compose.yaml
  train_modal.py              # mọi Modal function: fetch, prepare, train, eval
  configs/
    modal.yaml                # volume, revision dataset
    data/                     # data YAML, classes.yaml
    exp/                      # smoke, m0, e1..e5, r1, r2
  src/partcheck/              # __init__.py config.py prepare.py evaluate.py api.py
  tests/                      # test_config.py test_data.py test_api.py fixtures/
  sim/
    worlds/  models/  config/ # SDF, bridge.yaml, yolo.yaml
    sim.launch.py  eval_sim.py
  results/                    # report JSON do script sinh, data_audit.md (commit được)
```

## 4. Cấu hình sim đã thiết kế (chưa chạy thử)

Camera: 960×720, horizontal FOV 60°, pose trong SDF `0 0 0.45 0 1.5708 1.5708` (cao 0.45 m, nhìn thẳng xuống). Sensor `rgbd_camera`, topic Gazebo `rgbd_camera`. World cần plugin sensors (xem `sensors_demo.sdf` trong ros_gz_sim_demos). Gốc frame `table` ở tâm mặt bàn, trùng gốc world.

Static TF `table` → `camera_optical_frame`: z = 0.45, roll = π (đã kiểm bằng phép nhân ma trận cho pose ở trên).

`sim/config/bridge.yaml`:

```yaml
- ros_topic_name: "/camera/image_raw"
  gz_topic_name: "/rgbd_camera/image"
  ros_type_name: "sensor_msgs/msg/Image"
  gz_type_name: "gz.msgs.Image"
  direction: GZ_TO_ROS
  frame_id: "camera_optical_frame"
- ros_topic_name: "/camera/depth"
  gz_topic_name: "/rgbd_camera/depth_image"
  ros_type_name: "sensor_msgs/msg/Image"
  gz_type_name: "gz.msgs.Image"
  direction: GZ_TO_ROS
  frame_id: "camera_optical_frame"
- ros_topic_name: "/camera/camera_info"
  gz_topic_name: "/rgbd_camera/camera_info"
  ros_type_name: "sensor_msgs/msg/CameraInfo"
  gz_type_name: "gz.msgs.CameraInfo"
  direction: GZ_TO_ROS
  frame_id: "camera_optical_frame"
- ros_topic_name: "/clock"
  gz_topic_name: "/clock"
  ros_type_name: "rosgraph_msgs/msg/Clock"
  gz_type_name: "gz.msgs.Clock"
  direction: GZ_TO_ROS
```

`sim/config/yolo.yaml`:

```yaml
/yolo/yolo_node:
  ros__parameters:
    use_sim_time: true
    plugins: ["detection", "detection3d", "debug"]
    cameras: ["cam0"]
    cam0:
      rgb:
        topic: /camera/image_raw
        reliability: 1
      depth:
        topic: /camera/depth
        info_topic: /camera/camera_info
        reliability: 1
    detection:
      plugin: yolo_ros/DetectionPlugin
      model:
        path: /models/best.onnx
      inference:
        threshold: 0.5
        iou: 0.45
    detection3d:
      plugin: yolo_ros/Detect3DPlugin
      target_frame: table
    debug:
      plugin: yolo_ros/DebugPlugin
```

Build `yolo_ros` (một lần):

```bash
git clone https://github.com/mgonzs13/yolo_ros.git && cd yolo_ros
git checkout 3fa2c094b6671fa07965415973dc62c6832ff9b1
docker build --build-arg ROS_DISTRO=jazzy -t yolo_ros:jazzy .
# Dockerfile.sim: FROM yolo_ros:jazzy, cài ros-jazzy-ros-gz và ros-jazzy-rviz2
```

Lấy kết quả: `ros2 topic echo --once --full-length /yolo/cam0/detections_3d`.

## 5. Quyết định đã chốt

| # | Quyết định | Lý do |
| --- | --- | --- |
| D1 | 2D detection 32 class, train không dùng ảnh real | Trọng tâm sim-to-real, khớp JD, đủ nhỏ cho fresher |
| D2 | Ultralytics YOLO11, không viết training loop | Docs tốt, cấu hình được. Weight theo AGPL-3.0 |
| D3 | Train trên `4k_Material_Randomized` và `4K_Physics_Intrinsics_RGB_Exp`; không dùng `4K_Baseline` | Giữ ablation đã thiết kế; cả hai có checkpoint tác giả để đối chiếu. Chốt 30/11 |
| D4 | `real_dev` = scene 01, `real_test` = scene 02–04 | Chia theo thư mục, không cần code sampling, ảnh cùng scene không lọt sang hai tập. Đổi lại dev chỉ đại diện một điều kiện chụp |
| D5 | `optimizer=SGD lr0=0.01` cố định | `optimizer=auto` bỏ qua `lr0` và chọn optimizer theo số iteration, làm lẫn biến |
| D6 | Không dùng `time=` để chặn chi phí | Nó ghi đè `epochs`, các run không còn so được |
| D7 | Train trên Modal, tổng khoảng $40 | $30 credit + $10 tự trả |
| D8 | Gazebo Harmonic + ROS 2 Jazzy, không Isaac | Isaac Sim cần tối thiểu RTX 4080 16 GB; laptop giả định RTX 3060 6 GB |
| D9 | Dùng `yolo_ros`, không viết node ROS | Ít code. Đổi lại API không nằm trong vòng lặp sim |
| D10 | Sim chỉ chấm vị trí XY | Đọc source: ngưỡng lọc depth tối thiểu 6–8 cm nên Z bị trộn mặt bàn (suy luận, chưa chạy) |
| D11 | CI/CD bằng Makefile + Docker, không GitHub Actions | Chủ repo chốt 30/11 |
| D12 | Chỉ ba file unit test cho ba critical path | Giảm code phải maintain và bề mặt cho code AI kém chất lượng |
| D13 | Không thiết bị vật lý | Camera, bàn, linh kiện đều giả lập; 508 ảnh real là file tải về |
| D14 | Đọc data từ volume cũ `kitvision-data`, ghi run vào `partcheck-runs` | Không phải upload lại. Dự án `kitvision` cũ đã bỏ vì fail, nên phần `prepared` của nó không được tin cậy khi chưa audit |

## 6. Đã biết và chưa biết

**Đã thấy trong manifest volume (29/11/2026 17:26 UTC):** real đủ 101, 67, 100, 240 ảnh kèm nhãn; Physics 3.999 ảnh; có 2 checkpoint; không thấy `4k_Material_Randomized` và CAD. Manifest được gửi bị cắt ở cuối.

**Chưa kiểm chứng:**

- Layout, split train/val, độ phân giải, revision của data trong volume (T03).
- Vì sao Physics có 3.999 ảnh trong khi dataset card ghi 4.000 mỗi bộ (T03).
- Dòng 92.5 trong paper có đúng là bộ Physics không (T07).
- Tốc độ train và chi phí thật (T08).
- Build `yolo_ros` với `ROS_DISTRO=jazzy`; render Gazebo trong Docker hoặc WSL2; encoding depth (T11, T12).
- Định dạng, đơn vị CAD; điều khoản LICENSE của I-AsSET (T03, T04).
- Detector có chạy được trên ảnh Gazebo không (T16). Đây là rủi ro lớn nhất.

## 7. Bẫy đã biết

- Class id phải cùng thứ tự giữa synthetic, real và checkpoint. Sai thì mọi số phía sau sai.
- AP theo class của Ultralytics chỉ gồm class xuất hiện: map bằng `ap_class_index`.
- `yolo.yaml`: không viết list rỗng trên Jazzy; không khai `model.repo`, nếu khai package ưu tiên tải model từ Hugging Face thay cho file local.
- Export ONNX đúng imgsz của model (E4 là 960).
- Mesh: kiểm mm hay m; gốc mesh ở tâm linh kiện; `<static>true</static>`.
- Bridge `/clock` và bật `use_sim_time` cho mọi node, kể cả RViz.
- Modal có thể preempt: checkpoint phải nằm trên Volume.

## 8. Glossary

| Thuật ngữ | Nghĩa trong dự án |
| --- | --- |
| Sim-to-real | Train trên ảnh synthetic, đo trên ảnh real |
| Sim-to-sim | Train synthetic, đo trong Gazebo. Chỉ chứng minh tích hợp |
| Domain randomization | Thay đổi ngẫu nhiên material, ánh sáng, vật lý khi render |
| I-AsSET | Dataset `moiaraya/I-AsSET` đi kèm paper SynthRender (arXiv 2602.21141) |
| `real_dev` / `real_test` / `real_full` | 101 ảnh chọn config / 407 ảnh báo cáo / 508 ảnh đối chiếu checkpoint tác giả |
| `val-syn` | Phần val của bộ synthetic, dùng cho early stopping |
| `mAP50`, `mAP50-95` | Mean average precision ở IoU 0.5, và trung bình IoU 0.5–0.95 |
| E0 | Chấm checkpoint tác giả để kiểm harness |
| M0 | Run hiệu chuẩn chi phí và thử resume trên Modal |
| E1–E5 | Thí nghiệm train, xem PLAN.md |
| R1, R2 | Hai seed thêm cho config thắng ở 640 |
| Gate | Điều kiện phải đạt mới đi tiếp |
| SDF, world | Định dạng mô tả model và cảnh của Gazebo |
| TF, optical frame | Cây toạ độ ROS; optical frame có z ra trước, x sang phải, y xuống |
| Smoke test | Kiểm nhanh service vừa deploy còn trả đúng contract |
| Leakage | Thông tin tập test ảnh hưởng tới lựa chọn model |

## 9. Giữ context qua các session

Đầu session:

1. Đọc AGENTS.md, file này, PLAN.md.
2. Đọc dòng cuối của nhật ký bên dưới và danh sách issue đang mở.
3. Chọn issue có số nhỏ nhất mà mọi phụ thuộc đã đóng.

Cuối session: thêm một dòng nhật ký (ngày, issue, đã làm gì, còn gì, chi phí Modal đã dùng). Không viết lại dòng cũ. Quyết định mới: hỏi chủ repo, rồi chủ repo thêm vào mục 5.

## 10. Nhật ký trạng thái

| Ngày | Issue | Đã làm | Còn lại / vướng | Modal đã chi |
| --- | --- | --- | --- | --- |
| 2026-11-30 | (khởi tạo) | AGENTS.md, PLAN.md, HANDOFF.md, backlog issue. Chưa có code | Bắt đầu T01 | $0 theo dự án này |
| 2026-11-30 | T01 | Tạo khung repo, pin tooling, bỏ qua `secret/`. Clone sạch chạy được `make setup` và `make check`. Lỗi lint thử nghiệm trả mã 2 và đã hoàn tác | Chủ repo duyệt nhánh `t01-repo-tooling` | $0 |
| 2026-11-30 | T01 | Chuyển `make setup` sang `uv venv` và `uv pip install`. Clone sạch chạy `make setup` hai lần, cài đúng `requirements.lock` và chạy được `make check` | Chủ repo duyệt nhánh `t01-repo-tooling` | $0 |
| 2026-11-30 | T01 | Thay `requirements.lock` bằng `uv.lock` theo yêu cầu của chủ repo. `uv lock --check`, `make setup` và `make check` đều đạt trên clone sạch | Chủ repo duyệt nhánh `t01-repo-tooling` | $0 |
| 2026-11-30 | T02 | Thêm schema và YAML cho Modal, smoke, E1–E3. `make setup`, `uv lock --check` và `make check` đạt (9 test) | Revision I-AsSET chờ T04, tích hợp train chờ T08 | $0 |
| 2026-11-30 | T03 | Audit chỉ đọc `kitvision-data`, xác nhận split Physics đã duyệt và kiểm kê Material, CAD, real, checkpoint theo revision. Đọc toàn văn LICENSE và cập nhật mục 3 của PLAN | Chờ đối chiếu class ID và ngày đổi kỳ billing | $0 compute |
| 2026-11-30 | T03 | Xác minh blob của bảng class Real, đối chiếu metadata hai checkpoint và xem box ID 12–13. Chủ repo duyệt ghi ID 12 theo checkpoint và kiểm thử script ở chế độ chỉ đọc | Chờ ngày đổi kỳ billing | $0 compute |
| 2026-11-30 | T03 | Chủ repo duyệt lưu bản gốc `classes.txt` của Real dưới `partcheck/<revision>/`. Đã đọc lại và xác minh Git blob hash | Chờ ngày đổi kỳ billing | $0 compute |
| 2026-11-30 | T03 | Chủ repo chốt budget $40, spend limit $10 và ngày đổi kỳ 2026-11-30. Kiểm ba mẫu mỗi nhóm, đọc đủ 32 tên qua `model.names`, ghi quyết định dùng dữ liệu và xác minh manifest hiện có | Chưa có bản manifest cũ chứa `prepared_groups` để đối chiếu | $0 compute |
| 2026-11-30 | T04 | Pin I-AsSET `a08772fcac621e77d8ae8e2fc57081fa9332a0c0` và dùng `make fetch-data` để ghi vào `kitvision-data:/partcheck/iasset/<revision>/`. Material ở `Synthetic_Train_Sets/Additive_Ablation_Study/4k_Material_Randomized/yolo/` có 3.200 cặp train, 800 cặp val và `classes.txt`. Manual CAD có 32 file `.blend`. Đã kiểm 8.033 file (6.788.247.944 byte), ảnh/nhãn khớp tên, fingerprint danh sách đường dẫn, kích thước và thời điểm sửa giống nhau trước và sau lần chạy lại. Physics và real tiếp tục dùng từ `iris_raw` | Đơn vị CAD chưa xác định. T05 dùng layout đã ghi | Khoảng $0,03 CPU/RAM theo thời gian chạy và mức cấp phát, chưa đối soát billing |
| 2026-11-30 | T05 | Kiểm chứng symlink bằng commit và đọc lại từ container mới. `make check` đạt 21 test. Dừng lượt đọc tuần tự ở 9:25 do I/O chậm, chuyển sang đọc song song. `make data` đạt trong 2:55 và xác minh đọc lại 10 YAML cùng 1.016 symlink dưới `kitvision-data:/partcheck/iasset/<revision>/yolo/` | Chờ chủ repo duyệt nhánh `t05-prepare-data`. Chấm checkpoint thuộc T06/T07 | Khoảng $0,01 compute, chưa đối soát billing |
| 2026-11-30 | T05 | Trước khi mở PR, đối chiếu đủ 8 tiêu chí, chạy lại `make check` (21 test) và đọc trực tiếp 10 YAML trên Volume để kiểm số ảnh từng split và 32 class theo audit checkpoint | Chấm checkpoint thuộc T06/T07 | $0 compute bổ sung |
| 2026-11-30 | T08 | Nháp cấu hình M0, image CUDA và mount Volume cho train trên nhánh `t08-modal-training`. `make setup`, `make check` (21 test) và kiểm tra config M0 với SDK Modal 1.6.4 đạt local | Chờ hàm train và resume, build image trên Modal, đo L4/T4, đối soát Usage và kiểm ngân sách | $0 compute |
| 2026-11-30 | T08 | Thêm entrypoint train và resume từ `last.pt`, timeout theo lần gọi, một retry và target `make train`. `make check` đạt 21 test, CLI Modal và tham số Make đã kiểm local. Xác nhận `material.yaml` có trên `kitvision-data` | Chờ duyệt GPU L4, sau đó đo T4 và thử resume, đối soát Usage trước khi cập nhật ngân sách PLAN | $0 compute |
| 2026-11-30 | T08 | M0 L4 (`ap-ofYI6KUauCEaFAkKMiXq5g`) build image, quét 3.200 ảnh train trong 6:53, rồi lỗi ghi cache nhãn trên Volume chỉ đọc trước epoch 1. Modal ghi GPU 0% trong lúc quét. Retry vướng ID lượt thực thi, đã chuyển sang ID của lần gọi và chạy lại `make check` (21 test) | Chờ duyệt đưa cache nhãn vào thư mục tạm và chạy lại L4. Chưa có số đo epoch hoặc checkpoint | $0,16755 gồm compute và egress theo báo cáo Modal lúc kiểm |
| 2026-11-30 | T08 | Chủ repo duyệt lưu cache nhãn vào thư mục tạm. Ultralytics 8.4.221 tạo đúng cache train và val với hai cặp ảnh/nhãn Material thật qua hai lần dựng thư mục độc lập. `make check` đạt 21 test | Chờ duyệt lượt L4 `m0-l4-clean`, sau đó đo T4 và kiểm resume với checkpoint thật | $0 compute bổ sung |
| 2026-11-30 | T08 | M0 L4 và T4 cùng hoàn tất 3 epoch, batch 32. Đọc lại `results.csv` và xác nhận cả hai `best.pt` cùng `last.pt` trên Volume. L4 31,08 giây/epoch, T4 40,68 giây/epoch sau khi bỏ epoch đầu. Chọn L4 theo USD/epoch. L4 quét val 200 giây và có bốn mẫu một phút GPU 0% ở khâu chuẩn bị. Đối soát Usage và cập nhật dự toán P0–P2 $10,89 trong PLAN | Chờ duyệt thử ngắt/resume M0. T06 có thể dùng `m0-l4-clean/weights/best.pt` để kiểm luồng lấy checkpoint | $0,20483 cho hai lượt hoàn tất, $0,37690 gồm lượt L4 lỗi |
| 2026-11-30 | T08 | Chủ repo chốt L4. App thử resume `ap-LbcJCMXDwP0qgSVWnGX5z9` dừng sau 12:37 chờ cấp GPU. Modal ghi lần gọi vẫn pending trước khi dừng, chưa có container hoặc `last.pt` | Còn tiêu chí ngắt sau khi có checkpoint và chạy lại tới epoch cuối. Chưa commit, push hay mở PR | Chưa có chi phí cho App thử trong báo cáo billing lúc kiểm |
| 2026-11-30 | T08 | Theo yêu cầu, đã dừng hai App thử resume L4 `ap-FiQkfZF8trh0zGoWFMyaVI` và `ap-wIZ4H6D0dCYQzKeidgWpyM` khi còn chờ cấp GPU. Cả hai lần gọi ở trạng thái terminated, chưa có container | Tạm dừng theo yêu cầu chủ repo, chờ quay lại thử resume | Chưa có chi phí cho hai App trong báo cáo billing lúc kiểm |
| 2026-11-30 | T08 | App thử L4 `ap-CkoYBnIFCgFKbX2lAQUo8m` dừng sau 9:48. Cấu hình Modal trùng lượt L4 thành công. Lần gọi ở trạng thái terminated sau khi hủy, không có container, thời điểm bắt đầu hoặc timeout ghi nhận | Đề xuất T4 chỉ cho bài thử resume, chờ chủ repo duyệt GPU. L4 đã chốt cho dự án | Chưa có chi phí cho App này trong báo cáo billing lúc kiểm |
| 2026-11-30 | T08 | Chủ repo duyệt T4 cho bài thử resume. `modal volume ls` thấy `last.pt` của `m0-resume-t4`, dừng App `ap-Bsx0mUrU9VJ8480AgUokUb` khi đang train epoch 2. CSV lúc đó chỉ có epoch 1. App mới `ap-nSnjOs3Hcu4V5awEbenF36` tải `last.pt`, log resume từ epoch 2, thoát mã 0 và lưu đủ epoch 1–3 cùng hai checkpoint. L4 là GPU đã chốt cho các run 640 | P0–P2 dự toán $10,89, dưới gate $34. T06 có thể dùng checkpoint M0 đã lưu để xác minh đường chấm mặc định | Khoảng $0,10 cho thử resume, tổng M0 khoảng $0,48 theo Modal Billing |
| 2026-11-30 | T06 | Thêm CLI đánh giá và `make eval`. Chạy local `.pt` và `.onnx` trên 101 ảnh scene 01, kiểm AP `null` bằng ảnh 00021 và đối chiếu box dự đoán với nhãn. Lượt đầu trên Modal lỗi ghi label cache vào Volume chỉ đọc. Sau khi chuyển cache vào thư mục tạm, `make eval` CPU đạt trong 1:25 và sinh `results/t06-smoke/scene_01_pt.json`. `make check` đạt 21 test | Luồng lấy `best` mặc định chờ `partcheck-runs`. ONNX đã kiểm local. Gate E0 thuộc T07 | Khoảng $0,02 compute theo thời gian chạy, chưa đối soát billing |
| 2026-11-30 | T06 | Đồng bộ với T08, dùng chung staging dữ liệu. Xác minh `m0-l4-clean/weights/best.pt` và `imgsz=640`, export ONNX CPU và lưu `best.onnx` cạnh checkpoint. `make eval EXP=m0-l4-clean SPLIT=scene_01 FORMAT=onnx` đạt trong 0:33, tự chọn model và đọc `imgsz` từ run. Hai lượt local và Modal khớp SHA-256, mAP và AP từng class. `make check` đạt 21 test | Gate E0 thuộc T07 | Dưới $0,01 compute bổ sung theo thời gian chạy, chưa đối soát billing |
| 2026-11-30 | T07 | E0 đạt. Hai checkpoint tác giả chạy bằng `make eval` trên CPU Modal, mỗi lượt chấm 508 ảnh `real_full` ở `imgsz=1024`. SHA-256 khớp revision đã pin. So với cột zero-shot của [Bảng 10, paper v3](https://arxiv.org/html/2602.21141v3#S4.T10), Material đạt 94,85 / 82,77 (−0,25 / −0,13 điểm) và Physics đạt 92,80 / 80,39 (+0,30 / +0,09 điểm) theo mAP50 / mAP50-95. Lưu hai JSON và chạy `make check` đạt 21 test | T10 còn phụ thuộc T09 | Khoảng $0,065 theo Modal Billing tại thời điểm kiểm tra ([Material](https://modal.com/apps/dinhthanh21052003/main/ap-98SlULLXlZQlnw1kSHJgSp), [Physics](https://modal.com/apps/dinhthanh21052003/main/ap-9vvLGgJJWQWXz9zLdMzY1G)) |
| 2026-11-30 | T09 | Thêm pipeline tuần tự và help trên nhánh `t09-make-pipeline`. Smoke dùng T4 và timeout 900 giây. `make check` đạt 21 test. Dry-run song song xác nhận thứ tự và split `real_dev` kể cả khi truyền `SPLIT=real_test`. Kiểm local lỗi data thiếu, config không tồn tại và check fail đều trả mã 2, các bước sau không chạy | Chờ duyệt chạy Modal để xác nhận report smoke và từ chối ghi đè khi chạy lại | $0 compute |
| 2026-11-30 | T09 | Hai lượt `make pipeline EXP=smoke` dùng T4, timeout 900 giây. Lượt đầu thoát mã 0, train 1 epoch và sinh `results/smoke/real_dev_pt.json` trên 101 ảnh `real_dev`. SHA-256 trong report khớp `best.pt` trên Volume. Lượt hai thoát mã 2 với `Run smoke already exists`, dừng trước eval. SHA-256 của `best.pt`, `last.pt`, `results.csv` và report khớp giữa hai lần kiểm. `make check` đạt 21 test | Chờ chủ repo duyệt thay đổi trên nhánh `t09-make-pipeline` | $0,03319511 đã đối soát theo năm App ID trong Modal Billing |
| 2026-11-30 | T09 | Chủ repo duyệt đưa T09 vào `main`. Đối chiếu đủ 6 tiêu chí, chạy lại `make check` đạt 21 test và giữ report smoke làm bằng chứng nghiệm thu trong repo | T10 | $0 compute bổ sung |
| 2026-11-30 | T10 | Chạy E1–E3 bằng `make pipeline` trên T4, khởi động lệch nhịp. Cả ba hoàn tất 50 epoch. Đối chiếu `best.pt`, `results.csv` và ba JSON `real_dev`. Chọn E3 `combined` theo mAP50-95 77,05%, hơn E2 4,26 điểm phần trăm. mAP50 89,36% đạt gate 80%. E3 có 200 batch mỗi epoch, gấp đôi E1/E2 | Tính lại ngân sách trước run mới vì train E3 vượt 30% dự toán gốc. Kết quả chọn data áp dụng cho bước tiếp theo | $3,62596 cho chín App theo Modal Billing |
| 2026-11-30 | T11 | Kiểm tra bind mount và image chủ repo đã build. Lưu quy trình build qua ONNX Runtime CPU 1.20.0 từ NuGet trong Dockerfile.sim, Makefile và README. Build lại 5 package ROS, xác nhận `yolo_node` và `ldd` tìm được `libonnxruntime.so.1`. Build image sim, xác nhận Gazebo 8.15.0, bridge và RViz có trong image. `make check` đạt 21 test | World, launch, bridge, static TF, topic và depth encoding thực tế, RViz, `make sim` | $0 |
| 2026-11-30 | T11 | Thêm world layout00, bridge và launch. `gz sdf -k` báo Valid. Trong Docker, Gazebo Ogre2 headless phát đủ ba topic camera. ROS nhận mẫu trên cả ba topic với frame camera_optical_frame, CameraInfo 960×720, /clock tiến và TF table → camera_optical_frame có z=0,45 m, roll=π. `make check` đạt 21 test | Đo hz, ghi depth encoding, xem RGB/depth trong RViz và thêm make sim | $0 |
| 2026-11-30 | T11 | Thêm `make sim` với bind mount chỉ đọc và ROS discovery LOCALHOST, kiểm tra Ctrl+C dừng cả ba tiến trình. `ros2 topic hz` lần chạy headless cho RGB 5,41 Hz, depth 5,22 Hz, CameraInfo 9,71 Hz ở cửa sổ cuối; ba header là camera_optical_frame, depth là 32FC1. Đã xem bàn và hai khối trong Gazebo GUI, hai luồng ảnh trong RViz qua WSLg. `make check` đạt 21 test | Chủ repo duyệt nhánh. RViz vẫn có lúc ghi cảnh báo đồng hồ lùi trong phiên có container mô phỏng khác đang chạy, dù phiên kiểm tra có một publisher /clock và đã hiển thị hai ảnh | $0 |
| 2026-11-30 | T11 | Đối chiếu lại 7 tiêu chí chức năng. Trong phiên kiểm tra riêng dùng ROS_DOMAIN_ID 81, RViz hiển thị RGB/depth với use_sim_time và một publisher /clock, 0 cảnh báo đồng hồ lùi. Tần số nhận lượt này 6,19 / 4,49 / 9,85 Hz, frame camera_optical_frame, depth 32FC1. `gz sdf -k` Valid, `make check` 21 test | Chủ repo duyệt các thay đổi chưa commit trên t11-sim-camera trước khi cập nhật #11 | $0 |
| 2026-11-30 | T12 | Export `yolo11n.onnx` opset 12 ngoài Git (SHA-256 `a0b218c660b26bf322e2e5701c6697550de9e4ea6b50cb2ab1be405cb60dd5c1`). Chạy `make sim` trên CPU, node active và có message ở cả hai topic. `layout00` cho mảng rỗng ở 2D và 3D. Cảnh tạm dùng ảnh bus Ultralytics cho box 3D trong frame `table`. Lưu message ở `/tmp/partcheck-t12.LUWdrd`, ghi lệnh tái hiện trong README và chạy `make check` đạt 21 test | Model linh kiện và độ chính xác XY thuộc T18–T19 | $0 |
| 2026-11-30 | T13 | Thêm ba endpoint FastAPI, nạp ONNX CPU trước khi nhận request, đọc metadata từ report, và kiểm hợp đồng bằng 10 ca TestClient với predictor giả. Cặp ONNX và report T06 khớp SHA-256. Swagger trên Chrome upload ảnh 00021 và trả 200 với box `MM_Wood_Screw`. Curl xác nhận 400 cho file sai và 422 cho form sai. README có bài thực hành cho cả hai cách. `make check` đạt 31 test | Chờ chủ repo duyệt nhánh. T14 đóng gói và deploy | $0 |
| 2026-12-01 | T14 | Export E1 và E3 trên CPU, kiểm ONNX 640×640 và SHA-256 khớp hai report `real_dev`. `make check` đạt 31 test. Thiếu report và sai hash đều dừng trước build với mã 2. Trên clone sạch, `make setup` đạt, E3 build và Compose báo healthy. Đã gọi HTTP trực tiếp để kiểm ba endpoint và schema. Rollback dùng lại image E1 và `/v1/model` trả `e1`. Thử chạy lại cùng đầu vào giữ nguyên image, thay đổi đầu vào bị từ chối ghi đè tag | Chờ case `test_smoke` do chủ repo viết. Deploy hiện trả mã 2 vì pytest chưa tìm thấy case. Cần nghiệm thu deploy thành công từ clone sạch và ca smoke thất bại sau khi có test | $0,00773544 cho hai App eval theo Modal Billing |
| 2026-12-01 | T14 | Làm rõ lỗi đối số của các target API. Xác minh `make deploy` thiếu EXP và EXP sai định dạng đều báo cách dùng, thoát mã 2. Với `EXP=e3 API_PORT=18014`, Compose healthy và API trả version e3. `make check` đạt 31 test | Deploy dừng ở bước tìm `test_smoke` đang chờ chủ repo | $0 bổ sung |
| 2026-12-01 | T14 | Chủ repo cho phép thêm `test_smoke`. `make check` đạt 31 test và skip đúng 1 smoke offline. Clone sạch chạy `make setup` và `make deploy EXP=e3 API_PORT=18015` thành công với image E3 đã build ở lượt trước. Thiếu report trả mã 2 trước build. Smoke cố ý kỳ vọng e1 khi chạy e3 thất bại và Make trả mã 2. Rollback dùng lại đúng image ID E1 và smoke E1 pass | Đủ tiêu chí nghiệm thu, thay đổi đang ở nhánh `t14-api-cd` | $0 bổ sung |
| 2026-12-01 | T15 | Xác nhận cạnh dài theo mẫu T03 và sáu ảnh Material 1024×1024. E4 chạy `make pipeline EXP=e4 GPU=T4 TIMEOUT=18360`, hoàn tất 50 epoch. Đã đối chiếu SHA-256 của `best.pt` với report 101 ảnh `real_dev`. So với E3, mAP50 tăng 0,62 điểm phần trăm, mAP50-95 tăng 2,39 điểm và inference CPU tăng 23,29 ms/ảnh. `make check` đạt 31 test, skip 1 smoke offline | Report và thực chi ở nhánh `t15-e4-resolution`. Chọn model cuối và chấm `real_test` ở T17 | $3,12646123 cho ba App theo Modal Billing |
| 2026-12-01 | T16 | Tải sáu CAD Manual qua `modal volume get`. Blender xác nhận hệ mét và scale 1. Đối chiếu kích thước CAD với tọa độ OBJ, tâm mesh và Z chạm bàn. `gz sdf -k` Valid cho bảy model và ba world. Chụp RGB 960×720 từ ROS, đối chiếu từng box E3 trên CPU ở `conf=0.5`. Layout01, 02, 03 đều 6/6 theo gate 80% riêng từng world. Ảnh ở `data/t16/`. Đã mở Gazebo GUI và RViz trên layout03, xác nhận RViz subscribe RGB và depth `32FC1`. `make check` đạt 31 test, skip 1 smoke offline | Chủ repo tự nghiệm thu đơn vị và pose trong Gazebo theo README | $0 compute Modal |
| 2026-12-01 | T16 | Chủ repo xác nhận đã tự kiểm đơn vị và pose trong Gazebo. Kiểm thêm phiên live layout01 với E3 ONNX trên CPU. Node YOLO active, trả sáu class trong một mẫu detection và phát ảnh debug 960 px. Chạy lại `make check`, đạt 31 test và skip 1 smoke offline | Đưa nhánh `t16-cad-worlds` lên PR cho #16 | $0 compute Modal |
| 2026-12-01 | T17 | Thêm `r1.yaml` và `r2.yaml` trên nhánh `t17-final-model`. Đọc bằng `ExperimentConfig` và xác nhận chỉ khác E3 ở tên và seed. `make check` đạt 31 test, skip 1 smoke offline | Chưa có kết quả train hoặc report `real_dev` của R1/R2 | $0 compute từ lượt chuẩn bị |
| 2026-12-01 | T17 | Kiểm tra chỉ đọc Volume `partcheck-runs`: R1/R2 đều có `best.pt`, `last.pt` và 50 epoch trong `results.csv`; `args.yaml` xác nhận seed 1/2 và các thông số đã đối chiếu khớp E3. `make check` đạt 31 test, skip 1 smoke offline | Chờ duyệt chấm R1/R2 trên `real_dev` để tính mean và min–max, rồi chốt checkpoint trước `real_test` | Chưa đối soát phí train do chủ repo chạy, $0 compute từ lượt kiểm tra |
| 2026-12-01 | T17 | Chấm R1/R2 bằng `make eval` trên cùng 101 ảnh `real_dev`. E3/R1/R2 có mAP50 89,36/89,31/89,19%, mean 89,29% và khoảng 89,19–89,36%; mAP50-95 77,05/76,97/76,59%, mean 76,87% và khoảng 76,59–77,05%. Độ rộng 0,46 điểm nhỏ hơn chênh E1–E2 2,38 điểm, nên điều kiện hỏi seed bổ sung chưa kích hoạt. Thêm `make eval-plots`; một lượt mỗi ONNX trên i7-12700H, batch 1, cho E3 77,42% và 68,44 ms/ảnh, E4 79,51% và 162,46 ms/ảnh (mAP50-95, inference). Xác minh hash và plot sinh ra. `make check` đạt 31 test, skip 1 smoke offline | Chờ chủ repo chốt E3 hoặc E4 trước `real_test`; còn báo cáo theo scene, phân tích lỗi và deploy | Hai lượt CPU eval, thực chi chưa đối soát |
| 2026-12-01 | T17 | Chủ repo chốt E4 ở `imgsz=960` trước khi chấm `real_test` hoặc scene 02–04. E4 dẫn E3 trên `real_dev` về mAP50-95: +2,39 điểm với `.pt` và +2,08 điểm với ONNX, với ONNX chậm hơn 94,01 ms/ảnh trong phép đo cùng CPU. SHA-256 checkpoint `b049701fcf55f1b3b1861ef072c363713c05dccbdb221f0a96fdf87d27aa3a5c`, ONNX `b6a6e42118aca0549c45b58533d08cb24a86cdbab307a9a2821aa9afa70b71ec` | Chờ duyệt các lượt eval CPU còn lại; còn bảng theo scene, phân tích lỗi và deploy E4 | $0 compute từ lượt ghi quyết định |
| 2026-12-01 | T17 | Sau khi chốt E4, sinh đủ 25 JSON `real_test` và scene 01–04 cho E1–E4 `.pt` và E4 ONNX, cùng `real_dev_onnx.json` cho deploy. Đối chiếu split, revision và hash từng run. E4 trên 407 ảnh `real_test` đạt mAP50 / mAP50-95 95,47 / 82,15% `.pt` và 95,56 / 82,14% ONNX. E3 qua 10.000 batch train, gấp đôi 5.000 của E1/E2. `make eval-plots` sinh matrix và ảnh dưới `data/e4/plots/`. Ảnh `00101` và `00102` dự đoán `C_Steel_Ball_S` trên đốm sáng không có nhãn. Trong `00168`, box của `GF_Slotted_Pin_S` bị dự đoán thành `Festo_Torch`. `make deploy EXP=e4 API_PORT=18017` đạt smoke, Compose healthy, `/v1/model` trả `e4`. `make check` đạt 31 test, skip 1 smoke offline | Đủ tiêu chí T17 trên nhánh `t17-final-model`; số test dùng để báo cáo | Các lượt eval chạy CPU, thực chi chưa đối soát |
| 2026-12-01 | T18 | `make sim LAYOUT=01 SIM_MODEL=data/e4/best.onnx` chạy E4 960×960 trên CPU. Mount `/models/best.onnx` chỉ đọc, hash khớp T17. Ba message `/yolo/cam0/detections_3d` có sáu box frame `table`; RViz hiển thị sáu marker. `C_Plastic_Washer_L` có XY SDF (+130,000; +90,000) mm, đo (+129,733; +90,545) mm trong cả ba mẫu, sai số XY 0,607 mm. Kiểm TF z=0,45 m, roll 180° và header RGB/depth `camera_optical_frame`. Lưu YAML, log và ảnh RViz trong `data/t18/`. `make check` đạt 31 test, skip 1 smoke offline | Đủ nghiệm thu T18 trên nhánh `t18-sim-coordinates`. Đo hàng loạt thuộc T19 | $0 Modal |
| 2026-12-01 | T18 | Chạy lại `make sim LAYOUT=01 SIM_MODEL=data/e4/best.onnx SIM_CONTAINER=partcheck-sim-t18`. Kiểm mount chỉ đọc và SHA-256 trong container khớp report T17, input 960×960. Message mới có sáu box frame `table`, RViz hiển thị sáu marker. `C_Plastic_Washer_L` đo (+129,733 / +90,545) mm so với SDF (+130,000 / +90,000) mm, sai số XY 0,607 mm. Kiểm lại TF và header RGB/depth, lưu bằng chứng `data/t18/recheck-*`. `make check` đạt 31 test, skip 1 smoke offline | Đủ nghiệm thu #18. Đo hàng loạt thuộc T19 | $0 Modal |
| 2026-12-01 | T19 | `make sim-eval SIM_MODEL=data/e4/best.onnx` lấy một message mỗi world sau inference đầu tiên. Hai lượt cho bốn JSON giống SHA-256. Layout00 không có class mục tiêu. Layout01–03 tìm đủ 6/6 mỗi world, median/max XY lần lượt 0,602/1,473, 1,233/5,056 và 1,253/6,642 mm. Layout03 có một false positive `MM_Wood_Screw`. Đối chiếu từng sai số của layout01 từ SDF và YAML gốc, kiểm box dư bằng message ROS đã lưu. `make check` đạt 31 test, skip 1 smoke offline | Đủ tiêu chí #19 trên nhánh `t19-sim-eval`. YAML gốc ở `data/t19/` | $0 Modal |
| 2026-12-01 | T20 | Nháp README và đối chiếu bảng E0–E4, seed, scene, XY với report. Hai clone sạch chạy `make setup` và `make check` (31 pass, 1 smoke skip offline). `make deploy EXP=e4` dùng lại image có fingerprint khớp và qua smoke. Image API build riêng cũng qua smoke. `make yolo-image`, `make sim-image`, `make sim` chạy với cache Docker; RViz và ROS cho sáu box frame `table`, Swagger trả E4 với sáu detection. `make sim-eval` sinh bốn JSON khớp byte với Git. Video nội bộ 2:02 và release notes ở `data/t20/`. | Chủ repo chốt kết luận README. Giữ video nội bộ chờ xác nhận quyền công bố, chưa tạo tag hoặc GitHub Release. Lượt clone sạch dùng ONNX và mesh đã có quyền truy cập. | T20 không chạy compute Modal. Tổng theo app đến T20 là USD 10,53987869 trước credit, xem `results/modal-cost.md`. |
| 2026-12-01 | T22 (số nhánh tạm) | Thêm rig RGB-D SDF theo T18, danh mục 32 CAD, bốn demo 30 class, launch và RUNBOOK trên nhánh `t22-gazebo-demos`. `make check` đạt 34 test, skip 1 smoke offline. Bốn SDF hợp lệ và tái sinh byte-identical cùng snapshot từ clone sạch. FastAPI E4 CPU trả số đúng 20/30, 19/30, 21/30, 18/30 tại `conf=0.50`; dữ liệu và ảnh ở `data/demo/`. | Cả bốn hụt gate 24/30; giữ nguyên cấu hình inference và bố cục, chờ chủ repo quyết định. Pose rig thật chưa kiểm. | $0 compute Modal |
| 2026-12-01 | T22 | Thêm vật liệu bàn đỏ gạch nhám và đèn chính/phụ qua YAML. Thử riêng màu, ánh sáng và FOV 50° trên pose cũ, giữ FOV 60°. Loại hai vòng đệm nhựa khỏi danh mục demo, mỗi cảnh vẫn có 30 class. E4 CPU ở conf 0,50 đạt 23/30, 26/30, 25/30, 27/30. `make check` đạt 34 test, skip 1 smoke offline. | demo_01 thiếu 1 vật để đạt gate, giữ số lượt đầu. Bằng chứng mới ở `data/demo/red-matte/`, bàn xám giữ ở `data/demo/`. | $0 Modal |
| 2026-12-01 | T22 | Lưu preset RViz theo ảnh chủ repo, tắt hiển thị TF, dùng PointCloud2 kiểu Points 1 px và Orbit với Distance 0,7 m, Focal Shape Size 0,05, Pitch 1,5 rad. `make check` đạt 34 test, skip 1 smoke offline. `make demo-build DEMO=demo_02` sinh đúng preset với frame `table`. | Preset áp dụng khi mở lại RViz | $0 Modal |
| 2026-12-01 | T22 | Viết README tiếng Anh, chuyển hướng dẫn chi tiết vào `docs/`, giữ số detector và thêm bảng bốn demo bàn đỏ. Chụp RGB và RViz theo preset Orbit hiện tại, kiểm bố cục 2×2 và đối chiếu các bảng với JSON. Chủ repo xác nhận quyền đưa ảnh render vào repo GitHub private. Clone sạch chạy `make setup` và `make check` đạt 34 test, skip 1 smoke offline. | Chuẩn bị PR cập nhật main | $0 Modal |
