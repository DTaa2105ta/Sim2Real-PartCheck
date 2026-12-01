# Sim2Real-PartCheck

Sim2Real-PartCheck nhận diện linh kiện cơ khí bằng YOLO11 huấn luyện từ ảnh tổng hợp. Ảnh chụp thật dùng để chọn cấu hình và đánh giá detector 2D. Demo Gazebo dùng camera RGB-D để định vị linh kiện trên mặt bàn. Hai luồng inference trên CPU dùng cùng file E4 ONNX.

```mermaid
flowchart LR
    S["Ảnh tổng hợp I-AsSET"] --> T["Train YOLO11 trên Modal"]
    T --> V["Đánh giá detector 2D trên ảnh thật"]
    T --> M["E4 ONNX"]
    M --> A["FastAPI · box 2D qua HTTP"]
    G["Gazebo RGB-D"] --> B["ros_gz_bridge"]
    B --> Y["yolo_ros + tf2"]
    M --> Y
    Y --> R["RViz · box trong frame table"]
```

## Chạy bản demo E4

Chuẩn bị Git, GNU Make, uv, Python và Docker Compose. Mô phỏng build cho Linux amd64. Trên WSL 2 cần bật Docker Desktop WSL Integration cho distro đang chạy. Kiểm `docker version` có cả Client và Server. GUI Gazebo và RViz cần phiên đồ họa có `DISPLAY`. [Tooling](pyproject.toml) · [Docker Desktop với WSL 2](https://docs.docker.com/desktop/features/wsl/)

Từ clone của phiên bản cần chạy, chuẩn bị các đầu vào sau.

| Đầu vào | Lấy ở đâu |
| --- | --- |
| `data/e4/best.onnx` | Tài khoản được cấp quyền vào Modal Volume `partcheck-runs` tải `/e4/weights/best.onnx` bằng CLI bên dưới. |
| `results/e4/real_dev_onnx.json` | [Report deploy](results/e4/real_dev_onnx.json) có sẵn trong clone. `make deploy` kiểm SHA-256 và split `real_dev` trước khi build. |
| `sim/models/<class_name>/meshes/` | Tải CAD tại revision đã pin bằng tài khoản được cấp quyền rồi xuất OBJ và MTL theo [hướng dẫn T16](#t16--nghiệm-thu-linh-kiện-cad-trong-gazebo-và-rviz). |

```bash
make setup
make check
mkdir -p data/e4
uv run --locked --with modal==1.6.4 modal volume get \
  partcheck-runs /e4/weights/best.onnx data/e4/best.onnx
sha256sum data/e4/best.onnx
make deploy EXP=e4
```

So giá trị từ `sha256sum` với `model_sha256` trong report deploy và [report Gazebo](results/sim/layout01.json). Nếu đã có đúng file ONNX từ nguồn được phép, xác minh SHA-256 rồi chạy deploy. Mở Swagger tại `http://127.0.0.1:8000/docs`, kiểm `GET /v1/model` trả `e4` và gửi ảnh qua `POST /v1/detect`. [Modal CLI · volume get](https://modal.com/docs/cli/latest/volume#modal-volume-get)

Sau khi chuẩn bị mesh, chạy mô phỏng trong terminal có `DISPLAY`.

```bash
make yolo-image
make sim-image
make sim LAYOUT=01 SIM_MODEL=data/e4/best.onnx
```

Giữ phiên mô phỏng chạy. Trong terminal khác, mở Gazebo và RViz theo [hướng dẫn T11](#chạy-mô-phỏng-và-xem-ảnh) và [cấu hình RViz của T18](#t18--kiểm-tra-toạ-độ-xy-với-e4). Kiểm marker ở frame `table`. Dừng bằng `Ctrl+C`. Target `make sim-eval SIM_MODEL=data/e4/best.onnx` chạy các world lần lượt và ghi lại các report trong `results/sim/`. Dừng API bằng `API_IMAGE=partcheck-api:e4 docker compose down` với cùng Compose project đã dùng khi deploy.

## Đánh giá detector

Các report ghi dataset revision, SHA-256 của model, split, kích thước đầu vào, mAP50 và mAP50-95. E0 dùng checkpoint tác giả trên `real_full` để kiểm quy trình chấm. Chọn cấu hình trên `real_dev`, gồm scene 01, rồi đánh giá model đã chốt trên `real_test`, gồm scene 02–04. Mỗi ô ghi mAP50 / mAP50-95 theo %. Với E4, các giá trị theo thứ tự PT rồi ONNX. E3 có gấp đôi số iteration so với E1/E2 theo đối chiếu T17. [Audit dữ liệu](results/data_audit.md) · [T17](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/17)

| Run | Dữ liệu train hoặc vai trò | real_full (E0) hoặc real_dev | real_test |
| --- | --- | --- | --- |
| E0 | Checkpoint tác giả | [Material 94,85 / 82,77](results/e0_material/real_full_pt.json), [Physics 92,80 / 80,39](results/e0_physics/real_full_pt.json) | |
| E1 | Material | [82,93 / 70,41](results/e1/real_dev_pt.json) | [85,02 / 70,86](results/e1/real_test_pt.json) |
| E2 | Physics | [85,68 / 72,79](results/e2/real_dev_pt.json) | [84,12 / 69,30](results/e2/real_test_pt.json) |
| E3 | Combined, seed gốc | [89,36 / 77,05](results/e3/real_dev_pt.json) | [90,49 / 75,85](results/e3/real_test_pt.json) |
| R1 | Config E3, seed 1 | [89,31 / 76,97](results/r1/real_dev_pt.json) | |
| R2 | Config E3, seed 2 | [89,19 / 76,59](results/r2/real_dev_pt.json) | |
| E4 | Combined, kích thước đầu vào lớn hơn | [89,98 / 79,44](results/e4/real_dev_pt.json), [90,22 / 79,51](results/e4/real_dev_onnx.json) | [95,47 / 82,15](results/e4/real_test_pt.json), [95,56 / 82,14](results/e4/real_test_onnx.json) |

Trung bình (min–max) trên ba seed của cấu hình E3 là 89,29% (89,19–89,36%) theo mAP50 và 76,87% (76,59–77,05%) theo mAP50-95, tính từ ba report E3, R1 và R2 trong bảng. Đối chiếu lựa chọn E4 với hồ sơ T17 trước khi diễn giải kết quả test. [Quyết định và kết quả T17](HANDOFF.md#10-nhật-ký-trạng-thái)

| Scene | E1 PT | E2 PT | E3 PT | E4 PT | E4 ONNX |
| --- | --- | --- | --- | --- | --- |
| 01 · Ánh sáng kiểm soát | [82,93 / 70,41](results/e1/scene_01_pt.json) | [85,68 / 72,79](results/e2/scene_01_pt.json) | [89,36 / 77,05](results/e3/scene_01_pt.json) | [89,98 / 79,44](results/e4/scene_01_pt.json) | [90,22 / 79,51](results/e4/scene_01_onnx.json) |
| 02 · Ánh nắng qua cửa sổ | [90,90 / 79,21](results/e1/scene_02_pt.json) | [87,96 / 75,16](results/e2/scene_02_pt.json) | [93,60 / 81,80](results/e3/scene_02_pt.json) | [96,89 / 87,64](results/e4/scene_02_pt.json) | [97,39 / 88,02](results/e4/scene_02_onnx.json) |
| 03 · Nền sàn | [82,43 / 68,62](results/e1/scene_03_pt.json) | [81,85 / 66,94](results/e2/scene_03_pt.json) | [89,48 / 75,25](results/e3/scene_03_pt.json) | [94,47 / 81,45](results/e4/scene_03_pt.json) | [94,13 / 81,04](results/e4/scene_03_onnx.json) |
| 04 · Cảnh robot | [85,96 / 71,27](results/e1/scene_04_pt.json) | [85,34 / 70,13](results/e2/scene_04_pt.json) | [91,09 / 75,92](results/e3/scene_04_pt.json) | [96,27 / 82,27](results/e4/scene_04_pt.json) | [96,33 / 82,31](results/e4/scene_04_onnx.json) |

## Định vị trong Gazebo

Mỗi report T19 dùng một message detection và pose trong SDF. Đọc số vật tìm thấy, median và max lỗi XY theo mm, cùng số box false positive. Layout đối chứng trống có tỷ lệ tìm thấy và lỗi XY là `null`.

| World | Tìm thấy / số vật | Median XY (mm) | Max XY (mm) | False positive |
| --- | ---: | ---: | ---: | ---: |
| [layout00](results/sim/layout00.json) | 0/0 | N/A | N/A | 0 |
| [layout01](results/sim/layout01.json) | 6/6 | 0,602 | 1,473 | 0 |
| [layout02](results/sim/layout02.json) | 6/6 | 1,233 | 5,056 | 0 |
| [layout03](results/sim/layout03.json) | 6/6 | 1,253 | 6,642 | 1 |

## Giới hạn và chi phí

- `real_dev` đại diện cho một điều kiện chụp. Xem kết quả theo scene để đánh giá mức độ tổng quát. [Audit I-AsSET](results/data_audit.md)
- Định vị là sim-to-sim, trong frame `table` của Gazebo. Phép đo chỉ bao gồm XY. Dự án dùng ảnh chụp sẵn cho đánh giá 2D và chưa xác nhận định vị trên thiết bị vật lý. [Report Gazebo](results/sim/layout01.json)
- Weight dùng Ultralytics YOLO theo AGPL-3.0. I-AsSET giới hạn mục đích sử dụng, phân phối và sản phẩm phái sinh, đồng thời yêu cầu ghi công khi công bố. Chỉ sử dụng CAD, ảnh và weight trong phạm vi quyền đã được cấp. [Ultralytics License](https://www.ultralytics.com/license) · [I-AsSET LICENSE](https://huggingface.co/datasets/moiaraya/I-AsSET/blob/a08772fcac621e77d8ae8e2fc57081fa9332a0c0/LICENSE) · [SynthRender](https://arxiv.org/abs/2602.21141)
- Chi phí Modal theo app là **10,54 USD trước credit**. Phạm vi đối soát và cách chạy lại truy vấn nằm trong [bảng chi phí Modal](results/modal-cost.md).

I-AsSET đi kèm bài báo SynthRender của Araya-Martinez và cộng sự. Một số mô hình trong bộ dữ liệu được chỉnh hình để mô tả sát hơn hình dạng chức năng của linh kiện. Nguồn GlobalFastener.com — Global Fastener Data Platform. ©Festo SE & Co. KG, alle Rechte vorbehalten. Bộ CAD cũng sử dụng linh kiện của McMaster-Carr và FATH theo phạm vi ghi trong giấy phép. [SynthRender](https://arxiv.org/abs/2602.21141) · [I-AsSET LICENSE](https://huggingface.co/datasets/moiaraya/I-AsSET/blob/a08772fcac621e77d8ae8e2fc57081fa9332a0c0/LICENSE) · [GlobalFastener.com](https://www.globalfastener.com)

## T11 · Chuẩn bị Docker cho camera giả lập

Trong T11, Gazebo tạo ảnh màu và ảnh độ sâu, `ros_gz_bridge` chuyển dữ liệu sang ROS 2, còn RViz hiển thị ảnh để nghiệm thu. Task này kiểm tra sớm khả năng build `yolo_ros` để T12 có thể dùng các luồng ảnh đó cho detector. [Issue T11](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/11)

### Chạy từ WSL

Bật Docker Desktop **Settings → Resources → WSL Integration** cho distro chứa repo, rồi mở terminal tại thư mục repo. `docker version` cần hiện cả `Client` và `Server`. Quy trình dưới đây dùng Linux x86-64 (`amd64`). [Docker Desktop với WSL 2](https://docs.docker.com/desktop/features/wsl/)

```bash
make yolo-image
make yolo-image-check
make sim-image
```

| Lệnh | Bên trong diễn ra gì |
| --- | --- |
| `make yolo-image` | Build `yolo_ros:t11-deps` từ stage `deps` trong Dockerfile upstream tại commit đã pin. Sau đó, stage `yolo` trong [Dockerfile.sim](Dockerfile.sim) lấy thư viện ONNX Runtime và chạy `colcon` để biên dịch thành `yolo_ros:jazzy`. |
| `make yolo-image-check` | Mở container dùng một lần. `source` nạp môi trường ROS để CLI tìm thấy package, `ros2 pkg executables` tìm `yolo_node`, còn `ldd` kiểm tra file `.so` mà chương trình sẽ nạp. |
| `make sim-image` | Kiểm tra image YOLO rồi thêm `ros-jazzy-ros-gz` và `ros-jazzy-rviz2`. Kết quả là `partcheck-sim:jazzy`, image có các công cụ để chạy camera giả lập. |

Các lệnh trước đây đọc Dockerfile qua stdin nên chỉ tạo image trong Docker Desktop. Các target trong [Makefile](Makefile) lưu lại những lệnh shell đó. **Image** chứa phần mềm và thư viện đã cài. **Container** là một lần chạy từ image. Bind mount ánh xạ `sim/` từ WSL vào container để Gazebo đọc file world và cấu hình.

### Vì sao đổi nguồn tải ONNX Runtime?

URL GitHub mà upstream dùng trả `404`. Dockerfile này lấy ONNX Runtime CPU `1.20.0` từ gói NuGet chính thức, kiểm SHA-256 và giải nén phần Linux x64. `ONNXRUNTIME_ROOT` bảo CMake tìm thư viện và header ở `/opt/onnxruntime`. Header mô tả API C/C++ lúc biên dịch, còn `.so` chứa phần triển khai được nạp lúc chạy. [Gói Microsoft](https://www.nuget.org/packages/Microsoft.ML.OnnxRuntime/1.20.0) · [CMake tại commit đã pin](https://github.com/mgonzs13/yolo_ros/blob/3fa2c094b6671fa07965415973dc62c6832ff9b1/yolo_onnxruntime_vendor/CMakeLists.txt)

`colcon` truyền `ONNXRUNTIME_ROOT` cho mọi package CMake trong workspace. Các package ngoài `yolo_onnxruntime_vendor` có thể báo `Manually-specified variables were not used`. Xem dòng `Summary` để biết build có hoàn tất, rồi chạy `make yolo-image-check` để kiểm tra liên kết thư viện.

### Chạy mô phỏng và xem ảnh

Sau khi build image, chạy `make sim` ở terminal WSL và giữ terminal đó mở. Lệnh mount `sim/` ở chế độ chỉ đọc rồi khởi động Gazebo, bridge và static TF. Các chương trình xem và kiểm tra chạy trong cùng container để dùng duy nhất đồng hồ của phiên đó. [ROS 2 Jazzy discovery](https://github.com/ros2/ros2_documentation/blob/jazzy/source/Tutorials/Advanced/Improved-Dynamic-Discovery.rst)

Trong terminal WSL khác, mở **Gazebo GUI** để xoay góc nhìn 3D và xem bàn cùng hai khối hộp. Cửa sổ dùng WSLg qua `DISPLAY`. [Gazebo GUI](https://gazebosim.org/docs/harmonic/gui/) · [WSLg cho ứng dụng trong container](https://github.com/microsoft/wslg/blob/main/samples/container/Containers.md)

```bash
docker exec -it partcheck-sim bash -ec 'source /root/ros2_ws/install/setup.bash; exec gz sim -g'
```

Để xem hình từ camera, mở **RViz** trong terminal khác:

```bash
docker exec -it partcheck-sim bash -ec 'source /root/ros2_ws/install/setup.bash; exec rviz2 --ros-args -p use_sim_time:=true'
```

Trong RViz, đặt **Fixed Frame** thành `table`. Bấm **Add → Image** hai lần và chọn `/camera/image_raw` cho RGB, `/camera/depth` cho depth. Bật **Normalize Range** ở display depth để dễ thấy chênh lệch độ sâu. Giá trị encoding đọc từ `/camera/depth` bằng `ros2 topic echo --once --field encoding /camera/depth` là `32FC1`.

Nhấn `Ctrl+C` ở terminal `make sim` để dừng phiên mô phỏng.

### T16 · Nghiệm thu linh kiện CAD trong Gazebo và RViz

CAD Manual của I-AsSET được tải từ Modal vào `data/t16/cad/`. Giữ CAD, mesh xuất và ảnh nghiệm thu ngoài Git theo [audit giấy phép](results/data_audit.md#license).

```bash
mkdir -p data/t16/cad
cad=partcheck/iasset/a08772fcac621e77d8ae8e2fc57081fa9332a0c0/Assets/CADs/Manual
for part in FestoT FestoX C_Plastic_Washer_L GF_Split_Pin_L MM_Silencer_L MM_Wing; do
  uv run --locked --with modal==1.6.4 modal volume get \
    kitvision-data "$cad/$part.blend" "data/t16/cad/$part.blend"
done
```

Trong Blender 4.5 LTS, mở CAD với Auto Run Python Scripts tắt. Giữ các mesh cần render và material gốc. Nếu có parent, bỏ parent bằng **Clear and Keep Transformation**. Với linh kiện gồm nhiều mesh, chọn và gộp chúng trước khi đặt gốc. Dùng **Origin to Geometry** với **Center: Bounds**, rồi đưa vị trí về `0,0,0`. Xuất Wavefront OBJ với **Selection Only**, **Scale: 1**, **Forward: -Y**, **Up: Z**, **Materials** và **Triangulated Mesh**. Đặt `<class_name>.obj` cùng file `.mtl` trong `sim/models/<class_name>/meshes/`.

Đối chiếu kích thước nguồn và mesh theo thứ tự X × Y × Z, rồi xem bên hông trong Gazebo để kiểm đáy chạm mặt bàn. Các world chỉ xoay quanh trục Z và dùng nửa chiều cao mesh cho pose Z.

| Class | Vì sao chọn khi nhìn từ trên |
| --- | --- |
| `FestoT` | Đầu nối ba nhánh chữ T |
| `FestoX` | Đầu nối bốn nhánh |
| `C_Plastic_Washer_L` | Vòng phẳng có lỗ giữa |
| `GF_Split_Pin_L` | Thân dài, mảnh, đầu uốn |
| `MM_Silencer_L` | Thân trụ với phần nối có ren |
| `MM_Wing` | Hai cánh và thân giữa |

Chạy `make sim-image` để thêm ROS `image_view`. Trong terminal WSL, chọn một world và chạy `make sim SIM_WORLD=layout01`. Dùng hai lệnh `docker exec` ở mục trên để mở Gazebo GUI và RViz. Ở RViz, chọn **Fixed Frame: table**, thêm **Image** cho `/camera/image_raw` và `/camera/depth`. Kiểm sáu vật trong khung RGB, rồi kiểm pose từ góc nhìn bên hông trong Gazebo.

```bash
docker exec -e SDF_PATH=/work/sim/models partcheck-sim bash -ec \
  'source /root/ros2_ws/install/setup.bash; gz sdf -k /work/sim/worlds/layout01.sdf'
```

Để ghi PNG, mở một terminal WSL khác và giữ node chụp ảnh chạy. [ROS Jazzy ImageSaver](https://github.com/ros-perception/image_pipeline/blob/jazzy/image_view/src/image_saver_node.cpp)

```bash
docker exec -it partcheck-sim bash -ec 'source /root/ros2_ws/install/setup.bash; \
  exec ros2 run image_view image_saver --ros-args -r image:=/camera/image_raw \
  -p save_all_image:=false -p filename_format:=/tmp/t16-%04i.png'
```

Trong một terminal khác, gọi service, sao chép ảnh ra host và chấm bằng checkpoint E3. Đổi `world` cho khớp phiên đang chạy.

```bash
world=layout01
mkdir -p data/t16/rgb
docker exec partcheck-sim bash -ec 'source /root/ros2_ws/install/setup.bash; \
  ros2 service call /save std_srvs/srv/Empty "{}"'
docker exec partcheck-sim timeout 10 bash -c 'until test -s /tmp/t16-0000.png; do sleep 0.2; done'
docker cp partcheck-sim:/tmp/t16-0000.png "data/t16/rgb/$world.png"
.venv/bin/yolo predict model=data/e3/best.pt source="data/t16/rgb/$world.png" \
  imgsz=640 conf=0.5 iou=0.45 device=cpu save_txt=True save_conf=True \
  project="$PWD/data/t16/predict" name="$world"
```

Dừng phiên rồi lặp lại với `layout02` và `layout03`. Chấm bằng mắt trên ảnh có box. Một vật được tính một lần khi box nằm trên đúng vật và đúng class. Ghi nhầm class, bỏ sót và box dư riêng. Mỗi world phải đạt **ít nhất 5/6**. Nếu thiếu, giữ ảnh và số của lượt đầu rồi báo chủ repo trước khi đổi ánh sáng hoặc vật liệu.

### T18 · Kiểm tra toạ độ XY với E4

Dùng ONNX E4 đã chốt ở T17. Đối chiếu `sha256sum data/e4/best.onnx` với `model_sha256` trong [report ONNX](results/e4/real_dev_onnx.json), rồi chạy từ terminal WSL có `DISPLAY`.

```bash
make sim LAYOUT=01 SIM_MODEL=data/e4/best.onnx
```

Trong terminal khác, đợi node YOLO active rồi lấy một message và mở RViz.

```bash
mkdir -p data/t18
docker exec partcheck-sim bash -ec 'source /root/ros2_ws/install/setup.bash; \
  ros2 topic echo --once --full-length --timeout 15 \
  /yolo/cam0/detections_3d yolo_msgs/msg/DetectionArray' \
  > data/t18/layout01-detections_3d.yaml
docker exec -it partcheck-sim bash -ec 'source /root/ros2_ws/install/setup.bash; \
  exec rviz2 -d /work/sim/config/inspection.rviz --ros-args -p use_sim_time:=true'
```

Trong RViz, lớp **YOLO 3D boxes** hiển thị MarkerArray trong Fixed Frame `table`. Trong YAML, tìm `C_Plastic_Washer_L` và kiểm `bbox3d.frame_id: table`. Header của mảng mang frame camera. So `bbox3d.center.position.x/y` với hai thành phần đầu của pose linh kiện trong [layout01.sdf](sim/worlds/layout01.sdf). Cả hai nguồn dùng đơn vị mét.

Nếu sai dấu hoặc lệch lớn, chạy `ros2 run tf2_ros tf2_echo table camera_optical_frame` trong container, kiểm header của RGB/depth và đối chiếu pose camera trong [model bàn](sim/models/t16_table/model.sdf).

## T12 · Kiểm tra YOLO và đầu ra 3D

Từ thư mục repo, dùng image đã build ở T11. Export YOLO11n pretrained trên COCO bằng CPU, giữ weight ngoài Git và ghi checksum để nhận diện đúng file đã chạy. [Issue T12](https://github.com/DTaa2105ta/Sim2Real-PartCheck/issues/12) · [Exporter Ultralytics 8.4.221](https://github.com/ultralytics/ultralytics/blob/v8.4.221/ultralytics/engine/exporter.py)

```bash
t12_dir=$(mktemp -d)
printf 'T12 artifacts: %s\n' "$t12_dir"
(
  cd "$t12_dir" || exit 1
  uv run --python 3.11 --index https://download.pytorch.org/whl/cpu \
    --index-strategy unsafe-first-match --with 'torch==2.7.1+cpu' \
    --with 'torchvision==0.22.1+cpu' --with 'ultralytics==8.4.221' \
    --with 'onnx==1.20.1' yolo export model=yolo11n.pt format=onnx \
    opset=12 device=cpu imgsz=640 simplify=False &&
  sha256sum yolo11n.pt yolo11n.onnx
) &&
make check &&
make sim SIM_CONTAINER=partcheck-t12 SIM_MODEL="$t12_dir/yolo11n.onnx"
```

`SIM_MODEL` mount ONNX chỉ đọc tại `/models/best.onnx` và bật YOLO. Trong log, kiểm tra `Using execution provider: cpu` và `First inference completed`. Với ONNX này, log có thể báo lấy kích thước tĩnh 640×640 từ model.

Trong terminal thứ hai, đặt `t12_dir` bằng đường dẫn đã in ở trên rồi lấy mẫu ROS. Dấu `>` ghi output ra máy host.

```bash
t12_ros() {
  docker exec partcheck-t12 bash -ec 'source /root/ros2_ws/install/setup.bash; exec ros2 "$@"' _ "$@"
}
t12_ros lifecycle get /yolo/yolo_node
t12_ros topic list -t
t12_ros topic echo --once --timeout 15 /yolo/cam0/debug_image --field header
t12_ros topic echo --once --full-length --timeout 15 /yolo/cam0/detections_3d \
  > "$t12_dir/layout00-detections-3d.yaml"
t12_ros topic echo --once --full-length --timeout 15 /yolo/cam0/detections
cat "$t12_dir/layout00-detections-3d.yaml"
```

Kiểm tra node ở trạng thái `active`, topic `debug_image` trả header và file YAML chứa message 3D. Với hai khối hộp của `layout00`, có thể nhận `detections: []`. Nếu cần xác định detector có thấy vật hay không, lấy thêm mẫu ở `/yolo/cam0/detections`. Một box 3D hợp lệ có `bbox3d.frame_id: table`, còn header của mảng mang frame ảnh `camera_optical_frame`. [Plugin 3D tại commit đã pin](https://github.com/mgonzs13/yolo_ros/blob/3fa2c094b6671fa07965415973dc62c6832ff9b1/yolo_ros/src/plugins/detect_3d_plugin.cpp)

## T13 · Thực hành API nhận diện linh kiện

API nhận ảnh qua HTTP và trả JSON chứa box theo pixel của ảnh gốc. `GET /healthz` kiểm tra dịch vụ đã khởi động với model, còn `GET /v1/model` trả thông tin từ report. `POST /v1/detect` nhận file `image` và trường form `conf` trong khoảng 0–1, mặc định 0.25. [API contract](PLAN.md#7-api-contract) · [FastAPI 0.164.0](https://github.com/fastapi/fastapi/tree/0.164.0/docs/en/docs)

### 1. Chạy test hợp đồng API

```bash
make setup
uv run --locked pytest tests/test_api.py -v
uv run --locked pytest tests/test_api.py -k rejects_invalid_request -v
make check
```

1. Mở [tests/test_api.py](tests/test_api.py) và đọc fixture `api`. `with TestClient(app)` chạy startup. Loader giả giúp khởi động mà không cần weight. `app.dependency_overrides` đưa predictor giả vào route để test kiểm được cả giá trị `conf` mà route truyền đi.
2. Đọc `test_detect_returns_original_pixel_box` theo thứ tự chuẩn bị → gửi request → đối chiếu. `files=` gửi file trong body HTTP và `data=` gửi các trường text đi cùng. So sánh `status_code` trước rồi đọc JSON bằng `response.json()`.
3. Đọc `test_detect_rejects_invalid_request`. Bytes văn bản dù mang tên `part.png` vẫn trả 400. Thiếu `image` hoặc `conf` ngoài miền cho phép trả 422. `predictor.assert_not_called()` kiểm tra việc từ chối diễn ra trước inference.
4. Thử đổi kỳ vọng `200` thành `201` trong test box rồi chạy riêng test đó với `-k returns_original_pixel_box -v`. Đọc phần pytest so sánh giá trị thực tế với kỳ vọng, sau đó đổi về `200`. [TestClient và lifespan](https://github.com/fastapi/fastapi/blob/0.164.0/docs/en/docs/advanced/testing-events.md) · [Dependency overrides](https://github.com/fastapi/fastapi/blob/0.164.0/docs/en/docs/advanced/testing-dependencies.md)

### 2. Thử bằng Swagger và ONNX thật

Ví dụ dùng model ONNX từ T06 và [report đi kèm](results/m0-l4-clean/scene_01_onnx.json). Cần có sẵn weight ngoài Git và một ảnh để upload. Nếu dùng cặp khác, đặt lại ba biến môi trường theo cùng model và report. Đối với report chấm ONNX, đối chiếu SHA-256 của weight với `model_sha256` trong JSON.

```bash
export PARTCHECK_MODEL_PATH="$PWD/data/t06/m0-l4-clean/best.onnx"
export PARTCHECK_REPORT_PATH="$PWD/results/m0-l4-clean/scene_01_onnx.json"
export PARTCHECK_MODEL_VERSION=m0-l4-clean
sha256sum "$PARTCHECK_MODEL_PATH"
uv run --locked --group serve uvicorn partcheck.api:app --host 127.0.0.1 --port 8000
```

1. Sau khi terminal báo `Application startup complete`, mở `http://127.0.0.1:8000/docs`. Mở **GET /healthz → Try it out → Execute** và tìm `200` cùng `{"status":"ok"}`.
2. Thực hiện **GET /v1/model** rồi so `dataset_revision`, `split`, `map50` và `map50_95` với report. Đây là điểm đánh giá trên cả split.
3. Thực hiện **POST /v1/detect → Try it out**. Chọn ảnh trong trường `image` rồi bấm **Execute**. Xem **Request URL**, **Curl**, **Code** và **Response body**. Mỗi box có `[x1, y1, x2, y2]` tính theo pixel ảnh gửi lên. `confidence` là điểm của từng phát hiện, còn `latency_ms` là thời gian phía server gọi predictor.
4. Sao chép lệnh **Curl** mà Swagger tạo và chạy trong terminal thứ hai. Hoặc thử các lệnh sau để đọc cả HTTP status và JSON. Dấu `@` bảo curl đọc file, còn `-F` tạo form upload. Dừng server bằng **Ctrl+C** khi xong.

```bash
curl -i -F 'image=@data/t06/images/00021.png' http://127.0.0.1:8000/v1/detect
curl -i -F 'image=@pyproject.toml' http://127.0.0.1:8000/v1/detect
curl -i -F 'conf=0.25' http://127.0.0.1:8000/v1/detect
```

Ba lệnh trên lần lượt cho `200` với ảnh hợp lệ, `400` với file không giải mã thành ảnh và `422` khi thiếu trường `image`. Swagger lấy schema và mô tả các route từ `/openapi.json`. [Swagger trong FastAPI](https://github.com/fastapi/fastapi/blob/0.164.0/docs/en/docs/tutorial/first-steps.md#interactive-api-docs) · [Khởi tạo backend ONNX trong Ultralytics 8.4.221](https://github.com/ultralytics/ultralytics/blob/v8.4.221/ultralytics/engine/model.py)

## T14 · Deploy API bằng Docker Compose

Để tạo artifact mới, lấy `best.pt` và `args.yaml` của run từ `partcheck-runs` vào `data/<exp>/`. Chạy `make setup` rồi `make export EXP=e3`. Đưa `data/e3/best.onnx` lên `/e3/weights/best.onnx` bằng `modal volume put` và chạy `make eval EXP=e3 SPLIT=real_dev FORMAT=onnx`. [Export Ultralytics 8.4.221](https://github.com/ultralytics/ultralytics/blob/v8.4.221/docs/en/modes/export.md) · [Modal Volume CLI](https://modal.com/docs/cli/latest/volume)

Trên clone sạch có Docker Compose, đặt ONNX tại `data/e3/best.onnx` và report tại `results/e3/real_dev_onnx.json`, rồi chạy:

```bash
make setup
make deploy EXP=e3
make smoke SMOKE_VERSION=e3
make rollback TAG=e1  # Khi partcheck-api:e1 đã có trên máy
```

API mặc định nghe trên `127.0.0.1:8000`. Truyền cùng `API_PORT` cho các lệnh nếu đổi cổng. Mỗi image chứa model, report và version tương ứng. Giữ image cũ để rollback và kiểm version tại `/v1/model`. [Docker Compose `up`](https://docs.docker.com/reference/cli/docker/compose/up/)
