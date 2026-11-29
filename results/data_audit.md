# T03 · Audit `kitvision-data`

Kiểm tra ngày 2026-11-30 trên nhánh `t03-modal-audit`. Modal CLI và Python SDK 1.6.4 đọc Volume từ máy local. Chủ repo chốt Workspace budget $40, Spend limit $10 và xác nhận ngày đổi kỳ là 2026-11-30 theo ngày địa phương (Asia/Bangkok).

## Layout và số lượng

`modal volume ls kitvision-data /` liệt kê `iris_raw` và `iris_small`. Hai prefix đều có `Real_Test_Set`, `Synthetic_Train_Sets` và `Checkpoints`. `iris_raw` có cache Hugging Face. `iris_small` có `views/`, `manifest.json` và `verification.json`.

- Real RGB theo scene ở `Real_Test_Set/images/by_scene/<scene>/rgb/`. Nhãn ở `Real_Test_Set/annotations/yolo/by_scene/<scene>/`.
- Physics ở `Synthetic_Train_Sets/4K_Physics_Intrinsics_RGB_Exp/yolo/`, với các nhánh `images/{train,val}` và `labels/{train,val}` trong cả raw và prepared.

| Nhóm | Ảnh / nhãn raw | Ảnh / nhãn prepared | ID mẫu đầu, giữa, cuối | Kích thước raw | Kích thước prepared |
| --- | ---: | ---: | --- | --- | --- |
| `01_control_lighting` | 101 / 101 | 101 / 101 | `00000`, `00050`, `00100` | 1224×1024 | 960×803 |
| `02_sunlight_window` | 67 / 67 | 67 / 67 | `00101`, `00134`, `00167` | 1224×1024 | 960×803 |
| `03_floor_backgrounds` | 100 / 100 | 100 / 100 | `00168`, `00218`, `00267` | 1224×1024 | 960×803 |
| `04_robot_scene` | 240 / 240 | 240 / 240 | `00268`, `00388`, `00507` | 1224×1024 | 960×803 |
| Physics train | 3.199 / 3.199 | 3.199 / 3.199 | `000000`, `001987`, `003999` | 1024×1024 | 960×960 |
| Physics val | 800 / 800 | 800 / 800 | `000001`, `002043`, `003998` | 1024×1024 | 960×960 |

Các nhóm trong bảng khớp tên gốc của ảnh và nhãn theo từng split hoặc scene. Ba mẫu mỗi nhóm lấy theo tên file đã sắp xếp. Cả sáu mẫu Physics raw đạt cạnh dài ít nhất 960 cho E4. Hash của 18 ảnh raw và 18 nhãn đi kèm khớp cây nguồn theo Git blob hash hoặc SHA-256 LFS. Việc kiểm hash này thực hiện trên mẫu. `iris_small` là bản đã xử lý của KitVision. PartCheck dùng ảnh gốc.

## Manifest của bản prepared

Đã đọc toàn bộ `iris_small/manifest.json` và `verification.json`. Số 17.019 mục và SHA-256 `58f5d10f64c1ba7471c4fe3b2b181ff1528e85f76907a1666560241c3f412909` khớp `verification.json`. Manifest hiện có 1.016 mục Real, 15.999 mục Synthetic, 2 checkpoint, README và LICENSE. Liệt kê đệ quy cả hai prefix và đọc `iris_small/views/` xác nhận bốn scene real, Physics, Baseline và thư mục `pool`. Hai JSON hiện có không chứa khóa `prepared_groups`. Kiểm kê này dựa trên trạng thái Volume hiện tại. Chưa đối chiếu được phần cuối của bản manifest cũ được nhắc trong issue.

## Đối chiếu revision và quyết định dùng dữ liệu

Metadata của README, LICENSE và `classes.txt` Physics trong `iris_raw/.cache/huggingface/download/` ghi commit `95198878473cd9178edd27f93a0a2a6309017f34`. Đối chiếu với cây file của commit này trong `iris_raw/.cache/huggingface/trees/`.

