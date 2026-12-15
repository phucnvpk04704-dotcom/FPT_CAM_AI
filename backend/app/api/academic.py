from datetime import datetime, time
from io import BytesIO, StringIO
import csv
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.entities import (
    Attendance,
    Course,
    CourseEnrollment,
    ExamSchedule,
    Grade,
    Notification,
    PlatformIssue,
    Schedule,
    User,
    UserProfile,
)
from app.schemas.common import (
    BulkGradePayload,
    ExamSchedulePayload,
    PlatformIssueCreatePayload,
    PlatformIssueUpdatePayload,
)

router = APIRouter(tags=["Academic & Platform"])


def _compute_grade_metrics(att, proc, mid, fin, att_rate: float):
    parts = [
        (att, 0.10),
        (proc, 0.30),
        (mid, 0.20),
        (fin, 0.40),
    ]
    available = [(val, w) for val, w in parts if val is not None]
    if not available:
        return None, None, "IN_PROGRESS"
    # If all 4 components present, weighted 10-30-20-40; otherwise normalize over entered components
    total_weight = sum(w for _, w in available)
    total = round(sum(val * w for val, w in available) / total_weight, 2)
    if total >= 9.0:
        letter = "A+"
    elif total >= 8.5:
        letter = "A"
    elif total >= 8.0:
        letter = "B+"
    elif total >= 7.0:
        letter = "B"
    elif total >= 6.5:
        letter = "C+"
    elif total >= 5.5:
        letter = "C"
    elif total >= 5.0:
        letter = "D+"
    elif total >= 4.0:
        letter = "D"
    else:
        letter = "F"

    if fin is None:
        status = "IN_PROGRESS"
    elif total >= 5.0 and att_rate >= 80.0:
        status = "PASSED"
    else:
        status = "FAILED"
    return total, letter, status


def _student_attendance_summary_for_course(db: Session, course_id: int, student_id: int):
    schedules = (
        db.query(Schedule)
        .filter_by(course_id=course_id)
        .filter(Schedule.session_status != "CANCELLED")
        .all()
    )
    sched_ids = [s.id for s in schedules]
    records = (
        db.query(Attendance)
        .filter(Attendance.user_id == student_id, Attendance.schedule_id.in_(sched_ids))
        .all()
        if sched_ids else []
    )
    by_sched = {r.schedule_id: r for r in records}
    completed = sum(1 for s in schedules if s.session_status == "COMPLETED" or s.id in by_sched)
    present = sum(1 for s in schedules if (by_sched.get(s.id) and by_sched[s.id].status in {"PRESENT", "LATE", "EXCUSED"}))
    absent = sum(
        1 for s in schedules
        if (by_sched.get(s.id) and by_sched[s.id].status == "ABSENT")
        or (s.id not in by_sched and s.session_status == "COMPLETED")
    )
    evaluated = present + absent
    att_rate = round(present * 100 / evaluated, 1) if evaluated else 100.0
    return {
        "total_sessions": len(schedules),
        "completed_sessions": completed,
        "present_count": present,
        "absent_count": absent,
        "attendance_rate_percent": att_rate,
        "exam_eligible": att_rate >= 80.0,
    }


# ============================================================
# STUDENT COURSES SUMMARY
# ============================================================

