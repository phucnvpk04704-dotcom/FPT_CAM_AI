# FPT_Cam AI — Smart Attendance & Scheduling

MVP nền tảng điểm danh trực tuyến với 3 vai trò ADMIN / LECTURER / STUDENT.

## Kiến trúc
- `backend/`: FastAPI, SQLAlchemy, SQL Server, JWT/RBAC, CSV scheduler, face enrollment/verification.
- `frontend/`: React + Vite, giao diện responsive màu Orange/Black.
- SQL Server: chỉ dùng các bảng có tiền tố `fpc_`. Lệnh khởi tạo schema chỉ tạo bảng còn thiếu, không xóa/sửa bảng hiện hữu.

## Điều kiện môi trường
- Windows 10/11, Python 3.11, Node.js 20+, SQL Server, ODBC Driver 18 (hoặc 17).
- Face recognition yêu cầu cài InsightFace + ONNX Runtime và tải model `buffalo_l` ở lần chạy đầu. Chức năng nhận diện không bật giả lập khi thiếu model.

## Chạy backend
```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# Sửa SQL_SERVER, SQL_DATABASE, JWT_SECRET, FERNET_KEY trong .env
.\.venv\Scripts\python.exe -m app.db.init_db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
Mở `http://127.0.0.1:8000/docs`.

Nếu terminal đang ở thư mục gốc `D:\FPT_Cam_AI`, hãy chuyển vào `backend` trước để Python tìm thấy package `app` và file cấu hình `.env`:
```powershell
Set-Location .\backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m app.db.init_db
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Tạo tài khoản ADMIN đầu tiên:
```powershell
.\.venv\Scripts\python.exe -m app.core.create_admin --username admin --password "ChangeMe_123!" --email admin@school.edu
```

## Chạy frontend
```powershell
cd frontend
npm install
npm run dev
```
Mở `http://localhost:5173`. API mặc định `http://127.0.0.1:8000`.

## CSV đầu vào
Header bắt buộc: `subject,lecturer_code,student_codes,sessions`.
Header tùy chọn: `class_name,duration_slots,room_type`.
`lecturer_code` phải là mã hồ sơ giảng viên đã xác minh dạng `GV001`; `student_codes` là danh sách mã sinh viên đã xác minh dạng `PK001;PK002` (ngăn cách bằng dấu chấm phẩy hoặc `|`). Có thể lặp lại cùng giảng viên/sinh viên ở nhiều dòng học phần; thuật toán sẽ tránh xếp trùng giờ cho từng người.
Ví dụ:
```csv
subject,lecturer_code,student_codes,sessions,class_name,duration_slots,room_type
Cơ sở dữ liệu,GV001,PK001;PK002;PK003,2,WEB01,2,LAB
Trí tuệ nhân tạo,GV001,PK001;PK004,2,AI01,2,STANDARD
```
Mỗi dòng là một học phần với giảng viên phụ trách và roster sinh viên. `sessions` là tổng số buổi cần xếp; mỗi buổi chiếm `duration_slots` tiết liên tiếp. Hệ thống xác minh mã có hồ sơ đã duyệt, tránh trùng giảng viên/sinh viên/phòng cùng tiết và ưu tiên dàn đều buổi của từng môn cũng như tải từng người giữa các ngày. Nếu không tìm được phương án đủ buổi, hệ thống không lưu lịch.

## API chính
- `POST /api/auth/login`, `POST /api/auth/register-request`, `GET /api/auth/me`
- `POST /api/admin/users/{id}/approve`, `GET/POST/PUT/DELETE /api/admin/users`
- `POST /api/admin/schedules/generate` (multipart CSV), `GET /api/schedules/me`
- `POST /api/face/enroll`, `POST /api/face/verify`
- `POST /api/attendance/check-in`, `GET /api/attendance/course/{course_id}`
- `GET/PUT /api/profile/me`, `GET /api/profiles/public`
- `GET /api/admin/profiles/pending`, `POST /api/admin/profiles/{id}/verify|reject`

Khi gửi đăng ký tài khoản, sinh viên nhập mã `PK001` trở lên và giảng viên nhập mã `GV001` trở lên. ADMIN duyệt tài khoản trước; sau khi đăng nhập, người dùng hoàn thiện ngành/bộ môn, giới tính và độ tuổi trong Hồ sơ xác minh để gửi duyệt hồ sơ.

Hồ sơ sinh viên/giảng viên được gửi và duyệt riêng với yêu cầu phê duyệt tài khoản. Chỉ hồ sơ ở trạng thái `VERIFIED` mới xuất hiện trong danh sách công khai. Bảng `fpc_user_profiles` được tạo khi chạy `.\.venv\Scripts\python.exe -m app.db.init_db`.

## Lưu ý quan trọng trước khi triển khai thật
1. Đây là MVP kỹ thuật. Cần kiểm thử với camera, ánh sáng, khẩu trang và thiết bị thực tế trước khi dùng để chấm công chính thức.
2. Face embedding là dữ liệu sinh trắc học nhạy cảm: cần có thông báo/đồng ý, chính sách lưu trữ/xóa, phân quyền truy cập, mã hóa khóa bí mật và thời hạn lưu.
3. Endpoint xác thực hiện tại là so khớp 1:1 với hồ sơ đã đăng ký. Chưa có liveness/anti-spoof đạt chuẩn; ảnh chụp màn hình hoặc video có thể đánh lừa camera nếu không bổ sung cơ chế chống giả mạo.
4. Thuật toán xếp lịch bảo đảm không trùng giảng viên/sinh viên/phòng trong cùng slot. Chỉ mã GV/PK trong hồ sơ đã xác minh mới dùng được. Bảng `fpc_course_enrollments` lưu roster từng học phần; backend tự tạo riêng bảng này khi khởi động nếu bảng chưa tồn tại.
5. Chạy `.\.venv\Scripts\python.exe -m app.db.init_db` thủ công sau khi kiểm tra `.env`. Khi khởi động, backend chỉ tự tạo bảng roster fpc_course_enrollments nếu bảng còn thiếu; không tự sửa hoặc xóa schema khác.

## Bảo vệ SQL Server
`init_db.py` dùng `Base.metadata.create_all()` với tên bảng `fpc_*`: chỉ tạo bảng chưa tồn tại. Không có lệnh DROP, TRUNCATE hoặc tự tạo database. Hãy backup và kiểm tra quyền SQL Server trước khi chạy trên dữ liệu thật.