- **Physics**. Tập đường dẫn ảnh và nhãn trong raw khớp cây file của revision. Cả hai đều vắng ID ảnh `002113` trong dải `000000`–`003999`. Chủ repo duyệt dùng lại 3.199 train và 800 val, giữ split và không bù ảnh. Nguyên nhân tác giả bỏ ID này chưa được xác định.
- **Material**. Cây file của revision ghi 3.200 ảnh và 3.200 nhãn train, 800 ảnh và 800 nhãn val ở `Synthetic_Train_Sets/4k_Material_Randomized/yolo/`. Group này đang thiếu trên Volume và thuộc T04.
- **CAD**. Cây file cùng revision ghi 32 file trong mỗi nhóm `Assets/CADs/{3DGS,Manual,MeshyAI,TRELLIS}`. `Assets/CADs` đang thiếu trên Volume và thuộc T04.
- **Real**. Dùng lại 508 ảnh RGB và nhãn theo scene từ `iris_raw`. Tên và kích thước file khớp cây nguồn. Scene 01 dùng làm `real_dev`, scene 02–04 làm `real_test` và cả bốn scene dùng cho E0. File bảng class nguồn được lưu dưới `partcheck/<revision>/` với hash đã xác minh.
- **Checkpoint**. Dùng lại `yolo11m_Material_Randomized.pt` và `yolo11m_Physics_Intrinsics_RGB_Exp.pt` từ `iris_raw/Checkpoints/` cho E0. Cả đường dẫn, kích thước và SHA-256 khớp cây file nguồn. Hai checkpoint có cùng ánh xạ class ID.
- **Baseline**. Ngoài scope sử dụng của dự án.

Volume lưu ảnh, nhãn và bảng class nguồn với ID nguyên gốc. Tên hiển thị đã đối chiếu ở dưới là cơ sở cho data YAML của PartCheck khi chuẩn bị data. Nếu tải Material và CAD, dùng đúng revision đã duyệt dưới `partcheck/`, giữ đường dẫn tương đối từ upstream và đối chiếu với cây file hoặc checksum của revision.

## Class ID và ảnh kiểm tra

Cây file nguồn ghi cùng Git blob hash `2c73e4e2a1a5d75d7e8320239b354f1670ec22f3` cho `classes.txt` của Real, Physics và Material. File Physics trên Volume khớp hash. URL của revision đã tải trả HTTP 404. File Real tại commit `a08772fcac621e77d8ae8e2fc57081fa9332a0c0` tải được và khớp cùng Git blob hash, nên nội dung giống từng byte với file cần khôi phục.

| ID (đếm từ 0) | Ba bảng `classes.txt` | Trường `names` trong cả hai checkpoint |
| ---: | --- | --- |
| 12 | `GF_Hexagon_F_Roll-in_Nut_M5` | `GF_Hexagon_Nut` |
| 13 | `F_Roll-in_Nut_M5` | `F_Roll-in_Nut_M5` |

