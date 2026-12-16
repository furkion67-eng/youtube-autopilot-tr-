"""Merak Kutusu: produce one Turkish YouTube Short and upload it.

Runs unattended in GitHub Actions. Steps:
  1. Groq (OpenAI-compatible) writes a short "did you know" script as JSON.
  2. edge-tts narrates it with a Turkish neural voice (free, no key).
  3. Pillow + FFmpeg render a 1080x1920 video with one caption card per scene.
  4. YouTube Data API uploads it (resumable upload, refresh-token auth).

Secrets come only from environment variables:
  GROQ_API_KEY, YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
Nothing secret is printed or written to disk.
"""
from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import random
import re
import subprocess
import sys
import textwrap
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
VOICE = os.getenv("TTS_VOICE", "tr-TR-AhmetNeural")
UA = "merak-kutusu-shorts/1.0 (+https://github.com/furkion67-eng/youtube-autopilot-tr-)"
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
CATEGORIES = [
    "Osmanlı tarihi", "antik uygarlıklar", "uzay ve gökbilim", "insan vücudu",
    "hayvanlar dünyası", "okyanuslar", "icatlar ve mucitler", "dünya tarihi",
    "coğrafya ve ilginç yerler", "dil ve kelimelerin kökeni", "bilim tarihi",
    "Türkiye'nin ilginç yerleri", "doğa olayları", "teknolojinin tarihi",
]
PALETTE = [((20, 24, 46), (255, 196, 0)), ((10, 38, 33), (98, 230, 170)),
           ((42, 16, 40), (255, 120, 170)), ((14, 30, 52), (110, 190, 255))]


def log(msg: str) -> None:
    print(f"[merak] {msg}", flush=True)


# ---------------------------------------------------------------- script ----
def _post_json(url: str, payload: dict, headers: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode()[:300]}") from None


def write_script(history: list[str]) -> dict:
    key = os.environ["GROQ_API_KEY"]
    category = random.choice(CATEGORIES)
    recent = "; ".join(history[-60:]) or "yok"
    system = textwrap.dedent("""
        Sen "Merak Kutusu" adlı Türkçe YouTube Shorts kanalının senaristisin.
        Görevin: tek bir şaşırtıcı ama DOĞRULANMIŞ, iyi belgelenmiş bilgi seçip
        40-50 saniyelik bir anlatım yazmak.
        Kurallar:
        - Sadece ansiklopedilerde yer alan, tartışmasız bilgiler. Emin olmadığın
          rakam, tarih veya isim kullanma; efsaneyi gerçek gibi anlatma.
        - İlk cümle merak uyandıran bir kanca olsun, kanal tanıtımı ve "abone ol"
          ile başlama.
        - Doğal, akıcı, konuşma dilinde Türkçe. Toplam 95-125 kelime.
        - 5 ila 7 sahne. Her sahne 1-2 kısa cümle.
        - Sadece JSON döndür, başka hiçbir şey yazma.
        JSON şeması:
        {"topic": "kısa konu adı", "title": "en fazla 70 karakter, merak uyandıran",
         "scenes": ["sahne 1 metni", "..."],
         "description": "2-3 cümlelik açıklama", "tags": ["5-10 etiket"]}
    """).strip()
    user = f"Kategori: {category}. Daha önce işlenen konular (tekrar etme): {recent}"
    last_err = None
    for attempt in range(3):
        data = _post_json(
            "https://api.groq.com/openai/v1/chat/completions",
            {"model": MODEL, "temperature": 0.9, "max_tokens": 4096,
             "response_format": {"type": "json_object"},
             "messages": [{"role": "system", "content": system},
                          {"role": "user", "content": user}]},
            {"Authorization": f"Bearer {key}"})
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        try:
            script = json.loads(content)
            scenes = [s.strip() for s in script["scenes"] if str(s).strip()]
            if 4 <= len(scenes) <= 8 and script.get("title"):
                script["scenes"] = scenes
                script["category"] = category
                return script
            last_err = f"bad shape: {len(scenes)} scenes"
        except Exception as e:  # noqa: BLE001 - retry on any parse problem
            last_err = repr(e)
        log(f"script attempt {attempt + 1} rejected ({last_err}); retrying")
    raise RuntimeError(f"Could not get a valid script: {last_err}")


# ----------------------------------------------------------------- voice ----
async def _tts(text: str, out: Path) -> None:
    import edge_tts
    await edge_tts.Communicate(text, VOICE, rate="+6%").save(str(out))


def _gtts(text: str, out: Path) -> None:
    from gtts import gTTS
    gTTS(text=text, lang="tr").save(str(out))


def narrate(scenes: list[str], workdir: Path) -> list[tuple[Path, float]]:
    """Edge neural voice first; Google TTS as a fallback so a day is never lost."""
    parts = []
    engine = "edge"
    for i, text in enumerate(scenes):
        mp3 = workdir / f"voice_{i}.mp3"
        if engine == "edge":
            try:
                asyncio.run(_tts(text, mp3))
            except Exception as e:  # noqa: BLE001
                log(f"edge-tts failed ({type(e).__name__}); switching to Google TTS")
                engine = "gtts"
        if engine == "gtts":
            _gtts(text, mp3)
        parts.append((mp3, probe_duration(mp3)))
    log(f"narration engine: {engine}")
    return parts


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


