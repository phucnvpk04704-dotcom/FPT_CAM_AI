from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.entities import (
    Attendance,
    Course,
    CourseEnrollment,
    Room,
    Schedule,
    Semester,
    User,
    UserProfile,
)
from app.services.scheduler import SHIFTS

router = APIRouter(prefix="/schedules", tags=["Schedules"])


@router.get("/semesters")
def list_semesters(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.query(Semester).order_by(Semester.is_active.desc(), Semester.code.desc()).all()
    return [
        {
            "id": s.id,
            "code": s.code,
            "start_date": s.start_date.isoformat() if s.start_date else None,
            "end_date": s.end_date.isoformat() if s.end_date else None,
            "is_active": s.is_active,
        }
        for s in rows
    ]


@router.get("/rooms")
def list_available_rooms(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [
        {
            "room_code": r.room_code,
            "room_type": r.room_type,
            "capacity": r.capacity,
            "building": r.building,
        }
        for r in db.query(Room).filter_by(is_active=True).order_by(Room.room_code).all()
    ]


@router.get("/me")
def my_schedule(semester: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(Schedule, Course).join(Course, Course.id == Schedule.course_id)
    if semester:
        q = q.filter(Schedule.semester == semester)

    profile = None
    if user.role in {"STUDENT", "LECTURER"}:
        profile = db.query(UserProfile).filter_by(user_id=user.id).first()
        if user.role == "STUDENT":
            q = q.join(CourseEnrollment, CourseEnrollment.course_id == Course.id).filter(CourseEnrollment.user_id == user.id)
        else:
            q = q.filter(Course.lecturer_id == user.id)

    rows = q.order_by(Schedule.session_date, Schedule.shift, Schedule.start_slot, Schedule.session_no).all()

    attendance_by_schedule = {}
    if user.role == "STUDENT":
        attendance_by_schedule = {
            a.schedule_id: a for a in db.query(Attendance).filter_by(user_id=user.id).all()
        }

    my_code = (
        profile.student_code if user.role == "STUDENT" and profile
        else profile.lecturer_code if user.role == "LECTURER" and profile
        else None
    )

    result = []
    for s, c in rows:
        shift_num = s.shift or s.start_slot
        shift_label, default_start, default_end = SHIFTS.get(shift_num, (f"Ca {shift_num}", None, None))
        start_t = s.start_time or default_start
        end_t = s.end_time or default_end
        att = attendance_by_schedule.get(s.id)
        result.append({
            "schedule_id": s.id,
            "course_id": c.id,
            "subject": c.subject,
            "subject_code": c.subject_code,
            "lecturer": c.lecturer_name,
            "class_name": c.class_name,
            "room_type": c.room_type,
            "display_code": my_code,
            "day": s.day,
            "shift": shift_num,
            "shift_label": shift_label,
            "start_slot": s.start_slot,
            "duration_slots": s.duration_slots,
            "room": s.room,
            "semester": s.semester,
            "session_no": s.session_no,
            "session_status": s.session_status,
            "session_type": s.session_type,
            "note": s.note,
            "session_date": s.session_date.isoformat() if s.session_date else None,
            "start_time": start_t.isoformat()[:5] if start_t else None,
            "end_time": end_t.isoformat()[:5] if end_t else None,
            "attendance_status": (
                att.status if att
                else "ABSENT" if s.session_status == "COMPLETED"
                else "NOT_MARKED"
            ) if user.role == "STUDENT" else "TEACHING" if user.role == "LECTURER" else None,
            "late_minutes": att.late_minutes if att else 0,
            "checked_at": att.checked_at.isoformat() if att and att.checked_at else None,
        })
    return result
