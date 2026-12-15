import csv
import io
import re
from datetime import date, datetime, timedelta
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.security import hash_password, require_roles
from app.db.session import get_db
from app.models.entities import (
    Attendance,
    AttendanceAdjustment,
    AttendanceEvidence,
    AttendanceRequest,
    ClassMember,
    Course,
    CourseEnrollment,
    ExamSchedule,
    FaceProfile,
    Grade,
    MajorClass,
    MajorClassMember,
    Notification,
    PlatformIssue,
    Room,
    Schedule,
    SchoolClass,
    Semester,
    SubjectCatalog,
    User,
    UserProfile,
)
from app.schemas.common import (
    CourseCreatePayload,
    CourseUpdatePayload,
    MajorClassMemberAddPayload,
    MajorClassMemberUpdatePayload,
    MajorClassPayload,
    ManualScheduleCreatePayload,
    ManualScheduleUpdatePayload,
    RoomPayload,
    SchoolClassPayload,
    SemesterPayload,
    SubjectPayload,
    UserCreate,
    UserUpdate,
)
from app.services.scheduler import DAY_NAMES, SHIFTS, SessionRequest, read_csv, solve_schedule

router = APIRouter(prefix="/admin", tags=["Admin"], dependencies=[Depends(require_roles("ADMIN"))])


def serialize(u: User, profile: UserProfile | None = None, face_enrolled: bool = False):
    return {
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role,
        "is_approved": u.is_approved,
        "is_active": u.is_active,
        "class_name": ((profile.major_class_code or profile.class_name) if profile else u.class_name),
        "major_class_code": profile.major_class_code if profile else None,
        "major_class_name": profile.major_class_name if profile else None,
        "student_code": profile.student_code if profile else None,
        "lecturer_code": profile.lecturer_code if profile else None,
        "department": profile.department if profile else None,
        "faculty": profile.faculty if profile else None,
        "gender": profile.gender if profile else None,
        "birth_date": profile.birth_date.isoformat() if profile and profile.birth_date else None,
        "age": profile.age if profile else None,
        "verification_status": profile.verification_status if profile else None,
        "face_enrolled": face_enrolled,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


def _calc_age(birth_date: date | None) -> int | None:
    if not birth_date:
        return None
    return date.today().year - birth_date.year - (
        (date.today().month, date.today().day) < (birth_date.month, birth_date.day)
    )


def _sync_student_major_class(
    db: Session,
    user: User,
    profile: UserProfile | None,
    major_class_code: str | None,
    major_class_name: str | None = None,
):
    if user.role != "STUDENT" or not profile:
        return
    code = (major_class_code or "").strip().upper() or None
    if not code:
        return
    mc = db.query(MajorClass).filter_by(class_code=code).first()
    if not mc and major_class_name:
        mc = MajorClass(
            class_code=code,
            name=major_class_name.strip(),
            department=profile.department,
        )
        db.add(mc)
        db.flush()
    profile.major_class_code = code
    profile.major_class_name = mc.name if mc else (major_class_name.strip() if major_class_name else profile.major_class_name)
    profile.class_name = code
    user.class_name = code
    if mc:
        db.query(MajorClassMember).filter(
            MajorClassMember.user_id == user.id,
            MajorClassMember.major_class_id != mc.id,
        ).delete(synchronize_session=False)
        if not db.query(MajorClassMember).filter_by(major_class_id=mc.id, user_id=user.id).first():
            db.add(MajorClassMember(major_class_id=mc.id, user_id=user.id))


def _check_schedule_conflict(
    db: Session,
    course: Course,
    session_date: date,
    shift: int,
    room: str,
    exclude_schedule_id: int | None = None,
):
    if session_date.weekday() == 6:
        raise HTTPException(422, "Chủ nhật là ngày nghỉ, không thể xếp lịch học vào Chủ nhật")

    q = db.query(Schedule, Course).join(Course, Course.id == Schedule.course_id).filter(
        Schedule.session_date == session_date,
        Schedule.shift == shift,
        Schedule.session_status != "CANCELLED",
    )
    if exclude_schedule_id is not None:
        q = q.filter(Schedule.id != exclude_schedule_id)

    same_slot = q.all()
    if not same_slot:
        return

    target_students = {
        uid for (uid,) in db.query(CourseEnrollment.user_id).filter_by(course_id=course.id).all()
    }

    for sched, other_course in same_slot:
        if sched.room.upper() == room.upper():
            raise HTTPException(409, f"Phòng {room} đã có lớp {other_course.subject} ({other_course.class_name}) vào ngày {session_date} Ca {shift}")
        if course.lecturer_id and other_course.lecturer_id == course.lecturer_id:
            raise HTTPException(409, f"Giảng viên {course.lecturer_name} bị trùng lịch dạy {other_course.subject} vào ngày {session_date} Ca {shift}")
        if target_students:
            other_students = {
                uid for (uid,) in db.query(CourseEnrollment.user_id).filter_by(course_id=other_course.id).all()
            }
            overlap = target_students & other_students
            if overlap:
                raise HTTPException(409, f"Có {len(overlap)} sinh viên bị trùng lịch học môn {other_course.subject} vào ngày {session_date} Ca {shift}")


# ============================================================
# USERS CRUD & APPROVAL
# ============================================================

@router.get("/users")
def list_users(
    status: str | None = Query(None),
    role: str | None = Query(None),
    q: str | None = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(User, UserProfile).outerjoin(UserProfile, UserProfile.user_id == User.id)
    if status == "pending":
        query = query.filter(User.is_approved == False, User.is_active == True)  # noqa: E712
    elif status == "locked":
        query = query.filter(User.is_active == False)  # noqa: E712
    if role:
        query = query.filter(User.role == role.upper())
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                User.username.ilike(like),
                UserProfile.student_code.ilike(like),
                UserProfile.lecturer_code.ilike(like),
            )
        )
    enrolled_ids = {uid for (uid,) in db.query(FaceProfile.user_id).all()}
    return [serialize(user, profile, user.id in enrolled_ids) for user, profile in query.order_by(User.id.desc()).all()]


