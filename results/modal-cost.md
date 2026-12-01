# Chi phí Modal đến T20

Modal ghi nhận **10,53987869 USD trước credit** cho các app của Sim2Real-PartCheck trong khoảng truy vấn từ 29/11 đến hết 01/12/2026 (UTC), trích xuất ngày 01/12/2026. Khoản này là tổng theo app của dự án. Hai bản tổng hợp kỳ 2026-11 và 2026-12 đều hiện **0,00 USD Billed Cost** ở cấp workspace tại thời điểm kiểm tra. [Modal Billing](https://modal.com/docs/guide/billing)

| Nhóm app | Số app có dòng trong report | USD trước credit |
| --- | ---: | ---: |
| `partcheck-train` | 13 | 10,19744109 |
| `partcheck-evaluate` và `partcheck-t17-eval-retry` | 30 | 0,28515749 |
| `partcheck-fetch-data` | 11 | 0,05724939 |
| `partcheck-t05-symlink-check` | 2 | 0,00003072 |
| **Tổng** | **56** | **10,53987869** |

`modal billing report --start 2026-11-29 --end 2026-12-02 --json` trả từng dòng theo app và kỳ UTC. Lọc `description` bắt đầu bằng `partcheck-`, giữ cả các lượt lỗi và thử lại nếu có dòng chi phí, rồi cộng trường `cost` bằng số thập phân. `modal billing summary --for YYYY-MM` dùng để đối chiếu số sau credit ở cấp workspace. Chi phí chung của volume và egress cấp workspace nằm trong bản tổng hợp workspace. Phần đó chưa có số quy riêng cho dự án.
