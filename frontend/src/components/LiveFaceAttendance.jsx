import { useEffect, useRef, useState } from 'react';
import { Camera, CheckCircle2, ScanFace, AlertTriangle } from 'lucide-react';
import { request } from '../services/api';

export default function LiveFaceAttendance({ session, onSuccess, onLateAbsent, onClose }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [ready, setReady] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [autoScan, setAutoScan] = useState(true);
  const [scanning, setScanning] = useState(false);
  const [statusMsg, setStatusMsg] = useState('Đưa khuôn mặt vào khung hình (hỗ trợ nhiều khuôn mặt cùng lúc)...');
  const [result, setResult] = useState(null);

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
        setCameraError('Không mở được webcam. Hãy cấp quyền truy cập camera.');
      }
    })();
    return () => {
      active = false;
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  function captureFrame() {
    if (!videoRef.current?.videoWidth) return null;
    const canvas = document.createElement('canvas');
    canvas.width = videoRef.current.videoWidth;
    canvas.height = videoRef.current.videoHeight;
    canvas.getContext('2d').drawImage(videoRef.current, 0, 0);
    return canvas.toDataURL('image/jpeg', 0.9);
  }

  async function attemptCheckIn() {
    if (scanning || result) return;
    const frame = captureFrame();
    if (!frame) return;
    setScanning(true);
    try {
      const data = await request('/attendance/check-in', {
        method: 'POST',
        body: JSON.stringify({ schedule_id: session.schedule_id, image_base64: frame }),
      });
      setResult(data);
      setStatusMsg(data.message);
      if (data.checked_in) {
        onSuccess?.(data);
      } else {
        onLateAbsent?.(data);
      }
    } catch (err) {
      setStatusMsg(err.message || 'Đang quét khuôn mặt...');
    } finally {
      setScanning(false);
    }
  }

  useEffect(() => {
    if (!ready || !autoScan || result) return;
    const timer = setInterval(() => {
      attemptCheckIn();
    }, 1500);
    return () => clearInterval(timer);
  }, [ready, autoScan, result, scanning]);

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <div>
            <h3>Điểm danh khuôn mặt AI</h3>
            <p className="muted" style={{ marginBottom: 0 }}>
              {session.subject} ({session.class_name}) · Buổi {session.session_no} · {session.start_time}-{session.end_time} · {session.room}
            </p>
          </div>
          <button type="button" className="btn secondary small-btn" onClick={onClose}>Đóng</button>
        </div>

        <div className="face-step">
          <div className="inline" style={{ justifyContent: 'space-between', width: '100%' }}>
            <span className="inline">
              <ScanFace size={18} />
              <b>{statusMsg}</b>
            </span>
            <label className="inline" style={{ fontSize: 11 }}>
              <input
                type="checkbox"
                checked={autoScan}
                onChange={(e) => setAutoScan(e.target.checked)}
                style={{ width: 'auto' }}
              />
              Tự động nhận diện
            </label>
          </div>
        </div>

        <div className="camera-box">
          <video ref={videoRef} playsInline muted />
          <div className="camera-actions">
            <button type="button" className="btn primary" disabled={!ready || scanning || Boolean(result)} onClick={attemptCheckIn}>
              <Camera size={16} /> {scanning ? 'Đang nhận diện...' : 'Quét điểm danh ngay'}
            </button>
          </div>
          {cameraError && <p className="error" style={{ color: '#fca5a5', padding: 12 }}>{cameraError}</p>}
        </div>

        {result && (
          <div className={`toast ${result.checked_in ? 'success-toast' : ''}`}>
            <div className="inline">
              {result.checked_in ? <CheckCircle2 size={18} color="#22c55e" /> : <AlertTriangle size={18} color="#f59e0b" />}
              <div>
                <b>{result.message}</b>
                <div style={{ fontSize: 11, opacity: 0.85, marginTop: 4 }}>
                  Độ khớp: {result.similarity} · Số khuôn mặt trong khung hình: {result.faces_detected} · Đi muộn: {result.late_minutes} phút
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
