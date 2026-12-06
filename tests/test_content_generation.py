import json
from unittest.mock import Mock
import pytest

from app import content_generation


def test_generate_content_validates_provider_output(monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", "test-key")
    payload = {
        "title": "Türkçe başlık",
        "description": "Açıklama",
        "tags": ["shorts"],
        "narration": "Bu, test için hazırlanmış yeterince uzun bir Türkçe seslendirme metnidir.",
        "scenes": ["İlk sahne", "İkinci sahne"],
    }
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"choices": [{"message": {"content": json.dumps(payload)}}]}
    monkeypatch.setattr(content_generation.requests, "post", lambda *a, **k: response)
    result = content_generation.generate_content("Yapay zekâ")
    assert result["title"] == payload["title"]
    assert result["scenes"] == payload["scenes"]


def test_generate_content_requires_api_key(monkeypatch):
    monkeypatch.delenv("MODEL_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="MODEL_API_KEY"):
        content_generation.generate_content("Yapay zekâ")


def test_generate_content_rejects_invalid_provider_output(monkeypatch):
    monkeypatch.setenv("MODEL_API_KEY", "test-key")
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"choices": [{"message": {"content": '{"title":"x","scenes":[]}'}}]}
    monkeypatch.setattr(content_generation.requests, "post", lambda *a, **k: response)
    with pytest.raises(ValueError):
        content_generation.generate_content("Yapay zekâ")
