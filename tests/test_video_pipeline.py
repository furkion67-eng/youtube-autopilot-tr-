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


def test_render_rejects_unsupported_aspect_before_tts(monkeypatch, tmp_path):
    import app.video_pipeline as pipeline

    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    def should_not_run(*_args, **_kwargs):
        raise AssertionError("TTS invalid aspect için çağrılmamalı")
    monkeypatch.setattr(pipeline, "synthesize_turkish", should_not_run)
    with pytest.raises(ValueError, match="9:16 veya 16:9"):
        pipeline.render_video("Başlık", "Bu yeterince uzun bir Türkçe anlatım metnidir.", ["Sahne"], 1, "1:1")


def test_scene_subtitles_are_valid_utf8_srt(tmp_path):
    from app.video_pipeline import write_scene_subtitles

    out = write_scene_subtitles(["İlk sahne", "İkinci sahne"], 10.0, tmp_path / "captions.srt")
    text = out.read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:05,000" in text
    assert "00:00:05,000 --> 00:00:10,000" in text
    assert "İlk sahne" in text and "İkinci sahne" in text
    assert text.startswith("1\n00:00:00,000 --> 00:00:05,000\n")
    assert "\\n" not in text
    assert text.count("\n\n") == 1


@pytest.mark.parametrize("scenes,duration", [
    (["Geçerli sahne", "   "], 10.0),
    (["Bir", "İki"], 0.001),
])
def test_scene_subtitles_reject_invalid_cues(tmp_path, scenes, duration):
    from app.video_pipeline import write_scene_subtitles

    with pytest.raises(ValueError):
        write_scene_subtitles(scenes, duration, tmp_path / "invalid.srt")


def test_tts_rejects_non_mp3_success_response(tmp_path, monkeypatch):
    import app.video_pipeline as pipeline

    class Response:
        content = b"<html>provider error</html>"
        def raise_for_status(self):
            return None

    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "test-voice")
    monkeypatch.setattr(pipeline.requests, "post", lambda *args, **kwargs: Response())
    output = tmp_path / "voice.mp3"

    with pytest.raises(RuntimeError, match="geçerli MP3"):
        pipeline.synthesize_turkish("Türkçe test metni", output)
    assert not output.exists()


def test_tts_persists_valid_mp3_payload(tmp_path, monkeypatch):
    import app.video_pipeline as pipeline

    class Response:
        content = b"ID3" + b"\x04\x00\x00" + b"\x00\x00\x00\x00" + b"audio"
        def raise_for_status(self):
            return None

    monkeypatch.setenv("ELEVENLABS_API_KEY", "test-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "test-voice")
    monkeypatch.setattr(pipeline.requests, "post", lambda *args, **kwargs: Response())
    output = tmp_path / "voice.mp3"

    pipeline.synthesize_turkish("Türkçe test metni", output)
    assert output.read_bytes().startswith(b"ID3")
