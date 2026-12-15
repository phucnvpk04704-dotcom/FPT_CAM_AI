import { useEffect, useRef, useState } from 'react';
import {
  Camera,
  CheckCircle2,
  Pause,
  Play,
  ScanFace,
  ShieldAlert,
  ShieldCheck,
  Users,
  VideoOff,
} from 'lucide-react';
import { request } from '../services/api';
import { formatViDate } from './ScheduleBoard';

export default function LecturerGroupCameraModal({ course, session, onCommitted, onClose, onError }) {
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const liveHitsRef = useRef({}); // student_id -> count of live frames passed
  const [ready, setReady] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [scanning, setScanning] = useState(false);
  const [paused, setPaused] = useState(false);
  const [saving, setSaving] = useState(false);
  const [requireTwoFrames, setRequireTwoFrames] = useState(true);
  const [lastFacesCount, setLastFacesCount] = useState(0);
  const [recognizedMap, setRecognizedMap] = useState({});
  const [verifyingMap, setVerifyingMap] = useState({}); // students with 1/2 live frames
  const [spoofAlerts, setSpoofAlerts] = useState([]);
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

      // Handle spoofed faces (phone/laptop screens, printed photos) — NEVER add to recognized list!
      if (res.spoof_detected?.length) {
        const nowTime = new Date().toLocaleTimeString('vi-VN');
        setSpoofAlerts((prev) => {
          const next = [...prev];
          for (const sp of res.spoof_detected) {
            if (sp.student_id) {
              // Reset any partial live hits for a student caught spoofing
              liveHitsRef.current[sp.student_id] = 0;
            }
            const key = `${sp.student_code || 'UNKNOWN'}-${sp.attack_type}`;
            const idx = next.findIndex((item) => item.key === key);
            const entry = {
              key,
              student_code: sp.student_code,
              full_name: sp.full_name || 'Không xác định',
              attack_type: sp.attack_type,
              liveness_score: sp.liveness_score,
              reason: sp.reason,
              time: nowTime,
              count: idx >= 0 ? next[idx].count + 1 : 1,
            };
            if (idx >= 0) next[idx] = entry;
            else next.unshift(entry);
          }
          return next.slice(0, 12);
        });
      }

      if (res.matches?.length) {
        setLastSnapshot(frame);
        const needed = requireTwoFrames ? 2 : 1;
        const newlyConfirmed = [];
        const stillVerifying = {};

        for (const m of res.matches) {
          const hits = (liveHitsRef.current[m.student_id] || 0) + 1;
          liveHitsRef.current[m.student_id] = hits;
          if (hits >= needed) {
            newlyConfirmed.push(m);
          } else {
            stillVerifying[m.student_id] = { ...m, hits, needed };
          }
        }

        setVerifyingMap((prev) => {
          const merged = { ...prev, ...stillVerifying };
          for (const c of newlyConfirmed) delete merged[c.student_id];
          return merged;
        });

        if (newlyConfirmed.length) {
          setRecognizedMap((prev) => {
            const next = { ...prev };
            for (const m of newlyConfirmed) {
              const existing = next[m.student_id];
              if (!existing || m.similarity > existing.similarity) {
                next[m.student_id] = { ...m, snapshot_image: frame };
              }
            }
            return next;
          });
        }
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
    }, 1250);
    return () => clearInterval(timer);
  }, [ready, paused, saving, scanning, requireTwoFrames]);

  async function stopAndCommit() {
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
  const verifyingList = Object.values(verifyingMap);

  return (
    <div className="modal-backdrop">
      <div className="modal-card" style={{ width: 'min(1080px, 96vw)' }} onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <div>
            <h3>
              <ScanFace size={20} style={{ verticalAlign: 'middle', marginRight: 8, color: 'var(--orange)' }} />
              Camera điểm danh tập thể AI
              <span className="pill green" style={{ marginLeft: 8, verticalAlign: 'middle' }}>
                <ShieldCheck size={12} /> Anti-Spoofing chủ động (Chặn ảnh điện thoại / màn hình)
              </span>
            </h3>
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

        <div className="grid-2" style={{ gridTemplateColumns: 'minmax(420px, 1.55fr) minmax(290px, 1fr)', alignItems: 'start' }}>
          <div>
            <div className="camera-box" style={{ marginTop: 0 }}>
              <video ref={videoRef} playsInline muted style={{ maxHeight: 460 }} />
              <div className="camera-actions" style={{ justifyContent: 'space-between', padding: '12px 16px' }}>
                <span style={{ color: '#fff', fontSize: 12 }}>
                  <Camera size={14} style={{ verticalAlign: 'middle', marginRight: 6, color: 'var(--orange-bright)' }} />
                  {paused ? 'Camera đang tạm dừng' : scanning ? 'Đang quét khuôn mặt & kiểm tra thật/giả...' : `Sẵn sàng · Phát hiện ${lastFacesCount} khuôn mặt`}
                </span>
                <div className="inline">
                  <label className="inline" style={{ color: '#e5e7eb', fontSize: 11 }}>
                    <input
                      type="checkbox"
                      checked={requireTwoFrames}
                      onChange={(e) => setRequireTwoFrames(e.target.checked)}
                      style={{ width: 'auto' }}
                    />
                    Xác thực 2 khung hình liên tiếp
                  </label>
                  <button type="button" className="btn secondary small-btn" disabled={!ready || scanning || saving} onClick={scanNow}>
                    Quét ngay
                  </button>
                </div>
              </div>
              {cameraError && <p className="error" style={{ padding: 12 }}>{cameraError}</p>}
            </div>

            {spoofAlerts.length > 0 && (
              <div style={{ marginTop: 10, background: '#fef2f2', border: '1.5px solid #ef4444', borderRadius: 11, padding: 12 }}>
                <div className="inline" style={{ justifyContent: 'space-between', marginBottom: 6 }}>
                  <b style={{ color: '#b91c1c', fontSize: 12 }}>
                    <ShieldAlert size={15} style={{ verticalAlign: 'middle', marginRight: 6 }} />
                    Cảnh báo phát hiện giả mạo — Đã chặn không cho điểm danh ({spoofAlerts.length})
                  </b>
                  <button type="button" className="text-button danger-text" onClick={() => setSpoofAlerts([])}>Xóa log</button>
                </div>
                <div style={{ maxHeight: 130, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {spoofAlerts.map((sp) => (
                    <div key={sp.key} style={{ background: '#fff', border: '1px solid #fecaca', borderRadius: 8, padding: '6px 10px', fontSize: 11 }}>
                      <div className="inline" style={{ justifyContent: 'space-between' }}>
                        <span>
                          {sp.student_code && <span className="pill red" style={{ marginRight: 6 }}>{sp.student_code}</span>}
                          <b>{sp.full_name}</b>
                        </span>
                        <span className="pill red">
                          {sp.attack_type === 'SCREEN_REPLAY' ? 'Màn hình ĐT / Laptop' : 'Ảnh in / 2D'} · Thật: {(sp.liveness_score * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="cell-sub" style={{ color: '#991b1b' }}>{sp.reason} · {sp.time} (×{sp.count})</div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="hint" style={{ marginTop: 8 }}>
              Công nghệ chống giả mạo thụ động (<b>Passive Anti-Spoofing</b>): sử dụng ensemble <b>MiniFASNetV2 + MiniFASNetV1SE</b> kết hợp phân tích viền màn hình, vân Moiré/LCD và xác thực đa khung hình — sinh viên chỉ cần đứng tự nhiên trước cam, không cần chớp mắt hay quay đầu.
            </div>
          </div>

          <div style={{ border: '1px solid var(--border)', borderRadius: 12, padding: 14, background: '#fafafa', display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div className="inline" style={{ justifyContent: 'space-between' }}>
              <b style={{ fontSize: 13 }}><Users size={15} style={{ verticalAlign: 'middle', marginRight: 5 }} />Người thật đã xác nhận ({recognizedList.length})</b>
              <span className="pill green">Live AI</span>
            </div>

            {verifyingList.length > 0 && (
              <div style={{ background: '#fffbeb', border: '1px solid #fde68a', borderRadius: 8, padding: '7px 10px', fontSize: 11, color: '#92400e' }}>
                Đang xác thực khung hình 1/2: {verifyingList.map((v) => `${v.student_code} (${v.full_name})`).join(', ')}
              </div>
            )}

            <div style={{ maxHeight: 320, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 7 }}>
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
                      {st.liveness_score != null && (
                        <div className="cell-sub" style={{ color: '#15803d' }}>
                          Người thật: {(st.liveness_score * 100).toFixed(0)}% · Khớp: {(st.similarity * 100).toFixed(0)}%
                        </div>
                      )}
                    </div>
                    <span className="pill green"><CheckCircle2 size={12} /> Hợp lệ</span>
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
