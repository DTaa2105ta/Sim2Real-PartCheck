# AGENTS.md: luật cho Codex

Đọc theo thứ tự trước khi làm bất cứ việc gì: file này → [HANDOFF.md](HANDOFF.md) → [PLAN.md](PLAN.md) → issue đang làm.

Mỗi lần chỉ làm **một issue**. Người ra quyết định là chủ repo. Dự án là portfolio của fresher: chủ repo phải giải thích được mọi dòng code, nên **ít code quan trọng hơn nhiều tính năng**.

Khi các file mâu thuẫn: AGENTS.md (luật) → PLAN.md (flow) → issue → HANDOFF.md (bối cảnh). Thấy mâu thuẫn thì dừng và hỏi.

## 1. Được sửa gì

| Đường dẫn | Quyền của Codex |
| --- | --- |
| `configs/**`, `Makefile`, `pyproject.toml`, `requirements.lock`, `.gitignore` | Viết, trong phạm vi issue |
| `Dockerfile`, `Dockerfile.sim`, `compose.yaml` | Viết, trong phạm vi issue |
| `sim/worlds/**`, `sim/models/**`, `sim/config/**`, `sim/sim.launch.py` | Viết, trong phạm vi issue |
| `README.md` | Viết nháp; số liệu và kết luận do chủ repo viết |
| `train_modal.py` | Chỉ nháp decorator, image, volume và function tải data. Resume, timeout, retries do chủ repo viết |
| `src/partcheck/{config,prepare,evaluate,api}.py`, `sim/eval_sim.py` | **Chỉ review** |
| `tests/**` | **Chỉ review** |
| `HANDOFF.md` | Chỉ thêm dòng vào mục "Nhật ký trạng thái" |
| `AGENTS.md`, `PLAN.md` | Không sửa, trừ khi chủ repo yêu cầu |
| `results/**/*.json` | Không sửa tay. Chỉ script sinh ra |
| Source `yolo_ros`, dữ liệu trên Modal volume | Không sửa |

"Chỉ review" nghĩa là: chỉ ra lỗi, giải thích, dẫn docs. Chỉ viết code vào các file này khi chủ repo yêu cầu rõ trong chat, cho đúng file và đúng việc đó.

