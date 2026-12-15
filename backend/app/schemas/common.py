from datetime import date, time
from typing import Literal
from pydantic import BaseModel, EmailStr, Field, model_validator


STUDENT_CODE_PATTERN = r"^SV\d{4,}$"
LECTURER_CODE_PATTERN = r"^GV\d{3,}$"
ROOM_CODE_PATTERN = r"^P\d{3,}$"


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=6, max_length=100)
    role: Literal["LECTURER", "STUDENT"]
    student_code: str | None = Field(default=None, max_length=40, pattern=STUDENT_CODE_PATTERN)
    lecturer_code: str | None = Field(default=None, max_length=40, pattern=LECTURER_CODE_PATTERN)
    department: str = Field(min_length=2, max_length=160)
    gender: Literal["Nam", "Nữ", "Khác"]
    birth_date: date
    class_name: str | None = Field(default=None, max_length=80)
    major_class_code: str | None = Field(default=None, max_length=40)
    major_class_name: str | None = Field(default=None, max_length=160)
    faculty: str | None = Field(default=None, max_length=160)
    username: str | None = Field(default=None, min_length=3, max_length=80)

    @model_validator(mode="after")
    def validate_role_code_and_age(self):
        if self.role == "STUDENT" and (not self.student_code or self.lecturer_code):
            raise ValueError("Sinh viên cần mã SV0001 trở đi và không nhập mã giảng viên")
        if self.role == "LECTURER" and (not self.lecturer_code or self.student_code):
            raise ValueError("Giảng viên cần mã GV001 trở đi và không nhập mã sinh viên")
        if self.birth_date > date.today():
            raise ValueError("Ngày sinh không hợp lệ")
        age = date.today().year - self.birth_date.year - (
            (date.today().month, date.today().day) < (self.birth_date.month, self.birth_date.day)
        )
        if age < 15 or age > 100:
            raise ValueError("Độ tuổi không hợp lệ (15-100)")
        return self


class LoginRequest(BaseModel):
    email: str | None = None
    username: str | None = None
    password: str

    @model_validator(mode="after")
    def validate_identifier(self):
        if not (self.email and self.email.strip()) and not (self.username and self.username.strip()):
            raise ValueError("Vui lòng nhập Gmail hoặc tên đăng nhập")
        return self


class PasswordChangePayload(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=100)


class UserCreate(BaseModel):
    username: str | None = None
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=6, max_length=100)
    role: Literal["ADMIN", "LECTURER", "STUDENT"]
    is_approved: bool = True
    class_name: str | None = None
    major_class_code: str | None = Field(default=None, max_length=40)
    major_class_name: str | None = Field(default=None, max_length=160)
    student_code: str | None = Field(default=None, max_length=40, pattern=STUDENT_CODE_PATTERN)
    lecturer_code: str | None = Field(default=None, max_length=40, pattern=LECTURER_CODE_PATTERN)
    department: str | None = None
    faculty: str | None = None
    gender: Literal["Nam", "Nữ", "Khác"] | None = None
    birth_date: date | None = None


class UserUpdate(BaseModel):
    email: EmailStr | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    role: Literal["ADMIN", "LECTURER", "STUDENT"] | None = None
    is_active: bool | None = None
    is_approved: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=100)
    student_code: str | None = Field(default=None, max_length=40, pattern=STUDENT_CODE_PATTERN)
    lecturer_code: str | None = Field(default=None, max_length=40, pattern=LECTURER_CODE_PATTERN)
    department: str | None = None
    faculty: str | None = None
    gender: Literal["Nam", "Nữ", "Khác"] | None = None
    birth_date: date | None = None
    class_name: str | None = None
    major_class_code: str | None = Field(default=None, max_length=40)
    major_class_name: str | None = Field(default=None, max_length=160)


class FacePayload(BaseModel):
    image_base64: str


class FacePoseCheckPayload(BaseModel):
    image_base64: str
    expected_pose: Literal["CENTER", "LEFT", "RIGHT"] = "CENTER"


