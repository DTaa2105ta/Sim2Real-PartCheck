# Chạy bốn demo Gazebo và FastAPI với E4

Chạy từ root của clone trên Linux amd64 hoặc WSL2 có WSLg. Cần Git, GNU Make, uv, Docker Engine và Compose v2. Mở terminal có `DISPLAY` để chạy Gazebo và RViz. API và Gazebo đều dùng E4 trên CPU. Bốn cảnh đặt 30 class khác nhau trên bàn đỏ gạch nhám, với đèn chính, đèn phụ và ánh sáng nền trung tính. FastAPI nhận PNG qua HTTP, còn `yolo_ros` nhận RGB và depth từ Gazebo.

## 1. Chuẩn bị môi trường, E4 và CAD

```bash
docker version
docker compose version
uv python install 3.11.18
make setup PYTHON=3.11.18
make check
mkdir -p data/e4 data/demo/red-matte/cad data/demo/tools
```

Dùng tài khoản Modal có quyền đọc hai volume. Nếu đã có E4 và CAD đúng revision từ nguồn được phép, có thể đặt thủ công vào cùng đường dẫn.

```bash
uv run --locked --with modal==1.6.4 modal volume get \
  partcheck-runs /e4/weights/best.onnx data/e4/best.onnx
printf '%s  %s\n' \
  b6a6e42118aca0549c45b58533d08cb24a86cdbab307a9a2821aa9afa70b71ec \
  data/e4/best.onnx | sha256sum -c
```

```bash
(
  set -eu
  cad=partcheck/iasset/a08772fcac621e77d8ae8e2fc57081fa9332a0c0/Assets/CADs/Manual
  while IFS= read -r part; do
    dest="data/demo/red-matte/cad/$part.blend"
    if [ ! -s "$dest" ]; then
      uv run --locked --with modal==1.6.4 modal volume get \
        kitvision-data "$cad/$part.blend" "$dest"
    fi
  done < <(.venv/bin/python -c '
from pathlib import Path
from sim.demo.assets import eligible_names
from sim.demo.config import Common, load_yaml
cfg = Common.model_validate(load_yaml(Path("sim/config/demos/common.yaml")))
print(*eligible_names(cfg), sep="\n")
')
)
```

```bash
(
  set -eu
  cd data/demo/tools
  name=blender-4.5.17-linux-x64.tar.xz
  curl -fL --retry 2 -o "$name" "https://download.blender.org/release/Blender4.5/$name"
  printf '%s  %s\n' \
    b7d09d1aa7c346fed1e56390e815dbf1589d47324734fbad9e2007fe75ca0b8d \
    "$name" | sha256sum -c
  tar -xf "$name"
)
make demo-assets
```

## 2. Build hoặc nạp Docker, rồi mở Uvicorn

```bash
make yolo-image
make sim-image
docker image inspect partcheck-sim:jazzy --format '{{.Id}}'
```

Để tái lập bằng đúng image đã nghiệm thu, lấy archive runtime và file checksum từ thư mục được cấp quyền. Đặt hai file trong `data/demo/runtime/` rồi chạy khối lệnh bên dưới. ID image đã nghiệm thu là `sha256:e8717c3ca45d53c13c23aa204f0e46cd4b711d96c4e0140d0a92b0798cefd7a6`.

```bash
(
  set -eu
  cd data/demo/runtime
  sha256sum -c partcheck-sim-jazzy.tar.sha256
  docker load -i partcheck-sim-jazzy.tar
)
docker image inspect partcheck-sim:jazzy --format '{{.Id}}'
```

Target deploy kiểm hash model với report rồi build image API và khởi động Uvicorn qua Compose. Dùng cùng `API_PORT` trong phiên.

```bash
make deploy EXP=e4 API_PORT=18022
curl -fsS http://127.0.0.1:18022/healthz
curl -fsS http://127.0.0.1:18022/v1/model
```

## 3. Tạo bốn sample local và gọi API từ host

