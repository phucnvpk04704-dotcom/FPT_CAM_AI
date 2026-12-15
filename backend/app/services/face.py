import base64
import cv2
import numpy as np
from cryptography.fernet import Fernet
from app.core.config import settings
from app.services.antispoof import evaluate_passive_liveness

_engine = None


def _fernet():
    if not settings.fernet_key:
        raise RuntimeError(
            "Thiếu FERNET_KEY trong .env. Tạo bằng: "
            "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    return Fernet(settings.fernet_key.encode())


def encrypt_embedding(vector: np.ndarray) -> bytes:
    return _fernet().encrypt(np.asarray(vector, dtype=np.float32).tobytes())


def encrypt_embeddings(vectors) -> bytes:
    matrix = np.stack([np.asarray(vector, dtype=np.float32).reshape(-1) for vector in vectors])
    return _fernet().encrypt(matrix.tobytes())


def decrypt_embedding(blob: bytes) -> np.ndarray:
    return np.frombuffer(_fernet().decrypt(blob), dtype=np.float32)


def decrypt_embeddings(blob: bytes) -> np.ndarray:
    values = np.frombuffer(_fernet().decrypt(blob), dtype=np.float32)
    if values.size % 512:
        raise ValueError("Dữ liệu khuôn mặt đã lưu không hợp lệ")
    return values.reshape(-1, 512)


def get_engine():
    global _engine
    if _engine is None:
        try:
            from insightface.app import FaceAnalysis
            _engine = FaceAnalysis(name=settings.face_model_name, providers=["CPUExecutionProvider"])
            _engine.prepare(ctx_id=-1, det_size=(settings.face_det_size, settings.face_det_size))
        except Exception as exc:
            raise RuntimeError(f"Không khởi tạo được InsightFace: {exc}")
    return _engine


def image_from_base64(value: str):
    if "," in value:
        value = value.split(",", 1)[1]
    raw = base64.b64decode(value, validate=True)
    arr = np.frombuffer(raw, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Ảnh không hợp lệ")
    if max(image.shape[:2]) > 1920:
        scale = 1920 / max(image.shape[:2])
        image = cv2.resize(image, None, fx=scale, fy=scale)
    return image


def _compute_yaw(face) -> float:
    landmarks = np.asarray(face.kps, dtype=np.float32)
    if landmarks.shape[0] < 3:
        raise ValueError("Không xác định được góc khuôn mặt, vui lòng chụp lại")
    eye_center = (landmarks[0] + landmarks[1]) / 2
    eye_distance = float(np.linalg.norm(landmarks[1] - landmarks[0]))
    if eye_distance < 1:
        raise ValueError("Không xác định được góc khuôn mặt, vui lòng chụp lại")
    return float((landmarks[2][0] - eye_center[0]) / eye_distance)


def _face_area_ratio(face, image_shape) -> float:
    h, w = image_shape[:2]
    x1, y1, x2, y2 = [float(v) for v in face.bbox]
    fw = max(0.0, x2 - x1)
    fh = max(0.0, y2 - y1)
    return (fw * fh) / max(1.0, float(w * h))


def _face_width_ratio(face, image_shape) -> float:
    _, w = image_shape[:2]
    x1, _, x2, _ = [float(v) for v in face.bbox]
    return max(0.0, x2 - x1) / max(1.0, float(w))


def extract_embedding(base64_image: str):
    vector, quality, _ = extract_face_sample(base64_image)
    return vector, quality


def extract_face_sample(base64_image: str, min_width_ratio: float = 0.14, check_liveness: bool = False):
    """Extract a single face embedding + quality + yaw for enrollment."""
    image = image_from_base64(base64_image)
    faces = get_engine().get(image)
    if len(faces) == 0:
        raise ValueError("Không thấy khuôn mặt trong khung hình")
    if len(faces) > 1:
        raise ValueError(f"Khi đăng ký khuôn mặt chỉ được có 1 người trong khung hình (phát hiện {len(faces)})")
    face = faces[0]
    if float(face.det_score) < 0.60:
        raise ValueError("Chất lượng ảnh thấp, vui lòng giữ đủ sáng và nhìn rõ mặt")
    if _face_width_ratio(face, image.shape) < min_width_ratio:
        raise ValueError("Khuôn mặt hơi xa, vui lòng đưa mặt lại gần camera hơn")
    if check_liveness:
        liveness = evaluate_passive_liveness(image, face.bbox)
        if not liveness["is_live"]:
            raise ValueError(liveness["reason"] or "Phát hiện khuôn mặt giả mạo (ảnh điện thoại / ảnh in)")
    vector = np.asarray(face.normed_embedding, dtype=np.float32)
    yaw = _compute_yaw(face)
    return vector, float(face.det_score), yaw


def analyze_pose_for_enrollment(base64_image: str, expected_pose: str) -> dict:
    """Real-time pose guidance for interactive face enrollment (CENTER / LEFT / RIGHT)."""
    image = image_from_base64(base64_image)
    faces = get_engine().get(image)
    if len(faces) == 0:
        return {"ok": False, "faces_count": 0, "message": "Chưa thấy khuôn mặt — hãy đưa mặt vào khung hình"}
    if len(faces) > 1:
        return {"ok": False, "faces_count": len(faces), "message": f"Phát hiện {len(faces)} khuôn mặt — chỉ 1 người khi xác thực"}

    face = faces[0]
    score = float(face.det_score)
    width_ratio = _face_width_ratio(face, image.shape)
    if score < 0.60:
        return {"ok": False, "faces_count": 1, "message": "Ảnh mờ hoặc thiếu sáng — hãy nhìn rõ vào camera"}
    if width_ratio < 0.16:
        return {"ok": False, "faces_count": 1, "too_far": True, "message": "Hãy đưa khuôn mặt lại gần camera hơn"}

    yaw = _compute_yaw(face)
    if expected_pose == "CENTER":
        ok = abs(yaw) <= 0.15
        msg = "Tuyệt vời! Giữ yên để chụp góc thẳng" if ok else "Hãy nhìn thẳng trực diện vào camera"
    elif expected_pose == "LEFT":
        ok = yaw <= -0.11
        msg = "Đạt góc quay trái!" if ok else "Hãy từ từ quay đầu sang TRÁI"
    elif expected_pose == "RIGHT":
        ok = yaw >= 0.11
        msg = "Đạt góc quay phải!" if ok else "Hãy từ từ quay đầu sang PHẢI"
    else:
        ok = False
        msg = "Góc không hợp lệ"

    return {
        "ok": ok,
        "faces_count": 1,
        "too_far": False,
        "det_score": round(score, 3),
        "width_ratio": round(width_ratio, 3),
        "yaw": round(yaw, 3),
        "message": msg,
    }


def verify_face_in_frame(base64_image: str, target_gallery: np.ndarray) -> dict:
    """Detect ALL faces in the frame and match the target student's enrolled gallery.

    Works seamlessly even when multiple people appear in the camera frame.
    """
    image = image_from_base64(base64_image)
    faces = get_engine().get(image)
    if not faces:
        raise ValueError("Không phát hiện khuôn mặt nào trong khung hình")

    best_score = -1.0
    best_quality = 0.0
    best_bbox = None
    valid_faces = 0

    for face in faces:
        det_score = float(face.det_score)
        if det_score < 0.45:
            continue
        valid_faces += 1
        probe = np.asarray(face.normed_embedding, dtype=np.float32)
        score = compare_embedding_gallery(probe, target_gallery)
        if score > best_score:
            best_score = score
            best_quality = det_score
            best_bbox = [round(float(v), 1) for v in face.bbox]

    if valid_faces == 0:
        raise ValueError("Khuôn mặt trong khung hình chưa rõ nét, vui lòng tiến lại gần và đủ sáng")

    return {
        "similarity": float(best_score),
        "quality": float(best_quality),
        "faces_detected": len(faces),
        "valid_faces": valid_faces,
        "bbox": best_bbox,
    }


def recognize_roster_in_frame(base64_image: str, roster_galleries: list[dict], threshold: float) -> dict:
    """Detect ALL faces in the classroom camera frame, run Passive Anti-Spoofing on each face,
    and match live faces 1-to-1 against enrolled students.

    Spoofed faces (phone/laptop screens, printed photos, replays) are rejected and reported
    in `spoof_detected` instead of `matches`.
    """
    image = image_from_base64(base64_image)
    faces = get_engine().get(image)
    if not faces:
        return {"faces_detected": 0, "valid_faces": 0, "matches": [], "spoof_detected": []}

    live_faces = []
    spoof_detected = []
    valid_count = 0

    for idx, face in enumerate(faces):
        det_score = float(face.det_score)
        if det_score < 0.45:
            continue
        valid_count += 1
        probe = np.asarray(face.normed_embedding, dtype=np.float32)
        bbox = [round(float(v), 1) for v in face.bbox]
        liveness = evaluate_passive_liveness(image, face.bbox)

        if not liveness["is_live"]:
            # Identify which student (if any) was being spoofed so lecturer sees a fraud alert
            suspected = None
            best_sim = -1.0
            for item in roster_galleries:
                sim = compare_embedding_gallery(probe, item["gallery"])
                if sim >= threshold and sim > best_sim:
                    best_sim = sim
                    suspected = item
            spoof_detected.append({
                "student_id": suspected["student_id"] if suspected else None,
                "student_code": suspected.get("student_code") if suspected else None,
                "full_name": suspected.get("full_name") if suspected else "Không xác định",
                "similarity": round(float(best_sim), 4) if suspected else None,
                "liveness_score": liveness["liveness_score"],
                "attack_type": liveness["attack_type"],
                "reason": liveness["reason"],
                "bbox": bbox,
            })
            continue

        live_faces.append((idx, probe, bbox, det_score, liveness["liveness_score"]))

    if not live_faces or not roster_galleries:
        return {
            "faces_detected": len(faces),
            "valid_faces": valid_count,
            "matches": [],
            "spoof_detected": spoof_detected,
        }

    candidates = []
    for face_idx, probe, bbox, det_score, liveness_score in live_faces:
        for item in roster_galleries:
            sim = compare_embedding_gallery(probe, item["gallery"])
            if sim >= threshold:
                candidates.append((sim, face_idx, item, bbox, det_score, liveness_score))

    candidates.sort(key=lambda x: x[0], reverse=True)
    used_faces = set()
    used_students = set()
    matches = []

    for sim, face_idx, item, bbox, det_score, liveness_score in candidates:
        sid = item["student_id"]
        if face_idx in used_faces or sid in used_students:
            continue
        used_faces.add(face_idx)
        used_students.add(sid)
        matches.append({
            "student_id": sid,
            "student_code": item.get("student_code"),
            "full_name": item.get("full_name"),
            "similarity": round(float(sim), 4),
            "det_score": round(float(det_score), 3),
            "liveness_score": liveness_score,
            "bbox": bbox,
        })

    return {
        "faces_detected": len(faces),
        "valid_faces": valid_count,
        "matches": matches,
        "spoof_detected": spoof_detected,
    }


def compare_embeddings(a, b):
    a = a / (np.linalg.norm(a) + 1e-12)
    b = b / (np.linalg.norm(b) + 1e-12)
    return float(np.dot(a, b))


def compare_embedding_gallery(probe, gallery):
    return max(compare_embeddings(probe, reference) for reference in gallery)


def encrypt_face_image(value: str) -> bytes:
    encoded = value.split(",", 1)[1] if "," in value else value
    raw = base64.b64decode(encoded, validate=True)
    return _fernet().encrypt(raw)


def decrypt_face_image(blob: bytes) -> bytes:
    return _fernet().decrypt(blob)
