import json
from types import SimpleNamespace

import pytest

from app.youtube_publish import _validate_mp4


def _probe_result(width, height):
    payload = {
        "format": {"format_name": "mov,mp4,m4a,3gp,3g2,mj2", "duration": "12.0"},
        "streams": [
            {"codec_type": "video", "width": width, "height": height},
            {"codec_type": "audio"},
        ],
    }
    return SimpleNamespace(stdout=json.dumps(payload))


@pytest.mark.parametrize("width,height", [(1080, 1920), (1920, 1080), (640, 360), (360, 640)])
def test_upload_gate_accepts_supported_landscape_and_portrait_sizes(monkeypatch, tmp_path, width, height):
    monkeypatch.setattr("app.youtube_publish.subprocess.run", lambda *a, **k: _probe_result(width, height))
    _validate_mp4(tmp_path / "video.mp4")


@pytest.mark.parametrize("width,height", [(320, 180), (180, 320), (640, 240), (240, 640)])
def test_upload_gate_rejects_low_resolution_placeholder_video(monkeypatch, tmp_path, width, height):
    monkeypatch.setattr("app.youtube_publish.subprocess.run", lambda *a, **k: _probe_result(width, height))
    with pytest.raises(ValueError, match="çözünürlüğü çok düşük"):
        _validate_mp4(tmp_path / "video.mp4")
