import { useEffect, useRef, useState } from 'react';
import { Camera, CheckCircle2, RefreshCw, Sparkles } from 'lucide-react';
import { request } from '../services/api';

const POSE_STEPS = [
  { key: 'CENTER', title: 'Bước 1/3: Nhìn thẳng vào camera', desc: 'Đưa khuôn mặt vào khung oval ở khoảng cách vừa đủ và giữ thẳng.' },
  { key: 'LEFT', title: 'Bước 2/3: Quay đầu sang TRÁI', desc: 'Từ từ xoay mặt sang trái khoảng 20–30 độ.' },
  { key: 'RIGHT', title: 'Bước 3/3: Quay đầu sang PHẢI', desc: 'Từ từ xoay mặt sang phải khoảng 20–30 độ.' },
];

export default function FacePoseEnrollment({ enrolled, onSubmit, busy = false }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [images, setImages] = useState([]);
  const [cameraError, setCameraError] = useState('');
  const [ready, setReady] = useState(false);
  const [autoGuide, setAutoGuide] = useState(true);
  const [guidance, setGuidance] = useState({ ok: false, message: 'Đang khởi động camera...' });

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        streamRef.current = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'user', width: { ideal: 960 }, height: { ideal: 720 } },
          audio: false,
        });
        if (active && videoRef.current) {
          videoRef.current.srcObject = streamRef.current;
          await videoRef.current.play();
          setReady(true);
        }
      } catch {
        setCameraError('Không truy cập được camera. Vui lòng cấp quyền camera trên trình duyệt.');
      }
    })();
    return () => {
      active = false;
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  function captureMirroredFrame() {
    if (!videoRef.current?.videoWidth) return null;
    const canvas = document.createElement('canvas');
    const w = videoRef.current.videoWidth;
    const h = videoRef.current.videoHeight;
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    // Flip horizontally to match the mirrored webcam preview so Left/Right match user's real direction
    ctx.translate(w, 0);
    ctx.scale(-1, 1);
    ctx.drawImage(videoRef.current, 0, 0, w, h);
    return canvas.toDataURL('image/jpeg', 0.9);
  }

  const complete = images.length === POSE_STEPS.length;
  const currentStep = POSE_STEPS[Math.min(images.length, POSE_STEPS.length - 1)];

  // Live guided pose checking & auto-capture
  useEffect(() => {
    if (!ready || !autoGuide || complete || busy) return;
    let cancelled = false;
    let checking = false;

    const timer = setInterval(async () => {
      if (checking || cancelled) return;
      const frame = captureMirroredFrame();
      if (!frame) return;
      checking = true;
      try {
        const res = await request('/face/check-pose', {
          method: 'POST',
          body: JSON.stringify({ image_base64: frame, expected_pose: currentStep.key }),
        });
        if (cancelled) return;
        setGuidance(res);
        if (res.ok) {
          setImages((prev) => (prev.length < POSE_STEPS.length ? [...prev, frame] : prev));
        }
      } catch (err) {
        if (!cancelled) setGuidance({ ok: false, message: err.message || 'Đang phân tích khuôn mặt...' });
      } finally {
        checking = false;
      }
    }, 900);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [ready, autoGuide, complete, busy, currentStep.key]);

  function manualCapture() {
    const frame = captureMirroredFrame();
    if (frame && images.length < POSE_STEPS.length) {
      setImages((prev) => [...prev, frame]);
    }
  }

  return (
    <section className="face-enrollment">
      <div className="panel-head">
        <div>
          <h3>{enrolled ? 'Cập nhật xác thực khuôn mặt' : 'Xác thực khuôn mặt tài khoản'}</h3>
          <p className="muted">
            Giống eKYC: đưa mặt vào khung oval, nhìn thẳng rồi quay trái và quay phải. Hệ thống tự động bắt góc chuẩn.
          </p>
        </div>
        <span className={`status ${enrolled ? 'ok' : 'wait'}`}>
          {enrolled ? 'Đã xác thực Face ID' : 'Chưa xác thực'}
        </span>
      </div>

      <div className="face-step">
        <div className="inline" style={{ justifyContent: 'space-between', width: '100%' }}>
          <div>
            <b>{complete ? 'Đã thu thập đủ 3 góc khuôn mặt chuẩn!' : currentStep.title}</b>
            <div className="cell-sub" style={{ color: '#9a3412', fontSize: 11 }}>
              {complete ? 'Nhấn "Lưu khuôn mặt vào hệ thống" để hoàn tất.' : guidance.message || currentStep.desc}
            </div>
          </div>
          <label className="inline" style={{ fontSize: 11, fontWeight: 600 }}>
            <input
              type="checkbox"
              checked={autoGuide}
              onChange={(e) => setAutoGuide(e.target.checked)}
              style={{ width: 'auto' }}
            />
            Tự động chụp khi đúng góc
          </label>
        </div>
      </div>

      <div className="camera-box">
        <video ref={videoRef} playsInline muted />
        {!complete && (
          <div className="face-oval-overlay">
            <div className={`face-oval ${guidance.ok ? 'ready' : ''}`} />
          </div>
        )}
        <div className="camera-actions">
          <button type="button" className="btn primary" disabled={!ready || busy || complete} onClick={manualCapture}>
            <Camera size={16} /> {complete ? 'Đã đủ 3 góc' : 'Chụp thủ công góc này'}
          </button>
        </div>
        {cameraError && <p className="error" style={{ color: '#fca5a5', padding: 12 }}>{cameraError}</p>}
      </div>

      {images.length > 0 && (
        <div className="face-thumbnails">
          {images.map((src, idx) => (
            <div key={idx}>
              <img src={src} alt={`Góc ${idx + 1}`} />
              <small>{idx === 0 ? 'Nhìn thẳng' : idx === 1 ? 'Quay trái' : 'Quay phải'}</small>
            </div>
          ))}
        </div>
      )}

      <div className="inline" style={{ justifyContent: 'space-between', marginTop: 12 }}>
        <button type="button" className="btn secondary" disabled={busy || images.length === 0} onClick={() => setImages([])}>
          <RefreshCw size={15} /> Chụp lại từ đầu
        </button>
        <button
          type="button"
          className="btn primary"
          disabled={busy || !complete}
          onClick={() => onSubmit(images)}
        >
          {busy ? <Sparkles size={15} /> : <CheckCircle2 size={15} />}
          {busy ? 'Đang mã hóa và lưu...' : enrolled ? 'Cập nhật khuôn mặt mới' : 'Lưu khuôn mặt vào hệ thống'}
        </button>
      </div>
    </section>
  );
}
