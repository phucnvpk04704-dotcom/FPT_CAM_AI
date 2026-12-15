import base64
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.security import require_roles
from app.db.session import get_db
from app.models.entities import (
    Attendance,
    AttendanceAdjustment,
    AttendanceEvidence,
    AttendanceRequest,
    Course,
    CourseEnrollment,
    ExamSchedule,
    FaceProfile,
    Grade,
    Notification,
    Room,
    Schedule,
    Semester,
    User,
    UserProfile,
)
from app.schemas.common import (
    AttendanceAdjustmentPayload,
    AttendanceStatusPayload,
    BatchAutoCheckInPayload,
    CheckInPayload,
    FacePayload,
    LateRequestPayload,
    MakeupSessionPayload,
    RequestReviewPayload,
    RestoreRequestPayload,
    SessionUpdatePayload,
)
from app.services.face import (
    decrypt_embeddings,
    decrypt_face_image,
    encrypt_face_image,
    recognize_roster_in_frame,
)
from app.services.scheduler import DAY_NAMES, SHIFTS

router = APIRouter(prefix="/attendance", tags=["Attendance"])


def _local_now() -> datetime:
    return datetime.utcnow() + timedelta(hours=settings.timezone_offset_hours)


def _session_times(schedule: Schedule):
    shift_num = schedule.shift or schedule.start_slot or 1
    _, default_start, default_end = SHIFTS.get(shift_num, ("Ca học", None, None))
    return schedule.start_time or default_start, schedule.end_time or default_end


def _session_ui_state(schedule: Schedule, record: Attendance | None, local_now: datetime) -> tuple[str, bool]:
    """Return (ui_color_state, can_check_in):
    - GREEN: already checked in (PRESENT / LATE / EXCUSED)
    - YELLOW: currently active / open for check-in
    - RED: absent or not yet started (upcoming)
    """
    if record and record.status in {"PRESENT", "LATE", "EXCUSED"}:
        return "GREEN", False
    if schedule.session_status == "CANCELLED":
        return "CANCELLED", False

    start_t, end_t = _session_times(schedule)
    is_live_window = False
    if schedule.session_status == "OPEN":
        is_live_window = True
    elif schedule.session_status in {"SCHEDULED", "RESCHEDULED"} and schedule.session_date == local_now.date() and start_t and end_t:
        start_dt = datetime.combine(schedule.session_date, start_t)
        end_dt = datetime.combine(schedule.session_date, end_t)
        if start_dt - timedelta(minutes=15) <= local_now <= end_dt:
            is_live_window = True

    if record and record.status == "ABSENT":
        return "RED", False
    if is_live_window:
        return "YELLOW", True
    return "RED", False


def _is_attendance_removed(db: Session, student_id: int, schedule_id: int) -> bool:
    latest = (
        db.query(AttendanceAdjustment)
        .filter_by(student_id=student_id, schedule_id=schedule_id)
        .order_by(AttendanceAdjustment.id.desc())
        .first()
    )
    return bool(latest and latest.action == "REMOVE_ATTENDANCE")


def _removed_student_ids_for_schedules(db: Session, schedule_ids: list[int]) -> set[tuple[int, int]]:
    if not schedule_ids:
        return set()
    rows = (
        db.query(AttendanceAdjustment)
        .filter(AttendanceAdjustment.schedule_id.in_(schedule_ids))
        .order_by(AttendanceAdjustment.id.asc())
        .all()
    )
    latest_action: dict[tuple[int, int], str] = {}
    for row in rows:
        latest_action[(row.schedule_id, row.student_id)] = row.action
    return {pair for pair, act in latest_action.items() if act == "REMOVE_ATTENDANCE"}


def _course_and_schedule_for_manager(course_id: int, schedule_id: int, db: Session, user: User):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không được thao tác trên lớp của giảng viên khác")
    schedule = db.get(Schedule, schedule_id)
    if not schedule or schedule.course_id != course.id:
        raise HTTPException(404, "Buổi học không thuộc học phần này")
    return course, schedule


# ============================================================
# STUDENT CHECK-IN & ATTENDANCE VIEW (GREEN / YELLOW / RED)
# ============================================================

