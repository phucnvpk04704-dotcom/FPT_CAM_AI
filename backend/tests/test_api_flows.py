from datetime import date, datetime, timedelta
from types import SimpleNamespace
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.db.session import Base, get_db
from app.main import app
from app.models.entities import FaceProfile, Room, Schedule, User
from app.services.face import encrypt_embeddings, recognize_roster_in_frame


@pytest.fixture()
def client_and_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    db = TestingSession()
    admin = User(
        username="admin",
        email="admin@fpt.edu.vn",
        full_name="Quản trị viên",
        password_hash=hash_password("Admin@123"),
        role="ADMIN",
        is_approved=True,
        is_active=True,
    )
    db.add(admin)
    db.add_all([
        Room(room_code="P001", room_type="STANDARD", capacity=40),
        Room(room_code="P002", room_type="STANDARD", capacity=40),
        Room(room_code="P003", room_type="LAB", capacity=35),
        Room(room_code="P004", room_type="PROJECTOR", capacity=40),
    ])
    db.commit()
    db.close()

    def override_get_db():
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    yield client, TestingSession
    app.dependency_overrides.clear()


def test_major_class_scheduler_and_lecturer_group_cam_workflow(client_and_db, monkeypatch):
    client, TestingSession = client_and_db

    # 1. Admin logs in and creates Major Class SE1801
    r_adm = client.post("/api/auth/login", json={"email": "admin@fpt.edu.vn", "password": "Admin@123"})
    assert r_adm.status_code == 200
    adm_hdr = {"Authorization": f"Bearer {r_adm.json()['access_token']}"}

    r_mc = client.post("/api/admin/major-classes", json={
        "class_code": "SE1801",
        "name": "Kỹ thuật phần mềm 1801",
        "department": "Kỹ thuật phần mềm",
    }, headers=adm_hdr)
    assert r_mc.status_code == 200, r_mc.text
    mc_id = r_mc.json()["id"]

    # 2. Two Students (SV0001, SV0002) and one Lecturer (GV001) register
    r_sv1 = client.post("/api/auth/register-request", json={
        "full_name": "Nguyễn Văn An",
        "email": "annv@gmail.com",
        "password": "Password123",
        "role": "STUDENT",
        "student_code": "SV0001",
        "department": "Kỹ thuật phần mềm",
        "major_class_code": "SE1801",
        "major_class_name": "Kỹ thuật phần mềm 1801",
        "gender": "Nam",
        "birth_date": "2004-05-10",
    })
    assert r_sv1.status_code == 200, r_sv1.text
    sv1_id = r_sv1.json()["user"]["id"]
    assert r_sv1.json()["user"]["major_class_code"] == "SE1801"

    r_sv2 = client.post("/api/auth/register-request", json={
        "full_name": "Trần Thị Bình",
        "email": "binhtt@gmail.com",
        "password": "Password123",
        "role": "STUDENT",
        "student_code": "SV0002",
        "department": "Kỹ thuật phần mềm",
        "gender": "Nữ",
        "birth_date": "2004-08-20",
    })
    assert r_sv2.status_code == 200, r_sv2.text
    sv2_id = r_sv2.json()["user"]["id"]

    r_gv = client.post("/api/auth/register-request", json={
        "full_name": "Thầy Trần Minh",
        "email": "minhtt@gmail.com",
        "password": "Password123",
        "role": "LECTURER",
        "lecturer_code": "GV001",
        "department": "Công nghệ thông tin",
        "gender": "Nam",
        "birth_date": "1988-03-15",
    })
    assert r_gv.status_code == 200, r_gv.text
    gv_id = r_gv.json()["user"]["id"]

    # Admin approves accounts and adds SV0002 into Major Class SE1801
    assert client.post(f"/api/admin/users/{sv1_id}/approve", headers=adm_hdr).status_code == 200
    assert client.post(f"/api/admin/users/{sv2_id}/approve", headers=adm_hdr).status_code == 200
    assert client.post(f"/api/admin/users/{gv_id}/approve", headers=adm_hdr).status_code == 200

    r_add_m = client.post(
        f"/api/admin/major-classes/{mc_id}/members",
        json={"student_codes": ["SV0002"]},
        headers=adm_hdr,
    )
    assert r_add_m.status_code == 200
    mc_detail = client.get(f"/api/admin/major-classes/{mc_id}", headers=adm_hdr).json()
    assert {s["student_code"] for s in mc_detail["students"]} == {"SV0001", "SV0002"}

    # 3. Admin generates AI schedule using ONLY Major Class code SE1801 in CSV
    csv_data = (
        "Môn học,Mã giảng viên,Mã lớp chuyên ngành,Số buổi học,Kiểu lớp học\n"
        "Trí tuệ nhân tạo,GV001,SE1801,6,PROJECTOR\n"
    ).encode("utf-8")
    start_d = date.today() + timedelta(days=1)
    if start_d.weekday() == 6:
        start_d += timedelta(days=1)
    r_gen = client.post(
        f"/api/admin/schedules/generate?semester=2027-1&start_date={start_d.isoformat()}",
        files={"file": ("sched.csv", csv_data, "text/csv")},
        headers=adm_hdr,
    )
    assert r_gen.status_code == 200, r_gen.text
    assert r_gen.json()["sessions"] == 6

    # Verify both SV0001 and SV0002 received schedules
    r_sv1_login = client.post("/api/auth/login", json={"email": "annv@gmail.com", "password": "Password123"})
    sv1_hdr = {"Authorization": f"Bearer {r_sv1_login.json()['access_token']}"}
    r_sv2_login = client.post("/api/auth/login", json={"email": "binhtt@gmail.com", "password": "Password123"})
    sv2_hdr = {"Authorization": f"Bearer {r_sv2_login.json()['access_token']}"}

    assert len(client.get("/api/schedules/me?semester=2027-1", headers=sv1_hdr).json()) == 6
    assert len(client.get("/api/schedules/me?semester=2027-1", headers=sv2_hdr).json()) == 6

    # Student self check-in MUST be blocked (403)
    dummy_b64 = "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="
    r_self_ci = client.post("/api/attendance/check-in", json={"schedule_id": 1, "image_base64": dummy_b64}, headers=sv1_hdr)
    assert r_self_ci.status_code == 403

    # 4. Lecturer opens session 1 and uses Group Classroom Camera
    r_gv_login = client.post("/api/auth/login", json={"email": "minhtt@gmail.com", "password": "Password123"})
    gv_hdr = {"Authorization": f"Bearer {r_gv_login.json()['access_token']}"}
    courses = client.get("/api/attendance/lecturer/courses?semester=2027-1", headers=gv_hdr).json()
    course_id = courses[0]["course_id"]
    course_detail = client.get(f"/api/attendance/course/{course_id}", headers=gv_hdr).json()
    sched1_id = course_detail["sessions"][0]["schedule_id"]

    assert client.patch(
        f"/api/attendance/course/{course_id}/sessions/{sched1_id}",
        json={"session_status": "OPEN", "reason": "Mở điểm danh"},
        headers=gv_hdr,
    ).status_code == 200

    # Enroll faces for SV1 and SV2
    v1 = np.zeros(512, dtype=np.float32)
    v1[0] = 1.0
    v2 = np.zeros(512, dtype=np.float32)
    v2[1] = 1.0
    db = TestingSession()
    db.add(FaceProfile(user_id=sv1_id, embedding_encrypted=encrypt_embeddings([v1, v1, v1])))
    db.add(FaceProfile(user_id=sv2_id, embedding_encrypted=encrypt_embeddings([v2, v2, v2])))
    db.commit()
    db.close()

    import app.api.attendance as att_api
    monkeypatch.setattr(
        att_api,
        "recognize_roster_in_frame",
        lambda img, galleries, threshold: {
            "faces_detected": 2,
            "valid_faces": 2,
            "matches": [
                {"student_id": sv1_id, "student_code": "SV0001", "full_name": "Nguyễn Văn An", "similarity": 0.91, "bbox": [0, 0, 100, 100]},
                {"student_id": sv2_id, "student_code": "SV0002", "full_name": "Trần Thị Bình", "similarity": 0.89, "bbox": [120, 0, 220, 100]},
            ],
        },
    )

    r_scan = client.post(
        f"/api/attendance/course/{course_id}/sessions/{sched1_id}/scan-faces",
        json={"image_base64": dummy_b64},
        headers=gv_hdr,
    )
    assert r_scan.status_code == 200
    assert len(r_scan.json()["matches"]) == 2

    # Turn off camera & batch commit both students
    r_batch = client.post(
        f"/api/attendance/course/{course_id}/sessions/{sched1_id}/batch-auto-checkin",
        json={
            "students": [
                {"student_id": sv1_id, "confidence": 0.91},
                {"student_id": sv2_id, "confidence": 0.89},
            ],
            "snapshot_image": dummy_b64,
        },
        headers=gv_hdr,
    )
    assert r_batch.status_code == 200
    assert r_batch.json()["saved_count"] == 2

    # 5. Lecturer deletes SV0001's attendance -> SV0001 is LOCKED and CANNOT be re-marked!
    r_del = client.request(
        "DELETE",
        f"/api/attendance/course/{course_id}/sessions/{sched1_id}/students/{sv1_id}",
        json={"reason": "Phát hiện bỏ về giữa giờ"},
        headers=gv_hdr,
    )
    assert r_del.status_code == 200

    # Manual re-mark must fail with 409
    r_re_manual = client.post(
        f"/api/attendance/course/{course_id}/sessions/{sched1_id}/students/{sv1_id}/manual",
        json={"reason": "Thử điểm danh lại"},
        headers=gv_hdr,
    )
    assert r_re_manual.status_code == 409

    # Scan-faces puts SV0001 in locked_removed, not eligible matches
    r_scan2 = client.post(
        f"/api/attendance/course/{course_id}/sessions/{sched1_id}/scan-faces",
        json={"image_base64": dummy_b64},
        headers=gv_hdr,
    )
    assert r_scan2.status_code == 200
    assert [m["student_id"] for m in r_scan2.json()["locked_removed"]] == [sv1_id]
    assert r_scan2.json()["matches"] == []

    # Batch auto-checkin skips SV0001
    r_batch2 = client.post(
        f"/api/attendance/course/{course_id}/sessions/{sched1_id}/batch-auto-checkin",
        json={"students": [{"student_id": sv1_id, "confidence": 0.91}]},
        headers=gv_hdr,
    )
    assert r_batch2.status_code == 200
    assert r_batch2.json()["skipped_locked"] == 1

    # Restore request by SV0001 must also be blocked (409)
    r_rest = client.post(
        "/api/attendance/requests/restore",
        json={"schedule_id": sched1_id, "reason": "Xin khôi phục lại"},
        headers=sv1_hdr,
    )
    assert r_rest.status_code == 409

    # 6. Lecturer creates a makeup session -> checked for conflicts and pushed to official timetable as REGULAR
    makeup_date = start_d + timedelta(days=2)
    if makeup_date.weekday() == 6:
        makeup_date += timedelta(days=1)
    r_makeup = client.post(
        f"/api/attendance/course/{course_id}/makeup",
        json={"session_date": makeup_date.isoformat(), "shift": 4, "room": "P001", "note": "Bù buổi nghỉ"},
        headers=gv_hdr,
    )
    assert r_makeup.status_code == 200, r_makeup.text
    makeup_sched_id = r_makeup.json()["schedule_id"]

    # Duplicate makeup at exact same date/shift must fail with 409
    r_makeup_dup = client.post(
        f"/api/attendance/course/{course_id}/makeup",
        json={"session_date": makeup_date.isoformat(), "shift": 4, "room": "P002", "note": "Trùng ca"},
        headers=gv_hdr,
    )
    assert r_makeup_dup.status_code == 409

    # Verify pushed to official timetable of both Lecturer and Student as REGULAR
    sv1_sched = client.get("/api/schedules/me?semester=2027-1", headers=sv1_hdr).json()
    added_row = next(s for s in sv1_sched if s["schedule_id"] == makeup_sched_id)
    assert added_row["session_type"] == "REGULAR"
    assert len(sv1_sched) == 7

    # 7. Admin can permanently delete SV0002 even after SV0002 has attendance & enrollment history
    r_del_sv2 = client.delete(f"/api/admin/users/{sv2_id}?permanent=true", headers=adm_hdr)
    assert r_del_sv2.status_code == 200, r_del_sv2.text
    all_users = client.get("/api/admin/users", headers=adm_hdr).json()
    assert all(u["id"] != sv2_id for u in all_users)


