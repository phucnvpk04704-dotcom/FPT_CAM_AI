import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Award,
  BookOpen,
  CalendarDays,
  Camera,
  CheckCircle2,
  Clock3,
  FilePlus2,
  GraduationCap,
  History,
  RotateCcw,
} from 'lucide-react';
import { request } from '../services/api';
import ScheduleBoard, { formatViDate } from '../components/ScheduleBoard';

export function StudentOverview({ user, semester, schedule, onNavigate, onOpenCourse, onError }) {
  const [courses, setCourses] = useState([]);
  const [exams, setExams] = useState([]);
  const [attSummary, setAttSummary] = useState(null);

  useEffect(() => {
    Promise.all([
      request(`/courses/me?semester=${encodeURIComponent(semester)}`),
      request(`/exams/me?semester=${encodeURIComponent(semester)}`),
      request(`/attendance/me?semester=${encodeURIComponent(semester)}`),
    ])
      .then(([co, ex, att]) => {
        setCourses(co);
        setExams(ex);
        setAttSummary(att.summary);
      })
      .catch(onError);
  }, [semester]);

  return (
    <>
      <section className="welcome">
        <div>
          <div className="eyebrow">SINH VIÊN · {user.student_code || user.full_name}{user.major_class_code ? ` · LỚP ${user.major_class_code}` : ''}</div>
          <h1>Xin chào, {user.full_name}</h1>
          <p>
            {user.major_class_name ? `Lớp chuyên ngành: ${user.major_class_name} (${user.major_class_code}) · ` : ''}
            Theo dõi lịch học từng tuần, gửi đơn đi muộn/khôi phục và xem bảng điểm học kỳ.
          </p>
        </div>
        <div className="welcome-icon"><GraduationCap size={40} /></div>
      </section>

      {!user.face_enrolled && (
        <div className="toast" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 14 }}>
          <span>
            <AlertTriangle size={16} style={{ verticalAlign: 'middle', marginRight: 6, color: '#f59e0b' }} />
            Bạn chưa xác thực khuôn mặt trong Hồ sơ. Hãy xác thực Face ID để có thể điểm danh online!
          </span>
          <button type="button" className="btn primary small-btn" onClick={() => onNavigate('profile')}>
            Xác thực khuôn mặt ngay
          </button>
        </div>
      )}

      <div className="stat-grid">
        <div className="stat-card" style={{ cursor: 'pointer' }} onClick={() => onNavigate('courses')}>
          <div className="stat-icon"><BookOpen size={18} /></div>
          <div className="muted">Môn học kỳ {semester}</div>
          <strong>{courses.length}</strong>
          <small>Nhấn xem chi tiết môn</small>
        </div>
        <div className="stat-card">
          <div className="stat-icon"><CalendarDays size={18} /></div>
          <div className="muted">Tổng buổi đã xếp</div>
          <strong>{schedule.length}</strong>
          <small>Có thể điều chỉnh số ngày xem</small>
        </div>
        <div className="stat-card" style={{ cursor: 'pointer' }} onClick={() => onNavigate('attendance')}>
          <div className="stat-icon"><CheckCircle2 size={18} /></div>
          <div className="muted">Tỷ lệ chuyên cần</div>
          <strong>{attSummary ? `${attSummary.attendance_rate_percent}%` : '—'}</strong>
          <small>Vắng: {attSummary?.ABSENT ?? 0} buổi</small>
        </div>
        <div className="stat-card">
          <div className="stat-icon"><Award size={18} /></div>
          <div className="muted">Lịch thi sắp tới</div>
          <strong>{exams.length}</strong>
          <small>Đã được giảng viên công bố</small>
        </div>
      </div>

      {exams.length > 0 && (
        <section className="panel">
          <h3>Lịch thi học kỳ {semester}</h3>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Môn học</th><th>Loại thi</th><th>Ngày thi</th><th>Giờ thi</th><th>Phòng</th><th>Ghi chú</th></tr></thead>
              <tbody>
                {exams.map((ex) => (
                  <tr key={ex.id}>
                    <td><b>{ex.subject}</b> <span className="cell-sub">{ex.class_name}</span></td>
                    <td><span className="pill orange">{ex.exam_type}</span></td>
                    <td><b>{formatViDate(ex.exam_date)}</b></td>
                    <td>{ex.start_time} - {ex.end_time}</td>
                    <td><span className="pill blue">{ex.room}</span></td>
                    <td>{ex.note || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="panel">
        <ScheduleBoard
          rows={schedule}
          role="STUDENT"
          title="Lịch học của bạn (nhấn vào buổi học để xem chi tiết môn)"
          onSelectSession={(row) => onOpenCourse(row.course_id)}
        />
      </section>
    </>
  );
}

export function StudentCoursesPage({ user, semester, initialCourseId, onNavigate, onError, onNotice }) {
  const [courses, setCourses] = useState([]);
  const [attendanceData, setAttendanceData] = useState(null);
  const [selectedId, setSelectedId] = useState(initialCourseId || null);

  async function load() {
    try {
      const [co, att] = await Promise.all([
        request(`/courses/me?semester=${encodeURIComponent(semester)}`),
        request(`/attendance/me?semester=${encodeURIComponent(semester)}`),
      ]);
      setCourses(co);
      setAttendanceData(att);
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, [semester]);

  useEffect(() => {
    if (initialCourseId) setSelectedId(initialCourseId);
  }, [initialCourseId]);

  const selectedCourse = courses.find((c) => c.course_id === Number(selectedId));
  const courseSessions = attendanceData?.sessions.filter((s) => s.course_id === Number(selectedId)) || [];

  if (selectedCourse) {
    return (
      <>
        <section className="panel">
          <div className="panel-head">
            <div>
              <button type="button" className="text-button" onClick={() => setSelectedId(null)}>
                ← Quay lại danh sách môn học
              </button>
              <h3 style={{ marginTop: 6 }}>{selectedCourse.subject} ({selectedCourse.class_name})</h3>
              <p className="muted" style={{ marginBottom: 0 }}>
                Giảng viên phụ trách: <b>{selectedCourse.lecturer}</b> {selectedCourse.lecturer_code ? `(${selectedCourse.lecturer_code})` : ''} · Phòng {selectedCourse.room_type} · Học kỳ {selectedCourse.semester}
              </p>
            </div>
            <span className={`pill ${selectedCourse.exam_eligible ? 'green' : 'red'}`}>
              {selectedCourse.exam_eligible ? 'Đủ điều kiện thi (≥80%)' : 'Cảnh báo vắng (>20%)'}
            </span>
          </div>

          <div className="stat-grid">
            <div className="stat-card">
              <div className="muted">Số buổi hoàn thành</div>
              <strong>{selectedCourse.completed_sessions} / {selectedCourse.total_sessions}</strong>
              <small>Tổng số buổi môn học</small>
            </div>
            <div className="stat-card">
              <div className="muted">Có mặt / Vắng</div>
              <strong>{selectedCourse.present_count} / <span style={{ color: 'var(--red)' }}>{selectedCourse.absent_count}</span></strong>
              <small>Chuyên cần: {selectedCourse.attendance_rate_percent}%</small>
            </div>
            <div className="stat-card">
              <div className="muted">Điểm tổng kết hiện tại</div>
              <strong>{selectedCourse.grade?.total_score ?? '—'}</strong>
              <small>Trạng thái: {selectedCourse.grade?.status}</small>
            </div>
          </div>

          <h4>Chi tiết điểm thành phần</h4>
          <div className="table-wrap" style={{ marginBottom: 18 }}>
            <table>
              <thead><tr><th>Chuyên cần (10%)</th><th>Quá trình (30%)</th><th>Giữa kỳ (20%)</th><th>Cuối kỳ (40%)</th><th>Tổng kết</th><th>Điểm chữ</th><th>Kết quả</th></tr></thead>
              <tbody>
                <tr>
                  <td>{selectedCourse.grade?.attendance_score ?? '—'}</td>
                  <td>{selectedCourse.grade?.process_score ?? '—'}</td>
                  <td>{selectedCourse.grade?.midterm_score ?? '—'}</td>
                  <td>{selectedCourse.grade?.final_score ?? '—'}</td>
                  <td><b>{selectedCourse.grade?.total_score ?? '—'}</b></td>
                  <td>{selectedCourse.grade?.letter_grade ?? '—'}</td>
                  <td><span className={`pill ${selectedCourse.grade?.status === 'PASSED' ? 'green' : selectedCourse.grade?.status === 'FAILED' ? 'red' : 'blue'}`}>{selectedCourse.grade?.status}</span></td>
                </tr>
              </tbody>
            </table>
          </div>

          {selectedCourse.exams?.length > 0 && (
            <>
              <h4>Lịch thi môn học</h4>
              <div className="table-wrap" style={{ marginBottom: 18 }}>
                <table>
                  <thead><tr><th>Loại thi</th><th>Ngày thi</th><th>Giờ thi</th><th>Phòng</th><th>Lưu ý</th></tr></thead>
                  <tbody>
                    {selectedCourse.exams.map((ex) => (
                      <tr key={ex.id}>
                        <td><span className="pill orange">{ex.exam_type}</span></td>
                        <td><b>{formatViDate(ex.exam_date)}</b></td>
                        <td>{ex.start_time} - {ex.end_time}</td>
                        <td><b>{ex.room}</b></td>
                        <td>{ex.note || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}

          <h4>Chi tiết từng buổi học & Điểm danh</h4>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Buổi</th><th>Ngày & Ca học</th><th>Phòng</th><th>Trạng thái</th><th>Giờ điểm danh</th></tr></thead>
              <tbody>
                {courseSessions.map((s) => (
                  <tr key={s.schedule_id}>
                    <td><b>Buổi {s.session_no}</b></td>
                    <td>{formatViDate(s.session_date)} · Ca {s.shift} ({s.start_time}-{s.end_time})</td>
                    <td>{s.room}</td>
                    <td>
                      <span className={`pill ${s.ui_color === 'GREEN' ? 'green' : s.ui_color === 'YELLOW' ? 'yellow' : 'red'}`}>
                        {s.status} {s.late_minutes > 0 ? `(muộn ${s.late_minutes}p)` : ''}
                      </span>
                    </td>
                    <td>{s.checked_at ? new Date(s.checked_at).toLocaleString('vi-VN') : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </>
    );
  }

  return (
    <section className="panel">
      <h3>Môn học của tôi · Học kỳ {semester}</h3>
      <p className="muted">Nhấn vào từng môn để xem giảng viên phụ trách, tiến độ buổi học, số buổi vắng và bảng điểm chi tiết.</p>
      {courses.length === 0 ? (
        <p className="muted">Bạn chưa được xếp môn nào trong học kỳ {semester}.</p>
      ) : (
        <div className="grid-3">
          {courses.map((c) => (
            <article key={c.course_id} className="course-card" style={{ cursor: 'pointer' }} onClick={() => setSelectedId(c.course_id)}>
              <div className="course-card-head">
                <div>
                  <span className="pill orange">{c.class_name}</span>
                  <h4 style={{ marginTop: 8 }}>{c.subject}</h4>
                </div>
                <span className={`pill ${c.exam_eligible ? 'green' : 'red'}`}>{c.attendance_rate_percent}%</span>
              </div>
              <div className="muted" style={{ margin: 0 }}>
                GV: <b>{c.lecturer}</b> · Hoàn thành: <b>{c.completed_sessions}/{c.total_sessions}</b> buổi · Vắng: <b>{c.absent_count}</b>
              </div>
              <div className="inline" style={{ justifyContent: 'space-between', marginTop: 4 }}>
                <span>Điểm tổng kết: <b>{c.grade?.total_score ?? 'Chưa có'}</b></span>
                <span className="text-button">Xem chi tiết →</span>
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

export function StudentAttendancePage({ user, semester, onNavigate, onError, onNotice }) {
  const [tab, setTab] = useState('checkin'); // checkin | late | restore | history
  const [data, setData] = useState({ sessions: [], summary: {} });
  const [selectedCourseId, setSelectedCourseId] = useState('');
  const [requests, setRequests] = useState([]);

  const [lateForm, setLateForm] = useState({ course_id: '', schedule_id: '', requested_minutes: 20, reason: '', proof_image: '' });
  const [restoreForm, setRestoreForm] = useState({ course_id: '', schedule_id: '', reason: '', proof_image: '' });

  async function load() {
    try {
      const [att, reqs] = await Promise.all([
        request(`/attendance/me?semester=${encodeURIComponent(semester)}`),
        request('/attendance/requests/me'),
      ]);
      setData(att);
      setRequests(reqs);
      const uniqueCourses = [...new Map(att.sessions.map((s) => [s.course_id, s])).values()];
      if (uniqueCourses.length && !selectedCourseId) {
        setSelectedCourseId(String(uniqueCourses[0].course_id));
      }
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, [semester]);

  const courses = [...new Map(data.sessions.map((s) => [s.course_id, { id: s.course_id, subject: s.subject, class_name: s.class_name }])).values()];
  const visibleSessions = data.sessions.filter((s) => String(s.course_id) === String(selectedCourseId));

  function readFileAsDataUrl(file, onDone) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => onDone(reader.result);
    reader.readAsDataURL(file);
  }

  async function submitLate(e) {
    e.preventDefault();
    if (!lateForm.proof_image) return onError('Cần đính kèm tấm ảnh chứng minh lý do đi muộn');
    try {
      const res = await request('/attendance/requests/late', {
        method: 'POST',
        body: JSON.stringify({
          schedule_id: Number(lateForm.schedule_id),
          requested_minutes: Number(lateForm.requested_minutes),
          reason: lateForm.reason,
          proof_image: lateForm.proof_image,
        }),
      });
      setLateForm({ course_id: '', schedule_id: '', requested_minutes: 20, reason: '', proof_image: '' });
      onNotice(res.message);
      load();
      setTab('history');
    } catch (err) {
      onError(err);
    }
  }

  async function submitRestore(e) {
    e.preventDefault();
    try {
      const res = await request('/attendance/requests/restore', {
        method: 'POST',
        body: JSON.stringify({
          schedule_id: Number(restoreForm.schedule_id),
          reason: restoreForm.reason,
          proof_image: restoreForm.proof_image || null,
        }),
      });
      setRestoreForm({ course_id: '', schedule_id: '', reason: '', proof_image: '' });
      onNotice(res.message);
      load();
      setTab('history');
    } catch (err) {
      onError(err);
    }
  }

  return (
    <>
      {!user.face_enrolled && (
        <div className="toast" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <span>Bạn cần xác thực khuôn mặt trong Hồ sơ để Camera lớp học nhận diện khi giảng viên điểm danh!</span>
          <button type="button" className="btn primary small-btn" onClick={() => onNavigate('profile')}>
            Mở Hồ sơ Face ID
          </button>
        </div>
      )}

      <div className="tabs">
        <button type="button" className={`tab-btn ${tab === 'checkin' ? 'active' : ''}`} onClick={() => setTab('checkin')}>
          <Camera size={14} /> Tình trạng điểm danh theo môn
        </button>
        <button type="button" className={`tab-btn ${tab === 'late' ? 'active' : ''}`} onClick={() => setTab('late')}>
          <FilePlus2 size={14} /> Đơn xin đi muộn
        </button>
        <button type="button" className={`tab-btn ${tab === 'restore' ? 'active' : ''}`} onClick={() => setTab('restore')}>
          <RotateCcw size={14} /> Xin khôi phục điểm danh
        </button>
        <button type="button" className={`tab-btn ${tab === 'history' ? 'active' : ''}`} onClick={() => setTab('history')}>
          <History size={14} /> Đơn đã gửi ({requests.length})
        </button>
      </div>

      {tab === 'checkin' && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h3>Bảng trạng thái các buổi học</h3>
              <p className="muted" style={{ marginBottom: 0 }}>
                Chú thích màu: <span className="pill green">Xanh lá: Đã điểm danh</span> · <span className="pill yellow">Vàng: Đang học (Giảng viên điểm danh trên lớp)</span> · <span className="pill red">Đỏ: Chưa học / Vắng</span>
              </p>
            </div>
            <select className="compact" value={selectedCourseId} onChange={(e) => setSelectedCourseId(e.target.value)} style={{ minWidth: 250 }}>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>{c.subject} ({c.class_name})</option>
              ))}
            </select>
          </div>

          {visibleSessions.length === 0 ? (
            <p className="muted">Chưa có buổi học nào cho môn đã chọn.</p>
          ) : (
            <div className="grid-3">
              {visibleSessions.map((s) => (
                <article key={s.schedule_id} className={`session-tile ${s.ui_color}`}>
                  <div className="inline" style={{ justifyContent: 'space-between' }}>
                    <b>Buổi {s.session_no} {s.session_type === 'MAKEUP' ? '(Học bù)' : ''}</b>
                    <span className={`pill ${s.ui_color === 'GREEN' ? 'green' : s.ui_color === 'YELLOW' ? 'yellow' : 'red'}`}>
                      {s.ui_color === 'GREEN' ? 'Đã học / Có mặt' : s.ui_color === 'YELLOW' ? 'Đang học · Chờ GV điểm danh' : s.status === 'ABSENT' ? 'Vắng mặt' : 'Chưa học'}
                    </span>
                  </div>
                  <div style={{ fontSize: 12 }}>
                    <Clock3 size={12} style={{ verticalAlign: 'middle' }} /> {formatViDate(s.session_date)} · Ca {s.shift} ({s.start_time}-{s.end_time})
                  </div>
                  <div style={{ fontSize: 12 }}>Phòng: <b>{s.room}</b> · GV: {s.lecturer}</div>
                  {s.checked_at && (
                    <div className="cell-sub" style={{ color: '#15803d' }}>
                      Đã ghi nhận lúc {new Date(s.checked_at).toLocaleTimeString('vi-VN')}
                      {s.late_minutes > 0 ? ` (muộn ${s.late_minutes} phút)` : ' (đúng giờ)'}
                    </div>
                  )}
                  {s.status === 'ABSENT' && (
                    <button
                      type="button"
                      className="btn secondary small-btn"
                      style={{ marginTop: 4 }}
                      onClick={() => {
                        setRestoreForm({ course_id: String(s.course_id), schedule_id: String(s.schedule_id), reason: '', proof_image: '' });
                        setTab('restore');
                      }}
                    >
                      Xin khôi phục điểm danh
                    </button>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {tab === 'late' && (
        <section className="panel narrow">
          <h3>Gửi đơn xin đi muộn (kèm ảnh chứng minh)</h3>
          <p className="muted">Quy định: muộn quá 15 phút hệ thống tự tính vắng. Nếu giảng viên duyệt đơn này, bạn được phép điểm danh lố giờ theo số phút đã xin.</p>
          <form onSubmit={submitLate} className="field" style={{ gap: 12 }}>
            <div className="field">
              <label>Chọn môn học</label>
              <select
                value={lateForm.course_id}
                onChange={(e) => setLateForm({ ...lateForm, course_id: e.target.value, schedule_id: '' })}
                required
              >
                <option value="">-- Chọn môn học --</option>
                {courses.map((c) => <option key={c.id} value={c.id}>{c.subject} ({c.class_name})</option>)}
              </select>
            </div>
            <div className="field">
              <label>Chọn buổi học (ngày giờ cụ thể)</label>
              <select
                value={lateForm.schedule_id}
                onChange={(e) => setLateForm({ ...lateForm, schedule_id: e.target.value })}
                required
              >
                <option value="">-- Chọn buổi học --</option>
                {data.sessions
                  .filter((s) => String(s.course_id) === String(lateForm.course_id))
                  .map((s) => (
                    <option key={s.schedule_id} value={s.schedule_id}>
                      Buổi {s.session_no} · {formatViDate(s.session_date)} ({s.start_time}-{s.end_time}) · {s.room}
                    </option>
                  ))}
              </select>
            </div>
            <div className="field">
              <label>Xin đi muộn bao nhiêu phút? (5 - 120 phút)</label>
              <input type="number" min={5} max={120} value={lateForm.requested_minutes} onChange={(e) => setLateForm({ ...lateForm, requested_minutes: e.target.value })} required />
            </div>
            <div className="field">
              <label>Lý do đi muộn</label>
              <textarea rows={3} value={lateForm.reason} onChange={(e) => setLateForm({ ...lateForm, reason: e.target.value })} placeholder="VD: Kẹt xe, hỏng xe giữa đường..." required />
            </div>
            <div className="field">
              <label>Ảnh chứng minh (bắt buộc)</label>
              <input type="file" accept="image/*" onChange={(e) => readFileAsDataUrl(e.target.files[0], (url) => setLateForm({ ...lateForm, proof_image: url }))} required />
              {lateForm.proof_image && <img src={lateForm.proof_image} alt="Preview" style={{ maxWidth: 220, borderRadius: 8, marginTop: 8 }} />}
            </div>
            <button type="submit" className="btn primary">Gửi đơn xin đi muộn tới giảng viên</button>
          </form>
        </section>
      )}

      {tab === 'restore' && (
        <section className="panel narrow">
          <h3>Đơn xin khôi phục điểm danh</h3>
          <p className="muted">Dành cho trường hợp lên lớp muộn quá 15 phút mà chưa kịp làm đơn xin đi muộn. Đơn sẽ gửi tới giảng viên phụ trách xét duyệt.</p>
          <form onSubmit={submitRestore} className="field" style={{ gap: 12 }}>
            <div className="field">
              <label>Chọn môn học</label>
              <select
                value={restoreForm.course_id}
                onChange={(e) => setRestoreForm({ ...restoreForm, course_id: e.target.value, schedule_id: '' })}
                required
              >
                <option value="">-- Chọn môn học --</option>
                {courses.map((c) => <option key={c.id} value={c.id}>{c.subject} ({c.class_name})</option>)}
              </select>
            </div>
            <div className="field">
              <label>Chọn ngày / buổi học cần khôi phục</label>
              <select
                value={restoreForm.schedule_id}
                onChange={(e) => setRestoreForm({ ...restoreForm, schedule_id: e.target.value })}
                required
              >
                <option value="">-- Chọn buổi học --</option>
                {data.sessions
                  .filter((s) => String(s.course_id) === String(restoreForm.course_id))
                  .map((s) => (
                    <option key={s.schedule_id} value={s.schedule_id}>
                      Buổi {s.session_no} · {formatViDate(s.session_date)} ({s.start_time}-{s.end_time}) · {s.status}
                    </option>
                  ))}
              </select>
            </div>
            <div className="field">
              <label>Lý do xin khôi phục điểm danh</label>
              <textarea rows={3} value={restoreForm.reason} onChange={(e) => setRestoreForm({ ...restoreForm, reason: e.target.value })} required />
            </div>
            <div className="field">
              <label>Ảnh minh chứng (tùy chọn)</label>
              <input type="file" accept="image/*" onChange={(e) => readFileAsDataUrl(e.target.files[0], (url) => setRestoreForm({ ...restoreForm, proof_image: url }))} />
            </div>
            <button type="submit" className="btn primary">Gửi đơn khôi phục tới giảng viên</button>
          </form>
        </section>
      )}

      {tab === 'history' && (
        <section className="panel">
          <h3>Lịch sử đơn xin đi muộn & khôi phục</h3>
          {requests.length === 0 ? (
            <p className="muted">Bạn chưa gửi đơn nào.</p>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Loại đơn</th><th>Môn & Buổi</th><th>Lý do</th><th>Trạng thái</th><th>Phản hồi giảng viên</th></tr></thead>
                <tbody>
                  {requests.map((r) => (
                    <tr key={r.id}>
                      <td><span className="pill orange">{r.request_type === 'LATE_PERMISSION' ? `Đi muộn (${r.requested_minutes}p)` : 'Khôi phục điểm danh'}</span></td>
                      <td><b>{r.subject}</b><span className="cell-sub">Buổi {r.session_no} · {formatViDate(r.session_date)}</span></td>
                      <td style={{ whiteSpace: 'normal', minWidth: 200 }}>{r.reason}</td>
                      <td><span className={`pill ${r.status === 'APPROVED' ? 'green' : r.status === 'REJECTED' ? 'red' : 'yellow'}`}>{r.status}</span></td>
                      <td>{r.review_note || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </>
  );
}

export function StudentGradesPage({ semester, onError }) {
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    request(`/grades/me${semester ? `?semester=${encodeURIComponent(semester)}` : ''}`)
      .then((res) => {
        setData(res);
        if (res.courses?.length && !selected) setSelected(res.courses[0]);
      })
      .catch(onError);
  }, [semester]);

  if (!data) return <section className="panel"><p className="muted">Đang tải bảng điểm...</p></section>;

  return (
    <>
      <div className="stat-grid">
        <div className="stat-card">
          <div className="muted">Điểm trung bình (GPA)</div>
          <strong>{data.gpa ?? '—'}</strong>
          <small>Thang điểm 10</small>
        </div>
        <div className="stat-card">
          <div className="muted">Môn đã đạt</div>
          <strong>{data.passed_count} / {data.total_courses}</strong>
          <small>Học kỳ {semester}</small>
        </div>
      </div>

      <section className="panel">
        <h3>Bảng điểm tất cả các môn</h3>
        <p className="muted">Nhấn vào từng môn học để xem chi tiết điểm thành phần.</p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Môn học</th><th>Lớp</th><th>Giảng viên</th><th>Chuyên cần</th><th>Tổng kết</th><th>Điểm chữ</th><th>Trạng thái</th></tr>
            </thead>
            <tbody>
              {data.courses.map((c) => (
                <tr key={c.course_id} style={{ cursor: 'pointer' }} onClick={() => setSelected(c)}>
                  <td><b>{c.subject}</b></td>
                  <td>{c.class_name}</td>
                  <td>{c.lecturer}</td>
                  <td><span className={`pill ${c.exam_eligible ? 'green' : 'red'}`}>{c.attendance_rate_percent}%</span></td>
                  <td><b>{c.grade?.total_score ?? '—'}</b></td>
                  <td>{c.grade?.letter_grade ?? '—'}</td>
                  <td><span className={`pill ${c.grade?.status === 'PASSED' ? 'green' : c.grade?.status === 'FAILED' ? 'red' : 'blue'}`}>{c.grade?.status}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {selected && (
        <section className="panel">
          <h3>Chi tiết điểm: {selected.subject} ({selected.class_name})</h3>
          <div className="stat-grid">
            <div className="stat-card"><div className="muted">Chuyên cần (10%)</div><strong>{selected.grade?.attendance_score ?? '—'}</strong></div>
            <div className="stat-card"><div className="muted">Quá trình / Lab (30%)</div><strong>{selected.grade?.process_score ?? '—'}</strong></div>
            <div className="stat-card"><div className="muted">Giữa kỳ (20%)</div><strong>{selected.grade?.midterm_score ?? '—'}</strong></div>
            <div className="stat-card"><div className="muted">Cuối kỳ (40%)</div><strong>{selected.grade?.final_score ?? '—'}</strong></div>
          </div>
          {selected.grade?.note && <p className="muted">Ghi chú của giảng viên: {selected.grade.note}</p>}
        </section>
      )}
    </>
  );
}

export function StudentScheduleAndExamsPage({ semester, schedule, onOpenCourse, onError }) {
  const [exams, setExams] = useState([]);

  useEffect(() => {
    request(`/exams/me?semester=${encodeURIComponent(semester)}`).then(setExams).catch(onError);
  }, [semester]);

  return (
    <>
      <section className="panel">
        <ScheduleBoard
          rows={schedule}
          role="STUDENT"
          title={`Toàn bộ lịch học kỳ ${semester} (Phân trang theo tuần / toàn kỳ)`}
          onSelectSession={(row) => onOpenCourse(row.course_id)}
        />
      </section>

      <section className="panel">
        <h3>Lịch thi học kỳ {semester}</h3>
        {exams.length === 0 ? (
          <p className="muted">Giảng viên chưa đăng ký lịch thi cho học kỳ này.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Môn học</th><th>Lớp</th><th>Kỳ thi</th><th>Ngày thi</th><th>Giờ thi</th><th>Phòng</th><th>Lưu ý</th></tr></thead>
              <tbody>
                {exams.map((ex) => (
                  <tr key={ex.id}>
                    <td><b>{ex.subject}</b></td>
                    <td>{ex.class_name}</td>
                    <td><span className="pill orange">{ex.exam_type}</span></td>
                    <td><b>{formatViDate(ex.exam_date)}</b></td>
                    <td>{ex.start_time} - {ex.end_time}</td>
                    <td><span className="pill blue">{ex.room}</span></td>
                    <td>{ex.note || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