# ---------------------------------------------------------------- render ----
def tr_upper(text: str) -> str:
    return text.replace("i", "İ").replace("ı", "I").upper()


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    for d in ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu"]:
        for n in names:
            p = Path(d) / n
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def make_card(text: str, index: int, total: int, topic: str, out: Path, colors) -> None:
    bg, accent = colors
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    # soft vignette band
    for y in range(H):
        shade = int(18 * abs(y - H / 2) / (H / 2))
        d.line([(0, y), (W, y)], fill=tuple(max(0, c - shade) for c in bg))
    d.text((W // 2, 170), "MERAK KUTUSU", font=_font(54), fill=accent, anchor="mm")
    d.text((W // 2, 245), tr_upper(topic)[:34], font=_font(34, bold=False),
           fill=(220, 220, 230), anchor="mm")
    size = 76
    font = _font(size)
    lines = _wrap(d, text, font, W - 160)
    while len(lines) > 7 and size > 52:
        size -= 6
        font = _font(size)
        lines = _wrap(d, text, font, W - 160)
    line_h = int(size * 1.32)
    y = H // 2 - (len(lines) * line_h) // 2
    for line in lines:
        d.text((W // 2 + 3, y + 3), line, font=font, fill=(0, 0, 0), anchor="mt")
        d.text((W // 2, y), line, font=font, fill=(255, 255, 255), anchor="mt")
        y += line_h
    # progress dots
    gap = 44
    x0 = W // 2 - gap * (total - 1) // 2
    for i in range(total):
        r = 11 if i == index else 7
        c = accent if i <= index else (90, 90, 110)
        d.ellipse([x0 + i * gap - r, H - 230 - r, x0 + i * gap + r, H - 230 + r], fill=c)
    img.save(out)


def render(script: dict, voice_parts: list[tuple[Path, float]], workdir: Path, out: Path) -> float:
    colors = random.choice(PALETTE)
    concat_lines, audio_lines = [], []
    total = 0.0
    for i, (text, (mp3, dur)) in enumerate(zip(script["scenes"], voice_parts)):
        card = workdir / f"card_{i}.png"
        make_card(text, i, len(voice_parts), script.get("topic", ""), card, colors)
        hold = dur + 0.25
        total += hold
        concat_lines += [f"file '{card.name}'", f"duration {hold:.3f}"]
        audio_lines.append(f"file '{mp3.name}'")
    concat_lines.append(f"file 'card_{len(voice_parts) - 1}.png'")
    (workdir / "video.txt").write_text("\n".join(concat_lines) + "\n")
    (workdir / "audio.txt").write_text("\n".join(audio_lines) + "\n")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "audio.txt",
                    "-af", "apad=pad_dur=0.25", "-c:a", "aac", "-b:a", "160k", "voice.m4a"],
                   cwd=workdir, check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "video.txt",
                    "-i", "voice.m4a", "-vf", "fps=30,format=yuv420p", "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "21", "-c:a", "copy", "-shortest",
                    "-movflags", "+faststart", str(out.resolve())], cwd=workdir, check=True)
    return total


# ---------------------------------------------------------------- upload ----
def access_token() -> str:
    body = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=body, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())["access_token"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"OAuth token refresh failed: HTTP {e.code} {e.read().decode()[:200]}") from None


def upload(path: Path, script: dict, privacy: str) -> str:
    token = access_token()
    title = script["title"].strip()[:95]
    if "#shorts" not in title.lower():
        title = f"{title} #shorts"[:100]
    description = (script.get("description", "").strip() +
                   "\n\nHer gün yeni bir merak: Merak Kutusu."
                   "\nBu videonun anlatımı ve seslendirmesi yapay zekâ yardımıyla hazırlanmıştır."
                   "\n#shorts #bilgi #merakkutusu")
    tags = [t for t in script.get("tags", []) if isinstance(t, str)][:12] + ["shorts", "merak kutusu"]
    meta = {
        "snippet": {"title": title, "description": description[:4900], "tags": tags,
                    "categoryId": "27", "defaultLanguage": "tr", "defaultAudioLanguage": "tr"},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False,
                   "containsSyntheticMedia": True},
    }
    size = path.stat().st_size
    init = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        data=json.dumps(meta).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    try:
        with urllib.request.urlopen(init, timeout=60) as r:
            location = r.headers["Location"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Upload init failed: HTTP {e.code} {e.read().decode()[:400]}") from None
    put = urllib.request.Request(location, data=path.read_bytes(), method="PUT",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4"})
    try:
        with urllib.request.urlopen(put, timeout=600) as r:
            video = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Upload failed: HTTP {e.code} {e.read().decode()[:400]}") from None
    return video["id"]


# ------------------------------------------------------------------ main ----
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--history", default="history/topics.json")
    ap.add_argument("--privacy", default=os.getenv("YT_PRIVACY", "private"),
                    choices=["private", "unlisted", "public"])
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--script-json", help="use this script file instead of calling the LLM")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    hist_path = Path(args.history)
    history = json.loads(hist_path.read_text()) if hist_path.exists() else []

    script = (json.loads(Path(args.script_json).read_text()) if args.script_json
              else write_script(history))
    log(f"topic: {script.get('topic')} | title: {script['title']} | scenes: {len(script['scenes'])}")
    (out / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2))

    voice = narrate(script["scenes"], out)
    stamp = dt.datetime.utcnow().strftime("%Y%m%d-%H%M")
    video = out / f"merak-kutusu-{stamp}.mp4"
    seconds = render(script, voice, out, video)
    log(f"rendered {video.name}: {seconds:.1f}s, {video.stat().st_size // 1024} KB")
    if seconds > 175:
        raise RuntimeError("Video longer than the 3-minute Shorts limit")

    if args.no_upload:
        log("upload skipped (--no-upload)")
    else:
        vid = upload(video, script, args.privacy)
        log(f"uploaded: https://youtube.com/shorts/{vid} (privacy={args.privacy})")
        (out / "video_id.txt").write_text(vid)

    history.append(script.get("topic") or script["title"])
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    hist_path.write_text(json.dumps(history[-300:], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
