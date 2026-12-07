import json
import subprocess
from pathlib import Path

import pytest

from app.youtube_publish import _validate_mp4


def _probe(stdout):
    return subprocess.CompletedProcess(
        args=["ffprobe"], returncode=0, stdout=json.dumps(stdout), stderr=""
    )


def test_mp4_requires_video_audio_and_positive_duration(monkeypatch, tmp_path):
    video = tmp_path / "valid.mp4"
    video.write_bytes(b"fixture")
    monkeypatch.setattr(
        "app.youtube_publish.subprocess.run",
        lambda *args, **kwargs: _probe({
            "format": {"format_name": "mov,mp4,m4a", "duration": "12.5"},
            "streams": [
                {"codec_type": "video", "width": 1080, "height": 1920},
                {"codec_type": "audio"},
            ],
        }),
    )
    _validate_mp4(video)


@pytest.mark.parametrize("metadata, message", [
    ({"format": {"format_name": "mp4", "duration": "10"},
      "streams": [{"codec_type": "audio"}]}, "görüntü akışı"),
    ({"format": {"format_name": "mp4", "duration": "10"},
      "streams": [{"codec_type": "video", "width": 0, "height": 0},
                  {"codec_type": "audio"}]}, "çözünürlük"),
    ({"format": {"format_name": "mp4", "duration": "10"},
      "streams": [{"codec_type": "video", "width": 1920, "height": 1080}]}, "ses akışı"),
    ({"format": {"format_name": "mp4", "duration": "0"},
      "streams": [{"codec_type": "video", "width": 1920, "height": 1080},
                  {"codec_type": "audio"}]}, "süresi"),
])
def test_mp4_rejects_incomplete_media(metadata, message, monkeypatch, tmp_path):
    video = tmp_path / "bad.mp4"
    video.write_bytes(b"fixture")
    monkeypatch.setattr(
        "app.youtube_publish.subprocess.run",
        lambda *args, **kwargs: _probe(metadata),
    )
    with pytest.raises(ValueError, match=message):
        _validate_mp4(video)
