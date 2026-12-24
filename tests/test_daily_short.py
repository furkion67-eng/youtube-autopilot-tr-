import importlib.util
import json
import random
import sys
from pathlib import Path

import pytest

pytest.importorskip("PIL")
from PIL import Image  # noqa: E402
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


def paint(path, look):
    """A picture whose layout depends only on `look`: same look, same composition."""
    rnd = random.Random(look)
    im = Image.new("RGB", (90, 160))
    for y in range(8):
        for x in range(5):
            im.paste((rnd.randrange(256),) * 3, (x * 18, y * 20, x * 18 + 18, y * 20 + 20))
    im.save(path)


def pictures(monkeypatch, tmp_path, scores, people=True, n=1, looks=None, cloudflare=False, per_scene=1):
    prompts, seeds = [], []
    for k in ("CF_ACCOUNT_ID", "CF_API_TOKEN"):
        if cloudflare:
            monkeypatch.setenv(k, "test")
        else:
            monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(ds.time, "sleep", lambda s: None)
    look = iter(looks or range(1000))

    def fetch(prompt, seed, out, tries=5):
        prompts.append(prompt)
        seeds.append(seed)
        paint(out, next(look))
        return True
    it = iter(scores)
    monkeypatch.setattr(ds, "fetch_image_cf" if cloudflare else "fetch_image", fetch)
    monkeypatch.setattr(ds, "check_image", lambda p, s: (next(it), ""))
    script = {"characters": "CHARS", "scenes": [
        {"text": "x", "images": [{"image": "a ship", "people": people}] * per_scene}] * n}
    names = [[p.name for p in g] for g in ds.make_images(script, tmp_path)]
    pictures.seeds = seeds
    return names, prompts


def test_bad_drawing_is_redrawn(monkeypatch, tmp_path):
    names, _ = pictures(monkeypatch, tmp_path, [2, 9])
    assert names == [["img_0a_1.jpg"]]


def test_best_drawing_is_kept_and_last_try_hides_faces(monkeypatch, tmp_path):
    names, prompts = pictures(monkeypatch, tmp_path, [3, 6, 5])
    assert names == [["img_0a_1.jpg"]]
    assert "no visible faces" in prompts[2] and "CHARS" not in prompts[2]


def test_rejected_scene_borrows_a_good_picture(monkeypatch, tmp_path):
    names, _ = pictures(monkeypatch, tmp_path, [1, 2, 3, 8], n=2)
    assert names == [["img_1a_0.jpg"], ["img_1a_0.jpg"]]


def test_unchecked_picture_is_accepted(monkeypatch, tmp_path):
    names, prompts = pictures(monkeypatch, tmp_path, [None], people=False)
    assert names == [["img_0a_0.jpg"]] and "CHARS" not in prompts[0]


def test_every_scene_gets_two_different_pictures(monkeypatch, tmp_path):
    names, _ = pictures(monkeypatch, tmp_path, [9] * 14, n=7, cloudflare=True, per_scene=2)
    assert [len(g) for g in names] == [2] * 7
    assert len({x for g in names for x in g}) == 14
    assert len(set(pictures.seeds)) == 14  # one shared seed repeats the composition


def test_copy_of_an_earlier_picture_is_redrawn(monkeypatch, tmp_path):
    # scene 2 first comes back as scene 1's picture, then as something new
    names, _ = pictures(monkeypatch, tmp_path, [9] * 3, n=2, looks=[1, 1, 2], cloudflare=True)
    assert names == [["img_0a_0.jpg"], ["img_1a_1.jpg"]]


def test_second_picture_that_stays_a_copy_is_left_out(monkeypatch, tmp_path):
    names, _ = pictures(monkeypatch, tmp_path, [9] * 4, looks=[1] * 4, cloudflare=True, per_scene=2)
    assert names == [["img_0a_0.jpg"]]


def test_cloudflare_request_never_carries_a_reference_picture(monkeypatch, tmp_path):
    monkeypatch.setenv("CF_ACCOUNT_ID", "a")
    monkeypatch.setenv("CF_API_TOKEN", "t")
    sent = []

    def refuse(req, timeout=0):
        sent.append(req.data)
        raise OSError("offline")
    monkeypatch.setattr(ds.urllib.request, "urlopen", refuse)
    monkeypatch.setattr(ds.time, "sleep", lambda s: None)
    assert ds.fetch_image_cf("a ship", 1, tmp_path / "x.jpg") is False
    assert sent and all(b"input_image" not in b for b in sent)


def test_older_one_picture_scripts_still_work():
    assert ds.scene_pictures({"image": "x", "people": False}) == [{"image": "x", "people": False}]
    assert ds.scene_pictures({"text": "t", "images": ["a", "b", "c"]}) == [
        {"image": "a", "people": True}, {"image": "b", "people": True}]


def test_clean_copy_beats_a_broken_new_picture(monkeypatch, tmp_path):
    names, _ = pictures(monkeypatch, tmp_path, [9, 9, 1, 1], n=2, looks=[1, 1, 2, 3], cloudflare=True)
    assert names == [["img_0a_0.jpg"], ["img_1a_0.jpg"]]
