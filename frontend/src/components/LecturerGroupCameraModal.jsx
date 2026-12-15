import { useEffect, useRef, useState } from 'react';
import { Camera, CheckCircle2, Pause, Play, ScanFace, ShieldAlert, Users, VideoOff } from 'lucide-react';
import { request } from '../services/api';
import { formatViDate } from './ScheduleBoard';

export default function LecturerGroupCameraModal({ course, session, onCommitted, onClose, onError }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const [ready, setReady] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [scanning, setScanning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [saving, setSaving] = useState(false);
  const [lastFacesCount, setLastFacesCount] = useState(0);
  const [recognizedMap, setRecognizedMap] = useState({}); // student_id -> { student_id, student_code, full_name, similarity, snapshot_image }
  const [lockedList, setLockedList] = useState([]);
  const [lastSnapshot, setLastSnapshot] = useState(null);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        streamRef.current = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        });
        if (active && videoRef.current) {
          videoRef.current.srcObject = streamRef.current;
          await videoRef.current.play();
          setReady(true);
        }
      } catch {
        setCameraError('Không mở được camera. Vui lòng cấp quyền camera trên trình duyệt.');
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
    return canvas.toDataURL('image/jpeg', 0.88);
  }

  async function scanNow() {
    if (scanning || saving) return;
    const frame = captureFrame();
    if (!frame) return;
    setScanning(true);
    try {
      const res = await request(
        `/attendance/course/${course.course_id}/sessions/${session.schedule_id}/scan-faces`,
        { method: 'POST', body: JSON.stringify({ image_base64: frame }) },
      );
      setLastFacesCount(res.faces_detected || 0);
      if (res.matches?.length) {
        setLastSnapshot(frame);
        setRecognizedMap((prev) => {
          const next = { ...prev };
          for (const m of res.matches) {
            const existing = next[m.student_id];
            if (!existing || m.similarity > existing.similarity) {
              next[m.student_id] = { ...m, snapshot_image: frame };
            }
          }
          return next;
        });
      }
      if (res.locked_removed?.length) {
        setLockedList((prev) => {
          const map = new Map(prev.map((x) => [x.student_id, x]));
          res.locked_removed.forEach((x) => map.set(x.student_id, x));
          return [...map.values()];
        });
      }
    } catch (err) {
      onError?.(err);
      setPaused(true);
    } finally {
      setScanning(false);
    }
  }

  useEffect(() => {
    if (!ready || paused || saving) return;
    const timer = setInterval(() => {
      scanNow();
    }, 1300);
    return () => clearInterval(timer);
  }, [ready, paused, saving, scanning]);

  async function stopAndCommit() {
    // Stop webcam first
    streamRef.current?.getTracks().forEach((t) => t.stop());
    setPaused(true);
    const studentsList = Object.values(recognizedMap);
    if (studentsList.length === 0) {
      onClose();
      return;
    }
    setSaving(true);
    try {
      const res = await request(
        `/attendance/course/${course.course_id}/sessions/${session.schedule_id}/batch-auto-checkin`,
        {
          method: 'POST',
          body: JSON.stringify({
            students: studentsList.map((s) => ({
              student_id: s.student_id,
              confidence: s.similarity,
              snapshot_image: s.snapshot_image,
            })),
            snapshot_image: lastSnapshot,
          }),
        },
      );
      onCommitted(res);
    } catch (err) {
      onError?.(err);
    } finally {
      setSaving(false);
    }
  }

  const recognizedList = Object.values(recognizedMap);

  return (
    <div className="modal-backdrop">
      <div className="modal-card" style={{ width: 'min(1040px, 96vw)' }} onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <div>
            <h3><ScanFace size={20} style={{ verticalAlign: 'middle', marginRight: 8, color: 'var(--orange)' }} />Camera điểm danh tập thể AI</h3>
            <p className="muted" style={{ marginBottom: 0 }}>
              {course.subject} ({course.class_name}) · Buổi {session.session_no} · {formatViDate(session.session_date)} ({session.start_time}-{session.end_time}) · Phòng {session.room}
            </p>
          </div>
          <div className="inline">
            <button type="button" className="btn secondary small-btn" onClick={() => setPaused((p) => !p)} disabled={!ready || saving}>
              {paused ? <><Play size={14} /> Tiếp tục quét</> : <><Pause size={14} /> Tạm dừng</>}
            </button>
            <button type="button" className="btn secondary small-btn" onClick={onClose} disabled={saving}>
              Hủy (Không lưu)
            </button>
          </div>
        </div>

        <div className="grid-2" style={{ gridTemplateColumns: 'minmax(420px, 1.65fr) minmax(260px, 1fr)', alignItems: 'start' }}>
          <div>
            <div className="camera-box" style={{ marginTop: 0 }}>
              <video ref={videoRef} playsInline muted style={{ maxHeight: 480 }} />
              <div className="camera-actions" style={{ justifyContent: 'space-between', padding: '12px 16px' }}>
                <span style={{ color: '#fff', fontSize: 12 }}>
                  <Camera size={14} style={{ verticalAlign: 'middle', marginRight: 6, color: 'var(--orange-bright)' }} />
                  {paused ? 'Camera đang tạm dừng quét' : scanning ? 'Đang quét & nhận diện khuôn mặt...' : `Sẵn sàng · Phát hiện ${lastFacesCount} khuôn mặt trong khung hình`}
                </span>
                <button type="button" className="btn secondary small-btn" disabled={!ready || scanning || saving} onClick={scanNow}>
                  Quét ngay
                </button>
              </div>
              {cameraError && <p className="error" style={{ padding: 12 }}>{cameraError}</p>}
            </div>

            <div className="hint" style={{ marginTop: 8 }}>
              Hướng dẫn: Sinh viên đứng trước camera (có thể nhiều sinh viên cùng lúc). Khi nhấn <b>"Tắt cam & Ghi danh toàn bộ"</b>, hệ thống sẽ lưu danh sách sinh viên đã nhận diện vào SQL Server.
            </div>
          </div>

          <div style={{ border: '1px solid var(--border)', borderRadius: 12, padding: 14, background: '#fafafa', display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="inline" style={{ justifyContent: 'space-between' }}>
              <b style={{ fontSize: 13 }}><Users size={15} style={{ verticalAlign: 'middle', marginRight: 5 }} />Đã nhận diện ({recognizedList.length})</b>
              <span className="pill green">Tự động</span>
            </div>

            <div style={{ maxHeight: 310, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 7 }}>
              {recognizedList.length === 0 ? (
                <p className="muted" style={{ margin: '18px 0', textAlign: 'center' }}>
                  Chưa ghi nhận sinh viên nào. Hãy mời sinh viên đứng vào khung hình...
                </p>
              ) : (
                recognizedList.map((st) => (
                  <div
                    key={st.student_id}
                    style={{
                      background: '#fff',
                      border: '1px solid #bbf7d0',
                      borderRadius: 9,
                      padding: '8px 10px',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                    }}
                  >
                    <div>
                      <span className="pill orange" style={{ marginRight: 6 }}>{st.student_code}</span>
                      <b style={{ fontSize: 12 }}>{st.full_name}</b>
                    </div>
                    <span className="pill green"><CheckCircle2 size={12} /> {(st.similarity * 100).toFixed(0)}%</span>
                  </div>
                ))
              )}
            </div>

            {lockedList.length > 0 && (
              <div style={{ background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 8, padding: 8, fontSize: 11, color: '#b91c1c' }}>
                <ShieldAlert size={13} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                Đã bỏ qua {lockedList.length} SV bị khóa điểm danh lại: {lockedList.map((x) => x.student_code).join(', ')}
              </div>
            )}

            <button
              type="button"
              className="btn primary full"
              disabled={saving}
              onClick={stopAndCommit}
            >
              <VideoOff size={15} />
              {saving
                ? 'Đang ghi danh vào hệ thống...'
                : recognizedList.length > 0
                  ? `Tắt cam & Ghi danh toàn bộ (${recognizedList.length} SV)`
                  : 'Tắt cam'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
