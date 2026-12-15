import csv
import io
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, time, timedelta

DAYS_DEFAULT = ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
DAY_NAMES = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]

# 4 fixed 2-hour shifts per day (2 morning, 2 afternoon)
SHIFTS: dict[int, tuple[str, time, time]] = {
    1: ("Ca 1 (Sáng)", time(7, 30), time(9, 30)),
    2: ("Ca 2 (Sáng)", time(9, 45), time(11, 45)),
    3: ("Ca 3 (Chiều)", time(13, 0), time(15, 0)),
    4: ("Ca 4 (Chiều)", time(15, 15), time(17, 15)),
}

DEFAULT_ROOMS: list[tuple[str, str]] = (
    [(f"P{i:03d}", "STANDARD") for i in range(1, 11)]
    + [(f"P{i:03d}", "LAB") for i in range(11, 19)]
    + [(f"P{i:03d}", "PROJECTOR") for i in range(19, 25)]
)

LECTURER_CODE_RE = re.compile(r"^GV\d{3,}$")
STUDENT_CODE_RE = re.compile(r"^SV\d{4,}$")

HEADER_ALIASES = {
    "subject": {"subject", "mon_hoc", "môn học", "ten_mon_hoc", "tên môn học", "mon hoc", "ten mon hoc"},
    "lecturer_code": {
        "lecturer_code", "ma_giang_vien", "mã giảng viên", "ma giang vien",
        "mã số giảng viên", "mã số giảng viên phụ trách", "ma so giang vien",
        "ma so giang vien phu trach", "giang_vien",
    },
    "student_codes": {
        "student_codes", "ma_sinh_vien", "mã sinh viên", "ma sinh vien",
        "mã số sinh viên", "ma so sinh vien", "danh sach sinh vien", "sinh_vien",
    },
    "sessions": {"sessions", "so_buoi", "số buổi", "so buoi", "so_buoi_hoc", "số buổi học", "so buoi hoc"},
    "class_name": {
        "class_name", "class_id", "id_lop_hoc", "id lớp học", "id lop hoc",
        "lop", "lớp", "ma_lop", "mã lớp", "ten_lop", "tên lớp",
        "major_class_code", "ma_lop_chuyen_nganh", "mã lớp chuyên ngành", "ma lop chuyen nganh",
        "id_lop_chuyen_nganh", "id lớp chuyên ngành", "lop_chuyen_nganh", "lớp chuyên ngành",
    },
    "room_type": {
        "room_type", "kieu_lop_hoc", "kiểu lớp học", "kieu lop hoc",
        "loai_phong", "loại phòng", "loai phong", "kieu_phong", "kiểu phòng",
    },
    "department": {"department", "nganh", "ngành", "ngành học", "bo_mon", "bộ môn"},
    "subject_code": {"subject_code", "ma_mon", "mã môn", "mã môn học"},
}

ROOM_TYPE_ALIASES = {
    "STANDARD": "STANDARD",
    "THUONG": "STANDARD",
    "THƯỜNG": "STANDARD",
    "PHONG THUONG": "STANDARD",
    "PHÒNG THƯỜNG": "STANDARD",
    "NORMAL": "STANDARD",
    "LAB": "LAB",
    "PHONG LAB": "LAB",
    "PHÒNG LAB": "LAB",
    "THUC HANH": "LAB",
    "THỰC HÀNH": "LAB",
    "PROJECTOR": "PROJECTOR",
    "MAY CHIEU": "PROJECTOR",
    "MÁY CHIẾU": "PROJECTOR",
    "PHONG MAY CHIEU": "PROJECTOR",
    "PHÒNG MÁY CHIẾU": "PROJECTOR",
}


@dataclass(frozen=True)
class SessionRequest:
    row_no: int
    subject: str
    subject_code: str | None
    lecturer_code: str
    student_codes: tuple[str, ...]
    class_name: str
    duration: int
    room_type: str
    session_no: int


def _normalize_header_map(fieldnames: list[str] | None) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for raw_name in fieldnames or []:
        cleaned = (raw_name or "").strip().lower()
        for canonical, aliases in HEADER_ALIASES.items():
            if cleaned in aliases and canonical not in mapping:
                mapping[raw_name] = canonical
                break
        else:
            mapping[raw_name] = cleaned
    return mapping


