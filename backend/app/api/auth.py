from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.session import get_db
from app.models.entities import FaceProfile, MajorClass, MajorClassMember, Notification, User, UserProfile
from app.schemas.common import LoginRequest, PasswordChangePayload, RegisterRequest

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/major-classes")
def public_major_classes(db: Session = Depends(get_db)):
    rows = db.query(MajorClass).order_by(MajorClass.class_code).all()
    return [
        {
            "id": mc.id,
            "class_code": mc.class_code,
            "name": mc.name,
            "department": mc.department,
        }
        for mc in rows
    ]


def public_user(u: User, db: Session) -> dict:
    profile = db.query(UserProfile).filter_by(user_id=u.id).first()
    face = db.query(FaceProfile).filter_by(user_id=u.id).first()
    major_code = profile.major_class_code if profile else None
    major_name = profile.major_class_name if profile else None
    return {
        "id": u.id,
        "username": u.username,
        "email": u.email,
        "full_name": u.full_name,
        "role": u.role,
        "is_approved": u.is_approved,
        "is_active": u.is_active,
        "class_name": (major_code or (profile.class_name if profile and profile.class_name else u.class_name)),
        "major_class_code": major_code,
        "major_class_name": major_name,
        "student_code": profile.student_code if profile else None,
        "lecturer_code": profile.lecturer_code if profile else None,
        "department": profile.department if profile else None,
        "faculty": profile.faculty if profile else None,
        "gender": profile.gender if profile else None,
        "birth_date": profile.birth_date.isoformat() if profile and profile.birth_date else None,
        "age": profile.age if profile else None,
        "verification_status": profile.verification_status if profile else ("VERIFIED" if u.role == "ADMIN" else "PENDING"),
        "face_enrolled": face is not None,
    }


@router.post("/register-request")
def register_request(data: RegisterRequest, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    code = (data.student_code or data.lecturer_code or "").strip().upper()
    username = (data.username or code).strip()

    if db.query(User).filter(or_(User.email == email, User.username == username)).first():
        raise HTTPException(409, "Gmail hoặc tên đăng nhập đã tồn tại trong hệ thống")

    if db.query(UserProfile).filter(
        or_(UserProfile.student_code == code, UserProfile.lecturer_code == code)
    ).first():
        raise HTTPException(409, f"Mã số {code} đã được đăng ký trước đó")

    from datetime import date
    age = date.today().year - data.birth_date.year - (
        (date.today().month, date.today().day) < (data.birth_date.month, data.birth_date.day)
    )

    major_code = (data.major_class_code or data.class_name or "").strip().upper() or None
    major_name = (data.major_class_name or "").strip() or None
    matched_mc = None
    if data.role == "STUDENT" and major_code:
        matched_mc = db.query(MajorClass).filter_by(class_code=major_code).first()
        if matched_mc and not major_name:
            major_name = matched_mc.name

    user = User(
        username=username,
        email=email,
        full_name=data.full_name.strip(),
        password_hash=hash_password(data.password),
        role=data.role,
        class_name=major_code if data.role == "STUDENT" else None,
        is_approved=False,
        is_active=True,
    )
    db.add(user)
    db.flush()

    db.add(UserProfile(
        user_id=user.id,
        student_code=code if data.role == "STUDENT" else None,
        lecturer_code=code if data.role == "LECTURER" else None,
        department=data.department.strip(),
        faculty=data.faculty.strip() if data.faculty else None,
        class_name=major_code if data.role == "STUDENT" else None,
        major_class_code=major_code if data.role == "STUDENT" else None,
        major_class_name=major_name if data.role == "STUDENT" else None,
        gender=data.gender,
        birth_date=data.birth_date,
        age=age,
        verification_status="PENDING",
    ))
    if matched_mc and data.role == "STUDENT":
        db.add(MajorClassMember(major_class_id=matched_mc.id, user_id=user.id))

    # Notify all active Admins about the new registration request
    admins = db.query(User).filter(User.role == "ADMIN", User.is_active == True).all()  # noqa: E712
    for adm in admins:
        db.add(Notification(
            user_id=adm.id,
            title="Yêu cầu đăng ký tài khoản mới",
            message=f"{user.full_name} ({code} · {email}) đã đăng ký tài khoản {data.role} và đang chờ phê duyệt.",
            category="ACCOUNT",
        ))

    db.commit()
    db.refresh(user)
    return {
        "message": "Đã gửi yêu cầu đăng ký tài khoản thành công. Vui lòng chờ Admin phê duyệt trước khi đăng nhập bằng Gmail.",
        "user": public_user(user, db),
    }


@router.post("/login")
def login(data: LoginRequest, db: Session = Depends(get_db)):
    identifier = (data.email or data.username or "").strip()
    if not identifier or not data.password:
        raise HTTPException(401, "Vui lòng nhập Gmail và mật khẩu")

    u = db.query(User).filter(
        or_(User.email == identifier.lower(), User.username == identifier)
    ).first()

    try:
        password_matches = bool(u and u.password_hash and verify_password(data.password, u.password_hash))
    except (ValueError, TypeError):
        password_matches = False

    if not password_matches:
        raise HTTPException(401, "Sai Gmail hoặc mật khẩu")
    if not u.is_active:
        raise HTTPException(403, "Tài khoản đã bị khóa. Vui lòng liên hệ Admin.")
    if not u.is_approved:
        raise HTTPException(403, "Tài khoản đang chờ Admin phê duyệt. Vui lòng thử lại sau khi được duyệt.")

    return {
        "access_token": create_access_token(u),
        "token_type": "bearer",
        "user": public_user(u, db),
    }


@router.get("/me")
def me(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return public_user(user, db)


@router.post("/change-password")
def change_password(
    data: PasswordChangePayload,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Mật khẩu hiện tại không đúng")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"message": "Đã đổi mật khẩu thành công"}
