import { useEffect, useState } from 'react';
import { Bell, CheckCircle2, KeyRound, LifeBuoy, Send } from 'lucide-react';
import { request } from '../services/api';
import FacePoseEnrollment from './FacePoseEnrollment';

export function NotificationCenter({ onError, onChanged }) {
  const [data, setData] = useState({ unread_count: 0, items: [] });

  async function load() {
    try {
      const res = await request('/notifications/me');
      setData(res);
      onChanged?.(res.unread_count);
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function mark(id) {
    try {
      await request(`/notifications/${id}/read`, { method: 'POST' });
      await load();
    } catch (e) {
      onError(e);
    }
  }

  async function markAll() {
    try {
      await request('/notifications/read-all', { method: 'POST' });
      await load();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <div>
          <h3><Bell size={18} style={{ verticalAlign: 'middle', marginRight: 6 }} />Thông báo hệ thống</h3>
          <p className="muted" style={{ marginBottom: 0 }}>{data.unread_count} thông báo chưa đọc</p>
        </div>
        <button type="button" className="btn secondary" onClick={markAll}>Đánh dấu đã đọc tất cả</button>
      </div>
      {data.items.length === 0 ? (
        <p className="muted">Chưa có thông báo nào.</p>
      ) : (
        data.items.map((item) => (
          <article className="notification-row" key={item.id} style={{ opacity: item.is_read ? 0.72 : 1 }}>
            <div>
              <b>{item.title} {!item.is_read && <span className="pill orange" style={{ marginLeft: 6 }}>Mới</span>}</b>
              <p>{item.message}</p>
              <small>{new Date(item.created_at).toLocaleString('vi-VN')} · {item.category}</small>
            </div>
            {!item.is_read && (
              <button type="button" className="text-button" onClick={() => mark(item.id)}>Đã đọc</button>
            )}
          </article>
        ))
      )}
    </section>
  );
}

export function ProfileView({ user, onUserUpdated, onError, onNotice, faceEnrolled, onFaceEnroll, busy }) {
  const [profile, setProfile] = useState({});
  const [saving, setSaving] = useState(false);
  const [pw, setPw] = useState({ current_password: '', new_password: '' });
  const [pwBusy, setPwBusy] = useState(false);

  async function load() {
    try {
      const mine = await request('/profile/me');
      setProfile(mine);
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, []);

  const value = {
    full_name: user.full_name || '',
    student_code: user.student_code || '',
    lecturer_code: user.lecturer_code || '',
    department: '',
    faculty: '',
    class_name: '',
    major_class_code: '',
    major_class_name: '',
    birth_date: '',
    gender: 'Nam',
    ...profile,
  };

  async function saveProfile(e) {
    e.preventDefault();
    setSaving(true);
    try {
      const body = {
        full_name: value.full_name,
        department: value.department,
        gender: value.gender,
        birth_date: value.birth_date,
        class_name: user.role === 'STUDENT' ? (value.major_class_code || value.class_name || null) : null,
        major_class_code: user.role === 'STUDENT' ? (value.major_class_code || null) : null,
        major_class_name: user.role === 'STUDENT' ? (value.major_class_name || null) : null,
        faculty: user.role === 'LECTURER' ? (value.faculty || null) : null,
        student_code: user.role === 'STUDENT' ? value.student_code : null,
        lecturer_code: user.role === 'LECTURER' ? value.lecturer_code : null,
      };
      const updated = await request('/profile/me', { method: 'PUT', body: JSON.stringify(body) });
      setProfile(updated);
      onUserUpdated?.({ ...user, full_name: value.full_name });
      onNotice?.('Đã cập nhật thông tin hồ sơ');
    } catch (e) {
      onError(e);
    } finally {
      setSaving(false);
    }
  }

  async function changePassword(e) {
    e.preventDefault();
    setPwBusy(true);
    try {
      const res = await request('/auth/change-password', { method: 'POST', body: JSON.stringify(pw) });
      setPw({ current_password: '', new_password: '' });
      onNotice?.(res.message);
    } catch (e) {
      onError(e);
    } finally {
      setPwBusy(false);
    }
  }

  return (
    <>
      <div className="grid-2">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h3>Hồ sơ cá nhân</h3>
              <p className="muted" style={{ marginBottom: 0 }}>Gmail đăng nhập: <b>{user.email}</b></p>
            </div>
            <span className="status ok"><CheckCircle2 size={13} /> Đã phê duyệt</span>
          </div>

          {user.role === 'ADMIN' ? (
            <p className="muted">Tài khoản Quản trị viên có toàn quyền quản lý hệ thống.</p>
          ) : (
            <form onSubmit={saveProfile} className="form-grid">
              <div className="field">
                <label>Họ và tên</label>
                <input value={value.full_name} onChange={(e) => setProfile({ ...value, full_name: e.target.value })} required />
              </div>
              <div className="field">
                <label>{user.role === 'STUDENT' ? 'Mã số sinh viên (SV0001+)' : 'Mã số giảng viên (GV001+)'}</label>
                <input
                  value={user.role === 'STUDENT' ? value.student_code : value.lecturer_code}
                  disabled
                />
              </div>
              <div className="field">
                <label>{user.role === 'STUDENT' ? 'Ngành học' : 'Bộ môn giảng dạy'}</label>
                <input value={value.department || ''} onChange={(e) => setProfile({ ...value, department: e.target.value })} required />
              </div>
              <div className="field">
                <label>Giới tính</label>
                <select value={value.gender || 'Nam'} onChange={(e) => setProfile({ ...value, gender: e.target.value })}>
                  <option value="Nam">Nam</option>
                  <option value="Nữ">Nữ</option>
                  <option value="Khác">Khác</option>
                </select>
              </div>
              <div className="field">
                <label>Ngày sinh</label>
                <input type="date" value={value.birth_date || ''} onChange={(e) => setProfile({ ...value, birth_date: e.target.value })} required />
              </div>
              {user.role === 'STUDENT' ? (
                <>
                  <div className="field">
                    <label>ID lớp chuyên ngành</label>
                    <input value={value.major_class_code || value.class_name || ''} onChange={(e) => setProfile({ ...value, major_class_code: e.target.value.toUpperCase(), class_name: e.target.value.toUpperCase() })} placeholder="VD: SE1801" />
                  </div>
                  <div className="field">
                    <label>Tên lớp chuyên ngành</label>
                    <input value={value.major_class_name || ''} onChange={(e) => setProfile({ ...value, major_class_name: e.target.value })} placeholder="VD: Kỹ thuật phần mềm 1801" />
                  </div>
                </>
              ) : (
                <div className="field">
                  <label>Khoa</label>
                  <input value={value.faculty || ''} onChange={(e) => setProfile({ ...value, faculty: e.target.value })} placeholder="VD: Công nghệ thông tin" />
                </div>
              )}
              <div style={{ gridColumn: '1 / -1' }}>
                <button type="submit" className="btn primary" disabled={saving}>
                  {saving ? 'Đang lưu...' : 'Cập nhật hồ sơ'}
                </button>
              </div>
            </form>
          )}
        </section>

        <section className="panel">
          <h3><KeyRound size={17} style={{ verticalAlign: 'middle', marginRight: 6 }} />Đổi mật khẩu</h3>
          <p className="muted">Bảo mật tài khoản đăng nhập bằng Gmail của bạn.</p>
          <form onSubmit={changePassword} className="field" style={{ gap: 12 }}>
            <div className="field">
              <label>Mật khẩu hiện tại</label>
              <input type="password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required />
            </div>
            <div className="field">
              <label>Mật khẩu mới (ít nhất 6 ký tự)</label>
              <input type="password" minLength={6} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required />
            </div>
            <button type="submit" className="btn dark" disabled={pwBusy}>
              {pwBusy ? 'Đang xử lý...' : 'Đổi mật khẩu'}
            </button>
          </form>
        </section>
      </div>

      {['STUDENT', 'LECTURER'].includes(user.role) && (
        <section className="panel">
          <FacePoseEnrollment enrolled={faceEnrolled} onSubmit={onFaceEnroll} busy={busy} />
        </section>
      )}
    </>
  );
}

export function IssuesView({ role, onError, onNotice }) {
  const [issues, setIssues] = useState([]);
  const [form, setForm] = useState({ title: '', category: 'OTHER', priority: 'MEDIUM', description: '' });
  const [editing, setEditing] = useState(null);
  const [reply, setReply] = useState({ status: 'RESOLVED', admin_response: '' });

  async function load() {
    try {
      setIssues(await request('/issues'));
    } catch (e) {
      onError(e);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function submitIssue(e) {
    e.preventDefault();
    try {
      const res = await request('/issues', { method: 'POST', body: JSON.stringify(form) });
      setForm({ title: '', category: 'OTHER', priority: 'MEDIUM', description: '' });
      onNotice?.(res.message);
      await load();
    } catch (e) {
      onError(e);
    }
  }

  async function saveAdminReply(e) {
    e.preventDefault();
    try {
      const res = await request(`/issues/${editing.id}`, { method: 'PATCH', body: JSON.stringify(reply) });
      setEditing(null);
      onNotice?.(res.message);
      await load();
    } catch (e) {
      onError(e);
    }
  }

  return (
    <>
      {role !== 'ADMIN' && (
        <section className="panel narrow">
          <h3><LifeBuoy size={18} style={{ verticalAlign: 'middle', marginRight: 6 }} />Báo cáo sự cố / Hỗ trợ nền tảng</h3>
          <p className="muted">Gửi phản hồi về lỗi lịch học, điểm danh, Face ID hoặc tài khoản trực tiếp tới Admin.</p>
          <form onSubmit={submitIssue} className="form-grid">
            <div className="field" style={{ gridColumn: '1 / -1' }}>
              <label>Tiêu đề vấn đề</label>
              <input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="VD: Lỗi nhận diện khuôn mặt / sai lớp học" required />
            </div>
            <div className="field">
              <label>Danh mục</label>
              <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                <option value="FACE_ID">Nhận diện khuôn mặt</option>
                <option value="ATTENDANCE">Điểm danh</option>
                <option value="SCHEDULE">Lịch học / Xếp lịch</option>
                <option value="GRADE">Bảng điểm</option>
                <option value="ACCOUNT">Tài khoản</option>
                <option value="OTHER">Khác</option>
              </select>
            </div>
            <div className="field">
              <label>Mức độ ưu tiên</label>
              <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                <option value="LOW">Thấp</option>
                <option value="MEDIUM">Trung bình</option>
                <option value="HIGH">Cao / Khẩn cấp</option>
              </select>
            </div>
            <div className="field" style={{ gridColumn: '1 / -1' }}>
              <label>Mô tả chi tiết</label>
              <textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required />
            </div>
            <div style={{ gridColumn: '1 / -1' }}>
              <button type="submit" className="btn primary"><Send size={14} /> Gửi tới Admin</button>
            </div>
          </form>
        </section>
      )}

      <section className="panel">
        <div className="panel-head">
          <div>
            <h3>{role === 'ADMIN' ? 'Quản lý các vấn đề trên nền tảng' : 'Lịch sử phản ánh của bạn'}</h3>
            <p className="muted" style={{ marginBottom: 0 }}>Theo dõi tiến độ xử lý sự cố</p>
          </div>
          <button type="button" className="btn secondary small-btn" onClick={load}>Làm mới</button>
        </div>
        {issues.length === 0 ? (
          <p className="muted">Không có vấn đề nào được ghi nhận.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Tiêu đề & Mô tả</th>
                  {role === 'ADMIN' && <th>Người gửi</th>}
                  <th>Danh mục</th>
                  <th>Ưu tiên</th>
                  <th>Trạng thái</th>
                  <th>Phản hồi Admin</th>
                  {role === 'ADMIN' && <th></th>}
                </tr>
              </thead>
              <tbody>
                {issues.map((it) => (
                  <tr key={it.id}>
                    <td style={{ whiteSpace: 'normal', minWidth: 220 }}>
                      <b>{it.title}</b>
                      <div className="cell-sub">{it.description}</div>
                    </td>
                    {role === 'ADMIN' && (
                      <td>
                        <b>{it.reporter_name}</b>
                        <span className="cell-sub">{it.reporter_role} · {it.reporter_email}</span>
                      </td>
                    )}
                    <td><span className="pill orange">{it.category}</span></td>
                    <td><span className={`pill ${it.priority === 'HIGH' ? 'red' : 'yellow'}`}>{it.priority}</span></td>
                    <td>
                      <span className={`pill ${it.status === 'RESOLVED' || it.status === 'CLOSED' ? 'green' : it.status === 'IN_PROGRESS' ? 'blue' : 'yellow'}`}>
                        {it.status}
                      </span>
                    </td>
                    <td style={{ whiteSpace: 'normal', minWidth: 180 }}>{it.admin_response || '—'}</td>
                    {role === 'ADMIN' && (
                      <td>
                        <button
                          type="button"
                          className="btn primary small-btn"
                          onClick={() => {
                            setEditing(it);
                            setReply({ status: it.status === 'OPEN' ? 'IN_PROGRESS' : 'RESOLVED', admin_response: it.admin_response || '' });
                          }}
                        >
                          Xử lý
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {editing && (
        <div className="modal-backdrop" onClick={() => setEditing(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>Xử lý vấn đề: {editing.title}</h3>
            <p className="muted">{editing.description}</p>
            <form onSubmit={saveAdminReply} className="field" style={{ gap: 12 }}>
              <div className="field">
                <label>Trạng thái mới</label>
                <select value={reply.status} onChange={(e) => setReply({ ...reply, status: e.target.value })}>
                  <option value="OPEN">OPEN</option>
                  <option value="IN_PROGRESS">IN_PROGRESS</option>
                  <option value="RESOLVED">RESOLVED</option>
                  <option value="CLOSED">CLOSED</option>
                </select>
              </div>
              <div className="field">
                <label>Nội dung phản hồi tới người dùng</label>
                <textarea rows={3} value={reply.admin_response} onChange={(e) => setReply({ ...reply, admin_response: e.target.value })} required />
              </div>
              <div className="inline" style={{ justifyContent: 'flex-end' }}>
                <button type="button" className="btn secondary" onClick={() => setEditing(null)}>Hủy</button>
                <button type="submit" className="btn primary">Lưu & Thông báo</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
