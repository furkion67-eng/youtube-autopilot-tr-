import json
import subprocess

import pytest

from app.youtube_publish import _validate_mp4


def test_render_rejects_wrong_dimensions(monkeypatch, tmp_path):
    video = tmp_path / "wrong-size.mp4"
    video.write_bytes(b"fixture")
    metadata = {
        "format": {"format_name": "mov,mp4,m4a", "duration": "12.5"},
        "streams": [
            {"codec_type": "video", "width": 1920, "height": 1080},
            {"codec_type": "audio"},
        ],
    }
    monkeypatch.setattr(
        "app.youtube_publish.subprocess.run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args=["ffprobe"], returncode=0, stdout=json.dumps(metadata), stderr=""
        ),
    )
    with pytest.raises(ValueError, match="beklenen 1080x1920 değil"):
        _validate_mp4(video, expected_dimensions=(1080, 1920))
