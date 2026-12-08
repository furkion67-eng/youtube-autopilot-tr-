import os
from pathlib import Path

import pytest

from app.main import _resolve_publish_path


def test_publish_accepts_mp4_inside_output_dir(tmp_path, monkeypatch):
    output = tmp_path / "output"
    output.mkdir()
    video = output / "ready.mp4"
    video.write_bytes(b"mp4")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    assert _resolve_publish_path("output/ready.mp4") == str(video.resolve())


@pytest.mark.parametrize("name", ["outside.mp4", "../outside.mp4", "notes.txt"])
def test_publish_rejects_files_outside_output_or_non_mp4(tmp_path, monkeypatch, name):
    output = tmp_path / "output"
    output.mkdir()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"mp4")
    (tmp_path / "notes.txt").write_text("not video")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    with pytest.raises((ValueError, FileNotFoundError)):
        _resolve_publish_path(name)


def test_publish_rejects_symlink_escape(tmp_path, monkeypatch):
    output = tmp_path / "output"
    output.mkdir()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"mp4")
    (output / "escape.mp4").symlink_to(outside)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    with pytest.raises(ValueError):
        _resolve_publish_path("output/escape.mp4")
