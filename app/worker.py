"""One-shot durable queue worker for the real Turkish video pipeline.

Run as a separate Railway worker process with the same persistent volume and
provider variables as the API. It never publishes; upload remains an explicit
approval-gated API operation.
"""
from __future__ import annotations

from app.content_generation import generate_content
from app.queue import claim_next_job, finish_job
from app.video_pipeline import render_video


def process_one(worker_id: str = "render-worker") -> dict | None:
    job = claim_next_job(worker_id)
    if job is None:
        return None
    job_id = int(job["id"])
    try:
        draft = generate_content(
            job["topic"],
            job.get("audience") or "Türkiye'deki genel izleyici",
            int(job.get("target_seconds") or 45),
        )
        video = render_video(
            draft["title"], draft["narration"], draft["scenes"], job_id, "9:16"
        )
        if not finish_job(job_id, worker_id, True, result={"draft": draft, "video": video}):
            raise RuntimeError("İş kiralaması işlem sırasında başka çalışana geçti.")
        return {"job_id": job_id, "status": "completed", "draft": draft, "video": video}
    except Exception as exc:
        finish_job(job_id, worker_id, False, f"{type(exc).__name__}: sağlayıcı işlemi başarısız")
        raise