Đã đọc `YOLO(checkpoint, task="detect").names` bằng Ultralytics 8.4.221 với PyTorch 2.7.1+cpu trên máy local. Cả hai checkpoint trả cùng ánh xạ dưới đây và khớp bảng class nguồn ở 31 ID. ID 12 là khác biệt duy nhất. [API Ultralytics](https://github.com/ultralytics/ultralytics/blob/v8.4.221/ultralytics/engine/model.py)

| ID | Tên trong cả hai checkpoint | ID | Tên trong cả hai checkpoint |
| ---: | --- | ---: | --- |
| 0 | `C_Steel_Ball_L` | 16 | `C_O_Ring_S` |
| 1 | `C_Steel_Ball_S` | 17 | `C_Plastic_Washer_L` |
| 2 | `GF_Split_Pin_L` | 18 | `C_Plastic_Washer_S` |
| 3 | `GF_Split_Pin_S` | 19 | `GF_Plain_Screw_M8` |
| 4 | `GF_Collar_L` | 20 | `MM_Wood_Screw` |
| 5 | `GF_Collar_S` | 21 | `GF_Screw_M5` |
| 6 | `FestoI` | 22 | `GF_Knurled_Screw_M8` |
| 7 | `FestoT` | 23 | `MM_Silencer_L` |
| 8 | `FestoV` | 24 | `MM_Silencer_S` |
| 9 | `FestoX` | 25 | `GF_Cone_Screw_M8` |
| 10 | `FestoY` | 26 | `MM_Spring` |
| 11 | `Festo_Torch` | 27 | `GF_Slotted_Pin_L` |
| 12 | `GF_Hexagon_Nut` | 28 | `GF_Slotted_Pin_S` |
| 13 | `F_Roll-in_Nut_M5` | 29 | `C_Washer_M6` |
| 14 | `C_O_Ring_L` | 30 | `C_Washer_M5` |
| 15 | `C_O_Ring_M` | 31 | `MM_Wing` |

Kiểm tra box trên hai ảnh real scene 01 (`00000`, `00001`) và hai ảnh Physics (train `000000`, val `000001`). Box ID 12 khoanh chi tiết dạng đai ốc lục giác, còn ID 13 khoanh chi tiết roll-in riêng. Kết quả phù hợp với sai tên hiển thị tại ID 12. Chủ repo duyệt ghi ID 12 theo tên checkpoint `GF_Hexagon_Nut` trong audit. Giữ ID 13 là `F_Roll-in_Nut_M5` và giữ nguyên dữ liệu nguồn.

## Script tải bảng class của real

Script tải file từ commit có blob giống hệt, kiểm tra hash rồi in đường dẫn đích. Chạy với `--apply` khi đã được phép ghi Volume. Đích nằm dưới `partcheck/` và lệnh tải lên dùng chế độ mặc định từ chối ghi đè.

Ngày 2026-11-30, chủ repo duyệt chạy với `--apply`. Bản gốc đã được lưu trong `kitvision-data` tại `/partcheck/95198878473cd9178edd27f93a0a2a6309017f34/Real_Test_Set/annotations/yolo/classes.txt`. Đọc lại từ Volume thấy 432 byte, 32 dòng và đúng Git blob hash ở trên.

```bash
#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
  ""|--apply) ;;
  *) printf 'Cách dùng: %s [--apply]\n' "$0" >&2; exit 2 ;;
esac

revision=95198878473cd9178edd27f93a0a2a6309017f34
download_revision=a08772fcac621e77d8ae8e2fc57081fa9332a0c0
expected_blob=2c73e4e2a1a5d75d7e8320239b354f1670ec22f3
file=Real_Test_Set/annotations/yolo/classes.txt
destination="/partcheck/$revision/$file"

download=$(uvx --from 'huggingface_hub==2.5.0' hf download moiaraya/I-AsSET "$file" \
  --repo-type dataset --revision "$download_revision" --quiet)
actual_blob=$(git hash-object --no-filters -- "$download")
if [[ "$actual_blob" != "$expected_blob" ]]; then
  printf 'Sai Git blob hash, kỳ vọng %s, nhận %s\n' "$expected_blob" "$actual_blob" >&2
  exit 1
fi

printf 'Git blob %s khớp. Đích kitvision-data:%s\n' "$actual_blob" "$destination"
if [[ "${1:-}" == --apply ]]; then
  uvx modal@1.6.4 volume put kitvision-data "$download" "$destination"
fi
```

[Hugging Face CLI](https://huggingface.co/docs/huggingface_hub/v2.5.0/en/guides/cli) · [Modal Volume CLI](https://modal.com/docs/cli/latest/volume#modal-volume-put)

## LICENSE

Đã đọc toàn văn `iris_raw/LICENSE` phiên bản 1.1. Git blob hash của nội dung khớp cây file trong cache. Điều 1 cho phép nghiên cứu học thuật phi thương mại, giáo dục và tái lập thí nghiệm. Điều này cho phép train và đánh giá AI với các nhóm ở Điều 2, cấm dùng 3Dfindit/CADENAS cùng dataset theo Điều 3.

| Nhóm | Điều kiện tại Điều 2 |
| --- | --- |
| `C_` | Tác giả giữ quyền. Dùng trong nghiên cứu học thuật phi thương mại. Phân phối lại hoặc dùng thương mại cần văn bản cho phép của tác giả. |
| `GF_` | Nghiên cứu học thuật phi thương mại. Ghi nguồn GlobalFastener.com. Cấm phân phối lại. |
| `MM_` | Văn bản McMaster-Carr cấp cho tác giả áp dụng cho mã 91520A323, 90866A145, 8969T715, 9836K21 và 7352N52. Dùng trong nghiên cứu học thuật phi thương mại. Cấm phân phối lại. |
| `Festo_` | Tác giả đã có văn bản cho phép. Festo giữ mọi quyền, yêu cầu ghi công theo LICENSE và cấm phân phối lại. |
| `F_` | Quyền không độc quyền và không chuyển nhượng đối với mã 096408. Giữ màu và hình gốc hoặc dùng bản giản lược từ chúng. Phân phối ngoài dataset cần văn bản đồng ý của FATH. |

**Train với Festo trong I-AsSET**. Theo Điều 1 và Điều 2(d), train hoặc đánh giá cho nghiên cứu học thuật phi thương mại thuộc phạm vi giấy phép và không cần xin phép Festo riêng. Giấy phép không cấp quyền thương mại hay tự phân phối lại ảnh, mesh hoặc weight. Điều 4 yêu cầu xin phép bằng văn bản để phân phối lại. Điều 5 giới hạn sản phẩm phái sinh ở nghiên cứu học thuật phi thương mại và giữ các ràng buộc của nhà cung cấp. Khi công bố, Điều 6 yêu cầu trích dẫn bài báo IEEE RAL, ghi công nhà cung cấp và nêu việc một số model đã chỉnh hình. Điều 7 quy định dữ liệu được cung cấp theo hiện trạng, không có bảo đảm. [LICENSE upstream](https://huggingface.co/datasets/moiaraya/I-AsSET/blob/main/LICENSE)
