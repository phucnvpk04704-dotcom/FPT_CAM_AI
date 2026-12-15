from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.security import get_current_user, require_roles
from app.db.session import get_db
from app.models.entities import FaceProfile, Notification, User, UserProfile
from app.schemas.common import ProfileUpdate

router = APIRouter(tags=["Profiles"])


def serialize_profile(profile: UserProfile, user: User | None = None, face_enrolled: bool = False):
    result = {
        "user_id": profile.user_id,
        "student_code": profile.student_code,
        "lecturer_code": profile.lecturer_code,
        "department": profile.department,
        "faculty": profile.faculty,
        "class_name": profile.major_class_code or profile.class_name or (user.class_name if user else None),
        "major_class_code": profile.major_class_code,
        "major_class_name": profile.major_class_name,
        "birth_date": profile.birth_date.isoformat() if profile.birth_date else None,
        "gender": profile.gender,
        "age": profile.age,
        "verification_status": profile.verification_status,
        "face_enrolled": face_enrolled,
    }
    if user:
        result.update({
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role,
            "class_name": profile.class_name or user.class_name,
        })
    return result


@router.get("/profile/me")
def my_profile(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    profile = db.query(UserProfile).filter_by(user_id=user.id).first()
    face_enrolled = db.query(FaceProfile).filter_by(user_id=user.id).first() is not None
    if not profile:
        return {
            "user_id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "role": user.role,
            "verification_status": "VERIFIED" if user.role == "ADMIN" else "NOT_SUBMITTED",
            "face_enrolled": face_enrolled,
        }
    return serialize_profile(profile, user, face_enrolled=face_enrolled)


@router.put("/profile/me")
def update_my_profile(data: ProfileUpdate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == "STUDENT":
        if not data.student_code or data.lecturer_code:
            raise HTTPException(422, "Sinh viên cần mã SV0001 trở đi và không nhập mã giảng viên")
    elif user.role == "LECTURER":
        if not data.lecturer_code or data.student_code:
            raise HTTPException(422, "Giảng viên cần mã GV001 trở đi và không nhập mã sinh viên")
    else:
        raise HTTPException(403, "Tài khoản quản trị không cần hồ sơ sinh viên/giảng viên")

    if data.birth_date:
        if data.birth_date > date.today():
            raise HTTPException(422, "Ngày sinh không được ở tương lai")
        age = date.today().year - data.birth_date.year - (
            (date.today().month, date.today().day) < (data.birth_date.month, data.birth_date.day)
        )
        if age < 15 or age > 100:
            raise HTTPException(422, "Tuổi phải từ 15 đến 100")
    elif data.age is not None:
        age = data.age
    else:
        raise HTTPException(422, "Cần nhập ngày sinh")

    if data.full_name:
        user.full_name = data.full_name.strip()

    for code in (data.student_code, data.lecturer_code):
        if code and db.query(UserProfile).filter(
            (UserProfile.student_code == code) | (UserProfile.lecturer_code == code),
            UserProfile.user_id != user.id,
        ).first():
            raise HTTPException(409, "Mã số này đã được sử dụng bởi tài khoản khác")

    profile = db.query(UserProfile).filter_by(user_id=user.id).first()
    was_verified = bool(profile and profile.verification_status == "VERIFIED")
    code_changed = bool(
        profile and (
            (user.role == "STUDENT" and profile.student_code != data.student_code)
            or (user.role == "LECTURER" and profile.lecturer_code != data.lecturer_code)
        )
    )

    profile_data = data.model_dump(exclude={"age", "full_name"})
    profile_data["age"] = age
    if user.role == "LECTURER":
        profile_data["class_name"] = None
        profile_data["major_class_code"] = None
        profile_data["major_class_name"] = None
    else:
        if profile_data.get("major_class_code"):
            profile_data["major_class_code"] = profile_data["major_class_code"].strip().upper()
            profile_data["class_name"] = profile_data["major_class_code"]
            user.class_name = profile_data["major_class_code"]

    # Keep VERIFIED status for approved accounts unless their identity code changed
    next_status = "VERIFIED" if (user.is_approved and (was_verified or not code_changed)) else "PENDING"

    if not profile:
        profile = UserProfile(user_id=user.id, **profile_data, verification_status=next_status)
        db.add(profile)
    else:
        for key, value in profile_data.items():
            setattr(profile, key, value)
        profile.verification_status = next_status
        profile.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(profile)
    face_enrolled = db.query(FaceProfile).filter_by(user_id=user.id).first() is not None
    return serialize_profile(profile, user, face_enrolled=face_enrolled)


@router.get("/profiles/public", dependencies=[Depends(require_roles("ADMIN"))])
def verified_profiles(db: Session = Depends(get_db)):
    rows = (
        db.query(UserProfile, User)
        .join(User, User.id == UserProfile.user_id)
        .filter(UserProfile.verification_status == "VERIFIED", User.is_active == True)  # noqa: E712
        .order_by(User.full_name)
        .all()
    )
    return [serialize_profile(profile, user) for profile, user in rows]


@router.get("/admin/profiles/pending", dependencies=[Depends(require_roles("ADMIN"))])
def pending_profiles(db: Session = Depends(get_db)):
    rows = (
        db.query(UserProfile, User)
        .join(User, User.id == UserProfile.user_id)
        .filter(UserProfile.verification_status == "PENDING")
        .order_by(UserProfile.updated_at)
        .all()
    )
    return [serialize_profile(profile, user) for profile, user in rows]


@router.post("/admin/profiles/{user_id}/verify", dependencies=[Depends(require_roles("ADMIN"))])
def verify_profile(user_id: int, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(user_id=user_id).first()
    if not profile:
        raise HTTPException(404, "Không tìm thấy hồ sơ")
    profile.verification_status = "VERIFIED"
    profile.updated_at = datetime.utcnow()
    db.add(Notification(
        user_id=user_id,
        title="Hồ sơ đã được xác minh",
        message="Hồ sơ cá nhân của bạn đã được Admin xác minh hợp lệ.",
        category="PROFILE",
    ))
    db.commit()
    return serialize_profile(profile)


@router.post("/admin/profiles/{user_id}/reject", dependencies=[Depends(require_roles("ADMIN"))])
def reject_profile(user_id: int, db: Session = Depends(get_db)):
    profile = db.query(UserProfile).filter_by(user_id=user_id).first()
    if not profile:
        raise HTTPException(404, "Không tìm thấy hồ sơ")
    profile.verification_status = "REJECTED"
    profile.updated_at = datetime.utcnow()
    db.add(Notification(
        user_id=user_id,
        title="Hồ sơ cần cập nhật",
        message="Hồ sơ của bạn chưa được duyệt. Vui lòng cập nhật lại thông tin.",
        category="PROFILE",
    ))
    db.commit()
    return serialize_profile(profile)
