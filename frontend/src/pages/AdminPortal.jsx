import { useEffect, useState } from 'react';
import {
  AlertCircle,
  BookOpen,
  Building2,
  CalendarPlus,
  Check,
  Edit3,
  GraduationCap,
  Lock,
  Plus,
  RefreshCw,
  Trash2,
  Unlock,
  Upload,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import { request } from '../services/api';
import ScheduleBoard, { formatViDate } from '../components/ScheduleBoard';

const SHIFTS = [
  { id: 1, label: 'Ca 1 (07:30 - 09:30)' },
  { id: 2, label: 'Ca 2 (09:45 - 11:45)' },
  { id: 3, label: 'Ca 3 (13:00 - 15:00)' },
  { id: 4, label: 'Ca 4 (15:15 - 17:15)' },
];

export function AdminOverview({ semester, onNavigate, onError }) {
  const [summary, setSummary] = useState(null);
  const [pending, setPending] = useState([]);
  const [schedule, setSchedule] = useState([]);

  async function load() {
    try {
      const [s, p, sch] = await Promise.all([
        request('/reports/admin/summary'),
        request('/admin/users?status=pending'),
        request(`/admin/schedules?semester=${encodeURIComponent(semester)}`),
      ]);
      setSummary(s);
      setPending(p);
      setSchedule(sch);
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, [semester]);

  return (
    <>
      <section className="welcome">
        <div>
          <div className="eyebrow">FPT SMART CAMPUS · QUẢN TRỊ VIÊN</div>
          <h1>Trung tâm điều hành hệ thống</h1>
          <p>Quản lý tài khoản, môn học, phòng học P001+, AI xếp lịch 3 tháng và giám sát mọi vấn đề nền tảng.</p>
        </div>
        <div className="welcome-icon"><GraduationCap size={42} /></div>
      </section>

      {summary && (
        <div className="stat-grid">
          <div className="stat-card">
            <div className="stat-icon"><Users size={18} /></div>
            <div className="muted">Sinh viên / Giảng viên</div>
            <strong>{summary.students} / {summary.lecturers}</strong>
            <small>{summary.pending_users} tài khoản chờ duyệt</small>
          </div>
          <div className="stat-card">
            <div className="stat-icon"><BookOpen size={18} /></div>
            <div className="muted">Học phần / Buổi học</div>
            <strong>{summary.courses} / {summary.sessions}</strong>
            <small>{summary.rooms} phòng học P001+ đang hoạt động</small>
          </div>
          <div className="stat-card">
            <div className="stat-icon"><Check size={18} /></div>
            <div className="muted">Tỷ lệ chuyên cần</div>
            <strong>{summary.attendance_rate_percent}%</strong>
            <small>{summary.pending_requests} đơn đi muộn/khôi phục chờ xử lý</small>
          </div>
          <div className="stat-card">
            <div className="stat-icon"><AlertCircle size={18} /></div>
            <div className="muted">Sự cố nền tảng</div>
            <strong>{summary.open_issues}</strong>
            <small>Đang mở / cần xử lý</small>
          </div>
        </div>
      )}

      {pending.length > 0 && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h3>Tài khoản mới chờ duyệt ({pending.length})</h3>
              <p className="muted" style={{ marginBottom: 0 }}>Sinh viên & giảng viên đăng ký cần Admin phê duyệt trước khi đăng nhập</p>
            </div>
            <button type="button" className="btn primary small-btn" onClick={() => onNavigate('admin')}>
              Mở quản lý tài khoản
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Họ tên</th><th>Gmail</th><th>Mã số</th><th>Ngành / Bộ môn</th><th>Vai trò</th></tr>
              </thead>
              <tbody>
                {pending.slice(0, 5).map((u) => (
                  <tr key={u.id}>
                    <td><b>{u.full_name}</b></td>
                    <td>{u.email}</td>
                    <td><span className="pill orange">{u.student_code || u.lecturer_code}</span></td>
                    <td>{u.department || '—'}</td>
                    <td>{u.role}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      <section className="panel">
        <ScheduleBoard rows={schedule} role="ADMIN" title={`Thời khóa biểu toàn trường · Học kỳ ${semester}`} />
      </section>
    </>
  );
}

export function AdminUsersPage({ onError, onNotice }) {
  const [users, setUsers] = useState([]);
  const [pending, setPending] = useState([]);
  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [accountFile, setAccountFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [modalUser, setModalUser] = useState(null); // null | {} (create) | existing user (edit)

  async function load() {
    try {
      const qs = new URLSearchParams();
      if (search.trim()) qs.set('q', search.trim());
      if (roleFilter) qs.set('role', roleFilter);
      const [all, p] = await Promise.all([
        request(`/admin/users?${qs.toString()}`),
        request('/admin/users?status=pending'),
      ]);
      setUsers(all);
      setPending(p);
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, [roleFilter]);

  async function approve(id) {
    try {
      await request(`/admin/users/${id}/approve`, { method: 'POST' });
      onNotice('Đã phê duyệt tài khoản');
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function reject(id) {
    if (!window.confirm('Từ chối và xóa yêu cầu đăng ký này?')) return;
    try {
      await request(`/admin/users/${id}/reject`, { method: 'POST' });
      onNotice('Đã từ chối yêu cầu đăng ký');
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function toggleActive(u) {
    try {
      await request(`/admin/users/${u.id}`, {
        method: 'PUT',
        body: JSON.stringify({ is_active: !u.is_active }),
      });
      onNotice(u.is_active ? 'Đã khóa tài khoản' : 'Đã mở khóa tài khoản');
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function removeUser(u) {
    if (!window.confirm(`Xóa vĩnh viễn tài khoản ${u.full_name} (${u.email}) cùng dữ liệu liên quan?`)) return;
    try {
      const res = await request(`/admin/users/${u.id}?permanent=true`, { method: 'DELETE' });
      onNotice(res.message);
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function importCsv(e) {
    e.preventDefault();
    if (!accountFile) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', accountFile);
      const res = await request('/admin/users/bulk-import', { method: 'POST', body: fd });
      setAccountFile(null);
      onNotice(`Đã nhập ${res.created} tài khoản (${res.students} SV, ${res.lecturers} GV). Mật khẩu mặc định: ${res.password_rule}`);
      load();
    } catch (e) {
      onError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <section className="panel">
        <div className="panel-head">
          <div>
            <h3>Yêu cầu đăng ký chờ phê duyệt <span className="count">{pending.length}</span></h3>
            <p className="muted" style={{ marginBottom: 0 }}>Kiểm tra đầy đủ thông tin Gmail, mã SV0001+/GV001+, ngành học trước khi duyệt</p>
          </div>
          <button type="button" className="btn secondary small-btn" onClick={load}><RefreshCw size={14} /> Làm mới</button>
        </div>
        {pending.length === 0 ? (
          <p className="muted">Không có yêu cầu đăng ký nào đang chờ.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Họ tên</th><th>Gmail</th><th>Vai trò</th><th>Mã số</th><th>Ngành / Bộ môn</th><th>Giới tính · Ngày sinh</th><th>Thao tác</th></tr>
              </thead>
              <tbody>
                {pending.map((u) => (
                  <tr key={u.id}>
                    <td><b>{u.full_name}</b></td>
                    <td>{u.email}</td>
                    <td><span className="pill blue">{u.role}</span></td>
                    <td><span className="pill orange">{u.student_code || u.lecturer_code}</span></td>
                    <td>{u.department || '—'}</td>
                    <td>{u.gender || '—'} · {u.birth_date || '—'}</td>
                    <td className="inline">
                      <button type="button" className="btn primary small-btn" onClick={() => approve(u.id)}><Check size={13} /> Duyệt</button>
                      <button type="button" className="btn danger small-btn" onClick={() => reject(u.id)}><X size={13} /> Từ chối</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3>Quản lý toàn bộ tài khoản ({users.length})</h3>
            <p className="muted" style={{ marginBottom: 0 }}>Thêm, sửa, khóa/mở khóa, đặt lại mật khẩu và nhập CSV hàng loạt</p>
          </div>
          <div className="inline">
            <input
              className="compact"
              placeholder="Tìm tên, Gmail, SV0001..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button type="button" className="btn secondary small-btn" onClick={load}>Tìm</button>
            <select className="compact" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
              <option value="">Tất cả vai trò</option>
              <option value="STUDENT">Sinh viên</option>
              <option value="LECTURER">Giảng viên</option>
              <option value="ADMIN">Admin</option>
            </select>
            <button type="button" className="btn primary small-btn" onClick={() => setModalUser({ role: 'STUDENT', gender: 'Nam', is_approved: true })}>
              <UserPlus size={14} /> Thêm tài khoản
            </button>
          </div>
        </div>

        <form className="inline" style={{ marginBottom: 14, padding: 12, background: '#fafafa', borderRadius: 10, border: '1px solid var(--border)' }} onSubmit={importCsv}>
          <b style={{ fontSize: 12 }}>Nhập hàng loạt từ CSV:</b>
          <input type="file" accept=".csv,text/csv" onChange={(e) => setAccountFile(e.target.files[0])} style={{ maxWidth: 260 }} required />
          <button type="submit" className="btn dark small-btn" disabled={busy}>
            <Upload size={14} /> {busy ? 'Đang nhập...' : 'Import tài khoản CSV'}
          </button>
          <span className="cell-sub">Cột chuẩn: role, email, full_name, student_code (SV0001+), lecturer_code (GV001+), major_class_code (mã lớp chuyên ngành)</span>
        </form>

        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Họ tên & Gmail</th><th>Vai trò & Mã số</th><th>Ngành / Lớp</th><th>Face ID</th><th>Trạng thái</th><th>Thao tác</th></tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>
                    <b>{u.full_name}</b>
                    <span className="cell-sub">{u.email}</span>
                  </td>
                  <td>
                    <span className="pill blue">{u.role}</span>{' '}
                    {(u.student_code || u.lecturer_code) && <span className="pill orange">{u.student_code || u.lecturer_code}</span>}
                  </td>
                  <td>
                    {u.department || '—'}
                    {(u.major_class_code || u.class_name) && (
                      <span className="cell-sub">
                        Lớp CN: <b>{u.major_class_code || u.class_name}</b>{u.major_class_name ? ` (${u.major_class_name})` : ''}
                      </span>
                    )}
                  </td>
                  <td>
                    <span className={`pill ${u.face_enrolled ? 'green' : 'yellow'}`}>
                      {u.face_enrolled ? 'Đã xác thực' : 'Chưa có'}
                    </span>
                  </td>
                  <td>
                    <span className={`pill ${!u.is_active ? 'red' : u.is_approved ? 'green' : 'yellow'}`}>
                      {!u.is_active ? 'Đã khóa' : u.is_approved ? 'Hoạt động' : 'Chờ duyệt'}
                    </span>
                  </td>
                  <td className="inline">
                    <button type="button" className="btn secondary small-btn" onClick={() => setModalUser(u)}><Edit3 size={13} /> Sửa</button>
                    {u.role !== 'ADMIN' && (
                      <>
                        <button type="button" className="btn secondary small-btn" onClick={() => toggleActive(u)}>
                          {u.is_active ? <Lock size={13} /> : <Unlock size={13} />}
                        </button>
                        <button type="button" className="btn danger small-btn" onClick={() => removeUser(u)}><Trash2 size={13} /></button>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {modalUser && (
        <UserFormModal
          initial={modalUser}
          onClose={() => setModalUser(null)}
          onSaved={() => {
            setModalUser(null);
            onNotice(modalUser.id ? 'Đã cập nhật tài khoản' : 'Đã tạo tài khoản mới');
            load();
          }}
          onError={onError}
        />
      )}
    </>
  );
}

function UserFormModal({ initial, onClose, onSaved, onError }) {
  const isEdit = Boolean(initial.id);
  const [form, setForm] = useState({
    full_name: initial.full_name || '',
    email: initial.email || '',
    role: initial.role || 'STUDENT',
    student_code: initial.student_code || '',
    lecturer_code: initial.lecturer_code || '',
    department: initial.department || 'Công nghệ thông tin',
    faculty: initial.faculty || '',
    class_name: initial.class_name || '',
    major_class_code: initial.major_class_code || initial.class_name || '',
    major_class_name: initial.major_class_name || '',
    gender: initial.gender || 'Nam',
    birth_date: initial.birth_date || '2004-01-01',
    password: '',
    is_approved: initial.is_approved ?? true,
  });
  const [saving, setSaving] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = {
        full_name: form.full_name,
        email: form.email,
        role: form.role,
        department: form.department || null,
        faculty: form.role === 'LECTURER' ? (form.faculty || null) : null,
        class_name: form.role === 'STUDENT' ? (form.major_class_code || form.class_name || null) : null,
        major_class_code: form.role === 'STUDENT' ? (form.major_class_code ? form.major_class_code.toUpperCase() : null) : null,
        major_class_name: form.role === 'STUDENT' ? (form.major_class_name || null) : null,
        gender: form.gender || null,
        birth_date: form.birth_date || null,
        student_code: form.role === 'STUDENT' ? form.student_code.toUpperCase() : null,
        lecturer_code: form.role === 'LECTURER' ? form.lecturer_code.toUpperCase() : null,
        is_approved: form.is_approved,
      };
      if (form.password) payload.password = form.password;
      if (isEdit) {
        await request(`/admin/users/${initial.id}`, { method: 'PUT', body: JSON.stringify(payload) });
      } else {
        await request('/admin/users', { method: 'POST', body: JSON.stringify(payload) });
      }
      onSaved();
    } catch (e) {
      onError(e);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h3>{isEdit ? `Chỉnh sửa tài khoản: ${initial.full_name}` : 'Thêm tài khoản mới'}</h3>
          <button type="button" className="btn secondary small-btn" onClick={onClose}>Đóng</button>
        </div>
        <form onSubmit={submit} className="form-grid">
          <div className="field">
            <label>Họ và tên</label>
            <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
          </div>
          <div className="field">
            <label>Gmail</label>
            <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
          </div>
          <div className="field">
            <label>Vai trò</label>
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              <option value="STUDENT">Sinh viên</option>
              <option value="LECTURER">Giảng viên</option>
              <option value="ADMIN">Admin</option>
            </select>
          </div>
          {form.role === 'STUDENT' && (
            <div className="field">
              <label>Mã sinh viên (SV0001+)</label>
              <input value={form.student_code} onChange={(e) => setForm({ ...form, student_code: e.target.value.toUpperCase() })} pattern="SV[0-9]{4,}" placeholder="SV0001" required />
            </div>
          )}
          {form.role === 'LECTURER' && (
            <div className="field">
              <label>Mã giảng viên (GV001+)</label>
              <input value={form.lecturer_code} onChange={(e) => setForm({ ...form, lecturer_code: e.target.value.toUpperCase() })} pattern="GV[0-9]{3,}" placeholder="GV001" required />
            </div>
          )}
          <div className="field">
            <label>Ngành / Bộ môn</label>
            <input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} />
          </div>
          {form.role === 'STUDENT' && (
            <>
              <div className="field">
                <label>ID lớp chuyên ngành</label>
                <input value={form.major_class_code} onChange={(e) => setForm({ ...form, major_class_code: e.target.value.toUpperCase() })} placeholder="VD: SE1801" />
              </div>
              <div className="field">
                <label>Tên lớp chuyên ngành</label>
                <input value={form.major_class_name} onChange={(e) => setForm({ ...form, major_class_name: e.target.value })} placeholder="VD: Kỹ thuật phần mềm 1801" />
              </div>
            </>
          )}
          <div className="field">
            <label>Giới tính</label>
            <select value={form.gender} onChange={(e) => setForm({ ...form, gender: e.target.value })}>
              <option value="Nam">Nam</option>
              <option value="Nữ">Nữ</option>
              <option value="Khác">Khác</option>
            </select>
          </div>
          <div className="field">
            <label>Ngày sinh</label>
            <input type="date" value={form.birth_date} onChange={(e) => setForm({ ...form, birth_date: e.target.value })} />
          </div>
          <div className="field">
            <label>{isEdit ? 'Mật khẩu mới (để trống nếu giữ nguyên)' : 'Mật khẩu (tối thiểu 6 ký tự)'}</label>
            <input type="password" minLength={6} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required={!isEdit} />
          </div>
          <div style={{ gridColumn: '1 / -1' }} className="inline">
            <button type="submit" className="btn primary" disabled={saving}>{saving ? 'Đang lưu...' : 'Lưu thông tin'}</button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function AdminEducationPage({ semester, onError, onNotice }) {
  const [tab, setTab] = useState('majorClasses');
  const [semesters, setSemesters] = useState([]);
  const [classes, setClasses] = useState([]);
  const [majorClasses, setMajorClasses] = useState([]);
  const [selectedMajorClass, setSelectedMajorClass] = useState(null);
  const [majorClassModal, setMajorClassModal] = useState(null);
  const [newMemberCodes, setNewMemberCodes] = useState('');
  const [editMemberModal, setEditMemberModal] = useState(null);
  const [courses, setCourses] = useState([]);
  const [subjects, setSubjects] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [courseModal, setCourseModal] = useState(null);
  const [rosterModal, setRosterModal] = useState(null);
  const [studentCodeInput, setStudentCodeInput] = useState('');
  const [roomForm, setRoomForm] = useState({ room_code: '', room_type: 'STANDARD', capacity: 40, building: 'FPT Campus' });
  const [subjectForm, setSubjectForm] = useState({ subject_code: '', name: '', default_sessions: 12, default_room_type: 'STANDARD', credits: 3, department: '' });
  const [semesterForm, setSemesterForm] = useState({ code: '', start_date: '', end_date: '', is_active: true });
  const [classForm, setClassForm] = useState({ class_code: '', name: '', semester, department: '' });

  async function load() {
    try {
      const [s, c, mc, co, sub, rm] = await Promise.all([
        request('/admin/semesters'),
        request('/admin/classes'),
        request('/admin/major-classes'),
        request('/admin/courses'),
        request('/admin/subjects'),
        request('/admin/rooms'),
      ]);
      setSemesters(s);
      setClasses(c);
      setMajorClasses(mc);
      setCourses(co);
      setSubjects(sub);
      setRooms(rm);
      if (selectedMajorClass) {
        const refreshed = await request(`/admin/major-classes/${selectedMajorClass.id}`).catch(() => null);
        setSelectedMajorClass(refreshed);
      }
    } catch (e) {
      onError(e);
    }
  }

  async function openMajorClass(id) {
    try {
      setSelectedMajorClass(await request(`/admin/major-classes/${id}`));
    } catch (e) {
      onError(e);
    }
  }

  async function addMajorMembers(e) {
    e.preventDefault();
    if (!selectedMajorClass || !newMemberCodes.trim()) return;
    const codes = newMemberCodes.split(/[;,\s|]+/).map((s) => s.trim().toUpperCase()).filter(Boolean);
    try {
      const res = await request(`/admin/major-classes/${selectedMajorClass.id}/members`, {
        method: 'POST',
        body: JSON.stringify({ student_codes: codes }),
      });
      setNewMemberCodes('');
      onNotice(res.message);
      await load();
    } catch (e) {
      onError(e);
    }
  }

  async function removeMajorMember(userId) {
    if (!selectedMajorClass || !window.confirm('Xóa sinh viên này khỏi lớp chuyên ngành?')) return;
    try {
      const res = await request(`/admin/major-classes/${selectedMajorClass.id}/members/${userId}`, { method: 'DELETE' });
      onNotice(res.message);
      await load();
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function addRoom(e) {
    e.preventDefault();
    try {
      await request('/admin/rooms', { method: 'POST', body: JSON.stringify(roomForm) });
      setRoomForm({ room_code: '', room_type: 'STANDARD', capacity: 40, building: 'FPT Campus' });
      onNotice('Đã thêm phòng học mới');
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function addSubject(e) {
    e.preventDefault();
    try {
      await request('/admin/subjects', { method: 'POST', body: JSON.stringify(subjectForm) });
      setSubjectForm({ subject_code: '', name: '', default_sessions: 12, default_room_type: 'STANDARD', credits: 3, department: '' });
      onNotice('Đã thêm môn học vào danh mục');
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function addSemester(e) {
    e.preventDefault();
    try {
      await request('/admin/semesters', {
        method: 'POST',
        body: JSON.stringify({ ...semesterForm, start_date: semesterForm.start_date || null, end_date: semesterForm.end_date || null }),
      });
      setSemesterForm({ code: '', start_date: '', end_date: '', is_active: true });
      onNotice('Đã tạo học kỳ');
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function addClass(e) {
    e.preventDefault();
    try {
      await request('/admin/classes', { method: 'POST', body: JSON.stringify(classForm) });
      setClassForm({ class_code: '', name: '', semester, department: '' });
      onNotice('Đã tạo lớp hành chính');
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function enrollStudent(e) {
    e.preventDefault();
    if (!studentCodeInput.trim()) return;
    try {
      const res = await request(`/admin/courses/${rosterModal.course_id}/students/${studentCodeInput.trim().toUpperCase()}`, { method: 'POST' });
      setStudentCodeInput('');
      onNotice(res.message);
      load();
    } catch (e) {
      onError(e);
    }
  }

  async function unenrollStudent(code) {
    try {
      const res = await request(`/admin/courses/${rosterModal.course_id}/students/${code}`, { method: 'DELETE' });
      onNotice(res.message);
      load();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <>
      <div className="tabs">
        <button type="button" className={`tab-btn ${tab === 'majorClasses' ? 'active' : ''}`} onClick={() => setTab('majorClasses')}>
          <Users size={15} /> Lớp chuyên ngành ({majorClasses.length})
        </button>
        <button type="button" className={`tab-btn ${tab === 'courses' ? 'active' : ''}`} onClick={() => setTab('courses')}>
          <BookOpen size={15} /> Lớp học phần ({courses.length})
        </button>
        <button type="button" className={`tab-btn ${tab === 'subjects' ? 'active' : ''}`} onClick={() => setTab('subjects')}>
          <GraduationCap size={15} /> Danh mục môn học ({subjects.length})
        </button>
        <button type="button" className={`tab-btn ${tab === 'rooms' ? 'active' : ''}`} onClick={() => setTab('rooms')}>
          <Building2 size={15} /> Phòng học P001+ ({rooms.length})
        </button>
        <button type="button" className={`tab-btn ${tab === 'semesters' ? 'active' : ''}`} onClick={() => setTab('semesters')}>
          <Users size={15} /> Học kỳ & Lớp ({semesters.length})
        </button>
      </div>

      {tab === 'majorClasses' && (
        <div className="grid-2" style={{ gridTemplateColumns: 'minmax(300px, 1fr) minmax(380px, 1.5fr)' }}>
          <section className="panel">
            <div className="panel-head">
              <div>
                <h3>Danh sách lớp chuyên ngành</h3>
                <p className="muted" style={{ marginBottom: 0 }}>Dùng ID lớp chuyên ngành trong file CSV xếp lịch tự động</p>
              </div>
              <button type="button" className="btn primary small-btn" onClick={() => setMajorClassModal({ class_code: '', name: '', department: '', description: '' })}>
                <Plus size={14} /> Thêm lớp CN
              </button>
            </div>
            {majorClasses.length === 0 ? (
              <p className="muted">Chưa có lớp chuyên ngành nào. Hãy tạo lớp chuyên ngành mới.</p>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead><tr><th>ID Lớp CN</th><th>Tên lớp chuyên ngành</th><th>Ngành</th><th>SV</th><th></th></tr></thead>
                  <tbody>
                    {majorClasses.map((mc) => (
                      <tr
                        key={mc.id}
                        style={{ cursor: 'pointer', background: selectedMajorClass?.id === mc.id ? '#fff7ed' : undefined }}
                        onClick={() => openMajorClass(mc.id)}
                      >
                        <td><span className="pill orange">{mc.class_code}</span></td>
                        <td><b>{mc.name}</b></td>
                        <td>{mc.department || '—'}</td>
                        <td><b>{mc.student_count}</b></td>
                        <td className="inline" onClick={(e) => e.stopPropagation()}>
                          <button type="button" className="btn secondary small-btn" onClick={() => setMajorClassModal(mc)}><Edit3 size={12} /></button>
                          <button
                            type="button"
                            className="btn danger small-btn"
                            onClick={async () => {
                              if (!window.confirm(`Xóa lớp chuyên ngành ${mc.class_code}?`)) return;
                              try {
                                const res = await request(`/admin/major-classes/${mc.id}`, { method: 'DELETE' });
                                if (selectedMajorClass?.id === mc.id) setSelectedMajorClass(null);
                                onNotice(res.message);
                                load();
                              } catch (e) {
                                onError(e);
                              }
                            }}
                          >
                            <Trash2 size={12} />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="panel">
            {!selectedMajorClass ? (
              <div className="empty">
                <Users size={30} />
                <b>Chọn một lớp chuyên ngành bên trái</b>
                <span>Xem, thêm, sửa, xóa thành viên sinh viên thuộc lớp chuyên ngành đó.</span>
              </div>
            ) : (
              <>
                <div className="panel-head">
                  <div>
                    <span className="pill orange">{selectedMajorClass.class_code}</span>
                    <h3 style={{ marginTop: 6 }}>{selectedMajorClass.name}</h3>
                    <p className="muted" style={{ marginBottom: 0 }}>
                      Ngành: {selectedMajorClass.department || '—'} · Sĩ số: <b>{selectedMajorClass.students.length} sinh viên</b>
                    </p>
                  </div>
                </div>

                <form onSubmit={addMajorMembers} className="inline" style={{ marginBottom: 14 }}>
                  <input
                    placeholder="Nhập mã SV để thêm (VD: SV0001;SV0002)"
                    value={newMemberCodes}
                    onChange={(e) => setNewMemberCodes(e.target.value.toUpperCase())}
                    style={{ flex: 1 }}
                    required
                  />
                  <button type="submit" className="btn primary small-btn"><UserPlus size={14} /> Thêm vào lớp</button>
                </form>

                {selectedMajorClass.students.length === 0 ? (
                  <p className="muted">Lớp chuyên ngành này chưa có sinh viên nào.</p>
                ) : (
                  <div className="table-wrap">
                    <table>
                      <thead><tr><th>Mã SV</th><th>Họ tên</th><th>Gmail</th><th>Ngành / Giới tính</th><th>Thao tác</th></tr></thead>
                      <tbody>
                        {selectedMajorClass.students.map((st) => (
                          <tr key={st.user_id}>
                            <td><span className="pill orange">{st.student_code}</span></td>
                            <td><b>{st.full_name}</b></td>
                            <td>{st.email}</td>
                            <td>{st.department || '—'} · {st.gender || '—'}</td>
                            <td className="inline">
                              <button
                                type="button"
                                className="btn secondary small-btn"
                                onClick={() => setEditMemberModal({ ...st, target_major_class_id: selectedMajorClass.id })}
                              >
                                <Edit3 size={12} /> Sửa / Chuyển lớp
                              </button>
                              <button type="button" className="btn danger small-btn" onClick={() => removeMajorMember(st.user_id)}>
                                <Trash2 size={12} />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
          </section>
        </div>
      )}

      {tab === 'courses' && (
        <section className="panel">
          <div className="panel-head">
            <div>
              <h3>Quản lý lớp học phần & phân công giảng dạy</h3>
              <p className="muted" style={{ marginBottom: 0 }}>Tạo thủ công hoặc tự động sinh từ CSV xếp lịch</p>
            </div>
            <button type="button" className="btn primary small-btn" onClick={() => setCourseModal({ semester, sessions_required: 12, room_type: 'STANDARD', student_codes: [] })}>
              <Plus size={14} /> Thêm lớp học phần
            </button>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Môn học</th><th>ID Lớp</th><th>Học kỳ</th><th>Giảng viên</th><th>Loại phòng</th><th>SV / Buổi</th><th>Thao tác</th></tr>
              </thead>
              <tbody>
                {courses.map((c) => (
                  <tr key={c.course_id}>
                    <td><b>{c.subject}</b>{c.subject_code && <span className="cell-sub">{c.subject_code}</span>}</td>
                    <td><span className="pill orange">{c.class_name}</span></td>
                    <td>{c.semester}</td>
                    <td>{c.lecturer} {c.lecturer_code && <span className="cell-sub">{c.lecturer_code}</span>}</td>
                    <td>{c.room_type}</td>
                    <td>{c.students_count} SV · {c.sessions_count}/{c.sessions_required} buổi</td>
                    <td className="inline">
                      <button type="button" className="btn secondary small-btn" onClick={() => setCourseModal(c)}>Sửa</button>
                      <button type="button" className="btn secondary small-btn" onClick={() => setRosterModal(c)}>+ / - SV</button>
                      <button
                        type="button"
                        className="btn danger small-btn"
                        onClick={async () => {
                          if (!window.confirm(`Xóa học phần ${c.subject} (${c.class_name})?`)) return;
                          try {
                            await request(`/admin/courses/${c.course_id}`, { method: 'DELETE' });
                            onNotice('Đã xóa lớp học phần');
                            load();
                          } catch (e) {
                            onError(e);
                          }
                        }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === 'subjects' && (
        <section className="panel">
          <h3>Danh mục môn học chuẩn</h3>
          <form onSubmit={addSubject} className="form-grid" style={{ marginBottom: 18 }}>
            <div className="field"><label>Mã môn</label><input placeholder="PRJ301" value={subjectForm.subject_code} onChange={(e) => setSubjectForm({ ...subjectForm, subject_code: e.target.value.toUpperCase() })} required /></div>
            <div className="field"><label>Tên môn học</label><input placeholder="Java Web Application" value={subjectForm.name} onChange={(e) => setSubjectForm({ ...subjectForm, name: e.target.value })} required /></div>
            <div className="field"><label>Số buổi mặc định</label><input type="number" min={1} max={90} value={subjectForm.default_sessions} onChange={(e) => setSubjectForm({ ...subjectForm, default_sessions: Number(e.target.value) })} /></div>
            <div className="field">
              <label>Kiểu phòng</label>
              <select value={subjectForm.default_room_type} onChange={(e) => setSubjectForm({ ...subjectForm, default_room_type: e.target.value })}>
                <option value="STANDARD">Phòng thường (STANDARD)</option>
                <option value="LAB">Phòng Lab (LAB)</option>
                <option value="PROJECTOR">Phòng máy chiếu (PROJECTOR)</option>
              </select>
            </div>
            <div className="field"><label>Ngành / Bộ môn</label><input placeholder="Kỹ thuật phần mềm" value={subjectForm.department} onChange={(e) => setSubjectForm({ ...subjectForm, department: e.target.value })} /></div>
            <div className="field" style={{ justifyContent: 'flex-end' }}><button type="submit" className="btn primary"><Plus size={14} /> Thêm môn học</button></div>
          </form>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Mã môn</th><th>Tên môn</th><th>Số buổi</th><th>Kiểu phòng</th><th>Bộ môn</th><th></th></tr></thead>
              <tbody>
                {subjects.map((s) => (
                  <tr key={s.id}>
                    <td><span className="pill orange">{s.subject_code}</span></td>
                    <td><b>{s.name}</b></td>
                    <td>{s.default_sessions} buổi</td>
                    <td>{s.default_room_type}</td>
                    <td>{s.department || '—'}</td>
                    <td>
                      <button type="button" className="btn danger small-btn" onClick={async () => { await request(`/admin/subjects/${s.id}`, { method: 'DELETE' }); load(); }}><Trash2 size={13} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === 'rooms' && (
        <section className="panel">
          <h3>Quản lý phòng học (từ P001 trở đi)</h3>
          <form onSubmit={addRoom} className="form-grid" style={{ marginBottom: 18 }}>
            <div className="field"><label>Mã phòng (P001+)</label><input placeholder="P025" pattern="P[0-9]{3,}" value={roomForm.room_code} onChange={(e) => setRoomForm({ ...roomForm, room_code: e.target.value.toUpperCase() })} required /></div>
            <div className="field">
              <label>Loại phòng</label>
              <select value={roomForm.room_type} onChange={(e) => setRoomForm({ ...roomForm, room_type: e.target.value })}>
                <option value="STANDARD">Phòng thường (STANDARD)</option>
                <option value="LAB">Phòng Lab (LAB)</option>
                <option value="PROJECTOR">Phòng máy chiếu (PROJECTOR)</option>
              </select>
            </div>
            <div className="field"><label>Sức chứa</label><input type="number" min={5} max={500} value={roomForm.capacity} onChange={(e) => setRoomForm({ ...roomForm, capacity: Number(e.target.value) })} /></div>
            <div className="field"><label>Tòa nhà</label><input value={roomForm.building} onChange={(e) => setRoomForm({ ...roomForm, building: e.target.value })} /></div>
            <div className="field" style={{ justifyContent: 'flex-end' }}><button type="submit" className="btn primary"><Plus size={14} /> Thêm phòng</button></div>
          </form>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Mã phòng</th><th>Kiểu phòng</th><th>Sức chứa</th><th>Tòa nhà</th><th>Trạng thái</th><th></th></tr></thead>
              <tbody>
                {rooms.map((r) => (
                  <tr key={r.id}>
                    <td><span className="pill orange">{r.room_code}</span></td>
                    <td>{r.room_type === 'LAB' ? 'Phòng Lab' : r.room_type === 'PROJECTOR' ? 'Phòng máy chiếu' : 'Phòng thường'}</td>
                    <td>{r.capacity} chỗ</td>
                    <td>{r.building || '—'}</td>
                    <td><span className={`pill ${r.is_active ? 'green' : 'red'}`}>{r.is_active ? 'Hoạt động' : 'Tạm ngưng'}</span></td>
                    <td>
                      <button type="button" className="btn danger small-btn" onClick={async () => { await request(`/admin/rooms/${r.id}`, { method: 'DELETE' }); load(); }}><Trash2 size={13} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {tab === 'semesters' && (
        <div className="grid-2">
          <section className="panel">
            <h3>Học kỳ</h3>
            <form onSubmit={addSemester} className="field" style={{ gap: 10, marginBottom: 14 }}>
              <input placeholder="Mã học kỳ (VD: FALL2026)" value={semesterForm.code} onChange={(e) => setSemesterForm({ ...semesterForm, code: e.target.value })} required />
              <div className="grid-2">
                <input type="date" value={semesterForm.start_date} onChange={(e) => setSemesterForm({ ...semesterForm, start_date: e.target.value })} />
                <input type="date" value={semesterForm.end_date} onChange={(e) => setSemesterForm({ ...semesterForm, end_date: e.target.value })} />
              </div>
              <button type="submit" className="btn primary">Tạo học kỳ</button>
            </form>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Mã kỳ</th><th>Bắt đầu</th><th>Kết thúc</th><th>Trạng thái</th></tr></thead>
                <tbody>
                  {semesters.map((s) => (
                    <tr key={s.id}>
                      <td><b>{s.code}</b></td>
                      <td>{formatViDate(s.start_date)}</td>
                      <td>{formatViDate(s.end_date)}</td>
                      <td><span className={`pill ${s.is_active ? 'green' : 'blue'}`}>{s.is_active ? 'Hiện tại' : 'Đã lưu'}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel">
            <h3>Lớp hành chính</h3>
            <form onSubmit={addClass} className="field" style={{ gap: 10, marginBottom: 14 }}>
              <input placeholder="ID Lớp (VD: SE1801)" value={classForm.class_code} onChange={(e) => setClassForm({ ...classForm, class_code: e.target.value })} required />
              <input placeholder="Tên lớp" value={classForm.name} onChange={(e) => setClassForm({ ...classForm, name: e.target.value })} required />
              <select value={classForm.semester} onChange={(e) => setClassForm({ ...classForm, semester: e.target.value })} required>
                <option value="">Chọn học kỳ</option>
                {semesters.map((s) => <option key={s.id} value={s.code}>{s.code}</option>)}
              </select>
              <button type="submit" className="btn primary">Tạo lớp</button>
            </form>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Mã lớp</th><th>Học kỳ</th><th>Sinh viên</th></tr></thead>
                <tbody>
                  {classes.map((c) => (
                    <tr key={c.id}>
                      <td><b>{c.class_code}</b></td>
                      <td>{c.semester}</td>
                      <td>{c.student_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {courseModal && (
        <CourseFormModal
          initial={courseModal}
          onClose={() => setCourseModal(null)}
          onSaved={() => {
            setCourseModal(null);
            onNotice('Đã lưu thông tin lớp học phần');
            load();
          }}
          onError={onError}
        />
      )}

      {rosterModal && (
        <div className="modal-backdrop" onClick={() => setRosterModal(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="panel-head">
              <h3>Quản lý sinh viên · {rosterModal.subject} ({rosterModal.class_name})</h3>
              <button type="button" className="btn secondary small-btn" onClick={() => setRosterModal(null)}>Đóng</button>
            </div>
            <form onSubmit={enrollStudent} className="inline" style={{ marginBottom: 14 }}>
              <input placeholder="Nhập mã SV (VD: SV0001)" value={studentCodeInput} onChange={(e) => setStudentCodeInput(e.target.value.toUpperCase())} pattern="SV[0-9]{4,}" required style={{ flex: 1 }} />
              <button type="submit" className="btn primary">Thêm sinh viên</button>
            </form>
            <div className="inline">
              <input placeholder="Mã SV cần gỡ (SV0001)" id="remove-sv-code" style={{ flex: 1 }} />
              <button
                type="button"
                className="btn danger"
                onClick={() => {
                  const val = document.getElementById('remove-sv-code')?.value?.trim().toUpperCase();
                  if (val) unenrollStudent(val);
                }}
              >
                Gỡ khỏi lớp
              </button>
            </div>
          </div>
        </div>
      )}

      {majorClassModal && (
        <MajorClassModal
          initial={majorClassModal}
          onClose={() => setMajorClassModal(null)}
          onSaved={() => {
            setMajorClassModal(null);
            onNotice(majorClassModal.id ? 'Đã cập nhật lớp chuyên ngành' : 'Đã tạo lớp chuyên ngành mới');
            load();
          }}
          onError={onError}
        />
      )}

      {editMemberModal && (
        <MajorMemberEditModal
          member={editMemberModal}
          majorClasses={majorClasses}
          currentClassId={selectedMajorClass?.id}
          onClose={() => setEditMemberModal(null)}
          onSaved={() => {
            setEditMemberModal(null);
            onNotice('Đã cập nhật thành viên lớp chuyên ngành');
            load();
          }}
          onError={onError}
        />
      )}
    </>
  );
}

function MajorClassModal({ initial, onClose, onSaved, onError }) {
  const isEdit = Boolean(initial.id);
  const [form, setForm] = useState({
    class_code: initial.class_code || '',
    name: initial.name || '',
    department: initial.department || '',
    description: initial.description || '',
    student_codes_text: '',
  });

  async function submit(e) {
    e.preventDefault();
    const codes = form.student_codes_text.split(/[;,\s|]+/).map((s) => s.trim().toUpperCase()).filter(Boolean);
    try {
      const body = {
        class_code: form.class_code.toUpperCase(),
        name: form.name,
        department: form.department || null,
        description: form.description || null,
        student_codes: isEdit ? [] : codes,
      };
      if (isEdit) {
        await request(`/admin/major-classes/${initial.id}`, { method: 'PUT', body: JSON.stringify(body) });
      } else {
        await request('/admin/major-classes', { method: 'POST', body: JSON.stringify(body) });
      }
      onSaved();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h3>{isEdit ? `Sửa lớp chuyên ngành: ${initial.class_code}` : 'Thêm lớp chuyên ngành mới'}</h3>
          <button type="button" className="btn secondary small-btn" onClick={onClose}>Đóng</button>
        </div>
        <form onSubmit={submit} className="form-grid">
          <div className="field"><label>ID lớp chuyên ngành</label><input value={form.class_code} onChange={(e) => setForm({ ...form, class_code: e.target.value.toUpperCase() })} placeholder="SE1801" required /></div>
          <div className="field"><label>Tên lớp chuyên ngành</label><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Kỹ thuật phần mềm 1801" required /></div>
          <div className="field" style={{ gridColumn: '1 / -1' }}><label>Chuyên ngành / Khoa</label><input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} placeholder="Kỹ thuật phần mềm" /></div>
          <div className="field" style={{ gridColumn: '1 / -1' }}><label>Mô tả</label><input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
          {!isEdit && (
            <div className="field" style={{ gridColumn: '1 / -1' }}>
              <label>Thêm sẵn mã sinh viên (tùy chọn, cách bởi dấu ;)</label>
              <input value={form.student_codes_text} onChange={(e) => setForm({ ...form, student_codes_text: e.target.value.toUpperCase() })} placeholder="SV0001;SV0002;SV0003" />
            </div>
          )}
          <div style={{ gridColumn: '1 / -1' }}>
            <button type="submit" className="btn primary">Lưu lớp chuyên ngành</button>
          </div>
        </form>
      </div>
    </div>
  );
}

function MajorMemberEditModal({ member, majorClasses, currentClassId, onClose, onSaved, onError }) {
  const [form, setForm] = useState({
    full_name: member.full_name || '',
    department: member.department || '',
    gender: member.gender || 'Nam',
    birth_date: member.birth_date || '',
    target_major_class_id: member.target_major_class_id || currentClassId,
  });

  async function submit(e) {
    e.preventDefault();
    try {
      await request(`/admin/major-classes/${currentClassId}/members/${member.user_id}`, {
        method: 'PUT',
        body: JSON.stringify({
          full_name: form.full_name,
          department: form.department || null,
          gender: form.gender,
          birth_date: form.birth_date || null,
          target_major_class_id: Number(form.target_major_class_id),
        }),
      });
      onSaved();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h3>Sửa thành viên: {member.student_code} · {member.full_name}</h3>
          <button type="button" className="btn secondary small-btn" onClick={onClose}>Đóng</button>
        </div>
        <form onSubmit={submit} className="form-grid">
          <div className="field"><label>Họ và tên</label><input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required /></div>
          <div className="field"><label>Chuyên ngành</label><input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} /></div>
          <div className="field">
            <label>Giới tính</label>
            <select value={form.gender} onChange={(e) => setForm({ ...form, gender: e.target.value })}>
              <option value="Nam">Nam</option>
              <option value="Nữ">Nữ</option>
              <option value="Khác">Khác</option>
            </select>
          </div>
          <div className="field"><label>Ngày sinh</label><input type="date" value={form.birth_date} onChange={(e) => setForm({ ...form, birth_date: e.target.value })} /></div>
          <div className="field" style={{ gridColumn: '1 / -1' }}>
            <label>Thuộc lớp chuyên ngành</label>
            <select value={form.target_major_class_id} onChange={(e) => setForm({ ...form, target_major_class_id: Number(e.target.value) })}>
              {majorClasses.map((mc) => (
                <option key={mc.id} value={mc.id}>{mc.class_code} · {mc.name}</option>
              ))}
            </select>
          </div>
          <div style={{ gridColumn: '1 / -1' }}><button type="submit" className="btn primary">Lưu thay đổi</button></div>
        </form>
      </div>
    </div>
  );
}

function CourseFormModal({ initial, onClose, onSaved, onError }) {
  const isEdit = Boolean(initial.course_id);
  const [form, setForm] = useState({
    subject: initial.subject || '',
    subject_code: initial.subject_code || '',
    lecturer_code: initial.lecturer_code || 'GV001',
    class_name: initial.class_name || '',
    semester: initial.semester || '2026-2',
    sessions_required: initial.sessions_required || 12,
    room_type: initial.room_type || 'STANDARD',
    student_codes_text: '',
  });

  async function submit(e) {
    e.preventDefault();
    try {
      if (isEdit) {
        await request(`/admin/courses/${initial.course_id}`, {
          method: 'PUT',
          body: JSON.stringify({
            subject: form.subject,
            subject_code: form.subject_code || null,
            lecturer_code: form.lecturer_code.toUpperCase(),
            class_name: form.class_name,
            sessions_required: Number(form.sessions_required),
            room_type: form.room_type,
          }),
        });
      } else {
        const codes = form.student_codes_text.split(/[;,\s|]+/).map((s) => s.trim().toUpperCase()).filter(Boolean);
        await request('/admin/courses', {
          method: 'POST',
          body: JSON.stringify({
            subject: form.subject,
            subject_code: form.subject_code || null,
            lecturer_code: form.lecturer_code.toUpperCase(),
            class_name: form.class_name,
            semester: form.semester,
            sessions_required: Number(form.sessions_required),
            room_type: form.room_type,
            student_codes: codes,
          }),
        });
      }
      onSaved();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h3>{isEdit ? 'Sửa lớp học phần' : 'Tạo lớp học phần mới'}</h3>
          <button type="button" className="btn secondary small-btn" onClick={onClose}>Đóng</button>
        </div>
        <form onSubmit={submit} className="form-grid">
          <div className="field"><label>Tên môn học</label><input value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} required /></div>
          <div className="field"><label>Mã môn (tùy chọn)</label><input value={form.subject_code} onChange={(e) => setForm({ ...form, subject_code: e.target.value.toUpperCase() })} /></div>
          <div className="field"><label>Mã giảng viên (GV001+)</label><input value={form.lecturer_code} onChange={(e) => setForm({ ...form, lecturer_code: e.target.value.toUpperCase() })} pattern="GV[0-9]{3,}" required /></div>
          <div className="field"><label>ID lớp học</label><input value={form.class_name} onChange={(e) => setForm({ ...form, class_name: e.target.value })} required /></div>
          {!isEdit && <div className="field"><label>Học kỳ</label><input value={form.semester} onChange={(e) => setForm({ ...form, semester: e.target.value })} required /></div>}
          <div className="field"><label>Số buổi học</label><input type="number" min={1} max={90} value={form.sessions_required} onChange={(e) => setForm({ ...form, sessions_required: e.target.value })} required /></div>
          <div className="field">
            <label>Kiểu lớp học</label>
            <select value={form.room_type} onChange={(e) => setForm({ ...form, room_type: e.target.value })}>
              <option value="STANDARD">Phòng thường (STANDARD)</option>
              <option value="LAB">Phòng Lab (LAB)</option>
              <option value="PROJECTOR">Phòng máy chiếu (PROJECTOR)</option>
            </select>
          </div>
          {!isEdit && (
            <div className="field" style={{ gridColumn: '1 / -1' }}>
              <label>Danh sách mã sinh viên (ngăn cách bởi dấu chấm phẩy)</label>
              <input placeholder="SV0001;SV0002;SV0003" value={form.student_codes_text} onChange={(e) => setForm({ ...form, student_codes_text: e.target.value })} />
            </div>
          )}
          <div style={{ gridColumn: '1 / -1' }}>
            <button type="submit" className="btn primary">Lưu học phần</button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function AdminSchedulerPage({ semester, setSemester, onError, onNotice, onScheduleChanged }) {
  const [aiSemester, setAiSemester] = useState(semester || '2027-1');
  const [startDate, setStartDate] = useState(new Date().toISOString().slice(0, 10));
  const [endDate, setEndDate] = useState('');
  const [replace, setReplace] = useState(false);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [aiResult, setAiResult] = useState(null);
  const [schedules, setSchedules] = useState([]);
  const [courses, setCourses] = useState([]);
  const [rooms, setRooms] = useState([]);
  const [manualModal, setManualModal] = useState(null);

  async function loadSchedules(targetSem = semester) {
    try {
      const [sch, co, rm] = await Promise.all([
        request(`/admin/schedules?semester=${encodeURIComponent(targetSem)}`),
        request(`/admin/courses?semester=${encodeURIComponent(targetSem)}`),
        request('/admin/rooms'),
      ]);
      setSchedules(sch);
      setCourses(co);
      setRooms(rm.filter((r) => r.is_active));
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    loadSchedules(semester);
  }, [semester]);

  async function runAiScheduler(e) {
    e.preventDefault();
    if (!file) return onError('Vui lòng chọn file CSV trước');
    if (!aiSemester.trim()) return onError('Vui lòng nhập mã học kỳ');
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const cleanSem = aiSemester.trim();
      const qs = new URLSearchParams({
        semester: cleanSem,
        start_date: startDate,
        replace_semester: String(replace),
      });
      if (endDate) qs.set('end_date', endDate);
      const res = await request(`/admin/schedules/generate?${qs.toString()}`, { method: 'POST', body: fd });
      setAiResult(res);
      setFile(null);
      onNotice(res.message);
      setSemester(cleanSem);
      await loadSchedules(cleanSem);
      onScheduleChanged?.();
    } catch (e) {
      onError(e);
    } finally {
      setBusy(false);
    }
  }

  async function deleteSession(id) {
    if (!window.confirm('Xóa buổi học này?')) return;
    try {
      const res = await request(`/admin/schedules/${id}`, { method: 'DELETE' });
      onNotice(res.message);
      loadSchedules();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <>
      <div className="grid-2">
        <section className="panel">
          <h3>AI Chia lịch tự động từ CSV (3 tháng · Ca 1-4)</h3>
          <p className="muted">
            Model AI đọc file CSV (Môn học, Mã GV, <b>Mã lớp chuyên ngành</b>, Số buổi, Kiểu phòng), tự động lấy toàn bộ sinh viên thuộc lớp chuyên ngành đó để xếp lịch không trùng,
            phân bổ phòng từ <b>P001+</b>, 4 ca/ngày (2h/ca), Thứ 2 – Thứ 7 (nghỉ Chủ nhật).
          </p>
          <form onSubmit={runAiScheduler} className="field" style={{ gap: 11 }}>
            <div className="grid-3">
              <div className="field">
                <label>Mã học kỳ (nhập kỳ mới tự do)</label>
                <input
                  value={aiSemester}
                  onChange={(e) => setAiSemester(e.target.value)}
                  placeholder="VD: 2027-1 hoặc SPRING2027"
                  required
                />
              </div>
              <div className="field">
                <label>Ngày bắt đầu kỳ</label>
                <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} required />
              </div>
              <div className="field">
                <label>Ngày kết thúc (mặc định +3 tháng)</label>
                <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
              </div>
            </div>

            <label className="dropzone">
              <Upload size={26} />
              <b>{file ? file.name : 'Chọn file CSV dữ liệu xếp lịch'}</b>
              <small>Hỗ trợ UTF-8 · Tối đa 2 MB</small>
              <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0])} />
            </label>

            <div className="hint">
              <b>Các cột CSV mới:</b> Môn học (<code>subject</code>), Mã giảng viên (<code>lecturer_code</code>: GV001), Mã lớp chuyên ngành (<code>major_class_code</code> / <code>class_name</code>: SE1801), Số buổi học (<code>sessions</code>), Kiểu lớp học (<code>room_type</code>: STANDARD / LAB / PROJECTOR hoặc Phòng thường / Phòng lab / Phòng máy chiếu).
            </div>

            <label className="inline" style={{ fontSize: 12 }}>
              <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} style={{ width: 'auto' }} />
              Ghi đè lịch học kỳ này (chỉ cho phép khi chưa có dữ liệu điểm danh)
            </label>

            <button type="submit" className="btn primary" disabled={busy}>
              {busy ? 'AI đang tối ưu lịch học...' : 'Chạy AI Xếp lịch tự động'}
            </button>
          </form>

          {aiResult && (
            <div className="toast success-toast">
              <b>{aiResult.message}</b>
              <div style={{ fontSize: 11, marginTop: 6 }}>
                Thời gian: {formatViDate(aiResult.start_date)} – {formatViDate(aiResult.end_date)} · Chế độ AI từng lớp:
                {Object.entries(aiResult.modes || {}).map(([name, mode]) => (
                  <div key={name}>• {name}: <b>{mode === 'ZIGZAG' ? 'Zic-zắc cách ngày' : 'Liên tiếp mật độ cao'}</b></div>
                ))}
              </div>
            </div>
          )}
        </section>

        <section className="panel">
          <div className="panel-head">
            <div>
              <h3>Thêm / Sửa lịch thủ công</h3>
              <p className="muted" style={{ marginBottom: 0 }}>Xử lý phát sinh, thêm buổi học hoặc điều chỉnh phòng/ca trực tiếp</p>
            </div>
            <button
              type="button"
              className="btn primary small-btn"
              disabled={!courses.length}
              onClick={() => setManualModal({ course_id: courses[0]?.course_id, session_date: startDate, shift: 1, room: rooms[0]?.room_code || 'P001', session_type: 'REGULAR', note: '' })}
            >
              <CalendarPlus size={14} /> Thêm buổi thủ công
            </button>
          </div>
          {courses.length === 0 ? (
            <p className="muted">Chưa có lớp học phần trong kỳ {semester}. Hãy chạy CSV hoặc tạo lớp học phần trước.</p>
          ) : (
            <div className="table-wrap" style={{ maxHeight: 420 }}>
              <table>
                <thead>
                  <tr><th>Ngày & Ca</th><th>Môn & Lớp</th><th>Phòng</th><th>Trạng thái</th><th></th></tr>
                </thead>
                <tbody>
                  {schedules.slice(0, 60).map((s) => (
                    <tr key={s.schedule_id}>
                      <td>
                        <b>{formatViDate(s.session_date)}</b>
                        <span className="cell-sub">Ca {s.shift} ({s.start_time}-{s.end_time})</span>
                      </td>
                      <td>
                        <b>{s.subject}</b>
                        <span className="cell-sub">{s.class_name} · Buổi {s.session_no}</span>
                      </td>
                      <td><span className="pill orange">{s.room}</span></td>
                      <td><span className={`pill ${s.session_status === 'CANCELLED' ? 'red' : 'green'}`}>{s.session_status}</span></td>
                      <td className="inline">
                        <button type="button" className="btn secondary small-btn" onClick={() => setManualModal(s)}><Edit3 size={12} /></button>
                        <button type="button" className="btn danger small-btn" onClick={() => deleteSession(s.schedule_id)}><Trash2 size={12} /></button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>

      {manualModal && (
        <ManualScheduleModal
          initial={manualModal}
          courses={courses}
          rooms={rooms}
          onClose={() => setManualModal(null)}
          onSaved={() => {
            setManualModal(null);
            onNotice('Đã cập nhật lịch học');
            loadSchedules();
            onScheduleChanged?.();
          }}
          onError={onError}
        />
      )}
    </>
  );
}

function ManualScheduleModal({ initial, courses, rooms, onClose, onSaved, onError }) {
  const isEdit = Boolean(initial.schedule_id);
  const [form, setForm] = useState({
    course_id: initial.course_id || courses[0]?.course_id || '',
    session_date: initial.session_date || new Date().toISOString().slice(0, 10),
    shift: initial.shift || 1,
    room: initial.room || rooms[0]?.room_code || 'P001',
    session_type: initial.session_type || 'REGULAR',
    session_status: initial.session_status || 'SCHEDULED',
    note: initial.note || '',
  });

  async function submit(e) {
    e.preventDefault();
    try {
      if (isEdit) {
        await request(`/admin/schedules/${initial.schedule_id}`, {
          method: 'PUT',
          body: JSON.stringify({
            session_date: form.session_date,
            shift: Number(form.shift),
            room: form.room,
            session_type: form.session_type,
            session_status: form.session_status,
            note: form.note || null,
          }),
        });
      } else {
        await request('/admin/schedules', {
          method: 'POST',
          body: JSON.stringify({
            course_id: Number(form.course_id),
            session_date: form.session_date,
            shift: Number(form.shift),
            room: form.room,
            session_type: form.session_type,
            note: form.note || null,
          }),
        });
      }
      onSaved();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="panel-head">
          <h3>{isEdit ? `Chỉnh sửa buổi #${initial.session_no}` : 'Thêm buổi học thủ công'}</h3>
          <button type="button" className="btn secondary small-btn" onClick={onClose}>Đóng</button>
        </div>
        <form onSubmit={submit} className="form-grid">
          {!isEdit && (
            <div className="field" style={{ gridColumn: '1 / -1' }}>
              <label>Lớp học phần</label>
              <select value={form.course_id} onChange={(e) => setForm({ ...form, course_id: e.target.value })}>
                {courses.map((c) => <option key={c.course_id} value={c.course_id}>{c.subject} ({c.class_name})</option>)}
              </select>
            </div>
          )}
          <div className="field"><label>Ngày học (Thứ 2 - Thứ 7)</label><input type="date" value={form.session_date} onChange={(e) => setForm({ ...form, session_date: e.target.value })} required /></div>
          <div className="field">
            <label>Ca học (2 giờ)</label>
            <select value={form.shift} onChange={(e) => setForm({ ...form, shift: Number(e.target.value) })}>
              {SHIFTS.map((sh) => <option key={sh.id} value={sh.id}>{sh.label}</option>)}
            </select>
          </div>
          <div className="field">
            <label>Phòng học</label>
            <select value={form.room} onChange={(e) => setForm({ ...form, room: e.target.value })}>
              {rooms.map((r) => <option key={r.room_code} value={r.room_code}>{r.room_code} ({r.room_type})</option>)}
            </select>
          </div>
          <div className="field">
            <label>Loại buổi</label>
            <select value={form.session_type} onChange={(e) => setForm({ ...form, session_type: e.target.value })}>
              <option value="REGULAR">Chính khóa (REGULAR)</option>
              <option value="MAKEUP">Học bù (MAKEUP)</option>
            </select>
          </div>
          {isEdit && (
            <div className="field">
              <label>Trạng thái</label>
              <select value={form.session_status} onChange={(e) => setForm({ ...form, session_status: e.target.value })}>
                <option value="SCHEDULED">SCHEDULED</option>
                <option value="OPEN">OPEN</option>
                <option value="COMPLETED">COMPLETED</option>
                <option value="CANCELLED">CANCELLED</option>
                <option value="RESCHEDULED">RESCHEDULED</option>
              </select>
            </div>
          )}
          <div className="field" style={{ gridColumn: '1 / -1' }}><label>Ghi chú</label><input value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /></div>
          <div style={{ gridColumn: '1 / -1' }}><button type="submit" className="btn primary">Lưu buổi học (kiểm tra trùng tự động)</button></div>
        </form>
      </div>
    </div>
  );
}
