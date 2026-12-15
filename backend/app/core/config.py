from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "FPT_Cam AI"
    api_prefix: str = "/api"
    sql_server: str = "localhost"
    sql_database: str = "education_db"
    sql_driver: str = "ODBC Driver 18 for SQL Server"
    sql_trusted_connection: str = "yes"
    sql_encrypt: str = "no"
    sql_trust_server_certificate: str = "yes"
    jwt_secret: str = "CHANGE_ME"
    jwt_expire_minutes: int = 720
    fernet_key: str = ""
    cors_origins: str = "http://localhost:5173"
    face_model_name: str = "buffalo_l"
    face_match_threshold: float = 0.42
    face_det_size: int = 640
    antispoof_enabled: bool = True
    antispoof_threshold: float = 0.55
    late_threshold_minutes: int = 15
    timezone_offset_hours: int = 7
    scheduler_days: str = "MON,TUE,WED,THU,FRI,SAT"
    scheduler_slots_per_day: int = 4
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    @property
    def database_url(self) -> str:
        from urllib.parse import quote_plus
        if self.sql_trusted_connection.lower() in ("yes", "true", "1"):
            raw = (
                f"DRIVER={{{self.sql_driver}}};SERVER={self.sql_server};"
                f"DATABASE={self.sql_database};Trusted_Connection=yes;"
                f"Encrypt={self.sql_encrypt};TrustServerCertificate={self.sql_trust_server_certificate};"
            )
        else:
            raise ValueError("Cấu hình SQL auth chưa được hỗ trợ trong bản mẫu; hãy dùng Windows Authentication.")
        return "mssql+pyodbc:///?odbc_connect=" + quote_plus(raw)


settings = Settings()
