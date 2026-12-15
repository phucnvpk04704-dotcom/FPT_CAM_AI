import csv
from io import BytesIO, StringIO

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.security import require_roles
from app.db.session import get_db
from app.models.entities import Attendance, AttendanceRequest, Course, CourseEnrollment, PlatformIssue, Room, Schedule, User, UserProfile

router = APIRouter(prefix="/reports", tags=["Reports"])


def _spreadsheet_response(headers, rows, filename, sheet_title):
    try:
        from openpyxl import Workbook
    except ImportError:
        output = StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(rows)
        csv_name = filename.rsplit(".", 1)[0] + ".csv"
        return StreamingResponse(BytesIO(("\ufeff" + output.getvalue()).encode("utf-8")),
                                 media_type="text/csv; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{csv_name}"'})

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = sheet_title
    sheet.append(headers)
    for row in rows:
        sheet.append(row)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        letter = column[0].column_letter
        sheet.column_dimensions[letter].width = min(max(max(len(str(cell.value or "")) for cell in column) + 2, 12), 32)
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


def _course_report(course_id: int, db: Session, actor: User):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Course not found")
    if actor.role == "LECTURER" and course.lecturer_id != actor.id:
        raise HTTPException(403, "You cannot view another lecturer's course")

    sessions = (db.query(Schedule).filter_by(course_id=course.id)
                .filter(Schedule.session_status != "CANCELLED")
                .order_by(Schedule.day, Schedule.session_no).all())
    roster = (db.query(User, UserProfile)
              .join(CourseEnrollment, CourseEnrollment.user_id == User.id)
              .outerjoin(UserProfile, UserProfile.user_id == User.id)
              .filter(CourseEnrollment.course_id == course.id).order_by(User.full_name).all())
    session_ids = [session.id for session in sessions]
    records = db.query(Attendance).filter(Attendance.schedule_id.in_(session_ids)).all() if session_ids else []
    by_pair = {(record.schedule_id, record.user_id): record for record in records}
    students = []
    total_required = sum(session.session_status == "COMPLETED" for session in sessions)
    overall = {"PRESENT": 0, "LATE": 0, "EXCUSED": 0, "ABSENT": 0, "REVIEW": 0, "PENDING": 0}
    for user, profile in roster:
        counts = dict.fromkeys(overall, 0)
        history = []
        for session in sessions:
            record = by_pair.get((session.id, user.id))
            status = record.status if record else "ABSENT" if session.session_status == "COMPLETED" else "UPCOMING"
            if record or session.session_status == "COMPLETED":
                counts[status] = counts.get(status, 0) + 1
                overall[status] = overall.get(status, 0) + 1
            history.append({"schedule_id": session.id, "session_no": session.session_no,
                            "day": session.day, "date": session.session_date.isoformat() if session.session_date else None,
                            "status": status, "checked_at": record.checked_at.isoformat() if record else None})
        attended = counts["PRESENT"] + counts["LATE"]
        evaluated = sum(session.session_status == "COMPLETED" or (session.id, user.id) in by_pair for session in sessions)
        students.append({"student_id": user.id, "student_code": profile.student_code if profile else None,
                         "student": user.full_name, "username": user.username, "total_sessions": evaluated,
                         **counts, "attendance_rate_percent": round(attended * 100 / evaluated, 2) if evaluated else 0,
                         "absence_rate_percent": round(counts["ABSENT"] * 100 / evaluated, 2) if evaluated else 0,
                         "history": history})
    return {"course": {"course_id": course.id, "subject": course.subject, "class_name": course.class_name,
                       "semester": course.semester, "lecturer": course.lecturer_name},
            "sessions": [{"schedule_id": item.id, "session_no": item.session_no, "day": item.day,
                          "date": item.session_date.isoformat() if item.session_date else None,
                          "start_slot": item.start_slot, "start_time": item.start_time.isoformat() if item.start_time else None,
                          "end_time": item.end_time.isoformat() if item.end_time else None,
                          "room": item.room, "status": item.session_status} for item in sessions],
            "summary": {"student_count": len(roster), "session_count": total_required, **overall},
            "students": students}


@router.get("/me")
def student_report(db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    query = (db.query(Schedule, Course).join(Course, Course.id == Schedule.course_id)
             .join(CourseEnrollment, CourseEnrollment.course_id == Course.id)
             .filter(CourseEnrollment.user_id == user.id, Schedule.session_status != "CANCELLED"))
    rows = query.order_by(Schedule.semester.desc(), Schedule.day, Schedule.session_no).all()
    attendances = {item.schedule_id: item for item in db.query(Attendance).filter_by(user_id=user.id).all()}
    items = []
    summary = {"total_sessions": 0, "PRESENT": 0, "LATE": 0, "EXCUSED": 0, "ABSENT": 0, "REVIEW": 0, "PENDING": 0}
    for session, course in rows:
        record = attendances.get(session.id)
        status = record.status if record else "ABSENT" if session.session_status == "COMPLETED" else "UPCOMING"
        if record or session.session_status == "COMPLETED":
            summary["total_sessions"] += 1
            summary[status] = summary.get(status, 0) + 1
        items.append({"schedule_id": session.id, "subject": course.subject, "class_name": course.class_name,
                      "semester": session.semester, "day": session.day, "session_no": session.session_no,
                      "date": session.session_date.isoformat() if session.session_date else None,
                      "start_slot": session.start_slot, "room": session.room, "status": status,
                      "checked_at": record.checked_at.isoformat() if record else None})
    total = summary["total_sessions"]
    summary["attendance_rate_percent"] = round((summary["PRESENT"] + summary["LATE"]) * 100 / total, 2) if total else 0
    summary["absence_rate_percent"] = round(summary["ABSENT"] * 100 / total, 2) if total else 0
    return {"summary": summary, "sessions": items}


@router.get("/course/{course_id}")
def course_report(course_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("LECTURER", "ADMIN"))):
    return _course_report(course_id, db, user)


@router.get("/me/export.xlsx")
def export_student_report(db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    data = student_report(db, user)
    rows = [[item["subject"], item["class_name"], item["semester"], item["session_no"],
             item["date"] or item["day"], item["room"], item["status"], item["checked_at"]]
            for item in data["sessions"]]
    return _spreadsheet_response(["Subject", "Class", "Semester", "Session", "Date", "Room", "Status", "Checked at"],
                                 rows, "my-attendance.xlsx", "My attendance")


@router.get("/course/{course_id}/export.xlsx")
def export_course_report(course_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("LECTURER", "ADMIN"))):
    data = _course_report(course_id, db, user)
    rows = [[student["student_code"], student["student"], student["username"], student["total_sessions"],
             student["PRESENT"], student["LATE"], student["EXCUSED"], student["ABSENT"],
             student["attendance_rate_percent"], student["absence_rate_percent"]]
            for student in data["students"]]
    filename = f"attendance-{data['course']['class_name']}-{data['course']['semester']}.xlsx"
    return _spreadsheet_response(["Student code", "Student", "Username", "Sessions", "Present", "Late", "Excused", "Absent", "Attendance %", "Absence %"],
                                 rows, filename, "Attendance")


@router.get("/admin/summary")
def admin_summary(db: Session = Depends(get_db), user: User = Depends(require_roles("ADMIN"))):
    users = db.query(User).filter(User.is_active == True).all()  # noqa: E712
    courses = db.query(Course).all()
    schedules = db.query(Schedule).filter(Schedule.session_status != "CANCELLED").all()
    schedule_ids = [session.id for session in schedules]
    course_ids = [course.id for course in courses]
    enrollments = db.query(CourseEnrollment).filter(CourseEnrollment.course_id.in_(course_ids)).all() if course_ids else []
    roster_by_course = {}
    for enrollment in enrollments:
        roster_by_course.setdefault(enrollment.course_id, set()).add(enrollment.user_id)
    eligible = {(session.id, user_id) for session in schedules if session.session_status == "COMPLETED"
                for user_id in roster_by_course.get(session.course_id, set())}
    records = db.query(Attendance).filter(Attendance.schedule_id.in_(schedule_ids)).all() if schedule_ids else []
    attendance_by_pair = {(record.schedule_id, record.user_id): record for record in records if (record.schedule_id, record.user_id) in eligible}
    counts = {"PRESENT": 0, "LATE": 0, "EXCUSED": 0, "ABSENT": 0, "REVIEW": 0, "PENDING": 0}
    for pair in eligible:
        status = attendance_by_pair[pair].status if pair in attendance_by_pair else "ABSENT"
        counts[status] = counts.get(status, 0) + 1
    denominator = len(eligible)
    return {
        "students": sum(item.role == "STUDENT" for item in users),
        "lecturers": sum(item.role == "LECTURER" for item in users),
        "pending_users": db.query(User).filter(User.is_approved == False, User.is_active == True).count(),  # noqa: E712
        "courses": len(courses),
        "rooms": db.query(Room).filter_by(is_active=True).count(),
        "sessions": len(schedules),
        "attendance_records": len(attendance_by_pair),
        "present": counts["PRESENT"],
        "late": counts["LATE"],
        "excused": counts["EXCUSED"],
        "absent": counts["ABSENT"],
        "open_issues": db.query(PlatformIssue).filter(PlatformIssue.status.in_(["OPEN", "IN_PROGRESS"])).count(),
        "pending_requests": db.query(AttendanceRequest).filter_by(status="PENDING").count(),
        "attendance_rate_percent": round((counts["PRESENT"] + counts["LATE"]) * 100 / denominator, 2) if denominator else 0,
    }
