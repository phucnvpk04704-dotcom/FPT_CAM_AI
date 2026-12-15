from datetime import date
from app.services.scheduler import SHIFTS, SessionRequest, read_csv, solve_schedule


def test_csv_parse_by_major_class_and_schedule_no_conflict():
    raw = (
        "Môn học,Mã giảng viên,Mã lớp chuyên ngành,Số buổi học,Kiểu lớp học\n"
        "Cơ sở dữ liệu,GV001,SE1801,12,LAB\n"
        "Trí tuệ nhân tạo,GV001,SE1801,12,PROJECTOR\n"
        "Mạng máy tính,GV002,SE1802,12,STANDARD\n"
    ).encode("utf-8")
    courses, _ = read_csv(raw)
    assert len(courses) == 3
    assert courses[0]["class_name"] == "SE1801"

    # Simulate hydrating student codes from MajorClassMember
    roster_map = {
        "SE1801": ("SV0001", "SV0002", "SV0003"),
        "SE1802": ("SV0004", "SV0005"),
    }
    requests = [
        SessionRequest(
            row_no=c["row_no"],
            subject=c["subject"],
            subject_code=c["subject_code"],
            lecturer_code=c["lecturer_code"],
            student_codes=roster_map[c["class_name"]],
            class_name=c["class_name"],
            duration=2,
            room_type=c["room_type"],
            session_no=no,
        )
        for c in courses
        for no in range(1, c["sessions_required"] + 1)
    ]

    result = solve_schedule(requests, start_date=date(2026, 9, 7))
    assert len(result) == 36

    seen_lecturer = set()
    seen_student = set()
    seen_room = set()
    for x in result:
        r = x["request"]
        d = x["session_date"]
        sh = x["shift"]
        assert d.weekday() != 6
        assert sh in SHIFTS
        assert x["room"].startswith("P")
        assert len(x["room"]) >= 4
        assert (r.lecturer_code, d, sh) not in seen_lecturer
        seen_lecturer.add((r.lecturer_code, d, sh))
        assert (x["room"], d, sh) not in seen_room
        seen_room.add((x["room"], d, sh))
        for sc in r.student_codes:
            assert (sc, d, sh) not in seen_student
            seen_student.add((sc, d, sh))


def test_sparse_zigzag_vs_dense():
    raw_sparse = (
        "Môn học,Mã giảng viên,Mã lớp chuyên ngành,Số buổi học,Kiểu lớp học\n"
        "Lập trình Python,GV001,SE1801,10,Phòng thường\n"
    ).encode("utf-8")
    courses_s, _ = read_csv(raw_sparse)
    req_sparse = [
        SessionRequest(
            row_no=courses_s[0]["row_no"], subject=courses_s[0]["subject"], subject_code=None,
            lecturer_code="GV001", student_codes=("SV0001", "SV0002"), class_name="SE1801",
            duration=2, room_type="STANDARD", session_no=i,
        )
        for i in range(1, 11)
    ]
    res_sparse = solve_schedule(req_sparse, start_date=date(2026, 9, 7))
    dates = [x["session_date"] for x in res_sparse]
    assert all((dates[i + 1] - dates[i]).days >= 2 for i in range(len(dates) - 1))

    req_dense = [
        SessionRequest(
            row_no=2, subject="Dự án tốt nghiệp", subject_code=None,
            lecturer_code="GV001", student_codes=("SV0001", "SV0002"), class_name="SE1801",
            duration=2, room_type="LAB", session_no=i,
        )
        for i in range(1, 66)
    ]
    res_dense = solve_schedule(req_dense, start_date=date(2026, 9, 7))
    assert len(res_dense) == 65


def test_csv_rejects_missing_columns():
    try:
        read_csv(b"subject,lecturer_code\nMath,GV001\n")
        assert False
    except ValueError as exc:
        assert "CSV thiếu cột bắt buộc" in str(exc)
