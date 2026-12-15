from datetime import date, datetime, time
from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    Time,
    Unicode,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class User(Base):
    __tablename__ = "fpc_users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(Unicode(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), index=True)  # ADMIN / LECTURER / STUDENT
    class_name: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class UserProfile(Base):
    __tablename__ = "fpc_user_profiles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), unique=True, index=True)
    student_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lecturer_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    department: Mapped[str | None] = mapped_column(Unicode(160), nullable=True)
    gender: Mapped[str | None] = mapped_column(Unicode(20), nullable=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    birth_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    faculty: Mapped[str | None] = mapped_column(Unicode(160), nullable=True)
    class_name: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    major_class_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    major_class_name: Mapped[str | None] = mapped_column(Unicode(160), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class FaceProfile(Base):
    __tablename__ = "fpc_face_profiles"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), unique=True)
    embedding_encrypted: Mapped[bytes] = mapped_column(LargeBinary)
    model_name: Mapped[str] = mapped_column(String(80), default="buffalo_l")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Room(Base):
    __tablename__ = "fpc_rooms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    room_type: Mapped[str] = mapped_column(String(40), default="STANDARD", index=True)  # STANDARD / LAB / PROJECTOR
    capacity: Mapped[int] = mapped_column(Integer, default=40)
    building: Mapped[str | None] = mapped_column(Unicode(80), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class SubjectCatalog(Base):
    __tablename__ = "fpc_subjects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(Unicode(160))
    default_sessions: Mapped[int] = mapped_column(Integer, default=12)
    default_room_type: Mapped[str] = mapped_column(String(40), default="STANDARD")
    credits: Mapped[int] = mapped_column(Integer, default=3)
    department: Mapped[str | None] = mapped_column(Unicode(160), nullable=True)
    description: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Course(Base):
    __tablename__ = "fpc_courses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject: Mapped[str] = mapped_column(Unicode(160))
    subject_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    lecturer_name: Mapped[str] = mapped_column(Unicode(160))
    lecturer_id: Mapped[int | None] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), nullable=True)
    class_name: Mapped[str] = mapped_column(String(80), index=True)
    sessions_required: Mapped[int] = mapped_column(Integer)
    duration_slots: Mapped[int] = mapped_column(Integer, default=2)
    students_count: Mapped[int] = mapped_column(Integer, default=0)
    room_type: Mapped[str] = mapped_column(String(40), default="STANDARD")
    semester: Mapped[str] = mapped_column(String(40), index=True)
    description: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)


