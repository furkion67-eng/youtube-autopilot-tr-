from app.main import _is_persistent_path


def test_path_inside_volume_is_persistent(tmp_path):
    mount = tmp_path / "volume"
    target = mount / "data" / "autopilot.sqlite3"
    assert _is_persistent_path(target, str(mount))


def test_path_outside_volume_is_not_persistent(tmp_path):
    mount = tmp_path / "volume"
    target = tmp_path / "container" / "autopilot.sqlite3"
    assert not _is_persistent_path(target, str(mount))


def test_missing_volume_mount_is_not_persistent(tmp_path):
    assert not _is_persistent_path(tmp_path / "data.sqlite3", "")


def test_symlink_escape_is_not_persistent(tmp_path):
    mount = tmp_path / "volume"
    mount.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = mount / "escape"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        return
    assert not _is_persistent_path(link / "db.sqlite3", str(mount))
