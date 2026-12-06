import pytest
from fastapi import HTTPException

from app import main
from app.pipeline_schemas import PublishRequest


def test_publish_rejects_missing_server_token(monkeypatch):
    monkeypatch.setattr(main.settings, "api_token", "")
    payload = PublishRequest(path="output/video.mp4", title="Test", approved=True)
    with pytest.raises(HTTPException) as exc:
        main.publish(payload, authorization="Bearer attacker-controlled")
    assert exc.value.status_code == 401


def test_publish_rejects_wrong_server_token(monkeypatch):
    monkeypatch.setattr(main.settings, "api_token", "configured-secret")
    payload = PublishRequest(path="output/video.mp4", title="Test", approved=True)
    with pytest.raises(HTTPException) as exc:
        main.publish(payload, authorization="Bearer wrong-secret")
    assert exc.value.status_code == 401
