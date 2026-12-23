import importlib.util
import json
import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL")
spec = importlib.util.spec_from_file_location(
    "daily_short", Path(__file__).resolve().parents[1] / "daily" / "daily_short.py")
ds = importlib.util.module_from_spec(spec)
sys.modules["daily_short"] = ds
spec.loader.exec_module(ds)


def reply(words_per_scene):
    script = {"title": "t", "topic": "k", "scenes": [
        {"text": " ".join(["kelime"] * words_per_scene), "image": "x"} for _ in range(7)]}
    return {"choices": [{"message": {"content": json.dumps(script)}}]}


def run(monkeypatch, replies):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setattr(ds.time, "sleep", lambda s: None)
    it = iter(replies)

    def fake(*a, **k):
        x = next(it)
        if isinstance(x, Exception):
            raise x
        return x
    monkeypatch.setattr(ds, "_post_json", fake)
    script = ds.write_script([])
    return sum(len(s["text"].split()) for s in script["scenes"])


def test_api_error_is_retried(monkeypatch):
    assert run(monkeypatch, [RuntimeError("HTTP 429"), reply(18)]) == 126


def test_wrong_length_is_rewritten(monkeypatch):
    assert run(monkeypatch, [reply(30), reply(18)]) == 126


def test_closest_script_is_used_when_none_fit(monkeypatch):
    assert run(monkeypatch, [reply(40), reply(25), reply(30), reply(5)]) == 175


def test_all_failures_raise(monkeypatch):
    with pytest.raises(RuntimeError):
        run(monkeypatch, [RuntimeError("HTTP 500")] * 4)
