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


def test_oauth_token_permissions_are_restricted(tmp_path):
    import os
    from app.youtube_publish import _secure_token_file

    token = tmp_path / "token.json"
    token.write_text("{}")
    os.chmod(token, 0o644)

    _secure_token_file(token)

    assert os.stat(token).st_mode & 0o777 == 0o600


def test_oauth_token_permissions_fail_closed(tmp_path, monkeypatch):
    from app.youtube_publish import _secure_token_file

    token = tmp_path / "token.json"
    token.write_text("{}")
    monkeypatch.setattr(
        "app.youtube_publish.os.chmod",
        lambda *_: (_ for _ in ()).throw(PermissionError()),
    )
    with pytest.raises(RuntimeError, match="güvenli hale getirilemedi"):
        _secure_token_file(token)


def test_oauth_token_file_must_exist(tmp_path):
    from app.youtube_publish import _secure_token_file

    with pytest.raises(RuntimeError, match="bulunamadı"):
        _secure_token_file(tmp_path / "missing.json")

def test_oauth_token_must_live_on_railway_volume(tmp_path, monkeypatch):
    from app.youtube_publish import _secure_token_file

    volume = tmp_path / "volume"
    volume.mkdir()
    outside = tmp_path / "token.json"
    outside.write_text("{}")
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(volume))

    with pytest.raises(PermissionError, match="kalıcı volume"):
        _secure_token_file(outside)


def test_oauth_token_inside_railway_volume_is_accepted(tmp_path, monkeypatch):
    from app.youtube_publish import _secure_token_file

    volume = tmp_path / "volume"
    volume.mkdir()
    token = volume / "token.json"
    token.write_text("{}")
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(volume))

    assert _secure_token_file(token) == token.resolve()


def test_oauth_requires_explicit_youtube_upload_scope():
    from types import SimpleNamespace
    from app.youtube_publish import _require_youtube_upload_scope

    with pytest.raises(RuntimeError, match="youtube.upload"):
        _require_youtube_upload_scope(SimpleNamespace(granted_scopes=["openid"]))


def test_oauth_accepts_explicit_youtube_upload_scope():
    from types import SimpleNamespace
    from app.youtube_publish import _require_youtube_upload_scope

    _require_youtube_upload_scope(SimpleNamespace(
        granted_scopes=["https://www.googleapis.com/auth/youtube.upload"]
    ))


def test_relative_oauth_token_path_resolves_inside_railway_volume(tmp_path, monkeypatch):
    from app.youtube_publish import _resolve_token_path

    volume = tmp_path / "data"
    volume.mkdir()
    monkeypatch.setenv("RAILWAY_VOLUME_MOUNT_PATH", str(volume))

    assert _resolve_token_path("token.json") == (volume / "token.json").resolve()
