from contextlib import asynccontextmanager
import os
import threading
from pathlib import Path

from fastapi import FastAPI, HTTPException, Header

from app.config import settings
from app.db import connect, init_db
from app.schemas import JobCreate
from app.pipeline_schemas import GenerateRequest, RenderRequest, PublishRequest
from app.dashboard import router as dashboard_router


_worker_thread: threading.Thread | None = None


def _worker_is_healthy(enabled: bool, thread: threading.Thread | None) -> bool:
    """A configured worker is healthy only while its poller thread is alive."""
    return bool(enabled and thread is not None and thread.is_alive())


@asynccontextmanager
async def lifespan(_: FastAPI):
    global _worker_thread
    init_db()
    worker_stop = threading.Event()
    worker_thread = None
    # The API and worker deliberately share one process and one mounted SQLite
    # volume; a second Railway service cannot safely mount the same SQLite file.
    if os.getenv("WORKER_ENABLED", "true").lower() in {"1", "true", "yes", "on"}:
        from app.worker_runner import run_loop
        worker_thread = threading.Thread(
            target=run_loop, args=(worker_stop,), name="queue-worker", daemon=True
        )
        worker_thread.start()
        _worker_thread = worker_thread
    try:
        yield
    finally:
        worker_stop.set()
        if worker_thread is not None:
            worker_thread.join(timeout=10)
        _worker_thread = None


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.include_router(dashboard_router)