class FaceEnrollmentPayload(BaseModel):
    images_base64: list[str] = Field(min_length=3, max_length=3)


class CheckInPayload(BaseModel):
    schedule_id: int
    image_base64: str | None = None
    images_base64: list[str] | None = Field(default=None, min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_images(self):
        if not self.image_base64 and not self.images_base64:
            raise ValueError("Cần cung cấp ảnh khuôn mặt từ camera")
        return self


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    student_code: str | None = Field(default=None, max_length=40, pattern=STUDENT_CODE_PATTERN)
    lecturer_code: str | None = Field(default=None, max_length=40, pattern=LECTURER_CODE_PATTERN)
    department: str = Field(min_length=2, max_length=160)
    faculty: str | None = Field(default=None, max_length=160)
    class_name: str | None = Field(default=None, max_length=80)
    major_class_code: str | None = Field(default=None, max_length=40)
    major_class_name: str | None = Field(default=None, max_length=160)
    birth_date: date | None = None
    gender: Literal["Nam", "Nữ", "Khác"]
    age: int | None = Field(default=None, ge=15, le=100)


class SemesterPayload(BaseModel):
    code: str = Field(min_length=2, max_length=40)
    start_date: date | None = None
    end_date: date | None = None
    is_active: bool = False

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("Ngày kết thúc không được trước ngày bắt đầu")
        return self


class SchoolClassPayload(BaseModel):
    class_code: str = Field(min_length=2, max_length=80)
    name: str = Field(min_length=2, max_length=160)
    semester: str = Field(min_length=2, max_length=40)
    department: str | None = Field(default=None, max_length=160)


class MajorClassPayload(BaseModel):
    class_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    department: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    student_codes: list[str] = Field(default_factory=list)


class MajorClassMemberAddPayload(BaseModel):
    student_codes: list[str] = Field(min_length=1)


class MajorClassMemberUpdatePayload(BaseModel):
    target_major_class_id: int | None = None
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    department: str | None = Field(default=None, max_length=160)
    gender: Literal["Nam", "Nữ", "Khác"] | None = None
    birth_date: date | None = None


class BatchAutoStudentPayload(BaseModel):
    student_id: int
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    snapshot_image: str | None = None


class BatchAutoCheckInPayload(BaseModel):
    students: list[BatchAutoStudentPayload] = Field(default_factory=list)
    snapshot_image: str | None = None


class RoomPayload(BaseModel):
    room_code: str = Field(min_length=2, max_length=40, pattern=ROOM_CODE_PATTERN)
    room_type: Literal["STANDARD", "LAB", "PROJECTOR"] = "STANDARD"
    capacity: int = Field(default=40, ge=5, le=500)
    building: str | None = Field(default="FPT Campus", max_length=80)
    is_active: bool = True


class SubjectPayload(BaseModel):
    subject_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    default_sessions: int = Field(default=12, ge=1, le=90)
    default_room_type: Literal["STANDARD", "LAB", "PROJECTOR"] = "STANDARD"
    credits: int = Field(default=3, ge=1, le=12)
    department: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=500)
    is_active: bool = True


class CourseCreatePayload(BaseModel):
    subject: str = Field(min_length=2, max_length=160)
    subject_code: str | None = Field(default=None, max_length=40)
    lecturer_code: str = Field(pattern=LECTURER_CODE_PATTERN)
    class_name: str = Field(min_length=2, max_length=80)
    sessions_required: int = Field(default=12, ge=1, le=90)
    room_type: Literal["STANDARD", "LAB", "PROJECTOR"] = "STANDARD"
    semester: str = Field(min_length=2, max_length=40)
    student_codes: list[str] = Field(default_factory=list)
    description: str | None = Field(default=None, max_length=500)


class CourseUpdatePayload(BaseModel):
    subject: str | None = Field(default=None, min_length=2, max_length=160)
    subject_code: str | None = Field(default=None, max_length=40)
    lecturer_code: str | None = Field(default=None, pattern=LECTURER_CODE_PATTERN)
    class_name: str | None = Field(default=None, max_length=80)
    sessions_required: int | None = Field(default=None, ge=1, le=90)
    room_type: Literal["STANDARD", "LAB", "PROJECTOR"] | None = None
    description: str | None = Field(default=None, max_length=500)


