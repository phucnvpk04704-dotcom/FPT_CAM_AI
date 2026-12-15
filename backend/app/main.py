from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api import auth, admin, face, attendance, schedules, profiles, reports, notifications, academic

app = FastAPI(
    title=settings.app_name,
    version="2.0.0",
    description="FPT Smart Campus Attendance, Grading & AI Scheduling API",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
for router in (
    auth.router,
    admin.router,
    face.router,
    attendance.router,
    schedules.router,
    profiles.router,
    reports.router,
    notifications.router,
    academic.router,
):
    app.include_router(router, prefix=settings.api_prefix)


@app.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name}