class CourseEnrollment(Base):
    __tablename__ = "fpc_course_enrollments"
    __table_args__ = (UniqueConstraint("course_id", "user_id", name="uq_fpc_course_enrollment_course_user"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("fpc_courses.id", ondelete="NO ACTION"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)


class Schedule(Base):
    __tablename__ = "fpc_schedules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("fpc_courses.id", ondelete="NO ACTION"), index=True)
    day: Mapped[str] = mapped_column(String(10))
    start_slot: Mapped[int] = mapped_column(Integer)
    duration_slots: Mapped[int] = mapped_column(Integer)
    shift: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 1..4 (2h each)
    room: Mapped[str] = mapped_column(String(40))
    semester: Mapped[str] = mapped_column(String(40), index=True)
    session_no: Mapped[int] = mapped_column(Integer, default=1)
    session_status: Mapped[str] = mapped_column(String(20), default="SCHEDULED", index=True)
    session_type: Mapped[str] = mapped_column(String(20), default="REGULAR")  # REGULAR / MAKEUP
    session_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    note: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)


class Attendance(Base):
    __tablename__ = "fpc_attendance"
    __table_args__ = (UniqueConstraint("user_id", "schedule_id", name="uq_fpc_attendance_student_schedule"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("fpc_schedules.id", ondelete="NO ACTION"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="PRESENT")  # PRESENT / LATE / ABSENT / EXCUSED
    confidence: Mapped[float] = mapped_column(Float, default=0)
    late_minutes: Mapped[int] = mapped_column(Integer, default=0)
    checked_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AttendanceEvidence(Base):
    __tablename__ = "fpc_attendance_evidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attendance_id: Mapped[int] = mapped_column(ForeignKey("fpc_attendance.id", ondelete="CASCADE"), unique=True, index=True)
    method: Mapped[str] = mapped_column(String(20), default="FACE")
    image_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class AttendanceAdjustment(Base):
    __tablename__ = "fpc_attendance_adjustments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(Integer, index=True)
    schedule_id: Mapped[int] = mapped_column(Integer, index=True)
    actor_user_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)
    action: Mapped[str] = mapped_column(String(30))
    old_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    new_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    reason: Mapped[str] = mapped_column(Unicode(500))
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class AttendanceRequest(Base):
    __tablename__ = "fpc_attendance_requests"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("fpc_courses.id", ondelete="NO ACTION"), index=True)
    schedule_id: Mapped[int] = mapped_column(ForeignKey("fpc_schedules.id", ondelete="NO ACTION"), index=True)
    request_type: Mapped[str] = mapped_column(String(30), index=True)  # LATE_PERMISSION / RESTORE_ATTENDANCE
    requested_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reason: Mapped[str] = mapped_column(Unicode(1000))
    proof_image: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)  # PENDING / APPROVED / REJECTED
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class Grade(Base):
    __tablename__ = "fpc_grades"
    __table_args__ = (UniqueConstraint("course_id", "student_id", name="uq_fpc_grade_course_student"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("fpc_courses.id", ondelete="NO ACTION"), index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)
    attendance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    process_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    midterm_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    final_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    letter_grade: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="IN_PROGRESS")  # IN_PROGRESS / PASSED / FAILED
    note: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ExamSchedule(Base):
    __tablename__ = "fpc_exam_schedules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("fpc_courses.id", ondelete="NO ACTION"), index=True)
    exam_type: Mapped[str] = mapped_column(String(30), default="FINAL")  # MIDTERM / FINAL / PRACTICAL / RETAKE
    exam_date: Mapped[date] = mapped_column(Date, index=True)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    room: Mapped[str] = mapped_column(String(40))
    note: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class PlatformIssue(Base):
    __tablename__ = "fpc_platform_issues"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)
    title: Mapped[str] = mapped_column(Unicode(200))
    category: Mapped[str] = mapped_column(String(40), default="OTHER")
    description: Mapped[str] = mapped_column(Unicode(2000))
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM")  # LOW / MEDIUM / HIGH
    status: Mapped[str] = mapped_column(String(20), default="OPEN", index=True)  # OPEN / IN_PROGRESS / RESOLVED / CLOSED
    admin_response: Mapped[str | None] = mapped_column(Unicode(1000), nullable=True)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class Notification(Base):
    __tablename__ = "fpc_notifications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)
    title: Mapped[str] = mapped_column(Unicode(160))
    message: Mapped[str] = mapped_column(Unicode(500))
    category: Mapped[str] = mapped_column(String(30), default="GENERAL")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class Semester(Base):
    __tablename__ = "fpc_semesters"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)


class SchoolClass(Base):
    __tablename__ = "fpc_classes"
    __table_args__ = (UniqueConstraint("class_code", "semester", name="uq_fpc_class_semester"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    class_code: Mapped[str] = mapped_column(String(80), index=True)
    name: Mapped[str] = mapped_column(Unicode(160))
    department: Mapped[str | None] = mapped_column(Unicode(160), nullable=True)
    semester: Mapped[str] = mapped_column(String(40), index=True)


class ClassMember(Base):
    __tablename__ = "fpc_class_members"
    __table_args__ = (UniqueConstraint("class_id", "user_id", name="uq_fpc_class_member"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    class_id: Mapped[int] = mapped_column(ForeignKey("fpc_classes.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)


class MajorClass(Base):
    __tablename__ = "fpc_major_classes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    class_code: Mapped[str] = mapped_column(String(40), unique=True, index=True)  # ID lớp chuyên ngành (VD: SE1801)
    name: Mapped[str] = mapped_column(Unicode(160))  # Tên lớp chuyên ngành (VD: Kỹ thuật phần mềm K18-01)
    department: Mapped[str | None] = mapped_column(Unicode(160), nullable=True)
    description: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MajorClassMember(Base):
    __tablename__ = "fpc_major_class_members"
    __table_args__ = (UniqueConstraint("major_class_id", "user_id", name="uq_fpc_major_class_member"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    major_class_id: Mapped[int] = mapped_column(ForeignKey("fpc_major_classes.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("fpc_users.id", ondelete="NO ACTION"), index=True)