def read_csv(file_bytes: bytes):
    try:
        text = file_bytes.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        header_map = _normalize_header_map(reader.fieldnames)
        canonical_headers = set(header_map.values())
        required = {"subject", "lecturer_code", "class_name", "sessions"}
        missing = required - canonical_headers
        if missing:
            raise ValueError(
                "CSV thiếu cột bắt buộc: " + ", ".join(sorted(missing))
                + ". Cần: môn học (subject), mã giảng viên (lecturer_code), mã lớp chuyên ngành (major_class_code / class_name), số buổi học (sessions)"
            )

        normalized = []
        for row in reader:
            item = {}
            for raw_key, value in row.items():
                if raw_key is None:
                    continue
                canonical_key = header_map.get(raw_key, raw_key.strip().lower())
                item[canonical_key] = (value or "").strip()
            if any(item.values()):
                normalized.append(item)

        courses, requests = [], []
        for row_no, row in enumerate(normalized, 2):
            subject = row.get("subject", "")
            lecturer_code = row.get("lecturer_code", "").upper()
            if not subject:
                raise ValueError(f"Dòng {row_no}: thiếu tên môn học")
            if not LECTURER_CODE_RE.fullmatch(lecturer_code):
                raise ValueError(f"Dòng {row_no}: mã giảng viên phải theo dạng GV001, GV002, ...")

            raw_codes = row.get("student_codes", "")
            student_codes = tuple(dict.fromkeys(
                code.strip().upper() for code in re.split(r"[;|,\s]+", raw_codes) if code.strip()
            ))
            invalid_codes = [code for code in student_codes if not STUDENT_CODE_RE.fullmatch(code)]
            if invalid_codes:
                raise ValueError(
                    f"Dòng {row_no}: mã sinh viên phải theo dạng SV0001, SV0002, ... (lỗi: {', '.join(invalid_codes[:5])})"
                )

            class_name = (row.get("class_name") or "").strip().upper()
            if not class_name:
                raise ValueError(f"Dòng {row_no}: thiếu mã lớp chuyên ngành (major_class_code / class_name)")

            try:
                session_count = int(row.get("sessions") or 0)
            except ValueError:
                raise ValueError(f"Dòng {row_no}: số buổi học phải là số nguyên")
            if not 1 <= session_count <= 90:
                raise ValueError(f"Dòng {row_no}: số buổi học phải từ 1 đến 90")

            raw_room_type = (row.get("room_type") or "STANDARD").strip().upper()
            room_type = ROOM_TYPE_ALIASES.get(raw_room_type)
            if not room_type:
                raise ValueError(
                    f"Dòng {row_no}: kiểu phòng '{raw_room_type}' không hợp lệ "
                    "(chỉ nhận STANDARD/Phòng thường, LAB/Phòng lab, PROJECTOR/Phòng máy chiếu)"
                )

            department = row.get("department") or None
            if department and len(department) > 160:
                raise ValueError(f"Dòng {row_no}: department không được vượt quá 160 ký tự")
            subject_code = (row.get("subject_code") or "").upper() or None

            course = {
                "row_no": row_no,
                "subject": subject,
                "subject_code": subject_code,
                "lecturer_code": lecturer_code,
                "student_codes": student_codes,
                "class_name": class_name,
                "sessions_required": session_count,
                "duration_slots": 2,  # 1 session = 2 hours (1 shift)
                "room_type": room_type,
                "department": department,
            }
            courses.append(course)
            requests.extend(
                SessionRequest(
                    row_no=row_no,
                    subject=subject,
                    subject_code=subject_code,
                    lecturer_code=lecturer_code,
                    student_codes=student_codes,
                    class_name=class_name,
                    duration=2,
                    room_type=room_type,
                    session_no=session_no,
                )
                for session_no in range(1, session_count + 1)
            )

        if not requests:
            raise ValueError("CSV không có dữ liệu học phần")
        return courses, requests
    except UnicodeDecodeError:
        raise ValueError("CSV phải được lưu dưới dạng UTF-8")


def build_teaching_days(start_date: date, end_date: date | None = None) -> list[date]:
    """Generate all Mon-Sat teaching dates within the semester window (Sunday off)."""
    if end_date is None:
        end_date = start_date + timedelta(days=89)  # 3-month default horizon (90 days)
    if end_date < start_date:
        raise ValueError("Ngày kết thúc học kỳ không được trước ngày bắt đầu")
    days: list[date] = []
    cur = start_date
    while cur <= end_date:
        if cur.weekday() != 6:  # 6 == Sunday (off)
            days.append(cur)
        cur += timedelta(days=1)
    if not days:
        raise ValueError("Khoảng thời gian học kỳ không có ngày học nào (Thứ 2 - Thứ 7)")
    return days


