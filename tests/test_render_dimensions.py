def test_mp4_rejects_wrong_render_dimensions(monkeypatch, tmp_path):
    video = tmp_path / "wrong-size.mp4"
    video.write_bytes(b"fixture")
    monkeypatch.setattr("app.youtube_publish.subprocess.run", lambda *args, **kwargs: _probe({
        "format": {"format_name": "mov,mp4,m4a", "duration": "12.5"},
        "streams": [{"codec_type": "video", "width": 1920, "height": 1080}, {"codec_type": "audio"}],
    }))
    with pytest.raises(ValueError, match="beklenen 1080x1920 değil"):
        _validate_mp4(video, expected_dimensions=(1080, 1920))