def test_recognize_roster_in_frame_multi_student(monkeypatch):
    v1 = np.zeros(512, dtype=np.float32)
    v1[0] = 1.0
    v2 = np.zeros(512, dtype=np.float32)
    v2[1] = 1.0

    fake_faces = [
        SimpleNamespace(det_score=0.95, normed_embedding=v2, bbox=[10, 10, 80, 80]),
        SimpleNamespace(det_score=0.93, normed_embedding=v1, bbox=[120, 20, 210, 140]),
    ]
    import app.services.face as face_svc
    monkeypatch.setattr(face_svc, "image_from_base64", lambda _: np.zeros((720, 1280, 3), dtype=np.uint8))
    monkeypatch.setattr(face_svc, "get_engine", lambda: SimpleNamespace(get=lambda img: fake_faces))
    # Face 0 (v2 / SV0002) is spoofed on a phone screen; Face 1 (v1 / SV0001) is a live student
    monkeypatch.setattr(
        face_svc,
        "evaluate_passive_liveness",
        lambda img, bbox: (
            {"is_live": False, "liveness_score": 0.12, "attack_type": "SCREEN_REPLAY", "reason": "Màn hình điện thoại"}
            if bbox[0] < 50
            else {"is_live": True, "liveness_score": 0.94, "attack_type": None, "reason": None}
        ),
    )

    galleries = [
        {"student_id": 1, "student_code": "SV0001", "full_name": "SV 1", "gallery": np.stack([v1])},
        {"student_id": 2, "student_code": "SV0002", "full_name": "SV 2", "gallery": np.stack([v2])},
    ]
    res = recognize_roster_in_frame("dummy", galleries, 0.42)
    assert res["faces_detected"] == 2
    assert {m["student_code"] for m in res["matches"]} == {"SV0001"}
    assert res["matches"][0]["liveness_score"] == 0.94
    assert len(res["spoof_detected"]) == 1
    assert res["spoof_detected"][0]["student_code"] == "SV0002"
    assert res["spoof_detected"][0]["attack_type"] == "SCREEN_REPLAY"