@router.post("/users")
def create_user(data: UserCreate, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    code = (data.student_code or data.lecturer_code or "").strip().upper() or None
    username = (data.username or code or email.split("@")[0]).strip()

    if data.role == "STUDENT" and not data.student_code:
        raise HTTPException(422, "Sinh viên cần nhập mã SV0001 trở đi")
    if data.role == "LECTURER" and not data.lecturer_code:
        raise HTTPException(422, "Giảng viên cần nhập mã GV001 trở đi")

    if db.query(User).filter(or_(User.username == username, User.email == email)).first():
        raise HTTPException(409, "Gmail hoặc tên đăng nhập đã tồn tại")
    if code and db.query(UserProfile).filter(
        or_(UserProfile.student_code == code, UserProfile.lecturer_code == code)
    ).first():
        raise HTTPException(409, f"Mã số {code} đã tồn tại")

    u = User(
        username=username,
        email=email,
        full_name=data.full_name.strip(),
        password_hash=hash_password(data.password),
        role=data.role,
        is_approved=data.is_approved,
        is_active=True,
        class_name=data.class_name,
    )
    db.add(u)
    db.flush()

    profile = None
    if data.role in {"STUDENT", "LECTURER"}:
        major_code = (data.major_class_code or data.class_name or "").strip().upper() or None
        profile = UserProfile(
            user_id=u.id,
            student_code=data.student_code,
            lecturer_code=data.lecturer_code,
            department=data.department,
            faculty=data.faculty,
            class_name=major_code if data.role == "STUDENT" else data.class_name,
            major_class_code=major_code if data.role == "STUDENT" else None,
            major_class_name=data.major_class_name if data.role == "STUDENT" else None,
            gender=data.gender,
            birth_date=data.birth_date,
            age=_calc_age(data.birth_date),
            verification_status="VERIFIED" if data.is_approved else "PENDING",
        )
        db.add(profile)
        db.flush()
        if data.role == "STUDENT" and major_code:
            _sync_student_major_class(db, u, profile, major_code, data.major_class_name)
    db.commit()
    db.refresh(u)
    return serialize(u, profile)


@router.put("/users/{user_id}")
def update_user(user_id: int, data: UserUpdate, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Không tìm thấy tài khoản")

    values = data.model_dump(exclude_unset=True)
    if "email" in values and values["email"]:
        new_email = values["email"].strip().lower()
        if db.query(User).filter(User.email == new_email, User.id != u.id).first():
            raise HTTPException(409, "Gmail này đã được tài khoản khác sử dụng")
        u.email = new_email
    if "full_name" in values and values["full_name"]:
        u.full_name = values["full_name"].strip()
    if "role" in values and values["role"]:
        u.role = values["role"]
    if "is_active" in values and values["is_active"] is not None:
        u.is_active = values["is_active"]
    if "is_approved" in values and values["is_approved"] is not None:
        u.is_approved = values["is_approved"]
    if "class_name" in values:
        u.class_name = values["class_name"]
    if "password" in values and values["password"]:
        u.password_hash = hash_password(values["password"])

    profile = db.query(UserProfile).filter_by(user_id=u.id).first()
    if u.role in {"STUDENT", "LECTURER"}:
        if not profile:
            profile = UserProfile(user_id=u.id, verification_status="VERIFIED" if u.is_approved else "PENDING")
            db.add(profile)
        for code_field in ("student_code", "lecturer_code"):
            if code_field in values and values[code_field]:
                code_val = values[code_field].strip().upper()
                if db.query(UserProfile).filter(
                    or_(UserProfile.student_code == code_val, UserProfile.lecturer_code == code_val),
                    UserProfile.user_id != u.id,
                ).first():
                    raise HTTPException(409, f"Mã số {code_val} đã được sử dụng")
                setattr(profile, code_field, code_val)
        for pfield in ("department", "faculty", "gender", "class_name", "major_class_code", "major_class_name", "birth_date"):
            if pfield in values:
                setattr(profile, pfield, values[pfield])
        if "birth_date" in values:
            profile.age = _calc_age(values["birth_date"])
        if u.role == "STUDENT" and ("major_class_code" in values or "class_name" in values):
            _sync_student_major_class(
                db, u, profile,
                values.get("major_class_code") or values.get("class_name"),
                values.get("major_class_name"),
            )
        if u.is_approved and profile.verification_status in {"PENDING", "INCOMPLETE"}:
            profile.verification_status = "VERIFIED"
        profile.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(u)
    return serialize(u, profile)


@router.delete("/users/{user_id}")
def delete_or_deactivate_user(user_id: int, permanent: bool = Query(False), db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Không tìm thấy tài khoản")
    if u.role == "ADMIN":
        raise HTTPException(400, "Không thể khóa hoặc xóa tài khoản Admin")

    if permanent:
        # Remove/nullify all FK references to fpc_users in dependency order
        att_ids = [aid for (aid,) in db.query(Attendance.id).filter_by(user_id=u.id).all()]
        if att_ids:
            db.query(AttendanceEvidence).filter(AttendanceEvidence.attendance_id.in_(att_ids)).delete(synchronize_session=False)
        db.query(AttendanceEvidence).filter_by(actor_user_id=u.id).update({AttendanceEvidence.actor_user_id: None}, synchronize_session=False)
        db.query(Attendance).filter_by(user_id=u.id).delete(synchronize_session=False)
        db.query(AttendanceAdjustment).filter(
            (AttendanceAdjustment.student_id == u.id) | (AttendanceAdjustment.actor_user_id == u.id)
        ).delete(synchronize_session=False)
        db.query(AttendanceRequest).filter_by(reviewed_by=u.id).update({AttendanceRequest.reviewed_by: None}, synchronize_session=False)
        db.query(AttendanceRequest).filter_by(student_id=u.id).delete(synchronize_session=False)
        db.query(Grade).filter_by(updated_by=u.id).update({Grade.updated_by: None}, synchronize_session=False)
        db.query(Grade).filter_by(student_id=u.id).delete(synchronize_session=False)
        db.query(ExamSchedule).filter_by(created_by=u.id).update({ExamSchedule.created_by: None}, synchronize_session=False)
        db.query(PlatformIssue).filter_by(resolved_by=u.id).update({PlatformIssue.resolved_by: None}, synchronize_session=False)
        db.query(PlatformIssue).filter_by(reporter_id=u.id).delete(synchronize_session=False)
        db.query(Course).filter_by(lecturer_id=u.id).update({Course.lecturer_id: None}, synchronize_session=False)

        enrolled_course_ids = [cid for (cid,) in db.query(CourseEnrollment.course_id).filter_by(user_id=u.id).all()]
        db.query(CourseEnrollment).filter_by(user_id=u.id).delete(synchronize_session=False)
        for cid in enrolled_course_ids:
            c = db.get(Course, cid)
            if c:
                c.students_count = max(0, (c.students_count or 1) - 1)

        db.query(ClassMember).filter_by(user_id=u.id).delete(synchronize_session=False)
        db.query(MajorClassMember).filter_by(user_id=u.id).delete(synchronize_session=False)
        db.query(FaceProfile).filter_by(user_id=u.id).delete(synchronize_session=False)
        db.query(Notification).filter_by(user_id=u.id).delete(synchronize_session=False)
        db.query(UserProfile).filter_by(user_id=u.id).delete(synchronize_session=False)
        db.delete(u)
        db.commit()
        return {"message": f"Đã xóa vĩnh viễn tài khoản {u.full_name} ({u.email})"}

    u.is_active = False
    db.commit()
    return {"message": "Đã khóa tài khoản; dữ liệu lịch sử được giữ nguyên"}


@router.post("/users/{user_id}/approve")
def approve_user(user_id: int, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Không tìm thấy tài khoản")
    u.is_approved = True
    u.is_active = True
    profile = db.query(UserProfile).filter_by(user_id=u.id).first()
    if profile:
        profile.verification_status = "VERIFIED"
        profile.updated_at = datetime.utcnow()
        if u.role == "STUDENT" and (profile.major_class_code or profile.class_name):
            _sync_student_major_class(db, u, profile, profile.major_class_code or profile.class_name, profile.major_class_name)
    db.add(Notification(
        user_id=u.id,
        title="Tài khoản đã được phê duyệt",
        message="Tài khoản của bạn đã được Admin duyệt. Hãy đăng nhập bằng Gmail và xác thực khuôn mặt trong Hồ sơ.",
        category="ACCOUNT",
    ))
    db.commit()
    return serialize(u, profile)


@router.post("/users/{user_id}/reject")
def reject_user(user_id: int, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "Không tìm thấy tài khoản")
    if u.is_approved:
        raise HTTPException(400, "Tài khoản đã được duyệt; hãy dùng chức năng khóa tài khoản")
    db.query(Notification).filter_by(user_id=u.id).delete(synchronize_session=False)
    db.query(UserProfile).filter_by(user_id=u.id).delete(synchronize_session=False)
    db.delete(u)
    db.commit()
    return {"message": "Đã từ chối và xóa yêu cầu đăng ký"}


@router.post("/users/bulk-import")
async def bulk_import_users(file: UploadFile = File(...), db: Session = Depends(get_db)):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Chỉ chấp nhận file CSV")
    raw = await file.read()
    if len(raw) > 2_000_000:
        raise HTTPException(413, "File CSV vượt quá 2 MB")
    try:
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        headers = {header.strip().lower() for header in (reader.fieldnames or []) if header}
        major_code_aliases = {
            "major_class_code", "ma_lop_chuyen_nganh", "mã lớp chuyên ngành",
            "ma lop chuyen nganh", "id_lop_chuyen_nganh", "id lớp chuyên ngành", "class_name",
        }
        major_name_aliases = {"major_class_name", "ten_lop_chuyen_nganh", "tên lớp chuyên ngành"}
        required = {"role", "email", "full_name"}
        if not required.issubset(headers) or not (headers & major_code_aliases):
            raise ValueError(
                "CSV cần tối thiểu các cột: role, email, full_name, student_code/lecturer_code, major_class_code (mã lớp chuyên ngành)"
            )
        rows = []
        for row_number, raw_row in enumerate(reader, start=2):
            row = {(key or "").strip().lower(): (value or "").strip() for key, value in raw_row.items()}
            if not any(row.values()):
                continue
            role = row.get("role", "").upper()
            email = row.get("email", "").lower()
            full_name = row.get("full_name", "")
            student_code = row.get("student_code", "").upper() or None
            lecturer_code = row.get("lecturer_code", "").upper() or None
            username = row.get("username", "").strip() or student_code or lecturer_code or ""
            department = row.get("department", "").strip() or "Công nghệ thông tin"
            gender = row.get("gender", "").strip() or "Khác"
            major_class_code = next(
                (row[k].strip().upper() for k in major_code_aliases if row.get(k, "").strip()),
                None,
            )
            major_class_name = next(
                (row[k].strip() for k in major_name_aliases if row.get(k, "").strip()),
                None,
            )
            if role not in {"STUDENT", "LECTURER"} or len(full_name) < 2 or len(full_name) > 160:
                raise ValueError(f"Vai trò hoặc họ tên không hợp lệ ở dòng {row_number}")
            if role == "STUDENT":
                valid_code = bool(student_code and re.fullmatch(r"SV\d{4,}", student_code) and not lecturer_code)
                if not major_class_code:
                    raise ValueError(f"Dòng {row_number}: sinh viên cần nhập mã lớp chuyên ngành (major_class_code)")
            else:
                valid_code = bool(lecturer_code and re.fullmatch(r"GV\d{3,}", lecturer_code) and not student_code)
            if not valid_code or len(email) > 255 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
                raise ValueError(f"Mã số (SV0001+/GV001+) hoặc Gmail không hợp lệ ở dòng {row_number}")
            rows.append({
                "role": role,
                "username": username,
                "email": email,
                "full_name": full_name,
                "student_code": student_code,
                "lecturer_code": lecturer_code,
                "department": department,
                "gender": gender,
                "major_class_code": major_class_code,
                "major_class_name": major_class_name,
            })
        if not rows or len(rows) > 1000:
            raise ValueError("CSV cần chứa từ 1 đến 1000 tài khoản")
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        raise HTTPException(422, str(exc))

    for field in ("username", "email"):
        values = [row[field] for row in rows]
        if len(values) != len(set(values)):
            raise HTTPException(409, f"Trùng {field} trong file CSV")

    usernames = [row["username"] for row in rows]
    emails = [row["email"] for row in rows]
    existing_users = db.query(User).filter(or_(User.username.in_(usernames), User.email.in_(emails))).all()
    if existing_users:
        conflicts = sorted({u.email for u in existing_users})
        raise HTTPException(409, "Tài khoản đã tồn tại: " + ", ".join(conflicts[:15]))

    codes = [row["student_code"] or row["lecturer_code"] for row in rows]
    if db.query(UserProfile).filter(
        or_(UserProfile.student_code.in_(codes), UserProfile.lecturer_code.in_(codes))
    ).first():
        raise HTTPException(409, "Một hoặc nhiều mã SV/GV đã tồn tại trong hệ thống")

    try:
        for row in rows:
            code = row["student_code"] or row["lecturer_code"]
            user = User(
                username=row["username"],
                email=row["email"],
                full_name=row["full_name"],
                password_hash=hash_password(code + "123456"),
                role=row["role"],
                is_approved=True,
                is_active=True,
            )
            db.add(user)
            db.flush()
            profile = UserProfile(
                user_id=user.id,
                student_code=row["student_code"],
                lecturer_code=row["lecturer_code"],
                department=row["department"],
                gender=row["gender"],
                age=20 if row["role"] == "STUDENT" else 30,
                major_class_code=row["major_class_code"] if row["role"] == "STUDENT" else None,
                major_class_name=row["major_class_name"] if row["role"] == "STUDENT" else None,
                class_name=row["major_class_code"] if row["role"] == "STUDENT" else None,
                verification_status="VERIFIED",
            )
            db.add(profile)
            db.flush()
            if row["role"] == "STUDENT" and row["major_class_code"]:
                _sync_student_major_class(
                    db,
                    user,
                    profile,
                    row["major_class_code"],
                    row["major_class_name"] or f"Lớp {row['major_class_code']}",
                )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "created": len(rows),
        "students": sum(r["role"] == "STUDENT" for r in rows),
        "lecturers": sum(r["role"] == "LECTURER" for r in rows),
        "password_rule": "Mã số (SV/GV) + 123456",
    }


# ============================================================
# ROOMS (P001+) & SUBJECTS CATALOG
# ============================================================

@router.get("/rooms")
def list_rooms(db: Session = Depends(get_db)):
    return [
        {
            "id": r.id,
            "room_code": r.room_code,
            "room_type": r.room_type,
            "capacity": r.capacity,
            "building": r.building,
            "is_active": r.is_active,
        }
        for r in db.query(Room).order_by(Room.room_code).all()
    ]


@router.post("/rooms")
def create_room(data: RoomPayload, db: Session = Depends(get_db)):
    code = data.room_code.upper()
    if db.query(Room).filter_by(room_code=code).first():
        raise HTTPException(409, f"Phòng {code} đã tồn tại")
    room = Room(
        room_code=code,
        room_type=data.room_type,
        capacity=data.capacity,
        building=data.building,
        is_active=data.is_active,
    )
    db.add(room)
    db.commit()
    db.refresh(room)
    return {"id": room.id, "room_code": room.room_code, "room_type": room.room_type, "capacity": room.capacity, "building": room.building, "is_active": room.is_active}


@router.put("/rooms/{room_id}")
def update_room(room_id: int, data: RoomPayload, db: Session = Depends(get_db)):
    room = db.get(Room, room_id)
    if not room:
        raise HTTPException(404, "Không tìm thấy phòng")
    code = data.room_code.upper()
    if db.query(Room).filter(Room.room_code == code, Room.id != room_id).first():
        raise HTTPException(409, f"Mã phòng {code} đã tồn tại")
    room.room_code = code
    room.room_type = data.room_type
    room.capacity = data.capacity
    room.building = data.building
    room.is_active = data.is_active
    db.commit()
    return {"id": room.id, "room_code": room.room_code, "room_type": room.room_type, "capacity": room.capacity, "building": room.building, "is_active": room.is_active}


@router.delete("/rooms/{room_id}")
def delete_room(room_id: int, db: Session = Depends(get_db)):
    room = db.get(Room, room_id)
    if not room:
        raise HTTPException(404, "Không tìm thấy phòng")
    if db.query(Schedule).filter_by(room=room.room_code).first():
        room.is_active = False
        db.commit()
        return {"message": "Phòng đang có lịch sử dụng nên được tạm ngưng hoạt động"}
    db.delete(room)
    db.commit()
    return {"message": "Đã xóa phòng học"}


@router.get("/subjects")
def list_subjects(db: Session = Depends(get_db)):
    return [
        {
            "id": s.id,
            "subject_code": s.subject_code,
            "name": s.name,
            "default_sessions": s.default_sessions,
            "default_room_type": s.default_room_type,
            "credits": s.credits,
            "department": s.department,
            "description": s.description,
            "is_active": s.is_active,
        }
        for s in db.query(SubjectCatalog).order_by(SubjectCatalog.subject_code).all()
    ]


@router.post("/subjects")
def create_subject(data: SubjectPayload, db: Session = Depends(get_db)):
    code = data.subject_code.strip().upper()
    if db.query(SubjectCatalog).filter_by(subject_code=code).first():
        raise HTTPException(409, f"Mã môn {code} đã tồn tại")
    item = SubjectCatalog(
        subject_code=code,
        name=data.name.strip(),
        default_sessions=data.default_sessions,
        default_room_type=data.default_room_type,
        credits=data.credits,
        department=data.department,
        description=data.description,
        is_active=data.is_active,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "subject_code": item.subject_code, "name": item.name, "default_sessions": item.default_sessions, "default_room_type": item.default_room_type, "credits": item.credits, "department": item.department, "description": item.description, "is_active": item.is_active}


@router.put("/subjects/{subject_id}")
def update_subject(subject_id: int, data: SubjectPayload, db: Session = Depends(get_db)):
    item = db.get(SubjectCatalog, subject_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy môn học")
    code = data.subject_code.strip().upper()
    if db.query(SubjectCatalog).filter(SubjectCatalog.subject_code == code, SubjectCatalog.id != subject_id).first():
        raise HTTPException(409, f"Mã môn {code} đã tồn tại")
    item.subject_code = code
    item.name = data.name.strip()
    item.default_sessions = data.default_sessions
    item.default_room_type = data.default_room_type
    item.credits = data.credits
    item.department = data.department
    item.description = data.description
    item.is_active = data.is_active
    db.commit()
    return {"message": "Đã cập nhật môn học", "id": item.id}


@router.delete("/subjects/{subject_id}")
def delete_subject(subject_id: int, db: Session = Depends(get_db)):
    item = db.get(SubjectCatalog, subject_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy môn học")
    db.delete(item)
    db.commit()
    return {"message": "Đã xóa môn học khỏi danh mục"}


# ============================================================
# SEMESTERS, CLASSES & COURSES
# ============================================================

@router.get("/semesters")
def list_semesters(db: Session = Depends(get_db)):
    return [
        {
            "id": item.id,
            "code": item.code,
            "start_date": item.start_date.isoformat() if item.start_date else None,
            "end_date": item.end_date.isoformat() if item.end_date else None,
            "is_active": item.is_active,
        }
        for item in db.query(Semester).order_by(Semester.code.desc()).all()
    ]


@router.post("/semesters")
def create_semester(data: SemesterPayload, db: Session = Depends(get_db)):
    if db.query(Semester).filter_by(code=data.code).first():
        raise HTTPException(409, "Mã học kỳ đã tồn tại")
    if data.is_active:
        db.query(Semester).update({Semester.is_active: False})
    item = Semester(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "code": item.code,
        "start_date": item.start_date.isoformat() if item.start_date else None,
        "end_date": item.end_date.isoformat() if item.end_date else None,
        "is_active": item.is_active,
    }


@router.put("/semesters/{semester_id}")
def update_semester(semester_id: int, data: SemesterPayload, db: Session = Depends(get_db)):
    item = db.get(Semester, semester_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy học kỳ")
    if data.is_active:
        db.query(Semester).update({Semester.is_active: False})
    item.code = data.code
    item.start_date = data.start_date
    item.end_date = data.end_date
    item.is_active = data.is_active
    db.commit()
    return {"message": "Đã cập nhật học kỳ", "id": item.id}


@router.get("/classes")
def list_classes(semester: str | None = Query(None), db: Session = Depends(get_db)):
    query = db.query(SchoolClass)
    if semester:
        query = query.filter(SchoolClass.semester == semester)
    classes = query.order_by(SchoolClass.semester.desc(), SchoolClass.class_code).all()
    return [
        {
            "id": item.id,
            "class_code": item.class_code,
            "name": item.name,
            "department": item.department,
            "semester": item.semester,
            "student_count": db.query(ClassMember).filter_by(class_id=item.id).count(),
        }
        for item in classes
    ]


@router.post("/classes")
def create_class(data: SchoolClassPayload, db: Session = Depends(get_db)):
    if not db.query(Semester).filter_by(code=data.semester).first():
        db.add(Semester(code=data.semester, is_active=False))
        db.flush()
    if db.query(SchoolClass).filter_by(class_code=data.class_code, semester=data.semester).first():
        raise HTTPException(409, "Lớp học đã tồn tại trong học kỳ này")
    item = SchoolClass(**data.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "class_code": item.class_code,
        "name": item.name,
        "department": item.department,
        "semester": item.semester,
        "student_count": 0,
    }


@router.delete("/classes/{class_id}")
def delete_class(class_id: int, db: Session = Depends(get_db)):
    item = db.get(SchoolClass, class_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy lớp")
    db.query(ClassMember).filter_by(class_id=item.id).delete(synchronize_session=False)
    db.delete(item)
    db.commit()
    return {"message": "Đã xóa lớp học"}


@router.get("/classes/{class_id}")
def class_details(class_id: int, db: Session = Depends(get_db)):
    item = db.get(SchoolClass, class_id)
    if not item:
        raise HTTPException(404, "Không tìm thấy lớp")
    members = (
        db.query(User, UserProfile)
        .join(ClassMember, ClassMember.user_id == User.id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .filter(ClassMember.class_id == item.id)
        .order_by(User.full_name)
        .all()
    )
    return {
        "id": item.id,
        "class_code": item.class_code,
        "name": item.name,
        "department": item.department,
        "semester": item.semester,
        "students": [
            {
                "user_id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "student_code": profile.student_code if profile else None,
            }
            for user, profile in members
        ],
    }


# ============================================================
# MAJOR CLASSES (LỚP CHUYÊN NGÀNH) & MEMBERS CRUD
# ============================================================

@router.get("/major-classes")
def list_major_classes(db: Session = Depends(get_db)):
    rows = db.query(MajorClass).order_by(MajorClass.class_code).all()
    return [
        {
            "id": mc.id,
            "class_code": mc.class_code,
            "name": mc.name,
            "department": mc.department,
            "description": mc.description,
            "student_count": db.query(MajorClassMember).filter_by(major_class_id=mc.id).count(),
            "created_at": mc.created_at.isoformat() if mc.created_at else None,
        }
        for mc in rows
    ]


@router.post("/major-classes")
def create_major_class(data: MajorClassPayload, db: Session = Depends(get_db)):
    code = data.class_code.strip().upper()
    if db.query(MajorClass).filter_by(class_code=code).first():
        raise HTTPException(409, f"ID lớp chuyên ngành '{code}' đã tồn tại")
    mc = MajorClass(
        class_code=code,
        name=data.name.strip(),
        department=data.department.strip() if data.department else None,
        description=data.description.strip() if data.description else None,
    )
    db.add(mc)
    db.flush()

    added = 0
    for scode in data.student_codes:
        clean_code = scode.strip().upper()
        if not clean_code:
            continue
        row = (
            db.query(User, UserProfile)
            .join(UserProfile, UserProfile.user_id == User.id)
            .filter(UserProfile.student_code == clean_code, User.role == "STUDENT")
            .first()
        )
        if not row:
            raise HTTPException(422, f"Không tìm thấy sinh viên mã {clean_code}")
        st, prof = row
        _sync_student_major_class(db, st, prof, mc.class_code, mc.name)
        added += 1

    db.commit()
    db.refresh(mc)
    return {
        "id": mc.id,
        "class_code": mc.class_code,
        "name": mc.name,
        "department": mc.department,
        "description": mc.description,
        "student_count": added,
    }


@router.put("/major-classes/{major_class_id}")
def update_major_class(major_class_id: int, data: MajorClassPayload, db: Session = Depends(get_db)):
    mc = db.get(MajorClass, major_class_id)
    if not mc:
        raise HTTPException(404, "Không tìm thấy lớp chuyên ngành")
    new_code = data.class_code.strip().upper()
    if db.query(MajorClass).filter(MajorClass.class_code == new_code, MajorClass.id != mc.id).first():
        raise HTTPException(409, f"ID lớp chuyên ngành '{new_code}' đã tồn tại")
    mc.class_code = new_code
    mc.name = data.name.strip()
    mc.department = data.department.strip() if data.department else None
    mc.description = data.description.strip() if data.description else None

    # Sync updated major class code & name onto all members
    member_ids = [uid for (uid,) in db.query(MajorClassMember.user_id).filter_by(major_class_id=mc.id).all()]
    if member_ids:
        for st in db.query(User).filter(User.id.in_(member_ids)).all():
            st.class_name = mc.class_code
        for prof in db.query(UserProfile).filter(UserProfile.user_id.in_(member_ids)).all():
            prof.major_class_code = mc.class_code
            prof.major_class_name = mc.name
            prof.class_name = mc.class_code
            prof.updated_at = datetime.utcnow()

    db.commit()
    return {"message": "Đã cập nhật lớp chuyên ngành", "id": mc.id}


@router.delete("/major-classes/{major_class_id}")
def delete_major_class(major_class_id: int, db: Session = Depends(get_db)):
    mc = db.get(MajorClass, major_class_id)
    if not mc:
        raise HTTPException(404, "Không tìm thấy lớp chuyên ngành")
    member_ids = [uid for (uid,) in db.query(MajorClassMember.user_id).filter_by(major_class_id=mc.id).all()]
    if member_ids:
        for st in db.query(User).filter(User.id.in_(member_ids)).all():
            if st.class_name == mc.class_code:
                st.class_name = None
        for prof in db.query(UserProfile).filter(UserProfile.user_id.in_(member_ids)).all():
            if prof.major_class_code == mc.class_code:
                prof.major_class_code = None
                prof.major_class_name = None
                prof.class_name = None
    db.query(MajorClassMember).filter_by(major_class_id=mc.id).delete(synchronize_session=False)
    db.delete(mc)
    db.commit()
    return {"message": "Đã xóa lớp chuyên ngành"}


@router.get("/major-classes/{major_class_id}")
def get_major_class_details(major_class_id: int, db: Session = Depends(get_db)):
    mc = db.get(MajorClass, major_class_id)
    if not mc:
        raise HTTPException(404, "Không tìm thấy lớp chuyên ngành")
    members = (
        db.query(User, UserProfile)
        .join(MajorClassMember, MajorClassMember.user_id == User.id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .filter(MajorClassMember.major_class_id == mc.id)
        .order_by(UserProfile.student_code, User.full_name)
        .all()
    )
    return {
        "id": mc.id,
        "class_code": mc.class_code,
        "name": mc.name,
        "department": mc.department,
        "description": mc.description,
        "students": [
            {
                "user_id": u.id,
                "student_code": p.student_code if p else None,
                "full_name": u.full_name,
                "email": u.email,
                "department": p.department if p else None,
                "gender": p.gender if p else None,
                "birth_date": p.birth_date.isoformat() if p and p.birth_date else None,
                "is_approved": u.is_approved,
                "is_active": u.is_active,
            }
            for u, p in members
        ],
    }


@router.post("/major-classes/{major_class_id}/members")
def add_major_class_members(major_class_id: int, data: MajorClassMemberAddPayload, db: Session = Depends(get_db)):
    mc = db.get(MajorClass, major_class_id)
    if not mc:
        raise HTTPException(404, "Không tìm thấy lớp chuyên ngành")
    added = []
    for raw_code in data.student_codes:
        scode = raw_code.strip().upper()
        if not scode:
            continue
        row = (
            db.query(User, UserProfile)
            .join(UserProfile, UserProfile.user_id == User.id)
            .filter(UserProfile.student_code == scode, User.role == "STUDENT")
            .first()
        )
        if not row:
            raise HTTPException(404, f"Không tìm thấy sinh viên có mã {scode}")
        st, prof = row
        _sync_student_major_class(db, st, prof, mc.class_code, mc.name)
        added.append(scode)
    db.commit()
    return {"message": f"Đã thêm {len(added)} sinh viên vào lớp {mc.class_code}", "added": added}


@router.put("/major-classes/{major_class_id}/members/{user_id}")
def update_major_class_member(
    major_class_id: int,
    user_id: int,
    data: MajorClassMemberUpdatePayload,
    db: Session = Depends(get_db),
):
    mc = db.get(MajorClass, major_class_id)
    member = db.query(MajorClassMember).filter_by(major_class_id=major_class_id, user_id=user_id).first()
    if not mc or not member:
        raise HTTPException(404, "Không tìm thấy thành viên trong lớp chuyên ngành")
    st = db.get(User, user_id)
    prof = db.query(UserProfile).filter_by(user_id=user_id).first()
    if not st or not prof:
        raise HTTPException(404, "Không tìm thấy hồ sơ sinh viên")
    if data.full_name:
        st.full_name = data.full_name.strip()
    if data.department is not None:
        prof.department = data.department.strip() or prof.department
    if data.gender is not None:
        prof.gender = data.gender
    if data.birth_date is not None:
        prof.birth_date = data.birth_date
        prof.age = _calc_age(data.birth_date)
    if data.target_major_class_id and data.target_major_class_id != major_class_id:
        target_mc = db.get(MajorClass, data.target_major_class_id)
        if not target_mc:
            raise HTTPException(404, "Không tìm thấy lớp chuyên ngành đích")
        _sync_student_major_class(db, st, prof, target_mc.class_code, target_mc.name)
    prof.updated_at = datetime.utcnow()
    db.commit()
    return {"message": "Đã cập nhật thành viên lớp chuyên ngành"}


@router.delete("/major-classes/{major_class_id}/members/{user_id}")
def remove_major_class_member(major_class_id: int, user_id: int, db: Session = Depends(get_db)):
    mc = db.get(MajorClass, major_class_id)
    member = db.query(MajorClassMember).filter_by(major_class_id=major_class_id, user_id=user_id).first()
    if not mc or not member:
        raise HTTPException(404, "Không tìm thấy thành viên trong lớp chuyên ngành")
    db.delete(member)
    st = db.get(User, user_id)
    prof = db.query(UserProfile).filter_by(user_id=user_id).first()
    if st and st.class_name == mc.class_code:
        st.class_name = None
    if prof and prof.major_class_code == mc.class_code:
        prof.major_class_code = None
        prof.major_class_name = None
        prof.class_name = None
    db.commit()
    return {"message": f"Đã xóa sinh viên khỏi lớp {mc.class_code}"}


@router.get("/courses")
def list_courses(semester: str | None = Query(None), db: Session = Depends(get_db)):
    query = db.query(Course)
    if semester:
        query = query.filter(Course.semester == semester)
    courses = query.order_by(Course.semester.desc(), Course.class_name, Course.subject).all()
    profiles = {p.user_id: p for p in db.query(UserProfile).filter(UserProfile.lecturer_code.isnot(None)).all()}
    return [
        {
            "course_id": item.id,
            "subject": item.subject,
            "subject_code": item.subject_code,
            "class_name": item.class_name,
            "semester": item.semester,
            "lecturer": item.lecturer_name,
            "lecturer_id": item.lecturer_id,
            "lecturer_code": profiles[item.lecturer_id].lecturer_code if item.lecturer_id in profiles else None,
            "room_type": item.room_type,
            "sessions_required": item.sessions_required,
            "description": item.description,
            "students_count": db.query(CourseEnrollment).filter_by(course_id=item.id).count(),
            "sessions_count": db.query(Schedule).filter_by(course_id=item.id).count(),
        }
        for item in courses
    ]


@router.post("/courses")
def create_course(data: CourseCreatePayload, db: Session = Depends(get_db)):
    lecturer_row = (
        db.query(User, UserProfile)
        .join(UserProfile, UserProfile.user_id == User.id)
        .filter(
            UserProfile.lecturer_code == data.lecturer_code.upper(),
            User.role == "LECTURER",
            User.is_active == True,  # noqa: E712
            User.is_approved == True,  # noqa: E712
        )
        .first()
    )
    if not lecturer_row:
        raise HTTPException(422, f"Không tìm thấy giảng viên đang hoạt động với mã {data.lecturer_code}")
    lecturer, _ = lecturer_row

    if not db.query(Semester).filter_by(code=data.semester).first():
        db.add(Semester(code=data.semester, is_active=False))
        db.flush()

    school_class = db.query(SchoolClass).filter_by(class_code=data.class_name, semester=data.semester).first()
    if not school_class:
        school_class = SchoolClass(class_code=data.class_name, name=data.class_name, semester=data.semester)
        db.add(school_class)
        db.flush()

    course = Course(
        subject=data.subject.strip(),
        subject_code=data.subject_code.upper() if data.subject_code else None,
        lecturer_name=lecturer.full_name,
        lecturer_id=lecturer.id,
        class_name=data.class_name.strip(),
        sessions_required=data.sessions_required,
        duration_slots=2,
        students_count=0,
        room_type=data.room_type,
        semester=data.semester,
        description=data.description,
    )
    db.add(course)
    db.flush()

    enrolled_count = 0
    for scode in data.student_codes:
        srow = (
            db.query(User, UserProfile)
            .join(UserProfile, UserProfile.user_id == User.id)
            .filter(UserProfile.student_code == scode.strip().upper(), User.role == "STUDENT", User.is_active == True)  # noqa: E712
            .first()
        )
        if not srow:
            raise HTTPException(422, f"Không tìm thấy sinh viên {scode}")
        student, _ = srow
        db.add(CourseEnrollment(course_id=course.id, user_id=student.id))
        if not db.query(ClassMember).filter_by(class_id=school_class.id, user_id=student.id).first():
            db.add(ClassMember(class_id=school_class.id, user_id=student.id))
        enrolled_count += 1

    course.students_count = enrolled_count
    db.commit()
    return {"message": "Đã tạo lớp học phần mới", "course_id": course.id}


@router.put("/courses/{course_id}")
def update_course(course_id: int, data: CourseUpdatePayload, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    values = data.model_dump(exclude_unset=True)
    lecturer_code = values.pop("lecturer_code", None)
    if lecturer_code:
        row = (
            db.query(User, UserProfile)
            .join(UserProfile, UserProfile.user_id == User.id)
            .filter(
                UserProfile.lecturer_code == lecturer_code,
                User.role == "LECTURER",
                User.is_active == True,  # noqa: E712
                User.is_approved == True,  # noqa: E712
            )
            .first()
        )
        if not row:
            raise HTTPException(422, "Mã giảng viên không hợp lệ hoặc chưa được duyệt")
        lecturer, _ = row
        course.lecturer_id = lecturer.id
        course.lecturer_name = lecturer.full_name
    for key, value in values.items():
        setattr(course, key, value)
    if lecturer_code:
        db.add(Notification(
            user_id=course.lecturer_id,
            title="Cập nhật phân công giảng dạy",
            message=f"Bạn được phân công giảng dạy {course.subject} ({course.class_name}) học kỳ {course.semester}.",
            category="SCHEDULE",
        ))
    db.commit()
    return {"message": "Đã cập nhật học phần", "course_id": course.id}


@router.delete("/courses/{course_id}")
def delete_course(course_id: int, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    schedule_ids = [s.id for s in db.query(Schedule).filter_by(course_id=course.id).all()]
    if schedule_ids and db.query(Attendance).filter(Attendance.schedule_id.in_(schedule_ids)).first():
        raise HTTPException(409, "Lớp học phần đã có dữ liệu điểm danh, không thể xóa")
    if schedule_ids:
        db.query(AttendanceRequest).filter(AttendanceRequest.schedule_id.in_(schedule_ids)).delete(synchronize_session=False)
        db.query(Schedule).filter(Schedule.id.in_(schedule_ids)).delete(synchronize_session=False)
    db.query(ExamSchedule).filter_by(course_id=course.id).delete(synchronize_session=False)
    db.query(Grade).filter_by(course_id=course.id).delete(synchronize_session=False)
    db.query(CourseEnrollment).filter_by(course_id=course.id).delete(synchronize_session=False)
    db.delete(course)
    db.commit()
    return {"message": "Đã xóa lớp học phần"}


@router.post("/courses/{course_id}/students/{student_code}")
def enroll_student(course_id: int, student_code: str, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    row = (
        db.query(User, UserProfile)
        .join(UserProfile, UserProfile.user_id == User.id)
        .filter(
            UserProfile.student_code == student_code.upper(),
            User.role == "STUDENT",
            User.is_active == True,  # noqa: E712
            User.is_approved == True,  # noqa: E712
        )
        .first()
    )
    if not course or not row:
        raise HTTPException(404, "Không tìm thấy học phần hoặc sinh viên hợp lệ")
    student, student_profile = row
    if db.query(CourseEnrollment).filter_by(course_id=course.id, user_id=student.id).first():
        raise HTTPException(409, "Sinh viên đã có trong lớp học phần này")
    db.add(CourseEnrollment(course_id=course.id, user_id=student.id))
    course.students_count = db.query(CourseEnrollment).filter_by(course_id=course.id).count() + 1
    school_class = db.query(SchoolClass).filter_by(class_code=course.class_name, semester=course.semester).first()
    if school_class and not db.query(ClassMember).filter_by(class_id=school_class.id, user_id=student.id).first():
        db.add(ClassMember(class_id=school_class.id, user_id=student.id))
    if student_profile and not student_profile.class_name:
        student_profile.class_name = course.class_name
    db.add(Notification(
        user_id=student.id,
        title="Được thêm vào lớp học phần",
        message=f"Bạn đã được thêm vào môn {course.subject} ({course.class_name}) học kỳ {course.semester}.",
        category="SCHEDULE",
    ))
    db.commit()
    return {"message": f"Đã thêm sinh viên {student_code.upper()} vào lớp"}


@router.delete("/courses/{course_id}/students/{student_code}")
def unenroll_student(course_id: int, student_code: str, db: Session = Depends(get_db)):
    enrollment = (
        db.query(CourseEnrollment)
        .join(UserProfile, UserProfile.user_id == CourseEnrollment.user_id)
        .filter(CourseEnrollment.course_id == course_id, UserProfile.student_code == student_code.upper())
        .first()
    )
    if not enrollment:
        raise HTTPException(404, "Không tìm thấy sinh viên trong lớp này")
    student_id = enrollment.user_id
    course = db.get(Course, course_id)
    db.delete(enrollment)
    if course:
        course.students_count = max(0, db.query(CourseEnrollment).filter_by(course_id=course.id).count() - 1)
        db.add(Notification(
            user_id=student_id,
            title="Rời khỏi lớp học phần",
            message=f"Bạn đã được gỡ khỏi môn {course.subject} ({course.class_name}).",
            category="SCHEDULE",
        ))
    db.commit()
    return {"message": "Đã gỡ sinh viên khỏi lớp học phần"}


# ============================================================
# AI SMART SCHEDULER (CSV) & MANUAL SCHEDULE MANAGEMENT
# ============================================================

@router.post("/schedules/generate")
async def generate_schedule(
    file: UploadFile = File(...),
    semester: str = Query(..., min_length=2),
    start_date: date = Query(...),
    end_date: date | None = Query(None),
    replace_semester: bool = Query(False),
    db: Session = Depends(get_db),
):
    if start_date.weekday() == 6:
        raise HTTPException(422, "Ngày bắt đầu không thể là Chủ nhật; hãy chọn từ Thứ Hai đến Thứ Bảy")
    if end_date is None:
        end_date = start_date + timedelta(days=89)
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(400, "Chỉ chấp nhận file CSV")
    raw = await file.read()
    if len(raw) > 2_000_000:
        raise HTTPException(413, "CSV vượt quá 2 MB")

    existing_schedules = db.query(Schedule).filter(Schedule.semester == semester).all()
    if existing_schedules and not replace_semester:
        raise HTTPException(
            409,
            "Học kỳ này đã có lịch. Chọn mã học kỳ mới hoặc bật tùy chọn 'Ghi đè lịch học kỳ (nếu chưa điểm danh)'.",
        )
    if existing_schedules and replace_semester:
        sched_ids = [s.id for s in existing_schedules]
        if db.query(Attendance).filter(Attendance.schedule_id.in_(sched_ids)).first():
            raise HTTPException(409, "Học kỳ này đã phát sinh dữ liệu điểm danh nên không thể ghi đè tự động.")
        course_ids = [c.id for c in db.query(Course).filter_by(semester=semester).all()]
        db.query(AttendanceRequest).filter(AttendanceRequest.schedule_id.in_(sched_ids)).delete(synchronize_session=False)
        db.query(Schedule).filter(Schedule.id.in_(sched_ids)).delete(synchronize_session=False)
        if course_ids:
            db.query(ExamSchedule).filter(ExamSchedule.course_id.in_(course_ids)).delete(synchronize_session=False)
            db.query(Grade).filter(Grade.course_id.in_(course_ids)).delete(synchronize_session=False)
            db.query(CourseEnrollment).filter(CourseEnrollment.course_id.in_(course_ids)).delete(synchronize_session=False)
            db.query(Course).filter(Course.id.in_(course_ids)).delete(synchronize_session=False)
        db.flush()

    active_rooms = [
        (r.room_code, r.room_type)
        for r in db.query(Room).filter_by(is_active=True).order_by(Room.room_code).all()
    ]

    try:
        courses, _ = read_csv(raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(422, str(exc))

    # Resolve student_codes from MajorClass (lớp chuyên ngành) if not explicitly supplied in CSV
    hydrated_requests: list[SessionRequest] = []
    for item in courses:
        if not item["student_codes"]:
            mc = db.query(MajorClass).filter_by(class_code=item["class_name"]).first()
            if not mc:
                raise HTTPException(
                    422,
                    f"Dòng {item['row_no']}: Không tìm thấy lớp chuyên ngành '{item['class_name']}'. "
                    "Admin cần tạo lớp chuyên ngành và thêm sinh viên trước khi chia lịch.",
                )
            member_rows = (
                db.query(User, UserProfile)
                .join(MajorClassMember, MajorClassMember.user_id == User.id)
                .join(UserProfile, UserProfile.user_id == User.id)
                .filter(
                    MajorClassMember.major_class_id == mc.id,
                    User.role == "STUDENT",
                    User.is_active == True,  # noqa: E712
                    User.is_approved == True,  # noqa: E712
                )
                .all()
            )
            codes = tuple(p.student_code for _, p in member_rows if p.student_code)
            if not codes:
                raise HTTPException(
                    422,
                    f"Dòng {item['row_no']}: Lớp chuyên ngành '{item['class_name']}' ({mc.name}) chưa có sinh viên nào hoạt động.",
                )
            item["student_codes"] = codes

        for session_no in range(1, item["sessions_required"] + 1):
            hydrated_requests.append(
                SessionRequest(
                    row_no=item["row_no"],
                    subject=item["subject"],
                    subject_code=item.get("subject_code"),
                    lecturer_code=item["lecturer_code"],
                    student_codes=item["student_codes"],
                    class_name=item["class_name"],
                    duration=2,
                    room_type=item["room_type"],
                    session_no=session_no,
                )
            )

    try:
        result = solve_schedule(
            requests=hydrated_requests,
            start_date=start_date,
            end_date=end_date,
            rooms=active_rooms or None,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc))

    lecturer_codes = {item["lecturer_code"] for item in courses}
    student_codes = {code for item in courses for code in item["student_codes"]}
    profiles = (
        db.query(UserProfile, User)
        .join(User, User.id == UserProfile.user_id)
        .filter(
            User.is_active == True,  # noqa: E712
            User.is_approved == True,  # noqa: E712
            or_(
                UserProfile.lecturer_code.in_(lecturer_codes),
                UserProfile.student_code.in_(student_codes),
            ),
        )
        .all()
    )
    lecturer_by_code = {p.lecturer_code: u for p, u in profiles if p.lecturer_code and u.role == "LECTURER"}
    student_by_code = {p.student_code: u for p, u in profiles if p.student_code and u.role == "STUDENT"}
    missing_lecturers = sorted(lecturer_codes - lecturer_by_code.keys())
    missing_students = sorted(student_codes - student_by_code.keys())
    if missing_lecturers or missing_students:
        details = []
        if missing_lecturers:
            details.append("Giảng viên chưa tồn tại hoặc chưa được duyệt: " + ", ".join(missing_lecturers))
        if missing_students:
            details.append("Sinh viên chưa tồn tại hoặc chưa được duyệt: " + ", ".join(missing_students))
        raise HTTPException(422, "; ".join(details))

    created_by_row = {}
    try:
        semester_record = db.query(Semester).filter_by(code=semester).first()
        db.query(Semester).update({Semester.is_active: False})
        if not semester_record:
            semester_record = Semester(code=semester, is_active=True, start_date=start_date, end_date=end_date)
            db.add(semester_record)
            db.flush()
        else:
            semester_record.is_active = True
            semester_record.start_date = start_date
            semester_record.end_date = end_date

        notified_users = set()
        for item in courses:
            lecturer = lecturer_by_code[item["lecturer_code"]]
            school_class = db.query(SchoolClass).filter_by(class_code=item["class_name"], semester=semester).first()
            if not school_class:
                school_class = SchoolClass(
                    class_code=item["class_name"],
                    name=item["class_name"],
                    department=item.get("department"),
                    semester=semester,
                )
                db.add(school_class)
                db.flush()

            course = Course(
                subject=item["subject"],
                subject_code=item.get("subject_code"),
                lecturer_name=lecturer.full_name,
                lecturer_id=lecturer.id,
                class_name=item["class_name"],
                sessions_required=item["sessions_required"],
                duration_slots=2,
                students_count=len(item["student_codes"]),
                room_type=item["room_type"],
                semester=semester,
            )
            db.add(course)
            db.flush()
            created_by_row[item["row_no"]] = course

            for code in item["student_codes"]:
                student = student_by_code[code]
                db.add(CourseEnrollment(course_id=course.id, user_id=student.id))
                if not db.query(ClassMember).filter_by(class_id=school_class.id, user_id=student.id).first():
                    db.add(ClassMember(class_id=school_class.id, user_id=student.id))
                if (student.id, course.id) not in notified_users:
                    notified_users.add((student.id, course.id))
                    db.add(Notification(
                        user_id=student.id,
                        title="Lịch học kỳ mới đã được xếp",
                        message=f"Môn {course.subject} ({course.class_name}) học kỳ {semester} đã có lịch tự động.",
                        category="SCHEDULE",
                    ))
            db.add(Notification(
                user_id=lecturer.id,
                title="Lịch giảng dạy kỳ mới",
                message=f"Bạn được phân công giảng dạy {course.subject} ({course.class_name}) - {course.sessions_required} buổi.",
                category="SCHEDULE",
            ))

        for placement in result:
            req = placement["request"]
            course = created_by_row[req.row_no]
            db.add(Schedule(
                course_id=course.id,
                day=placement["day"],
                start_slot=placement["shift"],
                duration_slots=2,
                shift=placement["shift"],
                room=placement["room"],
                semester=semester,
                session_no=req.session_no,
                session_status="SCHEDULED",
                session_type="REGULAR",
                session_date=placement["session_date"],
                start_time=placement["start_time"],
                end_time=placement["end_time"],
            ))

        semester_record.end_date = max(p["session_date"] for p in result)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "message": f"AI đã xếp lịch thành công {len(result)} buổi cho {len(courses)} học phần (không trùng GV/SV/phòng).",
        "semester": semester,
        "start_date": start_date.isoformat(),
        "end_date": semester_record.end_date.isoformat(),
        "courses": len(courses),
        "sessions": len(result),
        "modes": {
            c["class_name"] + " · " + c["subject"]: next(
                (p["mode"] for p in result if p["request"].row_no == c["row_no"]),
                "ZIGZAG",
            )
            for c in courses
        },
    }


@router.get("/schedules")
def list_all_schedules(
    semester: str | None = Query(None),
    course_id: int | None = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Schedule, Course).join(Course, Course.id == Schedule.course_id)
    if semester:
        q = q.filter(Schedule.semester == semester)
    if course_id:
        q = q.filter(Schedule.course_id == course_id)
    rows = q.order_by(Schedule.session_date, Schedule.shift, Schedule.room).all()
    return [
        {
            "schedule_id": s.id,
            "course_id": c.id,
            "subject": c.subject,
            "class_name": c.class_name,
            "lecturer": c.lecturer_name,
            "semester": s.semester,
            "session_no": s.session_no,
            "session_date": s.session_date.isoformat() if s.session_date else None,
            "day": s.day,
            "shift": s.shift or s.start_slot,
            "shift_label": SHIFTS.get(s.shift or s.start_slot, ("Ca học", None, None))[0],
            "start_time": s.start_time.isoformat()[:5] if s.start_time else None,
            "end_time": s.end_time.isoformat()[:5] if s.end_time else None,
            "room": s.room,
            "session_status": s.session_status,
            "session_type": s.session_type,
            "note": s.note,
        }
        for s, c in rows
    ]


@router.post("/schedules")
def create_manual_schedule(data: ManualScheduleCreatePayload, db: Session = Depends(get_db)):
    course = db.get(Course, data.course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy lớp học phần")
    _check_schedule_conflict(db, course, data.session_date, data.shift, data.room.upper())
    _, start_t, end_t = SHIFTS[data.shift]
    next_no = (db.query(Schedule).filter_by(course_id=course.id).count()) + 1
    sched = Schedule(
        course_id=course.id,
        day=DAY_NAMES[data.session_date.weekday()],
        start_slot=data.shift,
        duration_slots=2,
        shift=data.shift,
        room=data.room.upper(),
        semester=course.semester,
        session_no=next_no,
        session_status="SCHEDULED",
        session_type=data.session_type,
        session_date=data.session_date,
        start_time=start_t,
        end_time=end_t,
        note=data.note,
    )
    db.add(sched)
    course.sessions_required = max(course.sessions_required, next_no)
    for (student_id,) in db.query(CourseEnrollment.user_id).filter_by(course_id=course.id).all():
        db.add(Notification(
            user_id=student_id,
            title="Bổ sung buổi học mới",
            message=f"{course.subject} ({course.class_name}): thêm buổi ngày {data.session_date} Ca {data.shift} tại {sched.room}.",
            category="SCHEDULE",
        ))
    if course.lecturer_id:
        db.add(Notification(
            user_id=course.lecturer_id,
            title="Bổ sung buổi giảng dạy",
            message=f"{course.subject} ({course.class_name}): thêm buổi ngày {data.session_date} Ca {data.shift} tại {sched.room}.",
            category="SCHEDULE",
        ))
    db.commit()
    db.refresh(sched)
    return {"message": "Đã thêm buổi học thủ công", "schedule_id": sched.id}


@router.put("/schedules/{schedule_id}")
def update_manual_schedule(schedule_id: int, data: ManualScheduleUpdatePayload, db: Session = Depends(get_db)):
    sched = db.get(Schedule, schedule_id)
    if not sched:
        raise HTTPException(404, "Không tìm thấy buổi học")
    course = db.get(Course, sched.course_id)

    target_date = data.session_date or sched.session_date
    target_shift = data.shift or sched.shift or sched.start_slot
    target_room = (data.room or sched.room).upper()
    target_status = data.session_status or sched.session_status

    if target_date and target_status != "CANCELLED":
        _check_schedule_conflict(db, course, target_date, target_shift, target_room, exclude_schedule_id=sched.id)

    if data.session_date:
        sched.session_date = data.session_date
        sched.day = DAY_NAMES[data.session_date.weekday()]
    if data.shift:
        sched.shift = data.shift
        sched.start_slot = data.shift
        _, start_t, end_t = SHIFTS[data.shift]
        sched.start_time = start_t
        sched.end_time = end_t
    if data.room:
        sched.room = target_room
    if data.session_status:
        sched.session_status = data.session_status
    if data.session_type:
        sched.session_type = data.session_type
    if data.note is not None:
        sched.note = data.note

    db.commit()
    return {"message": "Đã cập nhật buổi học", "schedule_id": sched.id}


@router.delete("/schedules/{schedule_id}")
def delete_manual_schedule(schedule_id: int, db: Session = Depends(get_db)):
    sched = db.get(Schedule, schedule_id)
    if not sched:
        raise HTTPException(404, "Không tìm thấy buổi học")
    if db.query(Attendance).filter_by(schedule_id=sched.id).first():
        raise HTTPException(409, "Buổi học đã có dữ liệu điểm danh; hãy chuyển trạng thái sang CANCELLED thay vì xóa")
    db.query(AttendanceRequest).filter_by(schedule_id=sched.id).delete(synchronize_session=False)
    db.delete(sched)
    db.commit()
    return {"message": "Đã xóa buổi học"}
