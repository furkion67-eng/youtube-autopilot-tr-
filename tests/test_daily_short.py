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


def pictures(monkeypatch, tmp_path, scores, people=True, n=1):
    prompts = []
    monkeypatch.delenv("CF_ACCOUNT_ID", raising=False)
    monkeypatch.setattr(ds.time, "sleep", lambda s: None)

    def fetch(prompt, seed, out, tries=5):
        prompts.append(prompt)
        out.write_bytes(b"x")
        return True
    it = iter(scores)
    monkeypatch.setattr(ds, "fetch_image", fetch)
    monkeypatch.setattr(ds, "check_image", lambda p, s: (next(it), ""))
    script = {"characters": "CHARS", "scenes": [{"image": "a ship", "people": people}] * n}
    return [p.name for p in ds.make_images(script, tmp_path)], prompts


def test_bad_drawing_is_redrawn(monkeypatch, tmp_path):
    names, _ = pictures(monkeypatch, tmp_path, [2, 9])
    assert names == ["img_0_1.jpg"]


def test_best_drawing_is_kept_and_last_try_hides_faces(monkeypatch, tmp_path):
    names, prompts = pictures(monkeypatch, tmp_path, [3, 6, 5])
    assert names == ["img_0_1.jpg"]
    assert "no visible faces" in prompts[2] and "CHARS" not in prompts[2]


def test_rejected_scene_borrows_a_good_picture(monkeypatch, tmp_path):
    names, _ = pictures(monkeypatch, tmp_path, [1, 2, 3, 8], n=2)
    assert names == ["img_1_0.jpg", "img_1_0.jpg"]


def test_unchecked_picture_is_accepted(monkeypatch, tmp_path):
    names, prompts = pictures(monkeypatch, tmp_path, [None], people=False)
    assert names == ["img_0_0.jpg"] and "CHARS" not in prompts[0]