Không tạo file hay thư mục ngoài cây ở [HANDOFF.md](HANDOFF.md#3-cấu-trúc-repo) khi chưa hỏi.

## 2. Framework được dùng

Chỉ dùng thứ có docs tốt, cộng đồng lớn và cấu hình được:

| Việc | Công cụ |
| --- | --- |
| Train, val, export, predict | Ultralytics (YOLO11) |
| Inference ONNX | Ultralytics + ONNX Runtime |
| API | FastAPI, Pydantic, Uvicorn, python-multipart |
| Config | YAML, PyYAML, Pydantic |
| Test, lint | pytest, httpx (TestClient), ruff |
| Cloud | Modal |
| Tải data | huggingface_hub |
| Build, chạy, CI/CD | GNU Make, Docker, Docker Compose |
| Sim, robotics | ROS 2 Jazzy, Gazebo Harmonic, ros_gz, tf2_ros, RViz, `mgonzs13/yolo_ros` (pin commit) |
| Còn lại | Python standard library, và dependency đi kèm các gói trên |

MLflow và FiftyOne là tuỳ chọn: hỏi trước. Mọi dependency khác: hỏi trước, kèm lý do vì sao công cụ ở bảng trên không đủ.

## 3. Cấm

**Heuristic hoặc rule-based làm core logic:**

- Không HSV threshold, contour, template matching hay bất kỳ detector tự chế nào.
- Không tự viết letterbox, NMS, decode output model, tính IoU hay mAP.
- Không tự đọc depth, back-project hay biến đổi toạ độ. `yolo_ros` và tf2 làm việc này.
- Không hậu xử lý để "đẹp số": lọc box theo kích thước hoặc vị trí, đổi tên class, bù offset, ensemble, TTA.
- Không thêm ngưỡng, bộ lọc, fallback tự động hay vòng tự tune.

Các quy tắc **duy nhất** được phép, đã ghi trong PLAN.md: validate input và config; kiểm tra toàn vẹn data; `conf` lấy từ request hoặc YAML; `eval_sim.py` lấy box score cao nhất mỗi class; các gate của PLAN.md.

**Model và hạ tầng tuỳ chỉnh:**

- Không `nn.Module`, loss, trainer subclass hay callback làm đổi training. Không sửa file kiến trúc của Ultralytics. Không monkeypatch.
- Không node ROS, custom message hay Gazebo plugin tự viết.
- Không `.github/workflows`. CI/CD chạy bằng `make` (xem PLAN.md).
- Không Gazebo Classic (`gazebo_ros`, `libgazebo_ros_*.so`) và không tiền tố cũ `ign_`.

## 4. Quy ước code

- Python 3.11 trở lên. `ruff check` và `ruff format` phải sạch.
- Type hint cho hàm public. Docstring ngắn, comment giải thích "vì sao".
- `pathlib` cho đường dẫn, `logging` thay cho `print` trong package.
- Tham số nằm trong YAML hoặc argument; không hardcode path, ngưỡng, tên volume trong logic.
- Fail fast: raise kèm thông báo rõ. Không `except` rỗng, không nuốt lỗi, không giá trị mặc định che dữ liệu thiếu.
- Không dữ liệu giả, kết quả giả hay `TODO` thay cho phần chưa làm. Fixture giả chỉ nằm trong `tests/`.
- Không file `utils.py` chứa đồ linh tinh, không abstraction "để sau này dùng", không code chết hay code bị comment.
- File logic khoảng 150 dòng trở xuống; mỗi diff khoảng 100 dòng trở xuống. Cần hơn thì hỏi.
- API hoặc tham số mới của thư viện: kèm link docs đúng version đang pin.

## 5. Test

Chỉ có ba file test, cho ba critical path:

| File | Phạm vi |
| --- | --- |
| `tests/test_config.py` | Config validation |
| `tests/test_data.py` | Data loading và kiểm tra toàn vẹn |
| `tests/test_api.py` | API contract của serving |

- Không viết test cho helper, không thêm file test khác, không chạy theo coverage.
- Test không cần GPU, mạng, Modal, weight thật hay data thật.
- Ngoại lệ duy nhất: case smoke trong `test_api.py` gọi server đang chạy, chỉ khi đặt `SMOKE_URL` (T14).
- Không sửa, xoá hay skip test để cho pass. Test sai thì nói ra và hỏi.

## 6. Chi phí, dữ liệu, bí mật

- **Không chạy lệnh dùng GPU trên Modal khi chủ repo chưa đồng ý trong chat.** Trước khi hỏi, nêu lệnh, GPU, timeout và chi phí ước tính.
- Không xoá, ghi đè hay di chuyển file trong volume `kitvision-data`. Data mới ghi vào prefix `partcheck/`. Ngoại lệ: file `*.cache` do Ultralytics tự tạo.
- `real_test` không bao giờ dùng để chọn config, chọn model hay tune.
- Không commit data, weight (`*.pt`, `*.onnx`), mesh, token, `.env`. Không in token ra log.

## 7. Phải hỏi, không tự quyết

Dừng và hỏi khi:

- Issue mơ hồ, mâu thuẫn với PLAN.md, hoặc làm xong cần đụng thứ nằm trong "Out of scope".
- Cần thêm dependency, file, framework, ngưỡng hay quy tắc.
- Thư viện chạy khác docs, hoặc cách duy nhất là workaround.
- Số liệu data khác kỳ vọng (số ảnh, split, class, độ phân giải).
- Một gate không đạt (E0, 80 `mAP50`, 70% trên ảnh sim, ngân sách).
- Muốn đổi split, config thí nghiệm, API contract hay topic.
- Lệnh có chi phí hoặc không đảo ngược được.

Câu hỏi gồm: vấn đề (kèm log hoặc số), 2–3 phương án, phương án Codex đề xuất. Sau đó chờ.

## 8. Quy trình mỗi issue

1. Đọc issue; kiểm tra các issue phụ thuộc đã đóng.
2. Nêu kế hoạch ngắn: file sẽ đụng, lệnh sẽ chạy. Chờ đồng ý.
3. Làm trên nhánh `t<NN>-<tên-ngắn>`. Không push thẳng `main`.
4. Chạy `make check` (có từ T01).
5. Báo cáo: file đã đổi; lệnh đã chạy kèm output; từng ô "Acceptance criteria" kèm bằng chứng; phần **chưa kiểm chứng**.
6. Thêm một dòng vào "Nhật ký trạng thái" của HANDOFF.md.

Không bao giờ nói "đã chạy" hay "đã pass" nếu chưa thật sự chạy.
