# Sim2Real-PartCheck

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
