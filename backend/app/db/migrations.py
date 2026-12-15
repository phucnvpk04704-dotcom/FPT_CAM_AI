from sqlalchemy import inspect, text
from app.db.session import SessionLocal, engine
from app.models.entities import Room

ADDITIVE_COLUMNS = {
    "fpc_user_profiles": {
        "birth_date": "DATE NULL",
        "faculty": "NVARCHAR(160) NULL",
        "class_name": "VARCHAR(80) NULL",
        "major_class_code": "VARCHAR(40) NULL",
        "major_class_name": "NVARCHAR(160) NULL",
    },
    "fpc_courses": {
        "subject_code": "VARCHAR(40) NULL",
        "description": "NVARCHAR(500) NULL",
    },
    "fpc_schedules": {
        "session_no": "INT NOT NULL CONSTRAINT DF_fpc_schedules_session_no DEFAULT 1",
        "session_status": "VARCHAR(20) NOT NULL CONSTRAINT DF_fpc_schedules_session_status DEFAULT 'SCHEDULED'",
        "session_date": "DATE NULL",
        "start_time": "TIME NULL",
        "end_time": "TIME NULL",
        "shift": "INT NULL",
        "session_type": "VARCHAR(20) NOT NULL CONSTRAINT DF_fpc_schedules_session_type DEFAULT 'REGULAR'",
        "note": "NVARCHAR(500) NULL",
    },
    "fpc_attendance": {
        "late_minutes": "INT NOT NULL CONSTRAINT DF_fpc_attendance_late_minutes DEFAULT 0",
    },
}

UNICODE_COLUMNS = {
    "fpc_users": {"full_name": 160},
    "fpc_user_profiles": {"department": 160, "gender": 20, "faculty": 160, "major_class_name": 160},
    "fpc_courses": {"subject": 160, "lecturer_name": 160, "description": 500},
    "fpc_schedules": {"note": 500},
    "fpc_notifications": {"title": 160, "message": 500},
    "fpc_classes": {"name": 160, "department": 160},
    "fpc_attendance_adjustments": {"reason": 500},
}


def ensure_default_rooms():
    """Seed rooms P001..P024 across STANDARD, LAB, and PROJECTOR types if empty."""
    db = SessionLocal()
    try:
        if db.query(Room).count() == 0:
            default_rooms = []
            for idx in range(1, 25):
                if idx <= 10:
                    rtype = "STANDARD"
                elif idx <= 18:
                    rtype = "LAB"
                else:
                    rtype = "PROJECTOR"
                default_rooms.append(
                    Room(
                        room_code=f"P{idx:03d}",
                        room_type=rtype,
                        capacity=40 if rtype != "LAB" else 35,
                        building="FPT Campus",
                        is_active=True,
                    )
                )
            db.add_all(default_rooms)
            db.commit()
    finally:
        db.close()


def _load_fpc_schema_mssql(connection) -> dict[str, dict[str, tuple[str, bool]]]:
    """Fast single-query schema lookup on sys.tables/sys.columns (avoids slow INFORMATION_SCHEMA)."""
    rows = connection.execute(text("""
        SELECT t.name, c.name, ty.name, c.is_nullable
        FROM sys.tables t
        JOIN sys.columns c ON t.object_id = c.object_id
        JOIN sys.types ty ON c.user_type_id = ty.user_type_id
        WHERE t.name LIKE 'fpc_%'
    """)).fetchall()
    schema: dict[str, dict[str, tuple[str, bool]]] = {}
    for table_name, col_name, type_name, is_nullable in rows:
        schema.setdefault(table_name, {})[col_name] = (str(type_name).upper(), bool(is_nullable))
    return schema


def ensure_additive_columns():
    """Add newly introduced nullable/defaulted columns without altering existing data."""
    with engine.begin() as connection:
        if engine.dialect.name == "mssql":
            schema = _load_fpc_schema_mssql(connection)
        else:
            insp = inspect(connection)
            schema = {
                t: {c["name"]: (str(c["type"]).upper(), bool(c.get("nullable", True))) for c in insp.get_columns(t)}
                for t in insp.get_table_names()
                if t.startswith("fpc_")
            }

        for table, columns in ADDITIVE_COLUMNS.items():
            if table not in schema:
                continue
            existing_cols = schema[table]
            for column, definition in columns.items():
                if column not in existing_cols:
                    connection.execute(text(f"ALTER TABLE [{table}] ADD [{column}] {definition}"))

        if "fpc_user_profiles" in schema:
            profile_cols = schema["fpc_user_profiles"]
            nullable_types = {"department": "NVARCHAR(160)", "gender": "NVARCHAR(20)", "age": "INT"}
            for column, sql_type in nullable_types.items():
                meta = profile_cols.get(column)
                if meta and not meta[1]:
                    connection.execute(text(f"ALTER TABLE [fpc_user_profiles] ALTER COLUMN [{column}] {sql_type} NULL"))

        if engine.dialect.name == "mssql":
            schema = _load_fpc_schema_mssql(connection)
            for table, columns in UNICODE_COLUMNS.items():
                if table not in schema:
                    continue
                for column, length in columns.items():
                    meta = schema[table].get(column)
                    if not meta:
                        continue
                    current_type, is_nullable = meta
                    if "VARCHAR" in current_type and "NVARCHAR" not in current_type:
                        nullability = "NULL" if is_nullable else "NOT NULL"
                        connection.execute(text(
                            f"ALTER TABLE [{table}] ALTER COLUMN [{column}] NVARCHAR({length}) {nullability}"
                        ))
    ensure_default_rooms()
