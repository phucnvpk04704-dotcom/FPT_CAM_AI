import { useEffect, useState } from 'react';
import {
  Award,
  BookOpen,
  CalendarDays,
  CalendarPlus,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  Download,
  FileCheck2,
  ScanFace,
  Search,
  Trash2,
  UserCheck,
  Users,
  XCircle,
} from 'lucide-react';
import { request, requestBlob } from '../services/api';
import ScheduleBoard, { formatViDate } from '../components/ScheduleBoard';
import LecturerGroupCameraModal from '../components/LecturerGroupCameraModal';

const SHIFTS = [
  { id: 1, label: 'Ca 1 (07:30 - 09:30)' },
  { id: 2, label: 'Ca 2 (09:45 - 11:45)' },
  { id: 3, label: 'Ca 3 (13:00 - 15:00)' },
  { id: 4, label: 'Ca 4 (15:15 - 17:15)' },
];

export function LecturerOverview({ user, semester, schedule, onOpenCourse, onNavigate, onError }) {
  const [courses, setCourses] = useState([]);
  const [pendingReqs, setPendingReqs] = useState([]);
  const [exams, setExams] = useState([]);

  useEffect(() => {
    Promise.all([
      request(`/attendance/lecturer/courses?semester=${encodeURIComponent(semester)}`),
      request('/attendance/requests/lecturer?status=PENDING'),
      request(`/exams/me?semester=${encodeURIComponent(semester)}`),
    ])
      .then(([co, reqs, ex]) => {
        setCourses(co);
        setPendingReqs(reqs);
        setExams(ex);
      })
      .catch(onError);
  }, [semester]);

  return (
    <>
      <section className="welcome">
        <div>
          <div className="eyebrow">GIẢNG VIÊN · {user.lecturer_code || user.full_name}</div>
          <h1>Xin chào, {user.full_name}</h1>
          <p>Quản lý lớp giảng dạy, điểm danh sinh viên, bảng điểm, lịch học bù và lịch thi trong một giao diện thống nhất.</p>
        </div>
        <div className="welcome-icon"><BookOpen size={40} /></div>
      </section>

      <div className="stat-grid">
        <div className="stat-card">
          <div className="stat-icon"><BookOpen size={18} /></div>
          <div className="muted">Lớp được phân công</div>
          <strong>{courses.length}</strong>
          <small>Học kỳ {semester}</small>
        </div>
        <div className="stat-card">
          <div className="stat-icon"><CalendarDays size={18} /></div>
          <div className="muted">Tổng buổi giảng dạy</div>
          <strong>{schedule.length}</strong>
          <small>Trong kỳ {semester}</small>
        </div>
        <div className="stat-card" style={{ cursor: 'pointer' }} onClick={() => onNavigate('requests')}>
          <div className="stat-icon"><FileCheck2 size={18} /></div>
          <div className="muted">Đơn đi muộn / khôi phục chờ duyệt</div>
          <strong>{pendingReqs.length}</strong>
          <small>Nhấn để xét duyệt ngay</small>
        </div>
        <div className="stat-card">
          <div className="stat-icon"><Award size={18} /></div>
          <div className="muted">Lịch thi đã đăng ký</div>
          <strong>{exams.length}</strong>
          <small>Hiển thị tới sinh viên</small>
        </div>
      </div>

      <section className="panel">
        <ScheduleBoard
          rows={schedule}
          role="LECTURER"
          title="Lịch giảng dạy theo tuần & tùy chỉnh ngày"
          onSelectSession={(row) => onOpenCourse(row.course_id, row.schedule_id)}
        />
      </section>
    </>
  );
}