```bash
make demo-samples
demo=demo_01  # Chọn demo_01, demo_02, demo_03 hoặc demo_04
sample="data/demo/red-matte/$demo"
(cd "$sample" && sha256sum -c rgb.sha256)
curl -fsS http://127.0.0.1:18022/v1/detect \
  -F "image=@$sample/rgb.png;type=image/png" \
  -F conf=0.50 > "$sample/http.json"
.venv/bin/python -m json.tool "$sample/http.json"
```

## 4. Mở Gazebo và RViz

```bash
make demo DEMO=demo_01
```

Đổi ID để mở demo khác. Giữ terminal mở. Gazebo hiển thị cảnh và giá đỡ. RViz dùng góc Orbit, point cloud Points 1 px và marker 3D trong frame `table`. Lớp hiển thị TF mặc định tắt. Bật mục **TF** khi cần kiểm cây toạ độ. Chờ ảnh RGB có nội dung và box màu xuất hiện trong RViz trước khi chụp. Nếu cần góc nhìn khác, xoay camera của Gazebo GUI rồi dùng công cụ chụp cửa sổ hệ điều hành. Lưu hai ảnh trong thư mục của demo với tên `gazebo.png` và `rviz.png`.

Trong terminal khác:

```bash
demo=demo_01
container="partcheck-${demo//_/-}"
ros() {
  docker exec "$container" bash -ec 'source /root/ros2_ws/install/setup.bash; exec ros2 "$@"' _ "$@"
}
ros topic list
ros topic echo /camera/camera_info --once --timeout 15
ros topic echo /camera/points sensor_msgs/msg/PointCloud2 \
  --once --field header --qos-reliability best_effort --timeout 15
ros run tf2_ros tf2_echo table camera_optical_frame
```

Dừng lệnh `tf2_echo` bằng Ctrl+C. Khi đã thấy marker, lưu một message 3D:

```bash
ros topic echo /yolo/cam0/detections_3d yolo_msgs/msg/DetectionArray \
  --once --full-length --timeout 25 \
  > "data/demo/red-matte/$demo/detections_3d.yaml"
```

Dừng demo bằng Ctrl+C trong terminal chạy Make. Nếu WSLg báo lỗi lúc tắt, dùng `docker ps` kiểm container demo đã thoát. Dừng API sau khi chạy cả bốn.

```bash
API_IMAGE=partcheck-api:e4 API_PORT=18022 docker compose down
```

## 5. Chấm và lưu bằng chứng

Đọc pose và class từng vật trong `snapshot.json`. Đặt các box `bbox_xyxy` trên PNG gốc để đối chiếu. Tính một điểm khi box nằm trên đúng vật với đúng class. Mỗi vật tính tối đa một lần. Ghi box dư, nhầm class, bỏ sót và số box 3D live riêng. Gate mỗi demo là **24/30** ở `conf=0.50`. Nếu hụt, giữ số và ảnh lượt đầu để chủ repo quyết định.

Kết quả bản bàn đỏ nhám nằm ở `data/demo/red-matte/acceptance.md`. Bản bàn xám trước đó giữ riêng tại `data/demo/acceptance.md` cùng các PNG và JSON gốc. Dùng bảng này để ghi lượt bạn tự chạy.

| Demo | Đúng / tổng | Gate | Bằng chứng local |
| --- | --- | --- | --- |
| demo_01 | Điền sau khi chấm | 24/30 | `data/demo/red-matte/demo_01/` |
| demo_02 | Điền sau khi chấm | 24/30 | `data/demo/red-matte/demo_02/` |
| demo_03 | Điền sau khi chấm | 24/30 | `data/demo/red-matte/demo_03/` |
| demo_04 | Điền sau khi chấm | 24/30 | `data/demo/red-matte/demo_04/` |

Giá đỡ dùng tham chiếu T18. Sai số so với thiết bị thật chưa được đo. Giữ ảnh, mesh, weight và archive trên local. Kiểm quyền sử dụng ảnh trước khi đưa vào CV hoặc công bố. [Audit giấy phép I-AsSET](../results/data_audit.md#license)
