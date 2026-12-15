from app.db.session import engine, Base
from app.db.migrations import ensure_additive_columns
from app.models import entities  # noqa: F401

if __name__ == "__main__":
    # create_all chỉ tạo các bảng fpc_* còn thiếu; không drop/truncate/alter bảng hiện hữu.
    Base.metadata.create_all(bind=engine, checkfirst=True)
    ensure_additive_columns()
    print("Đã tạo/kiểm tra các bảng fpc_* (không xóa dữ liệu hiện có).")
