import { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Award,
  Bell,
  BookOpen,
  CalendarDays,
  Camera,
  FileCheck2,
  GraduationCap,
  LayoutDashboard,
  LifeBuoy,
  LogOut,
  RefreshCw,
  Search,
  Upload,
  UserRound,
  Users,
} from 'lucide-react';
import { request, setToken } from './services/api';
import './style.css';
import { NotificationCenter, ProfileView, IssuesView } from './components/SharedViews';
import { AdminEducationPage, AdminOverview, AdminSchedulerPage, AdminUsersPage } from './pages/AdminPortal';
import {
  LecturerCoursesPage,
  LecturerOverview,
  LecturerRequestsPage,
  LecturerStudentSearchPage,
} from './pages/LecturerPortal';
import {
  StudentAttendancePage,
  StudentCoursesPage,
  StudentGradesPage,
  StudentOverview,
  StudentScheduleAndExamsPage,
} from './pages/StudentPortal';

function App() {
  const [user, setUser] = useState(null);
  const [page, setPage] = useState('overview');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  const [login, setLogin] = useState({ email: '', password: '' });
  const [registerMode, setRegisterMode] = useState(false);
  const [reg, setReg] = useState({
    full_name: '',
    email: '',
    role: 'STUDENT',
    student_code: '',
    lecturer_code: '',
    department: '',
    major_class_code: '',
    major_class_name: '',
    gender: 'Nam',
    birth_date: '',
    password: '',
  });
  const [publicMajorClasses, setPublicMajorClasses] = useState([]);

  const [semester, setSemester] = useState('2026-2');
  const [didInitSemester, setDidInitSemester] = useState(false);
  const [semesters, setSemesters] = useState([]);
  const [schedule, setSchedule] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [faceEnrolled, setFaceEnrolled] = useState(false);

  // Deep navigation state for Lecturer/Student clicking into a specific course/session
  const [focusCourseId, setFocusCourseId] = useState(null);
  const [focusScheduleId, setFocusScheduleId] = useState(null);

  const flashError = (e) => {
    setError(e?.message || String(e));
    setTimeout(() => setError(''), 7000);
  };

  const flashNotice = (msg) => {
    setNotice(msg);
    setTimeout(() => setNotice(''), 5000);
  };

  async function loadMe() {
    try {
      const u = await request('/auth/me');
      setUser(u);
      setFaceEnrolled(Boolean(u.face_enrolled));
    } catch {
      setToken(null);
    }
  }

  useEffect(() => {
    if (localStorage.getItem('fpc_token')) loadMe();
    request('/auth/major-classes').then(setPublicMajorClasses).catch(() => {});
  }, []);

  async function loadWorkspace(activeSem = semester, isInitial = false) {
    if (!user) return;
    try {
      const [sems, sch, notif] = await Promise.all([
        request('/schedules/semesters'),
        request(`/schedules/me?semester=${encodeURIComponent(activeSem)}`),
        request('/notifications/me'),
      ]);
      setSemesters(sems);
      if (isInitial) {
        const currentActive = sems.find((s) => s.is_active);
        if (currentActive && currentActive.code !== activeSem) {
          setSemester(currentActive.code);
        }
        setDidInitSemester(true);
      }
      setSchedule(sch);
      setUnreadCount(notif.unread_count || 0);
      if (user.role !== 'ADMIN') {
        const fs = await request('/face/status');
        setFaceEnrolled(Boolean(fs.enrolled));
      }
    } catch (e) {
      flashError(e);
    }
  }

  useEffect(() => {
    if (!user) {
      setDidInitSemester(false);
      return;
    }
    loadWorkspace(semester, !didInitSemester);
  }, [user, semester]);

  async function signIn(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const d = await request('/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email: login.email.trim(), password: login.password }),
      });
      setToken(d.access_token);
      setUser(d.user);
      setFaceEnrolled(Boolean(d.user?.face_enrolled));
      setPage('overview');
    } catch (e) {
      flashError(e);
    } finally {
      setBusy(false);
    }
  }

  async function submitRegister(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const d = await request('/auth/register-request', {
        method: 'POST',
        body: JSON.stringify({
          ...reg,
          student_code: reg.role === 'STUDENT' ? reg.student_code.toUpperCase() : null,
          lecturer_code: reg.role === 'LECTURER' ? reg.lecturer_code.toUpperCase() : null,
          major_class_code: reg.role === 'STUDENT' && reg.major_class_code ? reg.major_class_code.toUpperCase() : null,
          major_class_name: reg.role === 'STUDENT' && reg.major_class_name ? reg.major_class_name : null,
        }),
      });
      flashNotice(d.message);
      setRegisterMode(false);
      setReg({
        full_name: '',
        email: '',
        role: 'STUDENT',
        student_code: '',
        lecturer_code: '',
        department: '',
        major_class_code: '',
        major_class_name: '',
        gender: 'Nam',
        birth_date: '',
        password: '',
      });
    } catch (e) {
      flashError(e);
    } finally {
      setBusy(false);
    }
  }

  async function saveFaceEnrollment(images) {
    setBusy(true);
    try {
      const d = await request('/face/enroll', {
        method: 'POST',
        body: JSON.stringify({ images_base64: images }),
      });
      setFaceEnrolled(true);
      setUser((prev) => (prev ? { ...prev, face_enrolled: true } : prev));
      flashNotice(d.message);
    } catch (e) {
      flashError(e);
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    setToken(null);
    setUser(null);
    setSchedule([]);
    setPage('overview');
  }

  if (!user) {
    return (
      <div className="login-page">
        <div className="login-card">
          <div className="brand-mark">FC</div>
          <div className="eyebrow">FPT SMART CAMPUS PLATFORM</div>
          <h1>FPT_Cam <span>AI</span></h1>
          <p className="muted">
            {registerMode
              ? 'Đăng ký tài khoản Sinh viên / Giảng viên (Admin sẽ phê duyệt)'
              : 'Đăng nhập bằng Gmail hoặc tài khoản đã đăng ký'}
          </p>

          {!registerMode ? (
            <form onSubmit={signIn}>
              <div className="field">
                <label>Gmail / Tên đăng nhập</label>
                <input
                  value={login.email}
                  onChange={(e) => setLogin({ ...login, email: e.target.value })}
                  placeholder="vd: sinhvien@gmail.com"
                  required
                />
              </div>
              <div className="field">
                <label>Mật khẩu</label>
                <input
                  type="password"
                  value={login.password}
                  onChange={(e) => setLogin({ ...login, password: e.target.value })}
                  placeholder="Nhập mật khẩu"
                  required
                />
              </div>
              <button type="submit" className="btn primary full" disabled={busy}>
                {busy ? 'Đang đăng nhập...' : 'Đăng nhập hệ thống'}
              </button>
            </form>
          ) : (
            <form onSubmit={submitRegister} className="form-grid">
              <div className="field" style={{ gridColumn: '1 / -1' }}>
                <label>Họ và tên</label>
                <input value={reg.full_name} onChange={(e) => setReg({ ...reg, full_name: e.target.value })} placeholder="Nguyễn Văn A" required />
              </div>
              <div className="field" style={{ gridColumn: '1 / -1' }}>
                <label>Gmail</label>
                <input type="email" value={reg.email} onChange={(e) => setReg({ ...reg, email: e.target.value })} placeholder="nguyenvana@gmail.com" required />
              </div>
              <div className="field">
                <label>Vai trò</label>
                <select value={reg.role} onChange={(e) => setReg({ ...reg, role: e.target.value, student_code: '', lecturer_code: '' })}>
                  <option value="STUDENT">Sinh viên</option>
                  <option value="LECTURER">Giảng viên</option>
                </select>
              </div>
              {reg.role === 'STUDENT' ? (
                <div className="field">
                  <label>Mã số sinh viên (SV0001+)</label>
                  <input value={reg.student_code} onChange={(e) => setReg({ ...reg, student_code: e.target.value.toUpperCase() })} placeholder="SV0001" pattern="SV[0-9]{4,}" required />
                </div>
              ) : (
                <div className="field">
                  <label>Mã số giảng viên (GV001+)</label>
                  <input value={reg.lecturer_code} onChange={(e) => setReg({ ...reg, lecturer_code: e.target.value.toUpperCase() })} placeholder="GV001" pattern="GV[0-9]{3,}" required />
                </div>
              )}
              <div className="field">
                <label>{reg.role === 'STUDENT' ? 'Ngành học' : 'Bộ môn'}</label>
                <input value={reg.department} onChange={(e) => setReg({ ...reg, department: e.target.value })} placeholder="Kỹ thuật phần mềm" required />
              </div>
              {reg.role === 'STUDENT' && (
                <>
                  {publicMajorClasses.length > 0 && (
                    <div className="field" style={{ gridColumn: '1 / -1' }}>
                      <label>Chọn nhanh lớp chuyên ngành có sẵn (tùy chọn)</label>
                      <select
                        value={publicMajorClasses.some((mc) => mc.class_code === reg.major_class_code) ? reg.major_class_code : ''}
                        onChange={(e) => {
                          const found = publicMajorClasses.find((mc) => mc.class_code === e.target.value);
                          if (found) {
                            setReg({
                              ...reg,
                              major_class_code: found.class_code,
                              major_class_name: found.name,
                              department: found.department || reg.department,
                            });
                          }
                        }}
                      >
                        <option value="">-- Chọn lớp chuyên ngành hoặc nhập bên dưới --</option>
                        {publicMajorClasses.map((mc) => (
                          <option key={mc.id} value={mc.class_code}>{mc.class_code} · {mc.name}</option>
                        ))}
                      </select>
                    </div>
                  )}
                  <div className="field">
                    <label>ID lớp chuyên ngành</label>
                    <input value={reg.major_class_code} onChange={(e) => setReg({ ...reg, major_class_code: e.target.value.toUpperCase() })} placeholder="VD: SE1801" required />
                  </div>
                  <div className="field">
                    <label>Tên lớp chuyên ngành</label>
                    <input value={reg.major_class_name} onChange={(e) => setReg({ ...reg, major_class_name: e.target.value })} placeholder="VD: Kỹ thuật phần mềm 1801" required />
                  </div>
                </>
              )}
              <div className="field">
                <label>Giới tính</label>
                <select value={reg.gender} onChange={(e) => setReg({ ...reg, gender: e.target.value })}>
                  <option value="Nam">Nam</option>
                  <option value="Nữ">Nữ</option>
                  <option value="Khác">Khác</option>
                </select>
              </div>
              <div className="field">
                <label>Ngày sinh</label>
                <input type="date" value={reg.birth_date} onChange={(e) => setReg({ ...reg, birth_date: e.target.value })} required />
              </div>
              <div className="field">
                <label>Mật khẩu (≥ 6 ký tự)</label>
                <input type="password" minLength={6} value={reg.password} onChange={(e) => setReg({ ...reg, password: e.target.value })} required />
              </div>
              <div style={{ gridColumn: '1 / -1' }}>
                <button type="submit" className="btn primary full" disabled={busy}>
                  {busy ? 'Đang gửi...' : 'Gửi đăng ký (Chờ Admin duyệt)'}
                </button>
              </div>
            </form>
          )}

          <p className="login-foot">
            <button type="button" className="text-button" onClick={() => setRegisterMode(!registerMode)}>
              {registerMode ? '← Đã có tài khoản? Quay lại đăng nhập' : 'Chưa có tài khoản? Đăng ký ngay'}
            </button>
          </p>

          {error && <div className="toast">{error}</div>}
          {notice && <div className="toast success-toast">{notice}</div>}
        </div>
      </div>
    );
  }

  const navByRole = {
    ADMIN: [
      { id: 'overview', label: 'Tổng quan hệ thống', icon: LayoutDashboard },
      { id: 'admin', label: 'Tài khoản & Phê duyệt', icon: Users },
      { id: 'education', label: 'Môn học, Lớp & Phòng P001+', icon: GraduationCap },
      { id: 'scheduler', label: 'AI Xếp lịch & Lịch thủ công', icon: Upload },
      { id: 'issues', label: 'Vấn đề nền tảng', icon: LifeBuoy },
      { id: 'notifications', label: 'Thông báo', icon: Bell, badge: unreadCount },
    ],
    LECTURER: [
      { id: 'overview', label: 'Trang chủ · Lịch dạy', icon: LayoutDashboard },
      { id: 'courses', label: 'Lớp của tôi', icon: BookOpen },
      { id: 'search', label: 'Tìm kiếm sinh viên', icon: Search },
      { id: 'requests', label: 'Duyệt đơn sinh viên', icon: FileCheck2 },
      { id: 'profile', label: 'Hồ sơ & Face ID', icon: UserRound },
      { id: 'issues', label: 'Báo cáo sự cố', icon: LifeBuoy },
      { id: 'notifications', label: 'Thông báo', icon: Bell, badge: unreadCount },
    ],
    STUDENT: [
      { id: 'overview', label: 'Trang chủ · Lịch học', icon: LayoutDashboard },
      { id: 'courses', label: 'Môn học của tôi', icon: BookOpen },
      { id: 'attendance', label: 'Theo dõi điểm danh & Đơn từ', icon: Camera },
      { id: 'grades', label: 'Bảng điểm', icon: Award },
      { id: 'schedule', label: 'Lịch học & Lịch thi', icon: CalendarDays },
      { id: 'profile', label: 'Hồ sơ & Face ID', icon: UserRound },
      { id: 'issues', label: 'Báo cáo sự cố', icon: LifeBuoy },
      { id: 'notifications', label: 'Thông báo', icon: Bell, badge: unreadCount },
    ],
  };

  const nav = navByRole[user.role] || [];
  const activeNav = nav.find((n) => n.id === page);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="logo">
          <div className="brand-mark small">FC</div>
          <div>
            <b>FPT_Cam <span>AI</span></b>
            <small>SMART CAMPUS</small>
          </div>
        </div>
        <div className="side-label">WORKSPACE · {user.role}</div>
        {nav.map((n) => (
          <button
            key={n.id}
            type="button"
            className={`nav-item ${page === n.id ? 'active' : ''}`}
            onClick={() => {
              if (n.id !== 'courses') {
                setFocusCourseId(null);
                setFocusScheduleId(null);
              }
              setPage(n.id);
            }}
          >
            <span className="nav-item-left"><n.icon size={17} /> {n.label}</span>
            {n.badge > 0 && <span className="nav-badge">{n.badge}</span>}
          </button>
        ))}

        <div className="sidebar-bottom">
          <div className="profile-chip">
            <div className="avatar">{user.full_name?.[0] || 'U'}</div>
            <div style={{ minWidth: 0 }}>
              <b style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{user.full_name}</b>
              <small>{user.student_code || user.lecturer_code || user.role}</small>
            </div>
          </div>
          <button type="button" className="nav-item" onClick={logout}>
            <span className="nav-item-left"><LogOut size={17} /> Đăng xuất</span>
          </button>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <div className="eyebrow">FPT_Cam AI / {user.role}</div>
            <h2>{activeNav?.label || 'Bảng điều khiển'}</h2>
          </div>
          <div className="top-actions">
            <div className="inline">
              <span style={{ fontSize: 11, fontWeight: 700, color: '#6b7280' }}>Học kỳ:</span>
              {semesters.length > 0 ? (
                <select className="compact" value={semester} onChange={(e) => setSemester(e.target.value)}>
                  {semesters.map((s) => (
                    <option key={s.id} value={s.code}>{s.code} {s.is_active ? '(Hiện tại)' : ''}</option>
                  ))}
                  {!semesters.some((s) => s.code === semester) && <option value={semester}>{semester}</option>}
                </select>
              ) : (
                <input className="semester" value={semester} onChange={(e) => setSemester(e.target.value)} />
              )}
              <button type="button" className="btn secondary small-btn" onClick={() => loadWorkspace(semester)}>
                <RefreshCw size={13} />
              </button>
            </div>
            <div className="top-user">
              <span className="online-dot" />
              <span>{user.email}</span>
              <div className="avatar">{user.full_name?.[0] || 'U'}</div>
            </div>
          </div>
        </header>

        {error && (
          <div className="toast inline-toast">
            <span>{error}</span>
            <button type="button" onClick={() => setError('')}>×</button>
          </div>
        )}
        {notice && (
          <div className="toast success-toast inline-toast">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice('')}>×</button>
          </div>
        )}

        {/* ADMIN PAGES */}
        {user.role === 'ADMIN' && page === 'overview' && (
          <AdminOverview semester={semester} onNavigate={setPage} onError={flashError} />
        )}
        {user.role === 'ADMIN' && page === 'admin' && (
          <AdminUsersPage onError={flashError} onNotice={flashNotice} />
        )}
        {user.role === 'ADMIN' && page === 'education' && (
          <AdminEducationPage semester={semester} onError={flashError} onNotice={flashNotice} />
        )}
        {user.role === 'ADMIN' && page === 'scheduler' && (
          <AdminSchedulerPage
            semester={semester}
            setSemester={setSemester}
            onError={flashError}
            onNotice={flashNotice}
            onScheduleChanged={() => loadWorkspace(semester)}
          />
        )}

        {/* LECTURER PAGES */}
        {user.role === 'LECTURER' && page === 'overview' && (
          <LecturerOverview
            user={user}
            semester={semester}
            schedule={schedule}
            onNavigate={setPage}
            onOpenCourse={(cid, sid) => {
              setFocusCourseId(cid);
              setFocusScheduleId(sid);
              setPage('courses');
            }}
            onError={flashError}
          />
        )}
        {user.role === 'LECTURER' && page === 'courses' && (
          <LecturerCoursesPage
            semester={semester}
            initialCourseId={focusCourseId}
            initialScheduleId={focusScheduleId}
            onError={flashError}
            onNotice={flashNotice}
            onScheduleChanged={() => loadWorkspace(semester)}
          />
        )}
        {user.role === 'LECTURER' && page === 'search' && (
          <LecturerStudentSearchPage onError={flashError} />
        )}
        {user.role === 'LECTURER' && page === 'requests' && (
          <LecturerRequestsPage onError={flashError} onNotice={flashNotice} />
        )}

        {/* STUDENT PAGES */}
        {user.role === 'STUDENT' && page === 'overview' && (
          <StudentOverview
            user={user}
            semester={semester}
            schedule={schedule}
            onNavigate={setPage}
            onOpenCourse={(cid) => {
              setFocusCourseId(cid);
              setPage('courses');
            }}
            onError={flashError}
          />
        )}
        {user.role === 'STUDENT' && page === 'courses' && (
          <StudentCoursesPage
            user={user}
            semester={semester}
            initialCourseId={focusCourseId}
            onNavigate={setPage}
            onError={flashError}
            onNotice={flashNotice}
          />
        )}
        {user.role === 'STUDENT' && page === 'attendance' && (
          <StudentAttendancePage
            user={user}
            semester={semester}
            onNavigate={setPage}
            onError={flashError}
            onNotice={flashNotice}
          />
        )}
        {user.role === 'STUDENT' && page === 'grades' && (
          <StudentGradesPage semester={semester} onError={flashError} />
        )}
        {user.role === 'STUDENT' && page === 'schedule' && (
          <StudentScheduleAndExamsPage
            semester={semester}
            schedule={schedule}
            onOpenCourse={(cid) => {
              setFocusCourseId(cid);
              setPage('courses');
            }}
            onError={flashError}
          />
        )}

        {/* SHARED PAGES */}
        {page === 'profile' && (
          <ProfileView
            user={user}
            onUserUpdated={(u) => setUser((prev) => ({ ...prev, ...u }))}
            onError={flashError}
            onNotice={flashNotice}
            faceEnrolled={faceEnrolled}
            onFaceEnroll={saveFaceEnrollment}
            busy={busy}
          />
        )}
        {page === 'issues' && (
          <IssuesView role={user.role} onError={flashError} onNotice={flashNotice} />
        )}
        {page === 'notifications' && (
          <NotificationCenter onError={flashError} onChanged={setUnreadCount} />
        )}

        <footer>
          <span>© 2026 FPT_Cam AI · Smart Campus Attendance, Grading & Scheduling</span>
          <span>POWERED BY INSIGHTFACE & AI SCHEDULER</span>
        </footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById('root')).render(<App />);
