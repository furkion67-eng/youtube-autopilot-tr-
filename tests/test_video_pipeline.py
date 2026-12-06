from pathlib import Path
import pytest
from app.video_pipeline import make_card


def test_make_card(tmp_path):
    out = tmp_path / "card.png"
    make_card("Türkçe video başlığı", out, (540, 960))
    assert out.exists()
    assert out.stat().st_size > 1000


def test_publish_requires_approval(tmp_path):
    from app.youtube_publish import upload_video
    video = tmp_path / "video.mp4"
    video.write_bytes(b"not a real mp4")
    with pytest.raises(PermissionError):
        upload_video(str(video), "Test", approved=False)
