# Sửa file tiền vô TikTok bị từ chối cả file

Ngày 2026-12-17.

- Triệu chứng: tải `income_20261217100240(UTC+7).xlsx` lên thì không đơn nào được thêm. Production: lần tải TikTok thành công cuối là 2026-12-09; 23 đơn DELIVERED trong file chưa có tiền vô.
- Nguyên nhân: TikTok nay ghi một đơn hai dòng "Đơn hàng" khi quyết toán thêm khoản điều chỉnh sau (ví dụ 97.352 ngày 12-14 rồi -85 ngày 12-15; hoặc 0 và 198.102 cùng ngày). Bộ đọc dùng ID giao dịch làm khóa và coi ID lặp là lỗi dòng, nên từ chối cả file. File mẫu lúc thiết kế (11-19) không có ID lặp.
- Sửa: khóa TikTok thành `ID giao dịch|ngày quyết toán|#n`. Migration `0021_tiktok_settlement_line_key` đổi 170 khóa cũ trên production sang dạng mới để tải lại kỳ cũ không cộng trùng; downgrade từ chối khi đã có đơn nhiều dòng.
- Dự đoán trên production (chỉ đọc): file thêm 32 dòng (2.965.328 đ), 101 dòng giữ nguyên, 0 cập nhật, không đụng khóa. File đọc được 133 dòng, tổng 15.109.494 khớp sheet "Báo cáo".
- `uv run pytest` 1129 test xanh trước khi đổi tên hàm; test liên quan xanh sau đó; `ruff check` sạch.

Còn lại: commit, push để deploy (deploy tự sao lưu DB rồi chạy migrate), rồi tải lại file trên trang Shop Online.
