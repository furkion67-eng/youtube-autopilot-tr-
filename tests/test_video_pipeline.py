from pathlib import Path

import pytest

from app.video_pipeline import make_card
from app.youtube_publish import upload_video


def test_make_card(tmp_path):
    out = tmp_path / "card.png"
    make_card("Türkçe video başlığı", out, (540, 960))
    assert out.exists()
    assert out.stat().st_size > 1000


def test_publish_requires_approval(tmp_path, monkeypatch):
    output = tmp_path / "output"
    output.mkdir()
    video = output / "video.mp4"
    video.write_bytes(b"not a real mp4")
    monkeypatch.setenv("OUTPUT_DIR", str(output))

    with pytest.raises(PermissionError, match="approved=true"):
        upload_video(str(video), "Test", approved=False)


def test_publish_rejects_corrupt_mp4_before_oauth(tmp_path, monkeypatch):
    output = tmp_path / "output"
    output.mkdir()
    video = output / "corrupt.mp4"
    video.write_bytes(b"not a real mp4")
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    monkeypatch.delenv("YOUTUBE_CLIENT_SECRETS", raising=False)

    with pytest.raises(ValueError, match="bozuk"):
        upload_video(str(video), "Test video", approved=True)
