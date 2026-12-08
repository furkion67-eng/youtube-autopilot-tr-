from pathlib import Path

import pytest

from app.main import _resolve_publish_path


def test_relative_output_prefixed_path_resolves_inside_configured_output_dir(monkeypatch, tmp_path):
    output = tmp_path / "output"
    output.mkdir()
    video = output / "clip.mp4"
    video.write_bytes(b"mp4")
    monkeypatch.setenv("OUTPUT_DIR", str(output))
    monkeypatch.chdir(tmp_path / "elsewhere" if (tmp_path / "elsewhere").exists() else tmp_path)

    assert Path(_resolve_publish_path("output/clip.mp4")) == video.resolve()


def test_relative_filename_resolves_inside_configured_output_dir(monkeypatch, tmp_path):
    output = tmp_path / "artifacts"
    output.mkdir()
    video = output / "clip.mp4"
    video.write_bytes(b"mp4")
    monkeypatch.setenv("OUTPUT_DIR", str(output))

    assert Path(_resolve_publish_path("clip.mp4")) == video.resolve()


def test_relative_traversal_cannot_escape_output_dir(monkeypatch, tmp_path):
    output = tmp_path / "output"
    output.mkdir()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"mp4")
    monkeypatch.setenv("OUTPUT_DIR", str(output))

    with pytest.raises(ValueError, match="OUTPUT_DIR"):
        _resolve_publish_path("../outside.mp4")