def solve_schedule(
    requests: list[SessionRequest],
    start_date: date | None = None,
    end_date: date | None = None,
    rooms: list[tuple[str, str]] | None = None,
    existing_occupied: set[tuple[str, date, int]] | None = None,
):
    """AI Smart Scheduler over a 3-month Mon-Sat horizon with 4 shifts/day (2h each).

    - Hard constraints: no lecturer, student, or room double-booking on any (date, shift),
      strict room_type matching (STANDARD / LAB / PROJECTOR), rooms P001+.
    - Adaptive spacing:
      * Sparse courses (ideal gap >= 2.2 days): Zig-zag mode (cách ngày, tránh các ngày liên tiếp).
      * Dense courses or heavy global load: Dense mode (cho phép xếp liên tiếp theo ngày để đủ buổi trong 3 tháng).
    """
    start_date = start_date or date.today()
    teaching_days = build_teaching_days(start_date, end_date)
    num_days = len(teaching_days)
    day_index_by_date = {d: idx for idx, d in enumerate(teaching_days)}
    room_pool = rooms or DEFAULT_ROOMS

    rooms_by_type: dict[str, list[str]] = defaultdict(list)
    for code, rtype in room_pool:
        rooms_by_type[rtype.upper()].append(code)

    # Group sessions by course row_no
    by_course: dict[int, list[SessionRequest]] = defaultdict(list)
    for req in requests:
        by_course[req.row_no].append(req)

    # Validate room availability per type
    for row_no, course_reqs in by_course.items():
        rtype = course_reqs[0].room_type
        if not rooms_by_type.get(rtype):
            raise ValueError(f"Không có phòng hoạt động nào thuộc loại '{rtype}' trong hệ thống (từ P001 trở đi)")

    # Compute resource demand for ordering & density classification
    lecturer_total = defaultdict(int)
    student_total = defaultdict(int)
    for req in requests:
        lecturer_total[req.lecturer_code] += 1
        for code in req.student_codes:
            student_total[code] += 1

    occupied: set[tuple[str, date, int]] = set(existing_occupied or set())
    resource_day_load: dict[tuple[str, date], int] = defaultdict(int)
    resource_shift_load: dict[tuple[str, int], int] = defaultdict(int)
    course_day_indices: dict[int, list[int]] = defaultdict(list)
    course_preferred_room: dict[int, str] = {}

    # Order courses: hardest (most total sessions / most students / busiest lecturer / scarce room type) first
    course_order = sorted(
        by_course.keys(),
        key=lambda row_no: (
            -len(by_course[row_no]),
            -len(by_course[row_no][0].student_codes),
            -lecturer_total[by_course[row_no][0].lecturer_code],
            -max(student_total[c] for c in by_course[row_no][0].student_codes),
            len(rooms_by_type[by_course[row_no][0].room_type]),
            row_no,
        ),
    )

    # Interleave course sessions across the horizon so dense courses don't starve sparse ones
    # Compute course mode (ZIGZAG vs DENSE) and ideal target day indices
    course_modes: dict[int, str] = {}
    session_queue: list[tuple[float, int, SessionRequest]] = []
    for priority_idx, row_no in enumerate(course_order):
        reqs = by_course[row_no]
        total_sessions = len(reqs)
        max_member_load = max(
            lecturer_total[reqs[0].lecturer_code],
            max(student_total[c] for c in reqs[0].student_codes),
        )
        ideal_gap = num_days / max(1, total_sessions)
        global_gap = num_days / max(1, max_member_load)
        is_dense = ideal_gap < 2.2 or global_gap < 1.35 or total_sessions > (num_days * 0.55)
        course_modes[row_no] = "DENSE" if is_dense else "ZIGZAG"

        for k, req in enumerate(reqs):
            target_pos = (k + 0.5) * num_days / total_sessions
            # Schedule hardest courses first at each wave
            session_queue.append((k / total_sessions, priority_idx, req, target_pos))

    # Process wave by wave across the term, prioritizing harder courses inside each wave
    session_queue.sort(key=lambda item: (round(item[0], 3), item[1], item[2].session_no))

    placements_by_course: dict[int, list[dict]] = defaultdict(list)

    def is_slot_free(req: SessionRequest, d: date, shift: int, room: str) -> bool:
        if ("L:" + req.lecturer_code, d, shift) in occupied:
            return False
        if ("R:" + room, d, shift) in occupied:
            return False
        for scode in req.student_codes:
            if ("S:" + scode, d, shift) in occupied:
                return False
        return True

    def score_candidate(req: SessionRequest, day_idx: int, d: date, shift: int, room: str, target_pos: float, mode: str):
        existing_days = course_day_indices[req.row_no]
        same_day_count = existing_days.count(day_idx)
        adjacent_penalty = 0
        if mode == "ZIGZAG":
            # Avoid same day strongly, and avoid consecutive days (cách 1 ngày / zig-zag)
            if any(abs(day_idx - prev) == 1 for prev in existing_days):
                adjacent_penalty += 5000
            if any(abs(day_idx - prev) == 0 for prev in existing_days):
                adjacent_penalty += 50000
        else:
            # Dense mode: still prefer at most 1 session of same subject per day, allow consecutive days freely
            adjacent_penalty += same_day_count * 20000

        target_dist = abs(day_idx - target_pos) * 45
        lecturer_day = resource_day_load[("L:" + req.lecturer_code, d)] * 180
        student_day = sum(resource_day_load[("S:" + c, d)] for c in req.student_codes) * 20
        shift_balance = (
            resource_shift_load[("L:" + req.lecturer_code, shift)] * 35
            + sum(resource_shift_load[("S:" + c, shift)] for c in req.student_codes) * 4
        )
        pref_room = course_preferred_room.get(req.row_no)
        room_bonus = 0 if (pref_room is None or pref_room == room) else 15

        return (
            adjacent_penalty + target_dist + lecturer_day + student_day + shift_balance + room_bonus,
            abs(day_idx - target_pos),
            shift,
            room,
        )

    def occupy(req: SessionRequest, d: date, shift: int, room: str):
        occupied.add(("L:" + req.lecturer_code, d, shift))
        occupied.add(("R:" + room, d, shift))
        for scode in req.student_codes:
            occupied.add(("S:" + scode, d, shift))
            resource_day_load[("S:" + scode, d)] += 1
            resource_shift_load[("S:" + scode, shift)] += 1
        resource_day_load[("L:" + req.lecturer_code, d)] += 1
        resource_shift_load[("L:" + req.lecturer_code, shift)] += 1
        course_day_indices[req.row_no].append(day_index_by_date[d])
        course_preferred_room.setdefault(req.row_no, room)

    for _, _, req, target_pos in session_queue:
        mode = course_modes[req.row_no]
        candidate_rooms = rooms_by_type[req.room_type]
        best = None
        best_score = None

        # Search all (day, shift, room) — fast O(num_days * 4 * len(rooms))
        for day_idx, d in enumerate(teaching_days):
            for shift in (1, 2, 3, 4):
                # Quick skip if lecturer busy
                if ("L:" + req.lecturer_code, d, shift) in occupied:
                    continue
                if any(("S:" + scode, d, shift) in occupied for scode in req.student_codes):
                    continue
                chosen_room = None
                # Prefer course's usual room if free
                pref = course_preferred_room.get(req.row_no)
                if pref and pref in candidate_rooms and ("R:" + pref, d, shift) not in occupied:
                    chosen_room = pref
                else:
                    for room in candidate_rooms:
                        if ("R:" + room, d, shift) not in occupied:
                            chosen_room = room
                            break
                if chosen_room is None:
                    continue
                cand_score = score_candidate(req, day_idx, d, shift, chosen_room, target_pos, mode)
                if best_score is None or cand_score < best_score:
                    best_score = cand_score
                    best = (d, shift, chosen_room)

        if best is None:
            raise ValueError(
                f"Không thể xếp đủ buổi cho môn '{req.subject}' (lớp {req.class_name}, GV {req.lecturer_code}) "
                f"trong {num_days} ngày học ({start_date} đến {teaching_days[-1]}). "
                "Hãy tăng khoảng thời gian học kỳ hoặc bổ sung phòng học."
            )

        chosen_date, chosen_shift, chosen_room = best
        occupy(req, chosen_date, chosen_shift, chosen_room)
        _, start_t, end_t = SHIFTS[chosen_shift]
        placements_by_course[req.row_no].append({
            "request": req,
            "session_date": chosen_date,
            "day": DAY_NAMES[chosen_date.weekday()],
            "shift": chosen_shift,
            "start_slot": chosen_shift,
            "start_time": start_t,
            "end_time": end_t,
            "room": chosen_room,
            "mode": mode,
        })

    # Re-number session_no chronologically per course (1..N)
    final_result: list[dict] = []
    for row_no in sorted(placements_by_course.keys()):
        items = sorted(placements_by_course[row_no], key=lambda x: (x["session_date"], x["shift"]))
        for idx, item in enumerate(items, start=1):
            req = item["request"]
            item["request"] = SessionRequest(
                row_no=req.row_no,
                subject=req.subject,
                subject_code=req.subject_code,
                lecturer_code=req.lecturer_code,
                student_codes=req.student_codes,
                class_name=req.class_name,
                duration=req.duration,
                room_type=req.room_type,
                session_no=idx,
            )
            final_result.append(item)

    final_result.sort(key=lambda x: (x["session_date"], x["shift"], x["room"]))
    return final_result