@router.get("/me")
def my_attendance(semester: str | None = None, db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    local_now = _local_now()
    query = (
        db.query(Schedule, Course)
        .join(Course, Course.id == Schedule.course_id)
        .join(CourseEnrollment, CourseEnrollment.course_id == Course.id)
        .filter(CourseEnrollment.user_id == user.id)
    )
    if semester:
        query = query.filter(Schedule.semester == semester)
    rows = query.order_by(Schedule.session_date, Schedule.shift, Schedule.session_no).all()
    records = db.query(Attendance).filter_by(user_id=user.id).all()
    by_schedule = {record.schedule_id: record for record in records}

    sessions = []
    counts = {"PRESENT": 0, "LATE": 0, "EXCUSED": 0, "ABSENT": 0, "PENDING": 0, "REVIEW": 0}
    evaluated_sessions = 0

    for schedule, course in rows:
        if schedule.session_status == "CANCELLED":
            continue
        record = by_schedule.get(schedule.id)
        start_t, end_t = _session_times(schedule)
        ui_color, can_check_in = _session_ui_state(schedule, record, local_now)

        # Past date without record -> ABSENT if session is past or COMPLETED
        is_past_session = bool(
            schedule.session_status == "COMPLETED"
            or (
                schedule.session_date
                and end_t
                and datetime.combine(schedule.session_date, end_t) < local_now
                and schedule.session_status != "OPEN"
            )
        )
        status = record.status if record else ("ABSENT" if is_past_session else "UPCOMING")
        if record or is_past_session:
            counts[status] = counts.get(status, 0) + 1
            evaluated_sessions += 1

        sessions.append({
            "schedule_id": schedule.id,
            "course_id": course.id,
            "subject": course.subject,
            "class_name": course.class_name,
            "lecturer": course.lecturer_name,
            "semester": schedule.semester,
            "day": schedule.day,
            "shift": schedule.shift or schedule.start_slot,
            "session_no": schedule.session_no,
            "session_date": schedule.session_date.isoformat() if schedule.session_date else None,
            "start_time": start_t.isoformat()[:5] if start_t else None,
            "end_time": end_t.isoformat()[:5] if end_t else None,
            "room": schedule.room,
            "session_status": schedule.session_status,
            "session_type": schedule.session_type,
            "status": status,
            "ui_color": ui_color,  # GREEN / YELLOW / RED
            "can_check_in": False,  # Sinh viên không tự điểm danh; giảng viên điểm danh qua cam lớn hoặc thủ công
            "late_minutes": record.late_minutes if record else 0,
            "checked_at": record.checked_at.isoformat() if record else None,
            "confidence": record.confidence if record else None,
        })

    total = evaluated_sessions
    attended = counts["PRESENT"] + counts["LATE"] + counts["EXCUSED"]
    rate = round(attended * 100 / total, 2) if total else 100.0
    absence_rate = round(counts["ABSENT"] * 100 / total, 2) if total else 0.0
    return {
        "sessions": sessions,
        "summary": {
            "total_sessions": total,
            **counts,
            "attendance_rate_percent": rate,
            "absence_rate_percent": absence_rate,
        },
    }


@router.post("/check-in")
def check_in(data: CheckInPayload, db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    raise HTTPException(
        403,
        "Chức năng sinh viên tự điểm danh trực tuyến đã tắt. Giảng viên sẽ điểm danh trực tiếp trên lớp bằng Camera tập thể hoặc thủ công.",
    )


# ============================================================
# LATE PERMISSION & RESTORE ATTENDANCE REQUESTS
# ============================================================

@router.post("/requests/late")
def submit_late_request(
    data: LateRequestPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("STUDENT")),
):
    schedule = db.get(Schedule, data.schedule_id)
    if not schedule:
        raise HTTPException(404, "Không tìm thấy buổi học")
    course = db.get(Course, schedule.course_id)
    if not db.query(CourseEnrollment).filter_by(course_id=course.id, user_id=user.id).first():
        raise HTTPException(403, "Bạn không học môn này")
    if _is_attendance_removed(db, user.id, schedule.id):
        raise HTTPException(409, "Buổi học này bạn đã bị giảng viên xóa điểm danh nên không thể gửi đơn khôi phục.")

    req = AttendanceRequest(
        student_id=user.id,
        course_id=course.id,
        schedule_id=schedule.id,
        request_type="LATE_PERMISSION",
        requested_minutes=data.requested_minutes,
        reason=data.reason.strip(),
        proof_image=data.proof_image,
        status="PENDING",
    )
    db.add(req)
    if course.lecturer_id:
        db.add(Notification(
            user_id=course.lecturer_id,
            title="Đơn xin đi muộn mới",
            message=f"{user.full_name} xin đi muộn {data.requested_minutes} phút môn {course.subject} (Buổi {schedule.session_no}).",
            category="ATTENDANCE",
        ))
    db.commit()
    db.refresh(req)
    return {"message": "Đã gửi đơn xin đi muộn kèm ảnh chứng minh tới giảng viên", "id": req.id}


@router.post("/requests/restore")
def submit_restore_request(
    data: RestoreRequestPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("STUDENT")),
):
    schedule = db.get(Schedule, data.schedule_id)
    if not schedule:
        raise HTTPException(404, "Không tìm thấy buổi học")
    course = db.get(Course, schedule.course_id)
    if not db.query(CourseEnrollment).filter_by(course_id=course.id, user_id=user.id).first():
        raise HTTPException(403, "Bạn không học môn này")
    if _is_attendance_removed(db, user.id, schedule.id):
        raise HTTPException(409, "Buổi học này bạn đã bị giảng viên xóa điểm danh nên không thể gửi đơn khôi phục.")

    req = AttendanceRequest(
        student_id=user.id,
        course_id=course.id,
        schedule_id=schedule.id,
        request_type="RESTORE_ATTENDANCE",
        requested_minutes=None,
        reason=data.reason.strip(),
        proof_image=data.proof_image,
        status="PENDING",
    )
    db.add(req)
    if course.lecturer_id:
        db.add(Notification(
            user_id=course.lecturer_id,
            title="Đơn xin khôi phục điểm danh",
            message=f"{user.full_name} xin khôi phục điểm danh môn {course.subject} (Buổi {schedule.session_no}): {data.reason[:100]}",
            category="ATTENDANCE",
        ))
    db.commit()
    db.refresh(req)
    return {"message": "Đã gửi đơn xin khôi phục điểm danh tới giảng viên", "id": req.id}


