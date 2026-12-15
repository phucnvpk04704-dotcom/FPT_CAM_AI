from pathlib import Path
import cv2
import numpy as np
from app.core.config import settings

_MODEL_DIR = Path(__file__).resolve().parents[2] / "models" / "antispoof"
_MODEL_SPECS = [
    ("MiniFASNetV2", _MODEL_DIR / "MiniFASNetV2.onnx", 2.7),
    ("MiniFASNetV1SE", _MODEL_DIR / "MiniFASNetV1SE.onnx", 4.0),
]

_sessions: list[tuple[str, object, float]] | None = None


def _get_sessions():
    global _sessions
    if _sessions is None:
        import onnxruntime as ort
        loaded = []
        for name, path, scale in _MODEL_SPECS:
            if path.exists():
                sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
                loaded.append((name, sess, scale))
        _sessions = loaded
    return _sessions


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exps = np.exp(shifted)
    return exps / (np.sum(exps) + 1e-12)


def _crop_face_with_scale(image: np.ndarray, bbox, scale: float, out_w: int = 80, out_h: int = 80) -> np.ndarray:
    """Silent-Face-Anti-Spoofing multi-scale crop around [x1, y1, x2, y2].

    Expanded scale (2.7x / 4.0x) captures surrounding context such as phone bezels,
    laptop edges, hands holding screens, or paper boundaries.
    """
    src_h, src_w = image.shape[:2]
    x1, y1, x2, y2 = [float(v) for v in bbox]
    box_w = max(1.0, x2 - x1)
    box_h = max(1.0, y2 - y1)

    eff_scale = min((src_h - 1) / box_h, (src_w - 1) / box_w, scale)
    new_w = box_w * eff_scale
    new_h = box_h * eff_scale
    cx = x1 + box_w / 2.0
    cy = y1 + box_h / 2.0

    left = max(0, int(round(cx - new_w / 2.0)))
    top = max(0, int(round(cy - new_h / 2.0)))
    right = min(src_w - 1, int(round(cx + new_w / 2.0)))
    bottom = min(src_h - 1, int(round(cy + new_h / 2.0)))

    crop = image[top : bottom + 1, left : right + 1]
    if crop.size == 0:
        crop = image
    return cv2.resize(crop, (out_w, out_h), interpolation=cv2.INTER_LINEAR)


def _forensic_screen_print_signals(image: np.ndarray, bbox) -> dict:
    """Passive physics/forensic signals for screen replay & printed photo detection."""
    src_h, src_w = image.shape[:2]
    x1, y1, x2, y2 = [int(round(float(v))) for v in bbox]
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(src_w, x2), min(src_h, y2)
    face_roi = image[y1:y2, x1:x2]

    if face_roi.size == 0 or face_roi.shape[0] < 24 or face_roi.shape[1] < 24:
        return {
            "forensic_penalty": 0.0,
            "bezel_detected": False,
            "moire_ratio": 0.0,
            "glare_ratio": 0.0,
            "laplacian_var": 0.0,
            "flags": [],
        }

    gray = cv2.cvtColor(face_roi, cv2.COLOR_BGR2GRAY)
    gray_resized = cv2.resize(gray, (128, 128), interpolation=cv2.INTER_AREA)

    # 1. Texture sharpness (Laplacian variance)
    lap_var = float(cv2.Laplacian(gray_resized, cv2.CV_64F).var())

    # 2. High-frequency Moire / LCD pixel grid check via 2D FFT
    f = np.fft.fft2(gray_resized.astype(np.float32))
    fshift = np.fft.fftshift(f)
    mag = np.log1p(np.abs(fshift))
    cy, cx = 64, 64
    yy, xx = np.ogrid[:128, :128]
    dist = np.sqrt((yy - cy) ** 2 + (xx - cx) ** 2)
    high_ring = mag[(dist >= 28) & (dist <= 60)]
    mid_ring = mag[(dist >= 8) & (dist < 28)]
    # Screen pixel grids create sharp localized spikes in the high-frequency ring
    moire_spike = float((np.percentile(high_ring, 99.5) - np.median(high_ring)) / (np.mean(mid_ring) + 1e-6))

    # 3. Specular glare / bright screen reflection check (HSV)
    hsv = cv2.cvtColor(cv2.resize(face_roi, (128, 128)), cv2.COLOR_BGR2HSV)
    glare_mask = (hsv[:, :, 2] >= 248) & (hsv[:, :, 1] <= 22)
    glare_ratio = float(np.mean(glare_mask))

    # 4. Screen bezel / tight rectangular border around the face (1.8x expanded crop)
    bw, bh = max(1, x2 - x1), max(1, y2 - y1)
    ex1 = max(0, int(x1 - 0.45 * bw))
    ey1 = max(0, int(y1 - 0.45 * bh))
    ex2 = min(src_w, int(x2 + 0.45 * bw))
    ey2 = min(src_h, int(y2 + 0.45 * bh))
    ctx_roi = image[ey1:ey2, ex1:ex2]
    bezel_detected = False
    if ctx_roi.size > 0 and min(ctx_roi.shape[:2]) >= 40:
        ctx_gray = cv2.cvtColor(cv2.resize(ctx_roi, (160, 160)), cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(ctx_gray, 70, 180)
        lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=45, minLineLength=48, maxLineGap=8)
        horiz = 0
        vert = 0
        if lines is not None:
            for lx1, ly1, lx2, ly2 in lines.reshape(-1, 4):
                dx, dy = abs(int(lx2) - int(lx1)), abs(int(ly2) - int(ly1))
                # Ignore lines passing directly through the center of the face
                if dx > 40 and dy <= 5 and (ly1 < 38 or ly1 > 122):
                    horiz += 1
                elif dy > 40 and dx <= 5 and (lx1 < 38 or lx1 > 122):
                    vert += 1
        bezel_detected = horiz >= 2 and vert >= 2

    penalty = 0.0
    flags = []
    if bezel_detected:
        penalty += 0.25
        flags.append("Phát hiện khung viền màn hình / ảnh quanh khuôn mặt")
    if moire_spike > 0.72:
        penalty += 0.18
        flags.append("Phát hiện nhiễu vân màn hình (Moiré / LCD)")
    if glare_ratio > 0.12:
        penalty += 0.15
        flags.append("Phát hiện phản quang màn hình bất thường")
    if lap_var < 10.0:
        penalty += 0.12
        flags.append("Ảnh quá phẳng hoặc mất chi tiết bề mặt da thật")

    return {
        "forensic_penalty": round(min(0.55, penalty), 3),
        "bezel_detected": bezel_detected,
        "moire_ratio": round(moire_spike, 3),
        "glare_ratio": round(glare_ratio, 3),
        "laplacian_var": round(lap_var, 2),
        "flags": flags,
    }


