import json
import os
import stat

from app.youtube_publish import _persist_refreshed_credentials


class FakeCredentials:
    def to_json(self):
        return json.dumps({"token": "test-only", "refresh_token": "rotated"})


def test_refreshed_oauth_token_is_atomically_persisted_with_private_permissions(tmp_path):
    token = tmp_path / "secrets" / "youtube-token.json"
    _persist_refreshed_credentials(FakeCredentials(), token)

    assert json.loads(token.read_text(encoding="utf-8")) == {
        "token": "test-only", "refresh_token": "rotated"
    }
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    assert sorted(path.name for path in token.parent.iterdir()) == [token.name]
