from pathlib import Path
import pytest

from app.youtube_publish import upload_video


def test_publish_requires_explicit_approval(tmp_path):
    path = tmp_path / "video.mp4"
    path.write_bytes(b"dummy")
    with pytest.raises(PermissionError):
        upload_video(str(path), "Test", approved=False)


def test_publish_rejects_invalid_privacy(tmp_path):
    path = tmp_path / "video.mp4"
    path.write_bytes(b"dummy")
    with pytest.raises(ValueError):
        upload_video(str(path), "Test", privacy="friends", approved=True)


def test_headless_publish_fails_fast_without_oauth_token(monkeypatch, tmp_path):
    output = tmp_path / "output"
    output.mkdir()
    video = output / "video.mp4"
    video.write_bytes(b"validated-media-placeholder")
    client = tmp_path / "oauth-client.json"
    client.write_text('{"installed":{}}', encoding="utf-8")
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRETS", str(client))
    monkeypatch.setenv("YOUTUBE_TOKEN_FILE", str(tmp_path / "missing-token.json"))
    monkeypatch.setattr("app.youtube_publish._validate_mp4", lambda path: None)

    with pytest.raises(RuntimeError, match="OAuth tamamlanmamış"):
        upload_video(str(video), "Başlık", approved=True)
