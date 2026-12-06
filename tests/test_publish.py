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