class ManualScheduleCreatePayload(BaseModel):
    course_id: int
    session_date: date
    shift: int = Field(ge=1, le=4)
    room: str = Field(min_length=2, max_length=40)
    session_type: Literal["REGULAR", "MAKEUP"] = "REGULAR"
    note: str | None = Field(default=None, max_length=500)


class ManualScheduleUpdatePayload(BaseModel):
    session_date: date | None = None
    shift: int | None = Field(default=None, ge=1, le=4)
    room: str | None = Field(default=None, min_length=2, max_length=40)
    session_status: Literal["SCHEDULED", "OPEN", "COMPLETED", "CANCELLED", "RESCHEDULED"] | None = None
    session_type: Literal["REGULAR", "MAKEUP"] | None = None
    note: str | None = Field(default=None, max_length=500)


class AttendanceAdjustmentPayload(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class AttendanceStatusPayload(AttendanceAdjustmentPayload):
    status: Literal["PRESENT", "ABSENT", "LATE", "EXCUSED", "PENDING", "REVIEW"]


class SessionUpdatePayload(BaseModel):
    session_status: Literal["SCHEDULED", "OPEN", "COMPLETED", "CANCELLED", "RESCHEDULED"] | None = None
    session_date: date | None = None
    shift: int | None = Field(default=None, ge=1, le=4)
    start_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    room: str | None = Field(default=None, min_length=1, max_length=40)
    reason: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def validate_times(self):
        if self.start_time and self.end_time and time.fromisoformat(self.end_time) <= time.fromisoformat(self.start_time):
            raise ValueError("Giờ kết thúc phải sau giờ bắt đầu")
        return self


class MakeupSessionPayload(BaseModel):
    session_date: date
    shift: int = Field(ge=1, le=4)
    room: str = Field(min_length=2, max_length=40)
    note: str = Field(min_length=3, max_length=500)


class LateRequestPayload(BaseModel):
    schedule_id: int
    requested_minutes: int = Field(ge=5, le=120)
    reason: str = Field(min_length=5, max_length=1000)
    proof_image: str = Field(min_length=20)


class RestoreRequestPayload(BaseModel):
    schedule_id: int
    reason: str = Field(min_length=5, max_length=1000)
    proof_image: str | None = None


class RequestReviewPayload(BaseModel):
    status: Literal["APPROVED", "REJECTED"]
    review_note: str | None = Field(default=None, max_length=500)
    restore_status: Literal["PRESENT", "LATE", "EXCUSED"] = "EXCUSED"


class GradeItemPayload(BaseModel):
    student_id: int
    attendance_score: float | None = Field(default=None, ge=0, le=10)
    process_score: float | None = Field(default=None, ge=0, le=10)
    midterm_score: float | None = Field(default=None, ge=0, le=10)
    final_score: float | None = Field(default=None, ge=0, le=10)
    note: str | None = Field(default=None, max_length=500)


class BulkGradePayload(BaseModel):
    items: list[GradeItemPayload] = Field(min_length=1)


class ExamSchedulePayload(BaseModel):
    course_id: int
    exam_type: Literal["MIDTERM", "FINAL", "PRACTICAL", "RETAKE"] = "FINAL"
    exam_date: date
    start_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    room: str = Field(min_length=2, max_length=40)
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_times(self):
        if time.fromisoformat(self.end_time) <= time.fromisoformat(self.start_time):
            raise ValueError("Giờ kết thúc thi phải sau giờ bắt đầu")
        return self


class PlatformIssueCreatePayload(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    category: Literal["SCHEDULE", "ATTENDANCE", "FACE_ID", "ACCOUNT", "GRADE", "OTHER"] = "OTHER"
    description: str = Field(min_length=5, max_length=2000)
    priority: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"


class PlatformIssueUpdatePayload(BaseModel):
    status: Literal["OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED"]
    admin_response: str | None = Field(default=None, max_length=1000)
