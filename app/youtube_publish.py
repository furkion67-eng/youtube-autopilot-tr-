"""OAuth-backed YouTube upload with explicit approval and public-release opt-in."""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


def _persist_refreshed_credentials(credentials, token_path: str | Path) -> None:
    """Atomically persist refreshed OAuth credentials without exposing their contents."""
    target = Path(token_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".oauth-refresh-", dir=target.parent)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(credentials.to_json())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        os.chmod(target, 0o600)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def _validate_mp4(video: Path) -> None:
    """Reject corrupt or non-MP4 files before they reach the YouTube API."""
    try:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries", "format=format_name",
                "-of", "default=noprint_wrappers=1:nokey=1", str(video),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("MP4 doğrulaması için ffprobe gerekli; FFmpeg paketini kurun.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("MP4 doğrulaması zaman aşımına uğradı.") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError("Video dosyası bozuk veya FFmpeg tarafından okunamıyor.") from exc

    formats = {name.strip() for name in probe.stdout.strip().split(",")}
    if "mp4" not in formats and "mov" not in formats:
        raise ValueError("Yalnızca doğrulanmış MP4/MOV kapsayıcısı yüklenebilir.")


def _secure_token_file(token_path: str | Path) -> Path:
    """Restrict an existing OAuth token to its owner on POSIX deployments."""
    target = Path(token_path)
    if not target.is_file():
        raise RuntimeError("YouTube OAuth token dosyası bulunamadı.")
    try:
        os.chmod(target, 0o600)
    except OSError as exc:
        raise RuntimeError("YouTube OAuth token dosya izinleri güvenli hale getirilemedi.") from exc
    return target


def upload_video(path: str, title: str, description: str = "", tags: list[str] | None = None,
                 privacy: str = "private", approved: bool = False) -> dict:
    if not approved:
        raise PermissionError("Yayınlama için approved=true ile açık onay gerekli.")
    if privacy not in {"private", "unlisted", "public"}:
        raise ValueError("privacy private, unlisted veya public olmalı.")
    if privacy == "public" and os.getenv("ALLOW_PUBLIC_PUBLISH", "").lower() != "true":
        raise PermissionError(
            "Herkese açık yayın kapalı. Önce ALLOW_PUBLIC_PUBLISH=true ayarını açıkça etkinleştirin."
        )

    output_root = Path(os.getenv("OUTPUT_DIR", "output")).resolve()
    video = Path(path).resolve()
    if not video.is_relative_to(output_root):
        raise PermissionError("Yalnızca OUTPUT_DIR içindeki üretilmiş videolar yüklenebilir.")
    if not video.is_file() or video.suffix.lower() != ".mp4" or video.stat().st_size == 0:
        raise FileNotFoundError("Yüklenecek MP4 dosyası bulunamadı veya boş.")
    if len(title.strip()) < 3:
        raise ValueError("YouTube başlığı en az 3 karakter olmalı.")

    _validate_mp4(video)

    client_file = os.getenv("YOUTUBE_CLIENT_SECRETS")
    token = os.getenv("YOUTUBE_TOKEN_FILE", "token.json")
    if not client_file or not Path(client_file).is_file():
        raise RuntimeError("YOUTUBE_CLIENT_SECRETS dosyası yapılandırılmamış.")
    if not Path(token).is_file():
        raise RuntimeError(
            "YouTube OAuth tamamlanmamış: güvenilir yerel ortamda youtube.upload "
            "izniyle OAuth akışını tamamlayın ve token dosyasını Railway'e güvenli "
            "volume/secret mount olarak bağlayın (YOUTUBE_TOKEN_FILE)."
        )

    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as exc:
        raise RuntimeError("YouTube istemcisi eksik; requirements içindeki Google API paketlerini kurun.") from exc

    scopes = ["https://www.googleapis.com/auth/youtube.upload"]
    token_path = _secure_token_file(token)\n    creds = Credentials.from_authorized_user_file(str(token_path), scopes)
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        _persist_refreshed_credentials(creds, token)
    if not creds.valid:
        raise RuntimeError(
            "YouTube OAuth token geçersiz veya yenilenemiyor; güvenilir ortamda yeniden "
            "yetkilendirin ve güncel token dosyasını güvenli biçimde bağlayın."
        )
    youtube = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {"title": title[:100], "description": description[:5000],
                    "tags": (tags or [])[:500], "categoryId": "22"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    result = youtube.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True),
    ).execute()
    return {"video_id": result["id"], "url": f"https://www.youtube.com/watch?v={result['id']}",
            "privacy": privacy}
