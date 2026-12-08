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


def _validate_mp4(video: Path, expected_dimensions: tuple[int, int] | None = None) -> None:
    """Require a decodable MP4 with audio/video and optional exact render dimensions."""
    import json

    try:
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-show_entries",
                "format=format_name,duration:stream=codec_type,width,height",
                "-of", "json", str(video),
            ],
            check=True, capture_output=True, text=True, timeout=30,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("MP4 doğrulaması için ffprobe gerekli; FFmpeg paketini kurun.") from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError("MP4 doğrulaması zaman aşımına uğradı.") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError("Video dosyası bozuk veya FFmpeg tarafından okunamıyor.") from exc

    try:
        metadata = json.loads(probe.stdout)
        formats = set((metadata.get("format", {}).get("format_name") or "").split(","))
        streams = metadata.get("streams") or []
        video_streams = [s for s in streams if s.get("codec_type") == "video"]
        audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
        duration = float(metadata.get("format", {}).get("duration") or 0)
        dimensions_valid = any(
            int(s.get("width") or 0) > 0 and int(s.get("height") or 0) > 0
            for s in video_streams
        )
        # Reject tiny placeholder clips even when ffprobe can decode them.
        # Both landscape (16:9) and portrait (9:16) outputs must have at
        # least 640 pixels on the long edge and 360 on the short edge.
        resolution_valid = any(
            max(int(s.get("width") or 0), int(s.get("height") or 0)) >= 640
            and min(int(s.get("width") or 0), int(s.get("height") or 0)) >= 360
            for s in video_streams
        )
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("ffprobe geçerli medya bilgisi döndürmedi.") from exc

    if not ({"mp4", "mov"} & formats):
        raise ValueError("Yalnızca MP4/MOV kapsayıcısı yüklenebilir.")
    if not video_streams or not dimensions_valid:
        raise ValueError("Yükleme için geçerli görüntü akışı ve çözünürlük gerekli.")
    if not resolution_valid:
        raise ValueError("Video çözünürlüğü çok düşük; en az 640x360 (yatay) veya 360x640 (dikey) gerekli.")
    if expected_dimensions is not None:
        expected_width, expected_height = expected_dimensions
        if not any(int(s.get("width") or 0) == expected_width and int(s.get("height") or 0) == expected_height for s in video_streams):
            raise ValueError(f"Render çözünürlüğü beklenen {expected_width}x{expected_height} değil.")
    if not audio_streams:
        raise ValueError("Yükleme için ses akışı bulunmalı.")
    if duration <= 0:
        raise ValueError("Video süresi geçersiz.")


def _require_persistent_oauth_file(path: str | Path, label: str) -> Path:
    """Fail closed when Railway OAuth material is outside its mounted volume."""
    target = Path(path).resolve()
    mount_path = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "").strip()
    if mount_path:
        mount = Path(mount_path).resolve()
        if not target.is_relative_to(mount):
            raise PermissionError(
                f"{label} dosyası Railway kalıcı volume içinde olmalı; "
                "dosyayı /app/data içine taşıyıp ilgili değişkeni güncelleyin."
            )
    return target


def _resolve_token_path(token_path: str | Path) -> Path:
    """Resolve relative OAuth token paths inside Railway persistent storage."""
    target = Path(token_path).expanduser()
    mount_path = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "").strip()
    if not target.is_absolute() and mount_path:
        target = Path(mount_path) / target
    return target.resolve()


def _secure_token_file(token_path: str | Path) -> Path:
    """Restrict an existing OAuth token to its owner on POSIX deployments."""
    target = _resolve_token_path(token_path)
    if not target.is_file():
        raise RuntimeError("YouTube OAuth token dosyası bulunamadı.")
    target = _require_persistent_oauth_file(target, "YouTube OAuth token")
    try:
        os.chmod(target, 0o600)
    except OSError as exc:
        raise RuntimeError("YouTube OAuth token dosya izinleri güvenli hale getirilemedi.") from exc
    return target


def _require_youtube_upload_scope(credentials) -> None:
    """Fail closed unless Google confirms the granted upload scope."""
    required = "https://www.googleapis.com/auth/youtube.upload"
    granted = set(getattr(credentials, "granted_scopes", None) or [])
    if required not in granted:
        raise RuntimeError(
            "Google OAuth yetkisinde youtube.upload kapsamı doğrulanamadı; "
            "kanalı bu kapsam açıkça seçilerek yeniden yetkilendirin."
        )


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
    token = _resolve_token_path(os.getenv("YOUTUBE_TOKEN_FILE", "token.json"))
    if not client_file or not Path(client_file).is_file():
        raise RuntimeError("YOUTUBE_CLIENT_SECRETS dosyası yapılandırılmamış.")
    _require_persistent_oauth_file(client_file, "Google OAuth client")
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
    token_path = _secure_token_file(token)
    creds = Credentials.from_authorized_user_file(str(token_path), scopes)
    _require_youtube_upload_scope(creds)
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