@app.middleware("http")
async def security_headers(request, call_next):
    """Apply browser security policy to the dashboard and API responses."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self'; object-src 'none'; base-uri 'self'; "
        "frame-ancestors 'none'; form-action 'self'"
    )
    if request.url.path == "/":
        response.headers.setdefault("Cache-Control", "no-store")
    return response



def _is_persistent_file(path: str | Path, mount_path: str) -> bool:
    """Return true only for an existing file located inside the mounted volume."""
    if not mount_path:
        return False
    try:
        candidate = Path(path).resolve()
        mount = Path(mount_path).resolve()
        return candidate.is_file() and candidate.is_relative_to(mount)
    except (OSError, ValueError):
        return False


def _is_persistent_path(path: str | Path, mount_path: str) -> bool:
    """Check that a configured storage path is contained by the Railway volume."""
    if not mount_path:
        return False
    try:
        return Path(path).resolve().is_relative_to(Path(mount_path).resolve())
    except (OSError, ValueError):
        return False


def _require_api_token(authorization: str | None) -> None:
    """Protect job data and expensive generation endpoints with the service token."""
    import hmac

    expected = settings.api_token
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="API authentication required")


@app.get("/health")
def health():
    # A process-level 200 is not enough: verify the persistent DB and output
    # mount that the video pipeline actually depends on.
    import os
    import tempfile
    from pathlib import Path

    checks = {"database": "ok", "output_storage": "ok", "worker": "ok"}
    worker_enabled = os.getenv("WORKER_ENABLED", "true").lower() in {"1", "true", "yes", "on"}
    if not _worker_is_healthy(worker_enabled, _worker_thread):
        checks["worker"] = "error"
    volume_mount = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "")
    try:
        with connect() as db:
            db.execute("SELECT 1").fetchone()
        # On Railway, a writable SQLite file is insufficient if it lives in
        # the container layer: it would disappear on the next deployment.
        if volume_mount and not _is_persistent_file(settings.database_path, volume_mount):
            checks["database"] = "error"
    except Exception:
        checks["database"] = "error"

    output_dir = Path(os.getenv("OUTPUT_DIR", "output"))
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".health-", dir=output_dir):
            pass
        if volume_mount and not _is_persistent_path(output_dir, volume_mount):
            checks["output_storage"] = "error"
    except Exception:
        checks["output_storage"] = "error"

    healthy = all(value == "ok" for value in checks.values())
    body = {"status": "ok" if healthy else "degraded",
            "service": settings.app_name, "version": "0.1.0",
            "checks": checks}
    if not healthy:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content=body)
    return body


@app.post("/api/jobs", status_code=201)
def create_job(payload: JobCreate, authorization: str | None = Header(default=None)):
    _require_api_token(authorization)
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO jobs (topic) VALUES (?)",
            (payload.topic.strip(),),
        )
        row = db.execute("SELECT * FROM jobs WHERE id = ?", (cursor.lastrowid,)).fetchone()
    return dict(row)


@app.get("/api/jobs")
def list_jobs(authorization: str | None = Header(default=None)):
    _require_api_token(authorization)
    with connect() as db:
        rows = db.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT 100").fetchall()
    return [dict(row) for row in rows]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: int, authorization: str | None = Header(default=None)):
    _require_api_token(authorization)
    with connect() as db:
        row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return dict(row)


@app.post("/api/render")
def render(payload: "RenderRequest", authorization: str | None = Header(default=None)):
    _require_api_token(authorization)
    from app.pipeline_schemas import RenderRequest
    from app.video_pipeline import render_video
    if payload.aspect not in {"9:16", "16:9"}:
        raise HTTPException(status_code=422, detail="aspect 9:16 veya 16:9 olmalı")
    try:
        result = render_video(payload.title, payload.narration, payload.scenes, payload.job_id, payload.aspect)
        return {"status": "rendered", **result}
    except (ValueError, RuntimeError, OSError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _resolve_publish_path(raw_path: str) -> str:
    """Restrict uploads to generated artifacts inside OUTPUT_DIR, including symlink resolution."""
    from pathlib import Path

    root = Path(os.getenv("OUTPUT_DIR", "output")).resolve()
    candidate = Path(raw_path).expanduser()
    if not candidate.is_absolute():
        # API examples and clients commonly send "output/file.mp4", while
        # OUTPUT_DIR may itself be /app/data/output on Railway. Resolve such
        # paths relative to the configured output root, not the process CWD.
        parts = candidate.parts
        if parts and parts[0] == root.name:
            candidate = Path(*parts[1:])
        candidate = root / candidate
    candidate = candidate.resolve(strict=True)
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("Yalnızca OUTPUT_DIR içindeki üretilmiş videolar yayınlanabilir") from exc
    if not candidate.is_file() or candidate.suffix.lower() != ".mp4":
        raise ValueError("Yayın dosyası mevcut bir MP4 olmalı")
    return str(candidate)


@app.post("/api/publish")
def publish(payload: "PublishRequest", authorization: str | None = Header(default=None)):
    """Publishing is privileged: client-supplied approved=true is not authentication."""
    import hmac
    from app.pipeline_schemas import PublishRequest
    from app.youtube_publish import upload_video

    expected = settings.api_token
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Publishing authentication required")
    try:
        safe_path = _resolve_publish_path(payload.path)
        result = upload_video(safe_path, payload.title, payload.description, payload.tags, payload.privacy, payload.approved)
        return {"status": "uploaded", **result}
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (ValueError, FileNotFoundError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/create", status_code=202)
def create_short(
    payload: GenerateRequest,
    authorization: str | None = Header(default=None),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Queue generation once per client request key; retries return the original job."""
    _require_api_token(authorization)
    if idempotency_key is not None and not (8 <= len(idempotency_key) <= 128
                                             and idempotency_key.isascii()
                                             and all(c.isalnum() or c in "-_." for c in idempotency_key)):
        raise HTTPException(status_code=422, detail="Idempotency-Key 8-128 güvenli ASCII karakter olmalı")
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = None
        if idempotency_key:
            row = db.execute(
                """SELECT jobs.* FROM generation_requests
                   JOIN jobs ON jobs.id = generation_requests.job_id
                   WHERE generation_requests.idempotency_key = ?""",
                (idempotency_key,),
            ).fetchone()
        if row is None:
            cursor = db.execute(
                "INSERT INTO jobs (topic, audience, target_seconds) VALUES (?, ?, ?)",
                (payload.topic.strip(), payload.audience.strip(), payload.target_seconds),
            )
            job_id = cursor.lastrowid
            if idempotency_key:
                db.execute(
                    "INSERT INTO generation_requests (idempotency_key, job_id) VALUES (?, ?)",
                    (idempotency_key, job_id),
                )
            row = db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            replayed = False
        else:
            replayed = True
    return {"job_id": row["id"], "status": row["status"],
            "replayed": replayed,
            "status_url": f"/api/jobs/{row['id']}",
            "message": "Üretim kuyruğa alındı; tamamlanınca MP4 yolu iş kaydında görünecek."}