def test_passive_antispoof_onnx_pipeline_executes():
    from app.services.antispoof import evaluate_passive_liveness
    # Synthetic bright glare + sharp dark rectangular phone bezel around face bbox
    img = np.full((480, 640, 3), 252, dtype=np.uint8)
    import cv2
    cv2.rectangle(img, (190, 90), (450, 390), (10, 10, 10), 6)
    cv2.rectangle(img, (205, 105), (435, 375), (250, 250, 250), -1)
    result = evaluate_passive_liveness(img, [240, 150, 400, 330])
    assert "liveness_score" in result
    assert "dl_real_prob" in result
    assert result["is_live"] is False
    assert result["attack_type"] in {"SCREEN_REPLAY", "PRINT_PHOTO"}


def test_bulk_import_users_requires_major_class_code_for_students(client_and_db):
    client, _ = client_and_db
    r_adm = client.post("/api/auth/login", json={"email": "admin@fpt.edu.vn", "password": "Admin@123"})
    adm_hdr = {"Authorization": f"Bearer {r_adm.json()['access_token']}"}

    # Missing major_class_code column -> 422
    bad_csv = b"role,email,full_name,student_code,lecturer_code\nSTUDENT,a@gmail.com,Nguyen A,SV0010,\n"
    r_bad = client.post("/api/admin/users/bulk-import", files={"file": ("u.csv", bad_csv, "text/csv")}, headers=adm_hdr)
    assert r_bad.status_code == 422

    # Valid CSV with major_class_code -> creates users and auto-links MajorClass SE1901
    good_csv = (
        "role,email,full_name,student_code,lecturer_code,major_class_code\n"
        "STUDENT,sv10@gmail.com,Nguyen Van Muoi,SV0010,,SE1901\n"
        "LECTURER,gv10@gmail.com,Co Le Hoa,,GV010,\n"
    ).encode("utf-8")
    r_ok = client.post("/api/admin/users/bulk-import", files={"file": ("u.csv", good_csv, "text/csv")}, headers=adm_hdr)
    assert r_ok.status_code == 200, r_ok.text
    assert r_ok.json()["students"] == 1
    assert r_ok.json()["lecturers"] == 1

    mcs = client.get("/api/admin/major-classes", headers=adm_hdr).json()
    se1901 = next(m for m in mcs if m["class_code"] == "SE1901")
    assert se1901["student_count"] == 1
