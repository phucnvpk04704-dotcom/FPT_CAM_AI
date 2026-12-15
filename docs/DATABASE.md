# Database notes

Bản MVP tạo 5 bảng có tiền tố `fpc_`: users, face_profiles, courses, schedules, attendance.

- `fpc_users`: tài khoản và RBAC; `is_approved` kiểm soát duyệt; `is_active` dùng khóa mềm.
- `fpc_face_profiles`: embedding mã hóa Fernet, một hồ sơ cho mỗi sinh viên.
- `fpc_courses`: học phần, giảng viên, lớp, tổng buổi, học kỳ.
- `fpc_schedules`: từng buổi đã xếp, ngày, tiết, phòng.
- `fpc_attendance`: lịch sử điểm danh, unique (student, schedule).

Không chạy `create_all` tự động trong lúc app start. Chạy lệnh init thủ công sau khi xác minh server/database và backup. Không xóa dữ liệu hiện hữu. Các bảng có prefix riêng để tránh đụng tên bảng của hệ thống cũ.
