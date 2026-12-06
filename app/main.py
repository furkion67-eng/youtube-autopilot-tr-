from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.config import settings
from app.db import connect, init_db
from app.schemas import JobCreate
from app.pipeline_schemas import GenerateRequest, RenderRequest, PublishRequest


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "service": settings.app_name, "version": "0.1.0"}


@app.post("/api/jobs", status_code=201)
def create_job(payload: JobCreate):
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO jobs (topic) VALUES (?)",
            (payload.topic.strip(),),
        )
        row = db.execute("SELECT * FROM jobs WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


@app.get("/api/jobs")
def list_jobs():
    with connect() as db:
        rows = db.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 100").fetchall()
    return [dict(row) for row in rows]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: int):
    with connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row)


@app.post("/api/render")
def render(payload: "RenderRequest"):
    from app.pipeline_schemas import RenderRequest
    from app.video_pipeline import render_video
    if payload.aspect not in {"9:16", "16:9"}:
        raise HTTPException(status_code=422, detail="aspect 9:16 veya 16:9 olmalı")
    try:
        result = render_video(payload.title, payload.narration, payload.scenes, payload.job_id, payload.aspect)
        return {"status": "rendered", **result}
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/publish")
def publish(payload: "PublishRequest"):
    from app.pipeline_schemas import PublishRequest
    from app.youtube_publish import upload_video
    try:
        result = upload_video(payload.path, payload.title, payload.description, payload.tags, payload.privacy, payload.approved)
        return {"status": "uploaded", **result}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/create")
def create_short(payload: GenerateRequest):
    """Generate Turkish Short content, synthesize narration and render an MP4."""
    from app.content_generation import generate_content
    from app.video_pipeline import render_video
    with connect() as db:
        cursor = db.execute("INSERT INTO jobs (topic, status) VALUES (?, 'processing')", (payload.topic.strip(),))
        job_id = cursor.lastrowid
    try:
        draft = generate_content(payload.topic, payload.audience, payload.target_seconds)
        rendered = render_video(draft["title"], draft["narration"], draft["scenes"], job_id, "9:16")
        with connect() as db:
            db.execute("UPDATE jobs SET status='rendered', updated_at=CURRENT_TIMESTAMP WHERE id=?", (job_id,))
        return {"job_id": job_id, "status": "rendered", "draft": draft, "video": rendered,
                "next_step": "Önizle; onayladıktan sonra /api/publish çağrısıyla yükle."}
    except Exception as exc:
        with connect() as db:
            db.execute("UPDATE jobs SET status='failed', error=?, updated_at=CURRENT_TIMESTAMP WHERE id=?", (str(exc)[:1000], job_id))
        raise HTTPException(status_code=422, detail=str(exc)) from exc