@router.get("/requests/me")
def my_attendance_requests(db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    rows = (
        db.query(AttendanceRequest, Course, Schedule)
        .join(Course, Course.id == AttendanceRequest.course_id)
        .join(Schedule, Schedule.id == AttendanceRequest.schedule_id)
        .filter(AttendanceRequest.student_id == user.id)
        .order_by(AttendanceRequest.created_at.desc())
        .all()
    )
    return [
        {
            "id": req.id,
            "request_type": req.request_type,
            "course_id": course.id,
            "subject": course.subject,
            "class_name": course.class_name,
            "schedule_id": sched.id,
            "session_no": sched.session_no,
            "session_date": sched.session_date.isoformat() if sched.session_date else None,
            "requested_minutes": req.requested_minutes,
            "reason": req.reason,
            "has_proof_image": bool(req.proof_image),
            "proof_image": req.proof_image,
            "status": req.status,
            "review_note": req.review_note,
            "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
            "created_at": req.created_at.isoformat(),
        }
        for req, course, sched in rows
    ]


@router.get("/requests/lecturer")
def lecturer_attendance_requests(
    status: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    q = (
        db.query(AttendanceRequest, Course, Schedule, User, UserProfile)
        .join(Course, Course.id == AttendanceRequest.course_id)
        .join(Schedule, Schedule.id == AttendanceRequest.schedule_id)
        .join(User, User.id == AttendanceRequest.student_id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
    )
    if user.role == "LECTURER":
        q = q.filter(Course.lecturer_id == user.id)
    if status:
        q = q.filter(AttendanceRequest.status == status.upper())
    rows = q.order_by(AttendanceRequest.created_at.desc()).all()
    return [
        {
            "id": req.id,
            "request_type": req.request_type,
            "student_id": student.id,
            "student_name": student.full_name,
            "student_code": profile.student_code if profile else None,
            "course_id": course.id,
            "subject": course.subject,
            "class_name": course.class_name,
            "schedule_id": sched.id,
            "session_no": sched.session_no,
            "session_date": sched.session_date.isoformat() if sched.session_date else None,
            "requested_minutes": req.requested_minutes,
            "reason": req.reason,
            "proof_image": req.proof_image,
            "status": req.status,
            "review_note": req.review_note,
            "reviewed_at": req.reviewed_at.isoformat() if req.reviewed_at else None,
            "created_at": req.created_at.isoformat(),
        }
        for req, course, sched, student, profile in rows
    ]


@router.post("/requests/{request_id}/review")
def review_attendance_request(
    request_id: int,
    data: RequestReviewPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    req = db.get(AttendanceRequest, request_id)
    if not req:
        raise HTTPException(404, "Không tìm thấy đơn yêu cầu")
    course = db.get(Course, req.course_id)
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không có quyền duyệt đơn của lớp khác")

    req.status = data.status
    req.reviewed_by = user.id
    req.review_note = data.review_note
    req.reviewed_at = datetime.utcnow()

    if data.status == "APPROVED":
        record = db.query(Attendance).filter_by(user_id=req.student_id, schedule_id=req.schedule_id).first()
        if req.request_type == "RESTORE_ATTENDANCE":
            old_status = record.status if record else "ABSENT"
            if record is None:
                record = Attendance(
                    user_id=req.student_id,
                    schedule_id=req.schedule_id,
                    status=data.restore_status,
                    confidence=0,
                    late_minutes=0,
                    checked_at=_local_now(),
                )
                db.add(record)
            else:
                record.status = data.restore_status
            db.add(AttendanceAdjustment(
                student_id=req.student_id,
                schedule_id=req.schedule_id,
                actor_user_id=user.id,
                action="RESTORE_APPROVED",
                old_status=old_status,
                new_status=data.restore_status,
                reason=data.review_note or f"Duyệt đơn khôi phục: {req.reason}",
            ))
        elif req.request_type == "LATE_PERMISSION" and record and record.status == "ABSENT":
            if req.requested_minutes and record.late_minutes <= max(settings.late_threshold_minutes, req.requested_minutes):
                record.status = "LATE"

    label = "được chấp thuận" if data.status == "APPROVED" else "bị từ chối"
    type_name = "Đơn xin đi muộn" if req.request_type == "LATE_PERMISSION" else "Đơn xin khôi phục điểm danh"
    db.add(Notification(
        user_id=req.student_id,
        title=f"{type_name} {label}",
        message=f"{type_name} môn {course.subject} của bạn đã {label}." + (f" Ghi chú: {data.review_note}" if data.review_note else ""),
        category="ATTENDANCE",
    ))
    db.commit()
    return {"message": f"Đã cập nhật trạng thái đơn: {data.status}", "status": data.status}


# ============================================================
# LECTURER COURSES, SEARCH & COURSE MATRIX / SESSIONS
# ============================================================

@router.get("/lecturer/courses")
def lecturer_courses(
    semester: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    q = db.query(Course)
    if user.role == "LECTURER":
        q = q.filter(Course.lecturer_id == user.id)
    if semester:
        q = q.filter(Course.semester == semester)
    courses = q.order_by(Course.semester.desc(), Course.class_name, Course.subject).all()

    results = []
    for c in courses:
        students_count = db.query(CourseEnrollment).filter_by(course_id=c.id).count()
        schedules = db.query(Schedule).filter_by(course_id=c.id).filter(Schedule.session_status != "CANCELLED").all()
        completed_count = sum(1 for s in schedules if s.session_status == "COMPLETED")
        open_count = sum(1 for s in schedules if s.session_status == "OPEN")
        sched_ids = [s.id for s in schedules]
        present_records = (
            db.query(Attendance)
            .filter(Attendance.schedule_id.in_(sched_ids), Attendance.status.in_(["PRESENT", "LATE", "EXCUSED"]))
            .count()
            if sched_ids else 0
        )
        expected = students_count * completed_count
        att_rate = round(present_records * 100 / expected, 1) if expected else 100.0
        results.append({
            "course_id": c.id,
            "subject": c.subject,
            "subject_code": c.subject_code,
            "class_name": c.class_name,
            "semester": c.semester,
            "lecturer": c.lecturer_name,
            "room_type": c.room_type,
            "students_count": students_count,
            "total_sessions": len(schedules),
            "completed_sessions": completed_count,
            "open_sessions": open_count,
            "attendance_rate_percent": att_rate,
        })
    return results


@router.get("/lecturer/students/search")
def lecturer_search_students(
    q: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    like = f"%{q.strip()}%"
    courses_q = db.query(Course)
    if user.role == "LECTURER":
        courses_q = courses_q.filter(Course.lecturer_id == user.id)
    my_courses = {c.id: c for c in courses_q.all()}
    if not my_courses:
        return []

    rows = (
        db.query(User, UserProfile, CourseEnrollment)
        .join(CourseEnrollment, CourseEnrollment.user_id == User.id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .filter(
            CourseEnrollment.course_id.in_(list(my_courses.keys())),
            or_(
                UserProfile.student_code.ilike(like),
                User.full_name.ilike(like),
                User.email.ilike(like),
            ),
        )
        .order_by(UserProfile.student_code, User.full_name)
        .all()
    )

    by_student: dict[int, dict] = {}
    for student, profile, enrollment in rows:
        course = my_courses[enrollment.course_id]
        entry = by_student.setdefault(
            student.id,
            {
                "student_id": student.id,
                "student_code": profile.student_code if profile else None,
                "full_name": student.full_name,
                "email": student.email,
                "department": profile.department if profile else None,
                "major_class_code": profile.major_class_code if profile else None,
                "major_class_name": profile.major_class_name if profile else None,
                "gender": profile.gender if profile else None,
                "birth_date": profile.birth_date.isoformat() if profile and profile.birth_date else None,
                "courses": [],
            },
        )
        scheds = db.query(Schedule).filter_by(course_id=course.id).filter(Schedule.session_status != "CANCELLED").all()
        sched_ids = [s.id for s in scheds]
        records = (
            db.query(Attendance).filter(Attendance.user_id == student.id, Attendance.schedule_id.in_(sched_ids)).all()
            if sched_ids else []
        )
        present_cnt = sum(1 for r in records if r.status in {"PRESENT", "LATE", "EXCUSED"})
        absent_cnt = sum(1 for r in records if r.status == "ABSENT")
        grade = db.query(Grade).filter_by(course_id=course.id, student_id=student.id).first()
        entry["courses"].append({
            "course_id": course.id,
            "subject": course.subject,
            "class_name": course.class_name,
            "semester": course.semester,
            "total_sessions": len(scheds),
            "present_count": present_cnt,
            "absent_count": absent_cnt,
            "total_score": grade.total_score if grade else None,
            "grade_status": grade.status if grade else "IN_PROGRESS",
        })
    return list(by_student.values())


@router.get("/course/{course_id}")
def course_attendance(course_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("LECTURER", "ADMIN"))):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không được xem lớp của giảng viên khác")

    schedules = (
        db.query(Schedule)
        .filter_by(course_id=course_id)
        .order_by(Schedule.session_date, Schedule.shift, Schedule.session_no)
        .all()
    )
    roster = (
        db.query(User, UserProfile)
        .join(CourseEnrollment, CourseEnrollment.user_id == User.id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .filter(CourseEnrollment.course_id == course_id)
        .order_by(UserProfile.student_code, User.full_name)
        .all()
    )
    schedule_ids = [item.id for item in schedules]
    records = (
        db.query(Attendance).filter(Attendance.schedule_id.in_(schedule_ids)).all()
        if schedule_ids else []
    )
    attendance_by_pair = {(record.schedule_id, record.user_id): record for record in records}
    removed_pairs = _removed_student_ids_for_schedules(db, schedule_ids)
    evidence_by_attendance = (
        {
            item.attendance_id: item
            for item in db.query(AttendanceEvidence)
            .filter(AttendanceEvidence.attendance_id.in_([record.id for record in records]))
            .all()
        }
        if records else {}
    )

    sessions_payload = []
    for item in schedules:
        start_t, end_t = _session_times(item)
        students_list = []
        present_count = 0
        absent_count = 0
        for student, profile in roster:
            record = attendance_by_pair.get((item.id, student.id))
            status = record.status if record else ("ABSENT" if item.session_status == "COMPLETED" else "UPCOMING")
            if status in {"PRESENT", "LATE", "EXCUSED"}:
                present_count += 1
            elif status == "ABSENT":
                absent_count += 1
            students_list.append({
                "student_id": student.id,
                "student_code": profile.student_code if profile else None,
                "student": student.full_name,
                "email": student.email,
                "attendance_id": record.id if record else None,
                "status": status,
                "late_minutes": record.late_minutes if record else 0,
                "checked_at": record.checked_at.isoformat() if record else None,
                "confidence": record.confidence if record else None,
                "has_image": bool(evidence_by_attendance.get(record.id) and evidence_by_attendance[record.id].image_encrypted) if record else False,
                "method": evidence_by_attendance[record.id].method if record and record.id in evidence_by_attendance else "LEGACY" if record else None,
                "is_removed_locked": (item.id, student.id) in removed_pairs,
            })

        sessions_payload.append({
            "schedule_id": item.id,
            "session_no": item.session_no,
            "day": item.day,
            "shift": item.shift or item.start_slot,
            "start_slot": item.start_slot,
            "duration_slots": item.duration_slots,
            "room": item.room,
            "session_date": item.session_date.isoformat() if item.session_date else None,
            "start_time": start_t.isoformat()[:5] if start_t else None,
            "end_time": end_t.isoformat()[:5] if end_t else None,
            "session_status": item.session_status,
            "session_type": item.session_type,
            "note": item.note,
            "present_count": present_count,
            "absent_count": absent_count,
            "total_students": len(roster),
            "students": students_list,
        })

    # Full matrix per student across all sessions (for Lecturer's "Bảng điểm danh tổng thể")
    matrix = []
    active_sessions = [s for s in schedules if s.session_status != "CANCELLED"]
    for student, profile in roster:
        cell_list = []
        p_cnt = l_cnt = e_cnt = a_cnt = 0
        for s in active_sessions:
            rec = attendance_by_pair.get((s.id, student.id))
            st = rec.status if rec else ("ABSENT" if s.session_status == "COMPLETED" else "UPCOMING")
            if st == "PRESENT":
                p_cnt += 1
            elif st == "LATE":
                l_cnt += 1
            elif st == "EXCUSED":
                e_cnt += 1
            elif st == "ABSENT":
                a_cnt += 1
            cell_list.append({
                "schedule_id": s.id,
                "session_no": s.session_no,
                "session_date": s.session_date.isoformat() if s.session_date else None,
                "status": st,
                "late_minutes": rec.late_minutes if rec else 0,
            })
        evaluated = p_cnt + l_cnt + e_cnt + a_cnt
        att_rate = round((p_cnt + l_cnt + e_cnt) * 100 / evaluated, 1) if evaluated else 100.0
        matrix.append({
            "student_id": student.id,
            "student_code": profile.student_code if profile else None,
            "student": student.full_name,
            "email": student.email,
            "present": p_cnt,
            "late": l_cnt,
            "excused": e_cnt,
            "absent": a_cnt,
            "evaluated": evaluated,
            "attendance_rate_percent": att_rate,
            "exam_eligible": att_rate >= 80.0,
            "cells": cell_list,
        })

    return {
        "course": {
            "course_id": course.id,
            "subject": course.subject,
            "subject_code": course.subject_code,
            "class_name": course.class_name,
            "semester": course.semester,
            "lecturer": course.lecturer_name,
            "room_type": course.room_type,
            "students_count": len(roster),
            "sessions_count": len(active_sessions),
        },
        "sessions": sessions_payload,
        "matrix": matrix,
    }


@router.post("/course/{course_id}/makeup")
def create_makeup_session(
    course_id: int,
    data: MakeupSessionPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không có quyền tạo lịch học bù cho lớp của giảng viên khác")
    if data.session_date.weekday() == 6:
        raise HTTPException(422, "Chủ nhật là ngày nghỉ, không xếp lịch vào Chủ nhật")

    # Check room/lecturer/class/student conflicts against all scheduled sessions
    room_code = data.room.strip().upper()
    active_room = db.query(Room).filter_by(room_code=room_code, is_active=True).first()
    if db.query(Room).count() > 0 and not active_room:
        raise HTTPException(422, f"Phòng {room_code} không tồn tại hoặc đang tạm ngưng hoạt động")

    _, start_t, end_t = SHIFTS[data.shift]
    same_slot = (
        db.query(Schedule, Course)
        .join(Course, Course.id == Schedule.course_id)
        .filter(
            Schedule.session_date == data.session_date,
            Schedule.shift == data.shift,
            Schedule.session_status != "CANCELLED",
        )
        .all()
    )
    my_students = {uid for (uid,) in db.query(CourseEnrollment.user_id).filter_by(course_id=course.id).all()}
    for sched, other in same_slot:
        if sched.room.upper() == room_code:
            raise HTTPException(409, f"Phòng {room_code} đã có lớp {other.subject} ({other.class_name}) vào ngày {data.session_date} Ca {data.shift}")
        if course.lecturer_id and other.lecturer_id == course.lecturer_id:
            raise HTTPException(409, f"Bạn bị trùng lịch dạy {other.subject} ({other.class_name}) vào ngày {data.session_date} Ca {data.shift}")
        if other.class_name == course.class_name and other.semester == course.semester:
            raise HTTPException(409, f"Lớp {course.class_name} đã có lịch học môn {other.subject} vào ngày {data.session_date} Ca {data.shift}")
        other_students = {uid for (uid,) in db.query(CourseEnrollment.user_id).filter_by(course_id=other.id).all()}
        if my_students & other_students:
            raise HTTPException(409, f"Sinh viên lớp này bị trùng lịch môn {other.subject} vào ngày {data.session_date} Ca {data.shift}")

    # Also check exam schedule conflicts on the same date & overlapping time
    same_day_exams = (
        db.query(ExamSchedule, Course)
        .join(Course, Course.id == ExamSchedule.course_id)
        .filter(ExamSchedule.exam_date == data.session_date)
        .all()
    )
    for ex, ex_course in same_day_exams:
        if not (end_t <= ex.start_time or start_t >= ex.end_time):
            if ex.room.upper() == room_code:
                raise HTTPException(409, f"Phòng {room_code} đang có lịch thi môn {ex_course.subject} vào khung giờ này")
            ex_students = {uid for (uid,) in db.query(CourseEnrollment.user_id).filter_by(course_id=ex_course.id).all()}
            if my_students & ex_students:
                raise HTTPException(409, f"Sinh viên lớp này có lịch thi môn {ex_course.subject} vào khung giờ này")

    note_text = data.note.strip()
    if not note_text.lower().startswith("[học bù]"):
        note_text = f"[Học bù] {note_text}"

    sched = Schedule(
        course_id=course.id,
        day=DAY_NAMES[data.session_date.weekday()],
        start_slot=data.shift,
        duration_slots=2,
        shift=data.shift,
        room=room_code,
        semester=course.semester,
        session_no=1,
        session_status="SCHEDULED",
        session_type="REGULAR",  # Đẩy thẳng lên thời khóa biểu và coi như một buổi học chính thức
        session_date=data.session_date,
        start_time=start_t,
        end_time=end_t,
        note=note_text,
    )
    db.add(sched)
    db.flush()

    # Re-number active sessions chronologically so timetable & attendance matrix stay ordered
    active_sessions = (
        db.query(Schedule)
        .filter(Schedule.course_id == course.id, Schedule.session_status != "CANCELLED")
        .order_by(Schedule.session_date, Schedule.shift, Schedule.id)
        .all()
    )
    for idx, item in enumerate(active_sessions, start=1):
        item.session_no = idx
    course.sessions_required = max(course.sessions_required, len(active_sessions))

    sem_rec = db.query(Semester).filter_by(code=course.semester).first()
    if sem_rec and (not sem_rec.end_date or data.session_date > sem_rec.end_date):
        sem_rec.end_date = data.session_date

    for student_id in my_students:
        db.add(Notification(
            user_id=student_id,
            title="Lịch học bù mới (đã cập nhật vào thời khóa biểu)",
            message=(
                f"{course.subject} ({course.class_name}): Buổi học bù ngày {data.session_date.strftime('%d/%m/%Y')} "
                f"Ca {data.shift} ({start_t.isoformat()[:5]}-{end_t.isoformat()[:5]}) tại {sched.room} đã được thêm vào thời khóa biểu chính thức. "
                f"Ghi chú: {data.note}"
            ),
            category="SCHEDULE",
        ))
    db.commit()
    db.refresh(sched)
    return {
        "message": "Không trùng lịch/phòng — đã thêm buổi học bù vào thời khóa biểu chính thức và gửi thông báo cho sinh viên",
        "schedule_id": sched.id,
        "session_no": sched.session_no,
    }


@router.patch("/course/{course_id}/sessions/{schedule_id}")
def update_session(
    course_id: int,
    schedule_id: int,
    data: SessionUpdatePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    course, schedule = _course_and_schedule_for_manager(course_id, schedule_id, db, user)
    old_room = schedule.room
    changed = data.model_dump(exclude={"reason"}, exclude_unset=True)
    from datetime import time as time_type
    for key, value in changed.items():
        if key in {"start_time", "end_time"}:
            value = time_type.fromisoformat(value) if value else None
        setattr(schedule, key, value)
    if "shift" in changed and changed["shift"]:
        schedule.start_slot = changed["shift"]
        _, st, et = SHIFTS[changed["shift"]]
        if "start_time" not in changed:
            schedule.start_time = st
        if "end_time" not in changed:
            schedule.end_time = et
    if "session_date" in changed and changed["session_date"]:
        schedule.day = DAY_NAMES[changed["session_date"].weekday()]
    schedule.note = data.reason

    students = db.query(CourseEnrollment.user_id).filter_by(course_id=course.id).all()
    status_label = "Đã báo nghỉ" if schedule.session_status == "CANCELLED" else f"Cập nhật buổi {schedule.session_no}"
    for (student_id,) in students:
        db.add(Notification(
            user_id=student_id,
            title=f"{course.subject}: {status_label}",
            message=f"{course.subject} ({course.class_name}): {data.reason}" + (f" · Phòng: {schedule.room}" if schedule.room != old_room else ""),
            category="SCHEDULE",
        ))
    db.commit()
    return {
        "message": "Đã cập nhật buổi học",
        "schedule_id": schedule.id,
        "session_status": schedule.session_status,
        "room": schedule.room,
        "session_date": schedule.session_date.isoformat() if schedule.session_date else None,
    }


@router.post("/course/{course_id}/sessions/{schedule_id}/scan-faces")
def scan_classroom_faces(
    course_id: int,
    schedule_id: int,
    data: FacePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    """Scan a classroom camera frame to recognize multiple enrolled students in real time."""
    course, schedule = _course_and_schedule_for_manager(course_id, schedule_id, db, user)
    if schedule.session_status != "OPEN":
        raise HTTPException(409, "Vui lòng nhấn 'Mở điểm danh' cho buổi học này trước khi bật Camera tự động")

    roster = (
        db.query(User, UserProfile, FaceProfile)
        .join(CourseEnrollment, CourseEnrollment.user_id == User.id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .join(FaceProfile, FaceProfile.user_id == User.id)
        .filter(CourseEnrollment.course_id == course.id)
        .all()
    )

    galleries = []
    for st, prof, face_prof in roster:
        try:
            gal = decrypt_embeddings(face_prof.embedding_encrypted)
            galleries.append({
                "student_id": st.id,
                "student_code": prof.student_code if prof else None,
                "full_name": st.full_name,
                "gallery": gal,
            })
        except Exception:
            continue

    try:
        scan_res = recognize_roster_in_frame(data.image_base64, galleries, settings.face_match_threshold)
    except Exception as exc:
        raise HTTPException(422, str(exc))

    existing_records = {
        rec.user_id: rec
        for rec in db.query(Attendance).filter_by(schedule_id=schedule.id).all()
    }
    removed_pairs = _removed_student_ids_for_schedules(db, [schedule.id])

    eligible_matches = []
    already_marked = []
    locked_removed = []

    for m in scan_res["matches"]:
        sid = m["student_id"]
        if (schedule.id, sid) in removed_pairs:
            locked_removed.append(m)
            continue
        rec = existing_records.get(sid)
        if rec and rec.status in {"PRESENT", "LATE", "EXCUSED"}:
            already_marked.append(m)
            continue
        eligible_matches.append(m)

    return {
        "faces_detected": scan_res["faces_detected"],
        "valid_faces": scan_res["valid_faces"],
        "matches": eligible_matches,
        "already_marked": already_marked,
        "locked_removed": locked_removed,
        "spoof_detected": scan_res.get("spoof_detected", []),
    }


@router.post("/course/{course_id}/sessions/{schedule_id}/batch-auto-checkin")
def batch_auto_checkin(
    course_id: int,
    schedule_id: int,
    data: BatchAutoCheckInPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    """Commit all students recognized during the Lecturer's large-camera session."""
    course, schedule = _course_and_schedule_for_manager(course_id, schedule_id, db, user)
    if schedule.session_status == "CANCELLED":
        raise HTTPException(409, "Buổi học đã bị hủy")

    enrolled_ids = {
        uid for (uid,) in db.query(CourseEnrollment.user_id).filter_by(course_id=course.id).all()
    }
    removed_pairs = _removed_student_ids_for_schedules(db, [schedule.id])
    local_now = _local_now()
    start_t, _ = _session_times(schedule)

    late_minutes = 0
    if schedule.session_date and start_t and schedule.session_date == local_now.date():
        session_start_dt = datetime.combine(schedule.session_date, start_t)
        if local_now > session_start_dt:
            late_minutes = int((local_now - session_start_dt).total_seconds() // 60)

    saved_count = 0
    late_count = 0
    absent_late_count = 0
    skipped_locked = 0
    details = []
    seen_ids = set()

    for item in data.students:
        sid = item.student_id
        if sid in seen_ids or sid not in enrolled_ids:
            continue
        seen_ids.add(sid)

        if (schedule.id, sid) in removed_pairs:
            skipped_locked += 1
            details.append({"student_id": sid, "status": "LOCKED_REMOVED"})
            continue

        existing = db.query(Attendance).filter_by(user_id=sid, schedule_id=schedule.id).first()
        if existing and existing.status in {"PRESENT", "LATE", "EXCUSED"}:
            continue

        approved_late = (
            db.query(AttendanceRequest)
            .filter_by(
                student_id=sid,
                schedule_id=schedule.id,
                request_type="LATE_PERMISSION",
                status="APPROVED",
            )
            .order_by(AttendanceRequest.requested_minutes.desc())
            .first()
        )
        allowed_late = (
            max(settings.late_threshold_minutes, approved_late.requested_minutes or 0)
            if approved_late
            else settings.late_threshold_minutes
        )

        if late_minutes > allowed_late:
            final_status = "ABSENT"
            absent_late_count += 1
        elif late_minutes > 0:
            final_status = "LATE"
            late_count += 1
            saved_count += 1
        else:
            final_status = "PRESENT"
            saved_count += 1

        if existing is None:
            record = Attendance(
                user_id=sid,
                schedule_id=schedule.id,
                status=final_status,
                confidence=item.confidence,
                late_minutes=late_minutes,
                checked_at=local_now,
            )
            db.add(record)
            db.flush()
        else:
            existing.status = final_status
            existing.confidence = item.confidence
            existing.late_minutes = late_minutes
            existing.checked_at = local_now
            record = existing

        snap = item.snapshot_image or data.snapshot_image
        evidence = db.query(AttendanceEvidence).filter_by(attendance_id=record.id).first()
        if evidence is None:
            db.add(AttendanceEvidence(
                attendance_id=record.id,
                method="AUTO_CAM",
                image_encrypted=encrypt_face_image(snap) if snap else None,
                actor_user_id=user.id,
            ))
        else:
            evidence.method = "AUTO_CAM"
            evidence.actor_user_id = user.id
            if snap:
                evidence.image_encrypted = encrypt_face_image(snap)
            evidence.created_at = datetime.utcnow()

        db.add(Notification(
            user_id=sid,
            title="Điểm danh Camera lớp học",
            message=f"Giảng viên đã ghi nhận điểm danh môn {course.subject} (Buổi {schedule.session_no}): {final_status}" + (f" (muộn {late_minutes} phút)" if late_minutes > 0 else ""),
            category="ATTENDANCE",
        ))
        details.append({"student_id": sid, "status": final_status, "late_minutes": late_minutes})

    db.commit()
    return {
        "message": f"Đã lưu điểm danh tự động cho {saved_count} sinh viên có mặt" + (f", {absent_late_count} sinh viên muộn quá quy định" if absent_late_count else "") + (f", bỏ qua {skipped_locked} sinh viên đã bị khóa" if skipped_locked else ""),
        "saved_count": saved_count,
        "late_count": late_count,
        "absent_late_count": absent_late_count,
        "skipped_locked": skipped_locked,
        "details": details,
    }


@router.post("/course/{course_id}/sessions/{schedule_id}/students/{student_id}/manual")
def mark_attendance_manually(
    course_id: int,
    schedule_id: int,
    student_id: int,
    data: AttendanceAdjustmentPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    course, schedule = _course_and_schedule_for_manager(course_id, schedule_id, db, user)
    if not db.query(CourseEnrollment).filter_by(course_id=course.id, user_id=student_id).first():
        raise HTTPException(404, "Sinh viên không thuộc học phần này")
    if _is_attendance_removed(db, student_id, schedule.id):
        raise HTTPException(409, "Sinh viên này đã bị xóa điểm danh trong buổi học và không được phép điểm danh lại.")
    record = db.query(Attendance).filter_by(user_id=student_id, schedule_id=schedule.id).first()
    old_status = record.status if record else "ABSENT"
    now = _local_now()
    if record is None:
        record = Attendance(user_id=student_id, schedule_id=schedule.id, status="PRESENT", confidence=0, late_minutes=0, checked_at=now)
        db.add(record)
        db.flush()
    else:
        record.status = "PRESENT"
        record.confidence = 0
        record.late_minutes = 0
        record.checked_at = now
    evidence = db.query(AttendanceEvidence).filter_by(attendance_id=record.id).first()
    if evidence is None:
        db.add(AttendanceEvidence(attendance_id=record.id, method="MANUAL", actor_user_id=user.id))
    else:
        evidence.method = "MANUAL"
        evidence.actor_user_id = user.id
        evidence.created_at = datetime.utcnow()
    db.add(AttendanceAdjustment(
        student_id=student_id,
        schedule_id=schedule.id,
        actor_user_id=user.id,
        action="MANUAL_MARK",
        old_status=old_status,
        new_status="PRESENT",
        reason=data.reason,
    ))
    db.add(Notification(
        user_id=student_id,
        title="Điểm danh thủ công",
        message=f"Giảng viên đã điểm danh Có mặt cho bạn ở môn {course.subject} (Buổi {schedule.session_no}). Lý do: {data.reason}",
        category="ATTENDANCE",
    ))
    db.commit()
    return {"message": "Đã điểm danh thủ công thành công", "status": "PRESENT", "attendance_id": record.id}


@router.delete("/course/{course_id}/sessions/{schedule_id}/students/{student_id}")
def remove_attendance_manually(
    course_id: int,
    schedule_id: int,
    student_id: int,
    data: AttendanceAdjustmentPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    course, schedule = _course_and_schedule_for_manager(course_id, schedule_id, db, user)
    if not db.query(CourseEnrollment).filter_by(course_id=course.id, user_id=student_id).first():
        raise HTTPException(404, "Sinh viên không thuộc học phần này")
    record = db.query(Attendance).filter_by(user_id=student_id, schedule_id=schedule.id).first()
    if record is None:
        raise HTTPException(404, "Sinh viên chưa có bản ghi điểm danh")
    db.add(AttendanceAdjustment(
        student_id=student_id,
        schedule_id=schedule.id,
        actor_user_id=user.id,
        action="REMOVE_ATTENDANCE",
        old_status=record.status,
        new_status="ABSENT",
        reason=data.reason,
    ))
    db.add(Notification(
        user_id=student_id,
        title="Hủy kết quả điểm danh",
        message=f"Giảng viên đã xóa điểm danh môn {course.subject} (Buổi {schedule.session_no}). Lý do: {data.reason}",
        category="ATTENDANCE",
    ))
    db.query(AttendanceEvidence).filter_by(attendance_id=record.id).delete(synchronize_session=False)
    db.delete(record)
    db.commit()
    return {"message": "Đã xóa điểm danh của sinh viên"}


@router.patch("/course/{course_id}/sessions/{schedule_id}/students/{student_id}")
def adjust_attendance(
    course_id: int,
    schedule_id: int,
    student_id: int,
    data: AttendanceStatusPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    course, schedule = _course_and_schedule_for_manager(course_id, schedule_id, db, user)
    if not db.query(CourseEnrollment).filter_by(course_id=course.id, user_id=student_id).first():
        raise HTTPException(404, "Sinh viên không thuộc học phần này")
    if data.status in {"PRESENT", "LATE"} and _is_attendance_removed(db, student_id, schedule.id):
        raise HTTPException(409, "Sinh viên này đã bị xóa điểm danh trong buổi học và không được phép điểm danh lại.")
    record = db.query(Attendance).filter_by(user_id=student_id, schedule_id=schedule.id).first()
    old_status = record.status if record else "ABSENT"
    if record is None:
        record = Attendance(user_id=student_id, schedule_id=schedule.id, status=data.status, confidence=0, checked_at=_local_now())
        db.add(record)
    else:
        record.status = data.status
        record.checked_at = _local_now()
    db.add(AttendanceAdjustment(
        student_id=student_id,
        schedule_id=schedule.id,
        actor_user_id=user.id,
        action="STATUS_ADJUSTMENT",
        old_status=old_status,
        new_status=data.status,
        reason=data.reason,
    ))
    db.add(Notification(
        user_id=student_id,
        title="Cập nhật trạng thái điểm danh",
        message=f"Điểm danh môn {course.subject} (Buổi {schedule.session_no}) đổi thành {data.status}. Lý do: {data.reason}",
        category="ATTENDANCE",
    ))
    db.commit()
    return {"message": "Đã cập nhật trạng thái điểm danh", "status": data.status}


@router.get("/records/{attendance_id}/image")
def attendance_image(attendance_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("LECTURER", "ADMIN"))):
    record = db.get(Attendance, attendance_id)
    if not record:
        raise HTTPException(404, "Không tìm thấy bản ghi điểm danh")
    schedule = db.get(Schedule, record.schedule_id)
    course = db.get(Course, schedule.course_id) if schedule else None
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không được xem ảnh điểm danh của lớp khác")
    evidence = db.query(AttendanceEvidence).filter_by(attendance_id=record.id).first()
    if not evidence or not evidence.image_encrypted:
        raise HTTPException(404, "Bản ghi này không có ảnh điểm danh")
    return {
        "image_base64": base64.b64encode(decrypt_face_image(evidence.image_encrypted)).decode("ascii"),
        "content_type": "image/jpeg",
    }
