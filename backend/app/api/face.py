from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.security import require_roles
from app.db.session import get_db
from app.models.entities import FaceProfile, Notification, User
from app.schemas.common import FaceEnrollmentPayload, FacePayload, FacePoseCheckPayload
from app.services.face import (
    analyze_pose_for_enrollment,
    compare_embedding_gallery,
    decrypt_embeddings,
    encrypt_embeddings,
    extract_face_sample,
    verify_face_in_frame,
)

router = APIRouter(prefix="/face", tags=["Face Recognition"])


@router.get("/status")
def enrollment_status(db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT", "LECTURER"))):
    profile = db.query(FaceProfile).filter(FaceProfile.user_id == user.id).first()
    return {
        "enrolled": profile is not None,
        "model": profile.model_name if profile else settings.face_model_name,
        "updated_at": profile.updated_at.isoformat() if profile else None,
    }


@router.post("/check-pose")
def check_pose(
    data: FacePoseCheckPayload,
    user: User = Depends(require_roles("STUDENT", "LECTURER")),
):
    try:
        return analyze_pose_for_enrollment(data.image_base64, data.expected_pose)
    except Exception as exc:
        raise HTTPException(422, str(exc))


@router.post("/enroll")
def enroll(
    data: FaceEnrollmentPayload,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("STUDENT", "LECTURER")),
):
    samples = []
    yaws = []
    for index, image in enumerate(data.images_base64, start=1):
        try:
            vector, _, yaw = extract_face_sample(image, check_liveness=(index == 1))
        except Exception as exc:
            raise HTTPException(422, f"Ảnh {index}/3 không đạt yêu cầu: {exc}")
        samples.append(vector)
        yaws.append(yaw)

    if abs(yaws[0]) > 0.18:
        raise HTTPException(422, "Ảnh 1/3: hãy nhìn thẳng trực diện vào camera")
    if abs(yaws[1]) < 0.09 or abs(yaws[2]) < 0.09 or yaws[1] * yaws[2] >= 0:
        raise HTTPException(422, "Ảnh 2/3 và 3/3 cần quay đầu sang hai phía trái và phải đối diện nhau")

    # Anti-fraud: ensure all 3 angles belong to the same person
    if compare_embedding_gallery(samples[1], [samples[0]]) < 0.30 or compare_embedding_gallery(samples[2], [samples[0]]) < 0.30:
        raise HTTPException(422, "Ba góc khuôn mặt không khớp cùng một người. Vui lòng chụp lại.")

    # Anti-duplicate: prevent two different accounts from enrolling the same person's face
    other_profiles = db.query(FaceProfile).filter(FaceProfile.user_id != user.id).all()
    for other in other_profiles:
        try:
            other_gallery = decrypt_embeddings(other.embedding_encrypted)
            sim = compare_embedding_gallery(samples[0], other_gallery)
            if sim >= 0.60:
                raise HTTPException(
                    409,
                    "Khuôn mặt này đã được đăng ký cho một tài khoản khác. Liên hệ Admin nếu có nhầm lẫn.",
                )
        except HTTPException:
            raise
        except Exception:
            continue

    encrypted = encrypt_embeddings(samples)
    profile = db.query(FaceProfile).filter(FaceProfile.user_id == user.id).first()
    if profile:
        profile.embedding_encrypted = encrypted
        profile.model_name = settings.face_model_name
        profile.updated_at = datetime.utcnow()
    else:
        db.add(FaceProfile(
            user_id=user.id,
            embedding_encrypted=encrypted,
            model_name=settings.face_model_name,
        ))
    db.add(Notification(
        user_id=user.id,
        title="Xác thực khuôn mặt thành công",
        message="Dữ liệu khuôn mặt từ 3 góc nhìn đã được mã hóa và lưu vào hồ sơ của bạn.",
        category="PROFILE",
    ))
    db.commit()
    return {
        "message": "Đã xác thực và lưu khuôn mặt thành công từ 3 góc nhìn!",
        "reference_count": len(samples),
        "model": settings.face_model_name,
    }


@router.post("/verify")
def verify(data: FacePayload, db: Session = Depends(get_db), user: User = Depends(require_roles("STUDENT", "LECTURER"))):
    profile = db.query(FaceProfile).filter(FaceProfile.user_id == user.id).first()
    if not profile:
        raise HTTPException(409, "Bạn chưa xác thực khuôn mặt trong Hồ sơ")
    try:
        gallery = decrypt_embeddings(profile.embedding_encrypted)
        result = verify_face_in_frame(data.image_base64, gallery)
    except Exception as exc:
        raise HTTPException(422, str(exc))
    score = result["similarity"]
    return {
        "verified": score >= settings.face_match_threshold,
        "similarity": round(score, 4),
        "threshold": settings.face_match_threshold,
        "quality": round(result["quality"], 3),
        "faces_detected": result["faces_detected"],
    }
