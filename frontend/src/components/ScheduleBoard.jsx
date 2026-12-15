import { useMemo, useState } from 'react';
import { CalendarDays, ChevronLeft, ChevronRight, Clock3, MapPin } from 'lucide-react';

const DAYS_OF_WEEK = [
  ['MON', 'Thứ Hai'],
  ['TUE', 'Thứ Ba'],
  ['WED', 'Thứ Tư'],
  ['THU', 'Thứ Năm'],
  ['FRI', 'Thứ Sáu'],
  ['SAT', 'Thứ Bảy'],
];

export function formatViDate(iso) {
  if (!iso) return 'Chưa có ngày';
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

function getMonday(dateStr) {
  const d = new Date(`${dateStr}T00:00:00`);
  const day = d.getDay();
  const diff = day === 0 ? -6 : 1 - day;
  d.setDate(d.getDate() + diff);
  return d.toISOString().slice(0, 10);
}

function addDays(dateStr, days) {
  const d = new Date(`${dateStr}T00:00:00`);
  d.setDate(d.getDate() + days);
  return d.toISOString().slice(0, 10);
}

function statusMeta(row, role) {
  if (row.session_status === 'CANCELLED') return { label: 'Đã báo nghỉ', cls: 'red' };
  if (role === 'LECTURER') {
    if (row.session_status === 'OPEN') return { label: 'Đang mở điểm danh', cls: 'yellow' };
    if (row.session_status === 'COMPLETED') return { label: 'Đã dạy', cls: 'green' };
    return { label: row.session_type === 'MAKEUP' ? 'Học bù' : 'Lịch dạy', cls: 'orange' };
  }
  if (role === 'STUDENT') {
    if (row.attendance_status === 'PRESENT') return { label: 'Có mặt', cls: 'green' };
    if (row.attendance_status === 'LATE') return { label: `Muộn ${row.late_minutes || 0}p`, cls: 'yellow' };
    if (row.attendance_status === 'EXCUSED') return { label: 'Có phép', cls: 'blue' };
    if (row.attendance_status === 'ABSENT') return { label: 'Vắng mặt', cls: 'red' };
    if (row.session_status === 'OPEN') return { label: 'Đang mở điểm danh', cls: 'yellow' };
    return { label: 'Chưa học', cls: 'orange' };
  }
  return { label: row.session_status, cls: 'orange' };
}

export default function ScheduleBoard({ rows, role, onSelectSession, title = 'Lịch trình học tập & giảng dạy' }) {
  const [viewMode, setViewMode] = useState('WEEK'); // WEEK | RANGE | ALL
  const [weekIdx, setWeekIdx] = useState(0);
  const [daySpan, setDaySpan] = useState(7); // 7 | 14 | 30
  const [page, setPage] = useState(1);
  const pageSize = 12;

  const weeks = useMemo(() => {
    const dated = rows.filter((r) => r.session_date);
    if (!dated.length) return [];
    const map = new Map();
    for (const r of dated) {
      const mon = getMonday(r.session_date);
      if (!map.has(mon)) map.set(mon, []);
      map.get(mon).push(r);
    }
    return [...map.entries()]
      .sort((a, b) => a[0].localeCompare(b[0]))
      .map(([monday, items]) => ({ monday, sunday: addDays(monday, 5), items }));
  }, [rows]);

  const safeWeekIdx = Math.min(weekIdx, Math.max(0, weeks.length - 1));
  const activeWeek = weeks[safeWeekIdx];

  const rangeRows = useMemo(() => {
    if (viewMode !== 'RANGE') return [];
    const todayIso = new Date().toISOString().slice(0, 10);
    const startIso = weeks.length && todayIso < weeks[0].monday ? weeks[0].monday : todayIso;
    const endIso = addDays(startIso, daySpan - 1);
    const filtered = rows.filter((r) => r.session_date && r.session_date >= startIso && r.session_date <= endIso);
    return filtered.length ? filtered : rows.slice(0, daySpan * 2);
  }, [rows, viewMode, daySpan, weeks]);

  const totalPages = Math.max(1, Math.ceil(rows.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pagedRows = rows.slice((safePage - 1) * pageSize, safePage * pageSize);

  if (!rows.length) {
    return (
      <div className="empty">
        <CalendarDays size={32} />
        <b>Chưa có lịch trong học kỳ này</b>
        <span>Khi Admin xếp lịch từ CSV hoặc tạo lịch học, thời khóa biểu sẽ hiển thị tại đây.</span>
      </div>
    );
  }

  return (
    <div>
      <div className="panel-head" style={{ marginBottom: 12 }}>
        <div>
          <h4 style={{ margin: 0 }}>{title}</h4>
          <span className="muted">Tổng {rows.length} buổi học · Nghỉ Chủ nhật · Mỗi ca 2 giờ</span>
        </div>
        <div className="inline">
          <button
            type="button"
            className={`tab-btn ${viewMode === 'WEEK' ? 'active' : ''}`}
            onClick={() => setViewMode('WEEK')}
          >
            Theo tuần
          </button>
          <button
            type="button"
            className={`tab-btn ${viewMode === 'RANGE' ? 'active' : ''}`}
            onClick={() => setViewMode('RANGE')}
          >
            Theo số ngày
          </button>
          <button
            type="button"
            className={`tab-btn ${viewMode === 'ALL' ? 'active' : ''}`}
            onClick={() => setViewMode('ALL')}
          >
            Bảng toàn kỳ (Phân trang)
          </button>
        </div>
      </div>

      {viewMode === 'WEEK' && activeWeek && (
        <>
          <div className="week-pager">
            <button
              type="button"
              className="btn secondary small-btn"
              disabled={safeWeekIdx <= 0}
              onClick={() => setWeekIdx(safeWeekIdx - 1)}
            >
              <ChevronLeft size={15} /> Tuần trước
            </button>
            <div style={{ textAlign: 'center' }}>
              <b>Tuần {safeWeekIdx + 1} / {weeks.length}</b>
              <div className="cell-sub">
                {formatViDate(activeWeek.monday)} – {formatViDate(activeWeek.sunday)} ({activeWeek.items.length} buổi)
              </div>
            </div>
            <button
              type="button"
              className="btn secondary small-btn"
              disabled={safeWeekIdx >= weeks.length - 1}
              onClick={() => setWeekIdx(safeWeekIdx + 1)}
            >
              Tuần tiếp <ChevronRight size={15} />
            </button>
          </div>

          <div className="weekly-grid">
            {DAYS_OF_WEEK.map(([dayKey, dayLabel], offset) => {
              const colDate = addDays(activeWeek.monday, offset);
              const lessons = activeWeek.items.filter((r) => String(r.day).toUpperCase() === dayKey);
              return (
                <section className="weekly-day" key={dayKey}>
                  <div className="weekly-day-head">
                    <div>
                      <b>{dayLabel}</b>
                      <div className="cell-sub">{formatViDate(colDate).slice(0, 5)}</div>
                    </div>
                    <span className="pill orange">{lessons.length}</span>
                  </div>
                  {lessons.length ? (
                    lessons.map((r) => {
                      const st = statusMeta(r, role);
                      return (
                        <article
                          className="weekly-lesson"
                          key={r.schedule_id}
                          style={{ cursor: onSelectSession ? 'pointer' : 'default' }}
                          onClick={() => onSelectSession?.(r)}
                        >
                          <b>{r.subject}</b>
                          <small>{r.class_name} · Buổi {r.session_no}</small>
                          <small className="inline" style={{ gap: 4 }}>
                            <Clock3 size={11} /> Ca {r.shift || r.start_slot} ({r.start_time || '--'}-{r.end_time || '--'})
                          </small>
                          <small className="inline" style={{ gap: 4 }}>
                            <MapPin size={11} /> {r.room} · {r.lecturer}
                          </small>
                          <span className={`pill ${st.cls}`}>{st.label}</span>
                        </article>
                      );
                    })
                  ) : (
                    <p className="weekly-empty">Trống lịch</p>
                  )}
                </section>
              );
            })}
          </div>
        </>
      )}

      {viewMode === 'RANGE' && (
        <>
          <div className="week-pager">
            <span className="inline">
              <b style={{ fontSize: 12 }}>Xem trước:</b>
              {[7, 14, 30].map((d) => (
                <button
                  key={d}
                  type="button"
                  className={`btn small-btn ${daySpan === d ? 'primary' : 'secondary'}`}
                  onClick={() => setDaySpan(d)}
                >
                  {d} ngày
                </button>
              ))}
            </span>
            <span className="muted" style={{ margin: 0 }}>Hiển thị {rangeRows.length} buổi trong khung {daySpan} ngày</span>
          </div>
          <ScheduleTable rows={rangeRows} role={role} onSelectSession={onSelectSession} />
        </>
      )}

      {viewMode === 'ALL' && (
        <>
          <ScheduleTable rows={pagedRows} role={role} onSelectSession={onSelectSession} />
          <div className="week-pager">
            <button
              type="button"
              className="btn secondary small-btn"
              disabled={safePage <= 1}
              onClick={() => setPage(safePage - 1)}
            >
              <ChevronLeft size={15} /> Trang trước
            </button>
            <b>Trang {safePage} / {totalPages}</b>
            <button
              type="button"
              className="btn secondary small-btn"
              disabled={safePage >= totalPages}
              onClick={() => setPage(safePage + 1)}
            >
              Trang sau <ChevronRight size={15} />
            </button>
          </div>
        </>
      )}
    </div>
  );
}

function ScheduleTable({ rows, role, onSelectSession }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Ngày học</th>
            <th>Ca & Giờ</th>
            <th>Môn học / Lớp</th>
            <th>Phòng</th>
            <th>Giảng viên</th>
            <th>Trạng thái</th>
            {onSelectSession && <th></th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const st = statusMeta(r, role);
            return (
              <tr key={r.schedule_id}>
                <td>
                  <b>{formatViDate(r.session_date)}</b>
                  <span className="cell-sub">{r.day} · Buổi {r.session_no}</span>
                </td>
                <td>
                  <span className="pill orange">Ca {r.shift || r.start_slot}</span>
                  <span className="cell-sub">{r.start_time || '--'} - {r.end_time || '--'}</span>
                </td>
                <td>
                  <b>{r.subject}</b>
                  <span className="cell-sub">{r.class_name} {r.session_type === 'MAKEUP' ? '· Học bù' : ''}</span>
                </td>
                <td><b>{r.room}</b></td>
                <td>{r.lecturer}</td>
                <td><span className={`pill ${st.cls}`}>{st.label}</span></td>
                {onSelectSession && (
                  <td>
                    <button type="button" className="text-button" onClick={() => onSelectSession(r)}>
                      Chi tiết
                    </button>
                  </td>
                )}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
