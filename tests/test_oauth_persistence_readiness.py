from app.main import _is_persistent_file


def test_oauth_token_must_exist_inside_persistent_volume(tmp_path):
    volume = tmp_path / "volume"
    volume.mkdir()
    token = volume / "oauth" / "token.json"
    token.parent.mkdir()
    token.write_text("test-token", encoding="utf-8")

    assert _is_persistent_file(str(token), str(volume))


def test_oauth_token_outside_volume_is_not_persistent(tmp_path):
    volume = tmp_path / "volume"
    volume.mkdir()
    token = tmp_path / "ephemeral-token.json"
    token.write_text("test-token", encoding="utf-8")

    assert not _is_persistent_file(str(token), str(volume))


def test_missing_token_or_mount_is_not_persistent(tmp_path):
    volume = tmp_path / "volume"
    volume.mkdir()

    assert not _is_persistent_file(str(volume / "missing.json"), str(volume))
    assert not _is_persistent_file(str(volume / "missing.json"), "")
