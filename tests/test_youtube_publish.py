import pytest

from app.youtube_publish import upload_video


def test_publish_requires_explicit_approval():
    with pytest.raises(PermissionError, match="approved=true"):
        upload_video("output/video.mp4", "Başlık", approved=False)


def test_public_publish_requires_separate_opt_in(tmp_path, monkeypatch):
    output = tmp_path / "output"
    output.mkdir()
    video = output / "video.mp4"
    video.write_bytes(b"mp4")
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    monkeypatch.delenv("ALLOW_PUBLIC_PUBLISH", raising=False)
    with pytest.raises(PermissionError, match="ALLOW_PUBLIC_PUBLISH"):
        upload_video(str(video), "Başlık", privacy="public", approved=True)


def test_publish_rejects_path_outside_output_dir(tmp_path, monkeypatch):
    output = tmp_path / "output"
    output.mkdir()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"mp4")
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    with pytest.raises(PermissionError, match="OUTPUT_DIR"):
        upload_video(str(outside), "Başlık", approved=True)


def test_publish_rejects_empty_mp4(tmp_path, monkeypatch):
    output = tmp_path / "output"
    output.mkdir()
    video = output / "empty.mp4"
    video.write_bytes(b"")
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    with pytest.raises(FileNotFoundError, match="boş"):
        upload_video(str(video), "Başlık", approved=True)