@router.get("/courses/me")
def student_my_courses(semester: str | None = Query(None), db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    q = (
        db.query(Course)
        .join(CourseEnrollment, CourseEnrollment.course_id == Course.id)
        .filter(CourseEnrollment.user_id == user.id)
    )
    if semester:
        q = q.filter(Course.semester == semester)
    courses = q.order_by(Course.semester.desc(), Course.subject).all()

    items = []
    for c in courses:
        att = _student_attendance_summary_for_course(db, c.id, user.id)
        grade = db.query(Grade).filter_by(course_id=c.id, student_id=user.id).first()
        exams = db.query(ExamSchedule).filter_by(course_id=c.id).order_by(ExamSchedule.exam_date).all()
        lecturer_profile = db.query(UserProfile).filter_by(user_id=c.lecturer_id).first() if c.lecturer_id else None
        items.append({
            "course_id": c.id,
            "subject": c.subject,
            "subject_code": c.subject_code,
            "class_name": c.class_name,
            "semester": c.semester,
            "room_type": c.room_type,
            "description": c.description,
            "lecturer": c.lecturer_name,
            "lecturer_code": lecturer_profile.lecturer_code if lecturer_profile else None,
            **att,
            "grade": {
                "attendance_score": grade.attendance_score if grade else None,
                "process_score": grade.process_score if grade else None,
                "midterm_score": grade.midterm_score if grade else None,
                "final_score": grade.final_score if grade else None,
                "total_score": grade.total_score if grade else None,
                "letter_grade": grade.letter_grade if grade else None,
                "status": grade.status if grade else "IN_PROGRESS",
                "note": grade.note if grade else None,
            },
            "exams": [
                {
                    "id": ex.id,
                    "exam_type": ex.exam_type,
                    "exam_date": ex.exam_date.isoformat(),
                    "start_time": ex.start_time.isoformat()[:5],
                    "end_time": ex.end_time.isoformat()[:5],
                    "room": ex.room,
                    "note": ex.note,
                }
                for ex in exams
            ],
        })
    return items


# ============================================================
# GRADES (BẢNG ĐIỂM)
# ============================================================

@router.get("/grades/me")
def student_grades(semester: str | None = Query(None), db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT"))):
    courses = student_my_courses(semester=semester, db=db, user=user)
    scored = [c["grade"]["total_score"] for c in courses if c["grade"]["total_score"] is not None]
    gpa = round(sum(scored) / len(scored), 2) if scored else None
    return {
        "gpa": gpa,
        "passed_count": sum(1 for c in courses if c["grade"]["status"] == "PASSED"),
        "total_courses": len(courses),
        "courses": courses,
    }


@router.get("/grades/course/{course_id}")
def course_gradebook(course_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("LECTURER", "ADMIN"))):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không được xem bảng điểm của giảng viên khác")

    roster = (
        db.query(User, UserProfile)
        .join(CourseEnrollment, CourseEnrollment.user_id == User.id)
        .outerjoin(UserProfile, UserProfile.user_id == User.id)
        .filter(CourseEnrollment.course_id == course_id)
        .order_by(UserProfile.student_code, User.full_name)
        .all()
    )
    grades = {g.student_id: g for g in db.query(Grade).filter_by(course_id=course_id).all()}

    students = []
    for student, profile in roster:
        att = _student_attendance_summary_for_course(db, course_id, student.id)
        g = grades.get(student.id)
        students.append({
            "student_id": student.id,
            "student_code": profile.student_code if profile else None,
            "student": student.full_name,
            "email": student.email,
            "attendance_rate_percent": att["attendance_rate_percent"],
            "absent_count": att["absent_count"],
            "exam_eligible": att["exam_eligible"],
            "attendance_score": g.attendance_score if g else None,
            "process_score": g.process_score if g else None,
            "midterm_score": g.midterm_score if g else None,
            "final_score": g.final_score if g else None,
            "total_score": g.total_score if g else None,
            "letter_grade": g.letter_grade if g else None,
            "status": g.status if g else "IN_PROGRESS",
            "note": g.note if g else None,
        })

    return {
        "course": {
            "course_id": course.id,
            "subject": course.subject,
            "class_name": course.class_name,
            "semester": course.semester,
            "lecturer": course.lecturer_name,
        },
        "students": students,
    }


@router.put("/grades/course/{course_id}")
def save_course_grades(
    course_id: int,
    data: BulkGradePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không được nhập điểm lớp của giảng viên khác")

    enrolled_ids = {uid for (uid,) in db.query(CourseEnrollment.user_id).filter_by(course_id=course_id).all()}
    updated = 0
    for item in data.items:
        if item.student_id not in enrolled_ids:
            continue
        att = _student_attendance_summary_for_course(db, course_id, item.student_id)
        total, letter, status = _compute_grade_metrics(
            item.attendance_score,
            item.process_score,
            item.midterm_score,
            item.final_score,
            att["attendance_rate_percent"],
        )
        grade = db.query(Grade).filter_by(course_id=course_id, student_id=item.student_id).first()
        if not grade:
            grade = Grade(course_id=course_id, student_id=item.student_id)
            db.add(grade)
        grade.attendance_score = item.attendance_score
        grade.process_score = item.process_score
        grade.midterm_score = item.midterm_score
        grade.final_score = item.final_score
        grade.total_score = total
        grade.letter_grade = letter
        grade.status = status
        grade.note = item.note
        grade.updated_by = user.id
        grade.updated_at = datetime.utcnow()
        updated += 1
        db.add(Notification(
            user_id=item.student_id,
            title="Cập nhật bảng điểm",
            message=f"Điểm môn {course.subject} ({course.class_name}) đã được cập nhật" + (f" · Tổng kết: {total}" if total is not None else "."),
            category="GRADE",
        ))
    db.commit()
    return {"message": f"Đã lưu bảng điểm cho {updated} sinh viên"}


@router.post("/grades/course/{course_id}/sync-attendance")
def sync_attendance_grades(
    course_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không có quyền thao tác")

    enrolled_ids = [uid for (uid,) in db.query(CourseEnrollment.user_id).filter_by(course_id=course_id).all()]
    for student_id in enrolled_ids:
        att = _student_attendance_summary_for_course(db, course_id, student_id)
        att_score = round(att["attendance_rate_percent"] / 10.0, 2)
        grade = db.query(Grade).filter_by(course_id=course_id, student_id=student_id).first()
        if not grade:
            grade = Grade(course_id=course_id, student_id=student_id)
            db.add(grade)
        grade.attendance_score = att_score
        total, letter, status = _compute_grade_metrics(
            att_score, grade.process_score, grade.midterm_score, grade.final_score, att["attendance_rate_percent"]
        )
        grade.total_score = total
        grade.letter_grade = letter
        grade.status = status
        grade.updated_by = user.id
        grade.updated_at = datetime.utcnow()
    db.commit()
    return {"message": "Đã tự động quy đổi điểm chuyên cần từ dữ liệu điểm danh"}


@router.get("/grades/course/{course_id}/export.xlsx")
def export_gradebook(course_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("LECTURER", "ADMIN"))):
    data = course_gradebook(course_id, db, user)
    headers = ["Mã SV", "Họ tên", "Email", "Chuyên cần (%)", "Điểm CC (10%)", "Quá trình (30%)", "Giữa kỳ (20%)", "Cuối kỳ (40%)", "Tổng kết", "Điểm chữ", "Trạng thái"]
    rows = [
        [
            s["student_code"], s["student"], s["email"], s["attendance_rate_percent"],
            s["attendance_score"], s["process_score"], s["midterm_score"], s["final_score"],
            s["total_score"], s["letter_grade"], s["status"],
        ]
        for s in data["students"]
    ]
    try:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "BangDiem"
        ws.append(headers)
        for r in rows:
            ws.append(r)
        out = BytesIO()
        wb.save(out)
        out.seek(0)
        fname = f"grades-{data['course']['class_name']}-{data['course']['semester']}.xlsx"
        return StreamingResponse(
            out,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )
    except ImportError:
        out = StringIO(newline="")
        w = csv.writer(out)
        w.writerow(headers)
        w.writerows(rows)
        return StreamingResponse(BytesIO(("\ufeff" + out.getvalue()).encode("utf-8")), media_type="text/csv; charset=utf-8")


# ============================================================
# EXAM SCHEDULES (ĐĂNG KÝ LỊCH THI)
# ============================================================

@router.get("/exams/me")
def my_exams(semester: str | None = Query(None), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(ExamSchedule, Course).join(Course, Course.id == ExamSchedule.course_id)
    if semester:
        q = q.filter(Course.semester == semester)
    if user.role == "STUDENT":
        q = q.join(CourseEnrollment, CourseEnrollment.course_id == Course.id).filter(CourseEnrollment.user_id == user.id)
    elif user.role == "LECTURER":
        q = q.filter(Course.lecturer_id == user.id)

    rows = q.order_by(ExamSchedule.exam_date, ExamSchedule.start_time).all()
    return [
        {
            "id": ex.id,
            "course_id": c.id,
            "subject": c.subject,
            "class_name": c.class_name,
            "semester": c.semester,
            "lecturer": c.lecturer_name,
            "exam_type": ex.exam_type,
            "exam_date": ex.exam_date.isoformat(),
            "start_time": ex.start_time.isoformat()[:5],
            "end_time": ex.end_time.isoformat()[:5],
            "room": ex.room,
            "note": ex.note,
        }
        for ex, c in rows
    ]


@router.post("/exams")
def create_exam(
    data: ExamSchedulePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("LECTURER", "ADMIN")),
):
    course = db.get(Course, data.course_id)
    if not course:
        raise HTTPException(404, "Không tìm thấy học phần")
    if user.role == "LECTURER" and course.lecturer_id != user.id:
        raise HTTPException(403, "Không được đăng ký lịch thi cho lớp của giảng viên khác")

    st = time.fromisoformat(data.start_time)
    et = time.fromisoformat(data.end_time)
    # Check room overlap on same exam_date
    existing_exams = db.query(ExamSchedule).filter(
        ExamSchedule.exam_date == data.exam_date,
        ExamSchedule.room == data.room.upper(),
    ).all()
    for ex in existing_exams:
        if not (et <= ex.start_time or st >= ex.end_time):
            raise HTTPException(409, f"Phòng {data.room.upper()} đã có lịch thi khác vào khung giờ này")

    exam = ExamSchedule(
        course_id=course.id,
        exam_type=data.exam_type,
        exam_date=data.exam_date,
        start_time=st,
        end_time=et,
        room=data.room.upper(),
        note=data.note,
        created_by=user.id,
    )
    db.add(exam)

    for (student_id,) in db.query(CourseEnrollment.user_id).filter_by(course_id=course.id).all():
        db.add(Notification(
            user_id=student_id,
            title=f"Lịch thi môn {course.subject}",
            message=f"Môn {course.subject} ({course.class_name}) có lịch thi {data.exam_type} ngày {data.exam_date.strftime('%d/%m/%Y')} ({data.start_time}-{data.end_time}) tại {exam.room}.",
            category="EXAM",
        ))
    db.commit()
    db.refresh(exam)
    return {"message": "Đã đăng ký lịch thi và thông báo tới toàn bộ sinh viên trong lớp", "id": exam.id}


@router.delete("/exams/{exam_id}")
def delete_exam(exam_id: int, db: Session = Depends(get_db), user: User = Depends(require_roles("LECTURER", "ADMIN"))):
    exam = db.get(ExamSchedule, exam_id)
    if not exam:
        raise HTTPException(404, "Không tìm thấy lịch thi")
    course = db.get(Course, exam.course_id)
    if user.role == "LECTURER" and course and course.lecturer_id != user.id:
        raise HTTPException(403, "Không có quyền xóa lịch thi của giảng viên khác")
    db.delete(exam)
    db.commit()
    return {"message": "Đã xóa lịch thi"}


# ============================================================
# PLATFORM ISSUES / SUPPORT TICKETS (QUẢN LÝ VẤN ĐỀ NỀN TẢNG)
# ============================================================

@router.get("/issues")
def list_issues(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(PlatformIssue, User).join(User, User.id == PlatformIssue.reporter_id)
    if user.role != "ADMIN":
        q = q.filter(PlatformIssue.reporter_id == user.id)
    rows = q.order_by(PlatformIssue.created_at.desc()).all()
    return [
        {
            "id": issue.id,
            "reporter_id": reporter.id,
            "reporter_name": reporter.full_name,
            "reporter_email": reporter.email,
            "reporter_role": reporter.role,
            "title": issue.title,
            "category": issue.category,
            "description": issue.description,
            "priority": issue.priority,
            "status": issue.status,
            "admin_response": issue.admin_response,
            "created_at": issue.created_at.isoformat(),
            "updated_at": issue.updated_at.isoformat(),
        }
        for issue, reporter in rows
    ]


@router.post("/issues")
def create_issue(
    data: PlatformIssueCreatePayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    issue = PlatformIssue(
        reporter_id=user.id,
        title=data.title.strip(),
        category=data.category,
        description=data.description.strip(),
        priority=data.priority,
        status="OPEN",
    )
    db.add(issue)
    admins = db.query(User).filter(User.role == "ADMIN", User.is_active == True).all()  # noqa: E712
    for adm in admins:
        db.add(Notification(
            user_id=adm.id,
            title=f"Sự cố mới ({data.category})",
            message=f"{user.full_name}: {data.title}",
            category="SYSTEM",
        ))
    db.commit()
    db.refresh(issue)
    return {"message": "Đã gửi phản ánh vấn đề tới Admin", "id": issue.id}


@router.patch("/issues/{issue_id}")
def update_issue(
    issue_id: int,
    data: PlatformIssueUpdatePayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("ADMIN")),
):
    issue = db.get(PlatformIssue, issue_id)
    if not issue:
        raise HTTPException(404, "Không tìm thấy vấn đề")
    issue.status = data.status
    issue.admin_response = data.admin_response
    issue.resolved_by = user.id
    issue.updated_at = datetime.utcnow()
    db.add(Notification(
        user_id=issue.reporter_id,
        title=f"Cập nhật xử lý sự cố: {issue.title}",
        message=f"Trạng thái: {data.status}." + (f" Phản hồi của Admin: {data.admin_response}" if data.admin_response else ""),
        category="SYSTEM",
    ))
    db.commit()
    return {"message": "Đã cập nhật trạng thái xử lý vấn đề"}