def evaluate_passive_liveness(image: np.ndarray, bbox, threshold: float | None = None) -> dict:
    """Evaluate Passive Face Anti-Spoofing (Real vs Phone/Laptop Screen vs Printed Photo).

    Combines:
    1) Deep Learning ONNX ensemble (MiniFASNetV2 @ 2.7x + MiniFASNetV1SE @ 4.0x)
    2) Passive screen/print forensic analysis (bezel, Moiré FFT, glare, Laplacian texture)
    """
    thr = settings.antispoof_threshold if threshold is None else threshold
    if not settings.antispoof_enabled:
        return {
            "is_live": True,
            "liveness_score": 1.0,
            "dl_real_prob": 1.0,
            "attack_type": None,
            "reason": None,
            "signals": {},
        }

    sessions = _get_sessions()
    forensic = _forensic_screen_print_signals(image, bbox)

    if sessions:
        probs_sum = np.zeros(3, dtype=np.float32)
        for _, sess, scale in sessions:
            crop = _crop_face_with_scale(image, bbox, scale, 80, 80)
            tensor = np.transpose(crop.astype(np.float32), (2, 0, 1))[np.newaxis, ...]
            input_name = sess.get_inputs()[0].name
            logits = sess.run(None, {input_name: tensor})[0][0]
            probs_sum += _softmax(logits)
        probs = probs_sum / float(len(sessions))
        fake_print_prob = float(probs[0])
        dl_real_prob = float(probs[1])
        fake_replay_prob = float(probs[2])
        dl_label = int(np.argmax(probs))
    else:
        # Fallback if ONNX weights are missing
        dl_real_prob = max(0.0, 1.0 - forensic["forensic_penalty"] * 1.6)
        fake_print_prob = 0.0
        fake_replay_prob = 1.0 - dl_real_prob
        dl_label = 1 if dl_real_prob >= thr else 2

    # Fuse deep learning probability with forensic penalty
    combined_score = max(0.0, min(1.0, dl_real_prob - forensic["forensic_penalty"]))
    is_live = bool(dl_label == 1 and combined_score >= thr)

    attack_type = None
    reason = None
    if not is_live:
        if forensic["bezel_detected"] or fake_replay_prob >= fake_print_prob:
            attack_type = "SCREEN_REPLAY"
            reason = (
                "Cảnh báo giả mạo: Phát hiện khuôn mặt từ màn hình điện thoại / laptop / video"
                + (f" ({'; '.join(forensic['flags'])})" if forensic["flags"] else "")
            )
        else:
            attack_type = "PRINT_PHOTO"
            reason = (
                "Cảnh báo giả mạo: Phát hiện ảnh in / ảnh 2D không phải người thật"
                + (f" ({'; '.join(forensic['flags'])})" if forensic["flags"] else "")
            )

    return {
        "is_live": is_live,
        "liveness_score": round(combined_score, 4),
        "dl_real_prob": round(dl_real_prob, 4),
        "fake_print_prob": round(fake_print_prob, 4),
        "fake_replay_prob": round(fake_replay_prob, 4),
        "attack_type": attack_type,
        "reason": reason,
        "signals": forensic,
    }