@app.post("/api/worker/claim")
def worker_claim(worker_id: str, authorization: str | None = Header(default=None)):
    """Internal worker endpoint. Requires API_TOKEN; never exposes credentials."""
    import hmac
    from app.queue import claim_next_job

    expected = settings.api_token
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Worker authentication required")
    try:
        return {"job": claim_next_job(worker_id)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/worker/{job_id}/finish")
def worker_finish(job_id: int, worker_id: str, success: bool,
                  error: str | None = None,
                  authorization: str | None = Header(default=None)):
    import hmac
    from app.queue import finish_job

    expected = settings.api_token
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Worker authentication required")
    if not finish_job(job_id, worker_id, success, error):
        raise HTTPException(status_code=409, detail="Job lease is no longer owned by this worker")
    return {"job_id": job_id, "status": "completed" if success else "failed"}


@app.get("/api/readiness")
def readiness():
    """Return safe capability flags without exposing secret values or file contents."""
    import shutil
    from pathlib import Path

    client_file = os.getenv("YOUTUBE_CLIENT_SECRETS", "")
    token_file = Path(os.getenv("YOUTUBE_TOKEN_FILE", "token.json")).expanduser()
    if not token_file.is_absolute() and os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "").strip():
        token_file = Path(os.environ["RAILWAY_VOLUME_MOUNT_PATH"]) / token_file
    output_dir = Path(os.getenv("OUTPUT_DIR", "output")).resolve()
    database_file = Path(settings.database_path).resolve()
    volume_mount = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "")
    output_is_persistent = _is_persistent_path(output_dir, volume_mount)
    database_is_persistent = _is_persistent_path(database_file, volume_mount)
    token_is_persistent = _is_persistent_file(token_file, volume_mount)
    client_file_is_persistent = _is_persistent_file(client_file, volume_mount)
    checks = {
        "database_storage_persistent": database_is_persistent,
        "output_storage_persistent": output_is_persistent,
        "youtube_oauth_client_file_persistent": client_file_is_persistent,
        "youtube_oauth_token_persistent": token_is_persistent,
        "api_authentication": bool(settings.api_token),
        "model_provider": bool(os.getenv("MODEL_API_KEY")),
        "turkish_tts": bool(os.getenv("ELEVENLABS_API_KEY") and os.getenv("ELEVENLABS_VOICE_ID")),
        "ffmpeg": bool(shutil.which("ffmpeg") and shutil.which("ffprobe")),
        "youtube_oauth_client_file": bool(client_file and Path(client_file).is_file()),
        "youtube_oauth_token_file": token_file.is_file(),
        "public_publish_opt_in": os.getenv("ALLOW_PUBLIC_PUBLISH", "").lower() == "true",
    }
    required = (
        "database_storage_persistent", "output_storage_persistent",
        "api_authentication", "model_provider", "turkish_tts", "ffmpeg",
        "youtube_oauth_client_file", "youtube_oauth_client_file_persistent",
        "youtube_oauth_token_file", "youtube_oauth_token_persistent",
    )
    missing_steps = []
    if not checks["api_authentication"]:
        missing_steps.append({
            "service": "API authentication",
            "action": "Railway service Variables bölümünde güçlü bir API_TOKEN tanımlayın.",
        })
    if not checks["model_provider"]:
        missing_steps.append({
            "service": "LLM provider",
            "action": "Sağlayıcı panelinden bir API anahtarı oluşturup Railway Variables bölümüne MODEL_API_KEY olarak ekleyin; MODEL_BASE_URL ve MODEL_NAME değerlerini sağlayıcıya göre ayarlayın.",
        })
    if not checks["turkish_tts"]:
        missing_steps.append({
            "service": "ElevenLabs Turkish TTS",
            "action": "ElevenLabs hesabından API anahtarı ve kullanma izniniz olan Türkçe voice ID alın; Railway Variables bölümüne ELEVENLABS_API_KEY ve ELEVENLABS_VOICE_ID olarak ekleyin.",
        })
    if not checks["ffmpeg"]:
        missing_steps.append({
            "service": "FFmpeg",
            "action": "Container imajında ffmpeg ve ffprobe kurulu olmalı; yeni deployment sonrasında readiness kontrolünü tekrarlayın.",
        })
    if not checks["youtube_oauth_client_file"]:
        missing_steps.append({
            "service": "Google YouTube OAuth",
            "action": "Google Cloud Console'da YouTube Data API v3'ü etkinleştirip OAuth 2.0 istemci dosyasını güvenli biçimde /app/data içine yerleştirin ve YOUTUBE_CLIENT_SECRETS yolunu ayarlayın.",
        })
    elif not checks["youtube_oauth_client_file_persistent"]:
        missing_steps.append({
            "service": "Google YouTube OAuth client storage",
            "action": "OAuth istemci dosyasını Railway'in /app/data kalıcı volume alanına taşıyın; yalnızca dosya yolunu YOUTUBE_CLIENT_SECRETS değişkeninde tutun.",
        })
    if not checks["youtube_oauth_token_file"] or not checks["youtube_oauth_token_persistent"]:
        missing_steps.append({
            "service": "Google channel authorization",
            "action": "Uygulamanın Google OAuth yetkilendirme akışını tamamlayıp kanal token dosyasını /app/data kalıcı volume alanına kaydedin; token içeriğini paylaşmayın.",
        })
    if not checks["database_storage_persistent"] or not checks["output_storage_persistent"]:
        missing_steps.append({
            "service": "Railway persistent storage",
            "action": "DATABASE_PATH ve OUTPUT_DIR değerlerini /app/data altına yönlendirin ve Railway volume mount'unun /app/data olduğunu doğrulayın.",
        })

    return {
        "status": "ready" if all(checks[name] for name in required) else "needs_configuration",
        "checks": checks,
        "missing_steps": missing_steps,
        "publishing_default": "approval_required",
        "note": "Yalnızca yapılandırma varlığı raporlanır; hiçbir gizli değer veya OAuth token içeriği döndürülmez. Dosyanın bulunması OAuth geçerliliğini veya kanal erişimini kanıtlamaz.",
    }