export function LecturerCoursesPage({ semester, initialCourseId, initialScheduleId, onError, onNotice, onScheduleChanged }) {
  const [courses, setCourses] = useState([]);
  const [selectedCourseId, setSelectedCourseId] = useState(initialCourseId || null);
  const [courseTab, setCourseTab] = useState('sessions'); // sessions | matrix | grades | makeup | exams
  const [detail, setDetail] = useState(null);
  const [selectedSessionId, setSelectedSessionId] = useState(initialScheduleId || null);
  const [gradesData, setGradesData] = useState(null);
  const [gradeDrafts, setGradeDrafts] = useState({});
  const [exams, setExams] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [imageModal, setImageModal] = useState('');
  const [groupCamOpen, setGroupCamOpen] = useState(false);
  const [reasonModal, setReasonModal] = useState(null); // { title, actionLabel, onConfirm }
  const [reasonText, setReasonText] = useState('');

  const [makeupForm, setMakeupForm] = useState({ session_date: new Date().toISOString().slice(0, 10), shift: 1, room: 'P001', note: '' });
  const [examForm, setExamForm] = useState({ exam_type: 'FINAL', exam_date: new Date().toISOString().slice(0, 10), start_time: '07:30', end_time: '09:30', room: 'P001', note: '' });

  async function loadCourses() {
    try {
      const [co, rm] = await Promise.all([
        request(`/attendance/lecturer/courses?semester=${encodeURIComponent(semester)}`),
        request('/schedules/rooms'),
      ]);
      setCourses(co);
      setRooms(rm);
      if (rm.length && !makeupForm.room) {
        setMakeupForm((f) => ({ ...f, room: rm[0].room_code }));
        setExamForm((f) => ({ ...f, room: rm[0].room_code }));
      }
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    loadCourses();
  }, [semester]);

  async function loadCourseDetail(cid) {
    if (!cid) return;
    try {
      const [d, g, ex] = await Promise.all([
        request(`/attendance/course/${cid}`),
        request(`/grades/course/${cid}`),
        request(`/exams/me?semester=${encodeURIComponent(semester)}`),
      ]);
      setDetail(d);
      setGradesData(g);
      const draftMap = {};
      for (const st of g.students) {
        draftMap[st.student_id] = {
          student_id: st.student_id,
          attendance_score: st.attendance_score ?? '',
          process_score: st.process_score ?? '',
          midterm_score: st.midterm_score ?? '',
          final_score: st.final_score ?? '',
          note: st.note ?? '',
        };
      }
      setGradeDrafts(draftMap);
      setExams(ex.filter((item) => item.course_id === Number(cid)));
      if (!selectedSessionId || !d.sessions.some((s) => s.schedule_id === selectedSessionId)) {
        setSelectedSessionId(d.sessions[0]?.schedule_id || null);
      }
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    if (selectedCourseId) loadCourseDetail(selectedCourseId);
  }, [selectedCourseId]);

  useEffect(() => {
    if (initialCourseId) setSelectedCourseId(initialCourseId);
    if (initialScheduleId) setSelectedSessionId(initialScheduleId);
  }, [initialCourseId, initialScheduleId]);

  const activeSession = detail?.sessions.find((s) => s.schedule_id === selectedSessionId) || detail?.sessions[0];

  function askReason(title, actionLabel, callback) {
    setReasonText('');
    setReasonModal({ title, actionLabel, onConfirm: callback });
  }

  async function submitReasonModal(e) {
    e.preventDefault();
    if (!reasonText.trim() || !reasonModal) return;
    try {
      await reasonModal.onConfirm(reasonText.trim());
      setReasonModal(null);
    } catch (err) {
      onError(err);
    }
  }

  async function setSessionStatus(session, newStatus, defaultReason) {
    try {
      await request(`/attendance/course/${selectedCourseId}/sessions/${session.schedule_id}`, {
        method: 'PATCH',
        body: JSON.stringify({ session_status: newStatus, reason: defaultReason }),
      });
      onNotice(`Đã cập nhật trạng thái buổi ${session.session_no} → ${newStatus}`);
      await loadCourseDetail(selectedCourseId);
      onScheduleChanged?.();
    } catch (e) {
      onError(e);
    }
  }

  async function saveGrades() {
    const numOrNull = (v) => (v === '' || v === null || v === undefined ? null : Number(v));
    const items = Object.values(gradeDrafts).map((d) => ({
      student_id: d.student_id,
      attendance_score: numOrNull(d.attendance_score),
      process_score: numOrNull(d.process_score),
      midterm_score: numOrNull(d.midterm_score),
      final_score: numOrNull(d.final_score),
      note: d.note || null,
    }));
    try {
      const res = await request(`/grades/course/${selectedCourseId}`, {
        method: 'PUT',
        body: JSON.stringify({ items }),
      });
      onNotice(res.message);
      await loadCourseDetail(selectedCourseId);
    } catch (e) {
      onError(e);
    }
  }

  async function syncAttendanceGrades() {
    try {
      const res = await request(`/grades/course/${selectedCourseId}/sync-attendance`, { method: 'POST' });
      onNotice(res.message);
      await loadCourseDetail(selectedCourseId);
    } catch (e) {
      onError(e);
    }
  }

  async function downloadExcel(path, fallbackName) {
    try {
      const blob = await requestBlob(path);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = blob.downloadName || fallbackName;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      onError(e);
    }
  }

  async function createMakeup(e) {
    e.preventDefault();
    try {
      const res = await request(`/attendance/course/${selectedCourseId}/makeup`, {
        method: 'POST',
        body: JSON.stringify({ ...makeupForm, shift: Number(makeupForm.shift) }),
      });
      setMakeupForm({ ...makeupForm, note: '' });
      onNotice(res.message);
      await loadCourseDetail(selectedCourseId);
      if (res.schedule_id) {
        setSelectedSessionId(res.schedule_id);
        setCourseTab('sessions');
      }
      onScheduleChanged?.();
    } catch (e) {
      onError(e);
    }
  }

  async function createExam(e) {
    e.preventDefault();
    try {
      const res = await request('/exams', {
        method: 'POST',
        body: JSON.stringify({ ...examForm, course_id: Number(selectedCourseId) }),
      });
      setExamForm({ ...examForm, note: '' });
      onNotice(res.message);
      await loadCourseDetail(selectedCourseId);
    } catch (e) {
      onError(e);
    }
  }

  if (!selectedCourseId || !detail) {
    return (
      <section className="panel">
        <div className="panel-head">
          <div>
            <h3>Lớp của tôi · Học kỳ {semester}</h3>
            <p className="muted" style={{ marginBottom: 0 }}>Nhấn vào từng lớp để xem lịch chi tiết, điểm danh từng buổi, bảng điểm danh tổng thể, bảng điểm và đăng ký lịch thi</p>
          </div>
        </div>
        {courses.length === 0 ? (
          <p className="muted">Bạn chưa được phân công lớp nào trong học kỳ {semester}.</p>
        ) : (
          <div className="grid-3">
            {courses.map((c) => (
              <article key={c.course_id} className="course-card" style={{ cursor: 'pointer' }} onClick={() => setSelectedCourseId(c.course_id)}>
                <div className="course-card-head">
                  <div>
                    <span className="pill orange">{c.class_name}</span>
                    <h4 style={{ marginTop: 8 }}>{c.subject}</h4>
                  </div>
                  <span className="pill blue">{c.room_type}</span>
                </div>
                <div className="muted" style={{ margin: 0 }}>
                  Sĩ số: <b>{c.students_count} sinh viên</b> · Tiến độ: <b>{c.completed_sessions}/{c.total_sessions} buổi</b>
                </div>
                <div className="inline" style={{ justifyContent: 'space-between', marginTop: 4 }}>
                  <span className="pill green">Chuyên cần: {c.attendance_rate_percent}%</span>
                  <span className="text-button">Mở lớp →</span>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    );
  }

  return (
    <>
      <section className="panel">
        <div className="panel-head">
          <div>
            <button type="button" className="text-button" onClick={() => { setSelectedCourseId(null); setDetail(null); }}>
              ← Quay lại danh sách lớp của tôi
            </button>
            <h3 style={{ marginTop: 6 }}>{detail.course.subject} · Lớp {detail.course.class_name}</h3>
            <p className="muted" style={{ marginBottom: 0 }}>
              Kỳ {detail.course.semester} · Sĩ số {detail.course.students_count} sinh viên · {detail.course.sessions_count} buổi học · Phòng {detail.course.room_type}
            </p>
          </div>
          <div className="inline">
            <button type="button" className="btn secondary small-btn" onClick={() => downloadExcel(`/reports/course/${selectedCourseId}/export.xlsx`, 'attendance.xlsx')}>
              <Download size={14} /> Xuất Excel Điểm danh
            </button>
            <button type="button" className="btn secondary small-btn" onClick={() => downloadExcel(`/grades/course/${selectedCourseId}/export.xlsx`, 'grades.xlsx')}>
              <Download size={14} /> Xuất Excel Điểm
            </button>
          </div>
        </div>

        <div className="tabs">
          <button type="button" className={`tab-btn ${courseTab === 'sessions' ? 'active' : ''}`} onClick={() => setCourseTab('sessions')}>
            <Clock3 size={14} /> Các buổi học & Điểm danh ({detail.sessions.length})
          </button>
          <button type="button" className={`tab-btn ${courseTab === 'matrix' ? 'active' : ''}`} onClick={() => setCourseTab('matrix')}>
            <ClipboardCheck size={14} /> Bảng điểm danh tổng thể
          </button>
          <button type="button" className={`tab-btn ${courseTab === 'grades' ? 'active' : ''}`} onClick={() => setCourseTab('grades')}>
            <Award size={14} /> Bảng điểm lớp học
          </button>
          <button type="button" className={`tab-btn ${courseTab === 'makeup' ? 'active' : ''}`} onClick={() => setCourseTab('makeup')}>
            <CalendarPlus size={14} /> Tạo lịch học bù
          </button>
          <button type="button" className={`tab-btn ${courseTab === 'exams' ? 'active' : ''}`} onClick={() => setCourseTab('exams')}>
            <FileCheck2 size={14} /> Đăng ký lịch thi ({exams.length})
          </button>
        </div>

        {courseTab === 'sessions' && (
          <div className="grid-2" style={{ gridTemplateColumns: 'minmax(260px, 1fr) minmax(380px, 2fr)' }}>
            <div>
              <h4 style={{ marginTop: 0 }}>Danh sách các buổi học</h4>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 540, overflowY: 'auto' }}>
                {detail.sessions.map((s) => (
                  <button
                    key={s.schedule_id}
                    type="button"
                    onClick={() => setSelectedSessionId(s.schedule_id)}
                    style={{
                      textAlign: 'left',
                      padding: 12,
                      borderRadius: 10,
                      border: activeSession?.schedule_id === s.schedule_id ? '2px solid var(--orange)' : '1px solid var(--border)',
                      background: activeSession?.schedule_id === s.schedule_id ? '#fff7ed' : '#fff',
                    }}
                  >
                    <div className="inline" style={{ justifyContent: 'space-between', width: '100%' }}>
                      <b>Buổi {s.session_no} {s.session_type === 'MAKEUP' ? '(Học bù)' : ''}</b>
                      <span className={`pill ${s.session_status === 'OPEN' ? 'yellow' : s.session_status === 'COMPLETED' ? 'green' : s.session_status === 'CANCELLED' ? 'red' : 'blue'}`}>
                        {s.session_status}
                      </span>
                    </div>
                    <div className="cell-sub" style={{ marginTop: 4 }}>
                      {formatViDate(s.session_date)} · Ca {s.shift} ({s.start_time}-{s.end_time}) · {s.room}
                    </div>
                    <div style={{ fontSize: 11, marginTop: 4 }}>
                      Có mặt: <b>{s.present_count}/{s.total_students}</b> · Vắng: <b>{s.absent_count}</b>
                    </div>
                  </button>
                ))}
              </div>
            </div>

            {activeSession && (
              <div>
                <div className="panel-head" style={{ background: '#fafafa', padding: 14, borderRadius: 10, border: '1px solid var(--border)' }}>
                  <div>
                    <h4 style={{ margin: 0 }}>
                      Buổi {activeSession.session_no} · {formatViDate(activeSession.session_date)} ({activeSession.start_time}-{activeSession.end_time})
                    </h4>
                    <span className="muted" style={{ marginBottom: 0 }}>
                      Phòng {activeSession.room} · Có mặt {activeSession.present_count}/{activeSession.total_students} · Vắng {activeSession.absent_count}
                    </span>
                  </div>
                  <div className="inline">
                    {activeSession.session_status === 'OPEN' ? (
                      <button type="button" className="btn primary small-btn" onClick={() => setGroupCamOpen(true)}>
                        <ScanFace size={14} /> Điểm danh tự động (Cam lớn)
                      </button>
                    ) : (
                      <button type="button" className="btn primary small-btn" onClick={() => setSessionStatus(activeSession, 'OPEN', 'Giảng viên mở điểm danh')}>
                        Mở điểm danh
                      </button>
                    )}
                    <button type="button" className="btn success small-btn" onClick={() => setSessionStatus(activeSession, 'COMPLETED', 'Kết thúc buổi học')}>
                      Hoàn thành
                    </button>
                    <button
                      type="button"
                      className="btn danger small-btn"
                      onClick={() => askReason(`Báo nghỉ buổi ${activeSession.session_no}`, 'Xác nhận nghỉ', (r) => setSessionStatus(activeSession, 'CANCELLED', r))}
                    >
                      Báo nghỉ
                    </button>
                  </div>
                </div>

                <div className="table-wrap" style={{ marginTop: 12 }}>
                  <table>
                    <thead>
                      <tr><th>Mã SV</th><th>Họ tên</th><th>Trạng thái</th><th>Giờ & Muộn</th><th>Độ khớp</th><th>Thao tác</th></tr>
                    </thead>
                    <tbody>
                      {activeSession.students.map((st) => (
                        <tr key={st.student_id}>
                          <td><span className="pill orange">{st.student_code || '—'}</span></td>
                          <td><b>{st.student}</b></td>
                          <td>
                            <span className={`pill ${st.status === 'PRESENT' ? 'green' : st.status === 'LATE' ? 'yellow' : st.status === 'EXCUSED' ? 'blue' : 'red'}`}>
                              {st.status}
                            </span>
                            {st.method === 'MANUAL' && <span className="cell-sub">Thủ công</span>}
                            {st.method === 'AUTO_CAM' && <span className="cell-sub">Cam tập thể AI</span>}
                            {st.is_removed_locked && <span className="cell-sub" style={{ color: 'var(--red)', fontWeight: 700 }}>Đã xóa · Khóa điểm danh lại</span>}
                          </td>
                          <td>
                            {st.checked_at ? new Date(st.checked_at).toLocaleTimeString('vi-VN') : '—'}
                            {st.late_minutes > 0 && <span className="cell-sub">Muộn {st.late_minutes} phút</span>}
                          </td>
                          <td>{st.confidence ? st.confidence.toFixed(3) : '—'}</td>
                          <td className="inline">
                            {st.has_image && (
                              <button
                                type="button"
                                className="text-button"
                                onClick={async () => {
                                  const img = await request(`/attendance/records/${st.attendance_id}/image`);
                                  setImageModal(`data:${img.content_type};base64,${img.image_base64}`);
                                }}
                              >
                                Xem ảnh
                              </button>
                            )}
                            {!st.is_removed_locked ? (
                              <button
                                type="button"
                                className="btn success small-btn"
                                onClick={() =>
                                  askReason(`Điểm danh thủ công cho ${st.student}`, 'Điểm danh Có mặt', async (reason) => {
                                    await request(`/attendance/course/${selectedCourseId}/sessions/${activeSession.schedule_id}/students/${st.student_id}/manual`, {
                                      method: 'POST',
                                      body: JSON.stringify({ reason }),
                                    });
                                    onNotice('Đã điểm danh thủ công');
                                    loadCourseDetail(selectedCourseId);
                                  })
                                }
                              >
                                Điểm danh thủ công
                              </button>
                            ) : (
                              <span className="pill red">Không thể điểm danh lại</span>
                            )}
                            {st.attendance_id && (
                              <button
                                type="button"
                                className="btn danger small-btn"
                                onClick={() =>
                                  askReason(`Xóa điểm danh của ${st.student} (gian lận / bỏ về)`, 'Xóa điểm danh', async (reason) => {
                                    await request(`/attendance/course/${selectedCourseId}/sessions/${activeSession.schedule_id}/students/${st.student_id}`, {
                                      method: 'DELETE',
                                      body: JSON.stringify({ reason }),
                                    });
                                    onNotice('Đã xóa điểm danh');
                                    loadCourseDetail(selectedCourseId);
                                  })
                                }
                              >
                                Xóa
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}

        {courseTab === 'matrix' && (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Mã SV</th>
                  <th>Sinh viên</th>
                  {detail.sessions.filter((s) => s.session_status !== 'CANCELLED').map((s) => (
                    <th key={s.schedule_id} style={{ textAlign: 'center' }}>
                      B{s.session_no}
                      <span className="cell-sub">{s.session_date ? s.session_date.slice(5) : ''} · {s.start_time}</span>
                    </th>
                  ))}
                  <th>Có mặt / Vắng</th>
                  <th>Chuyên cần</th>
                </tr>
              </thead>
              <tbody>
                {detail.matrix.map((row) => (
                  <tr key={row.student_id}>
                    <td><span className="pill orange">{row.student_code}</span></td>
                    <td><b>{row.student}</b></td>
                    {row.cells.map((c) => (
                      <td key={c.schedule_id} style={{ textAlign: 'center' }}>
                        <span className={`pill ${c.status === 'PRESENT' ? 'green' : c.status === 'LATE' ? 'yellow' : c.status === 'EXCUSED' ? 'blue' : c.status === 'ABSENT' ? 'red' : 'orange'}`}>
                          {c.status === 'PRESENT' ? 'P' : c.status === 'LATE' ? `L(${c.late_minutes}p)` : c.status === 'EXCUSED' ? 'E' : c.status === 'ABSENT' ? 'A' : '·'}
                        </span>
                      </td>
                    ))}
                    <td><b>{row.present + row.late + row.excused}</b> / <span style={{ color: 'var(--red)' }}>{row.absent}</span></td>
                    <td>
                      <span className={`pill ${row.exam_eligible ? 'green' : 'red'}`}>
                        {row.attendance_rate_percent}% ({row.exam_eligible ? 'Đủ ĐK thi' : 'Cấm thi'})
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {courseTab === 'grades' && gradesData && (
          <>
            <div className="panel-head">
              <p className="muted" style={{ margin: 0 }}>
                Trọng số: Chuyên cần 10% · Quá trình 30% · Giữa kỳ 20% · Cuối kỳ 40% (Điều kiện qua môn: Tổng kết ≥ 5.0 và Chuyên cần ≥ 80%).
              </p>
              <div className="inline">
                <button type="button" className="btn secondary" onClick={syncAttendanceGrades}>
                  Đồng bộ điểm chuyên cần tự động
                </button>
                <button type="button" className="btn primary" onClick={saveGrades}>
                  Lưu toàn bộ bảng điểm
                </button>
              </div>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Mã SV</th><th>Sinh viên</th><th>Chuyên cần</th>
                    <th>CC (10%)</th><th>Quá trình (30%)</th><th>Giữa kỳ (20%)</th><th>Cuối kỳ (40%)</th>
                    <th>Tổng kết</th><th>Điểm chữ</th><th>Kết quả</th>
                  </tr>
                </thead>
                <tbody>
                  {gradesData.students.map((st) => {
                    const d = gradeDrafts[st.student_id] || {};
                    const upd = (field, val) =>
                      setGradeDrafts({ ...gradeDrafts, [st.student_id]: { ...d, [field]: val } });
                    return (
                      <tr key={st.student_id}>
                        <td><span className="pill orange">{st.student_code}</span></td>
                        <td><b>{st.student}</b></td>
                        <td>
                          <span className={`pill ${st.exam_eligible ? 'green' : 'red'}`}>
                            {st.attendance_rate_percent}%
                          </span>
                        </td>
                        {['attendance_score', 'process_score', 'midterm_score', 'final_score'].map((f) => (
                          <td key={f} style={{ minWidth: 85 }}>
                            <input
                              type="number"
                              min={0}
                              max={10}
                              step="0.1"
                              value={d[f] ?? ''}
                              onChange={(e) => upd(f, e.target.value)}
                              style={{ padding: '6px 8px', width: 72 }}
                            />
                          </td>
                        ))}
                        <td><b>{st.total_score ?? '—'}</b></td>
                        <td>{st.letter_grade ?? '—'}</td>
                        <td>
                          <span className={`pill ${st.status === 'PASSED' ? 'green' : st.status === 'FAILED' ? 'red' : 'blue'}`}>
                            {st.status === 'PASSED' ? 'Đạt' : st.status === 'FAILED' ? 'Không đạt' : 'Đang học'}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        )}

        {courseTab === 'makeup' && (
          <form onSubmit={createMakeup} className="form-grid" style={{ maxWidth: 680 }}>
            <div className="field"><label>Ngày học bù (Thứ 2 - Thứ 7)</label><input type="date" value={makeupForm.session_date} onChange={(e) => setMakeupForm({ ...makeupForm, session_date: e.target.value })} required /></div>
            <div className="field">
              <label>Ca học</label>
              <select value={makeupForm.shift} onChange={(e) => setMakeupForm({ ...makeupForm, shift: Number(e.target.value) })}>
                {SHIFTS.map((sh) => <option key={sh.id} value={sh.id}>{sh.label}</option>)}
              </select>
            </div>
            <div className="field">
              <label>Phòng học</label>
              <select value={makeupForm.room} onChange={(e) => setMakeupForm({ ...makeupForm, room: e.target.value })}>
                {rooms.map((r) => <option key={r.room_code} value={r.room_code}>{r.room_code} ({r.room_type})</option>)}
              </select>
            </div>
            <div className="field" style={{ gridColumn: '1 / -1' }}>
              <label>Lý do / Ghi chú gửi sinh viên</label>
              <input value={makeupForm.note} onChange={(e) => setMakeupForm({ ...makeupForm, note: e.target.value })} placeholder="VD: Bù cho buổi nghỉ ngày..." required />
            </div>
            <div style={{ gridColumn: '1 / -1' }}>
              <button type="submit" className="btn primary">Tạo lịch học bù (Kiểm tra trùng & Thông báo SV)</button>
            </div>
          </form>
        )}

        {courseTab === 'exams' && (
          <div className="grid-2">
            <form onSubmit={createExam} className="field" style={{ gap: 11 }}>
              <h4 style={{ margin: 0 }}>Đăng ký lịch thi mới cho lớp</h4>
              <div className="field">
                <label>Loại kỳ thi</label>
                <select value={examForm.exam_type} onChange={(e) => setExamForm({ ...examForm, exam_type: e.target.value })}>
                  <option value="FINAL">Thi cuối kỳ (FINAL)</option>
                  <option value="PRACTICAL">Thi thực hành (PRACTICAL)</option>
                  <option value="MIDTERM">Thi giữa kỳ (MIDTERM)</option>
                  <option value="RETAKE">Thi lại (RETAKE)</option>
                </select>
              </div>
              <div className="field"><label>Ngày thi</label><input type="date" value={examForm.exam_date} onChange={(e) => setExamForm({ ...examForm, exam_date: e.target.value })} required /></div>
              <div className="grid-2">
                <div className="field"><label>Giờ bắt đầu</label><input type="time" value={examForm.start_time} onChange={(e) => setExamForm({ ...examForm, start_time: e.target.value })} required /></div>
                <div className="field"><label>Giờ kết thúc</label><input type="time" value={examForm.end_time} onChange={(e) => setExamForm({ ...examForm, end_time: e.target.value })} required /></div>
              </div>
              <div className="field">
                <label>Phòng thi</label>
                <select value={examForm.room} onChange={(e) => setExamForm({ ...examForm, room: e.target.value })}>
                  {rooms.map((r) => <option key={r.room_code} value={r.room_code}>{r.room_code} ({r.room_type})</option>)}
                </select>
              </div>
              <div className="field"><label>Lưu ý cho sinh viên</label><input value={examForm.note} onChange={(e) => setExamForm({ ...examForm, note: e.target.value })} placeholder="Mang thẻ SV, được dùng tài liệu..." /></div>
              <button type="submit" className="btn primary">Đăng ký & Phát lịch thi tới toàn bộ SV</button>
            </form>

            <div>
              <h4 style={{ marginTop: 0 }}>Lịch thi đã đăng ký</h4>
              {exams.length === 0 ? (
                <p className="muted">Chưa có lịch thi nào cho lớp này.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead><tr><th>Loại</th><th>Ngày & Giờ</th><th>Phòng</th><th>Ghi chú</th><th></th></tr></thead>
                    <tbody>
                      {exams.map((ex) => (
                        <tr key={ex.id}>
                          <td><span className="pill orange">{ex.exam_type}</span></td>
                          <td><b>{formatViDate(ex.exam_date)}</b><span className="cell-sub">{ex.start_time} - {ex.end_time}</span></td>
                          <td><b>{ex.room}</b></td>
                          <td>{ex.note || '—'}</td>
                          <td>
                            <button type="button" className="btn danger small-btn" onClick={async () => { await request(`/exams/${ex.id}`, { method: 'DELETE' }); loadCourseDetail(selectedCourseId); }}>
                              <Trash2 size={13} />
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>
        )}
      </section>

      {reasonModal && (
        <div className="modal-backdrop" onClick={() => setReasonModal(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>{reasonModal.title}</h3>
            <form onSubmit={submitReasonModal} className="field" style={{ gap: 12 }}>
              <label>Lý do / Ghi chú (sẽ lưu lịch sử và thông báo sinh viên)</label>
              <textarea rows={3} value={reasonText} onChange={(e) => setReasonText(e.target.value)} required />
              <div className="inline" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn secondary" onClick={() => setReasonModal(null)}>Hủy</button>
                <button type="submit" className="btn primary">{reasonModal.actionLabel}</button>
              </div>
            </form>
          </div>
        </div>
      )}

      {imageModal && (
        <div className="image-modal" onClick={() => setImageModal('')}>
          <div className="image-modal-card" onClick={(e) => e.stopPropagation()}>
            <button type="button" className="btn secondary small-btn" onClick={() => setImageModal('')}>Đóng</button>
            <img src={imageModal} alt="Bằng chứng điểm danh" />
          </div>
        </div>
      )}

      {groupCamOpen && activeSession && detail && (
        <LecturerGroupCameraModal
          course={detail.course}
          session={activeSession}
          onCommitted={(res) => {
            setGroupCamOpen(false);
            onNotice(res.message);
            loadCourseDetail(selectedCourseId);
            onScheduleChanged?.();
          }}
          onClose={() => setGroupCamOpen(false)}
          onError={onError}
        />
      )}
    </>
  );
}

export function LecturerStudentSearchPage({ onError }) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [searched, setSearched] = useState(false);

  async function search(e) {
    e.preventDefault();
    if (!query.trim()) return;
    try {
      const res = await request(`/attendance/lecturer/students/search?q=${encodeURIComponent(query.trim())}`);
      setResults(res);
      setSearched(true);
    } catch (err) {
      onError(err);
    }
  }

  return (
    <section className="panel">
      <h3><Search size={18} style={{ verticalAlign: 'middle', marginRight: 6 }} />Tra cứu sinh viên giảng dạy</h3>
      <p className="muted">Tìm kiếm sinh viên thuộc các lớp bạn phụ trách theo Mã sinh viên (SV0001...), Họ tên hoặc Gmail.</p>
      <form onSubmit={search} className="inline" style={{ marginBottom: 18 }}>
        <input
          placeholder="Nhập mã SV (VD: SV0001) hoặc họ tên..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          style={{ maxWidth: 360 }}
          required
        />
        <button type="submit" className="btn primary"><Search size={14} /> Tìm kiếm</button>
      </form>

      {searched && results.length === 0 && <p className="muted">Không tìm thấy sinh viên nào khớp với "{query}".</p>}

      {results.map((st) => (
        <div key={st.student_id} className="course-card" style={{ marginBottom: 14 }}>
          <div className="course-card-head">
            <div>
              <span className="pill orange">{st.student_code}</span>
              {st.major_class_code && <span className="pill blue" style={{ marginLeft: 6 }}>Lớp CN: {st.major_class_code}{st.major_class_name ? ` (${st.major_class_name})` : ''}</span>}
              <h4 style={{ marginTop: 6 }}>{st.full_name}</h4>
              <span className="muted" style={{ marginBottom: 0 }}>{st.email} · Ngành: {st.department || '—'} · Giới tính: {st.gender || '—'}</span>
            </div>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Môn học</th><th>Lớp</th><th>Học kỳ</th><th>Điểm danh</th><th>Vắng</th><th>Điểm tổng kết</th></tr>
              </thead>
              <tbody>
                {st.courses.map((c) => (
                  <tr key={c.course_id}>
                    <td><b>{c.subject}</b></td>
                    <td>{c.class_name}</td>
                    <td>{c.semester}</td>
                    <td><span className="pill green">{c.present_count}/{c.total_sessions} buổi</span></td>
                    <td><span className={`pill ${c.absent_count > 0 ? 'red' : 'green'}`}>{c.absent_count}</span></td>
                    <td><b>{c.total_score ?? 'Chưa có'}</b> ({c.grade_status})</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      ))}
    </section>
  );
}

export function LecturerRequestsPage({ onError, onNotice }) {
  const [items, setItems] = useState([]);
  const [filter, setFilter] = useState('PENDING');
  const [proofImg, setProofImg] = useState('');

  async function load() {
    try {
      const qs = filter ? `?status=${filter}` : '';
      setItems(await request(`/attendance/requests/lecturer${qs}`));
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, [filter]);

  async function decide(req, status) {
    const note = window.prompt(status === 'APPROVED' ? 'Ghi chú duyệt đơn (tùy chọn):' : 'Lý do từ chối:');
    if (note === null) return;
    try {
      const res = await request(`/attendance/requests/${req.id}/review`, {
        method: 'POST',
        body: JSON.stringify({ status, review_note: note || null, restore_status: 'PRESENT' }),
      });
      onNotice(res.message);
      load();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h3>Duyệt đơn xin đi muộn & khôi phục điểm danh</h3>
          <p className="muted" style={{ marginBottom: 0 }}>Xem ảnh chứng minh đi muộn và xác nhận khôi phục điểm danh cho sinh viên</p>
        </div>
        <select className="compact" value={filter} onChange={(e) => setFilter(e.target.value)}>
          <option value="PENDING">Đang chờ duyệt</option>
          <option value="">Tất cả đơn</option>
          <option value="APPROVED">Đã duyệt</option>
          <option value="REJECTED">Đã từ chối</option>
        </select>
      </div>

      {items.length === 0 ? (
        <p className="muted">Không có đơn yêu cầu nào trong mục này.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Sinh viên</th><th>Loại đơn</th><th>Môn & Buổi</th><th>Nội dung & Số phút</th><th>Ảnh chứng minh</th><th>Trạng thái</th><th>Thao tác</th></tr>
            </thead>
            <tbody>
              {items.map((r) => (
                <tr key={r.id}>
                  <td>
                    <span className="pill orange">{r.student_code}</span>
                    <div><b>{r.student_name}</b></div>
                  </td>
                  <td>
                    <span className={`pill ${r.request_type === 'LATE_PERMISSION' ? 'yellow' : 'blue'}`}>
                      {r.request_type === 'LATE_PERMISSION' ? 'Xin đi muộn' : 'Khôi phục điểm danh'}
                    </span>
                  </td>
                  <td>
                    <b>{r.subject}</b>
                    <span className="cell-sub">{r.class_name} · Buổi {r.session_no} ({formatViDate(r.session_date)})</span>
                  </td>
                  <td style={{ whiteSpace: 'normal', minWidth: 200 }}>
                    {r.requested_minutes && <div><b>Xin muộn: {r.requested_minutes} phút</b></div>}
                    <div>{r.reason}</div>
                  </td>
                  <td>
                    {r.proof_image ? (
                      <button type="button" className="text-button" onClick={() => setProofImg(r.proof_image)}>Xem ảnh</button>
                    ) : '—'}
                  </td>
                  <td>
                    <span className={`pill ${r.status === 'APPROVED' ? 'green' : r.status === 'REJECTED' ? 'red' : 'yellow'}`}>
                      {r.status}
                    </span>
                  </td>
                  <td className="inline">
                    {r.status === 'PENDING' && (
                      <>
                        <button type="button" className="btn success small-btn" onClick={() => decide(r, 'APPROVED')}>
                          <CheckCircle2 size={13} /> Duyệt
                        </button>
                        <button type="button" className="btn danger small-btn" onClick={() => decide(r, 'REJECTED')}>
                          <XCircle size={13} /> Từ chối
                        </button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {proofImg && (
        <div className="image-modal" onClick={() => setProofImg('')}>
          <div className="image-modal-card" onClick={(e) => e.stopPropagation()}>
            <button type="button" className="btn secondary small-btn" onClick={() => setProofImg('')}>Đóng</button>
            <img src={proofImg} alt="Ảnh chứng minh của sinh viên" />
          </div>
        </div>
      )}
    </section>
  );
}
