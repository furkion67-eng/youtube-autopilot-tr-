"""Merak Kutusu: produce one Turkish story-style YouTube Short and upload it.

Runs unattended in GitHub Actions. Steps:
  1. Groq (OpenAI-compatible) writes a short story-style script as JSON:
     narration per scene plus two different English illustration prompts per scene.
  2. Cloudflare FLUX.2 draws two different cartoon pictures per scene (without
     its keys Pollinations draws one). Near-copies of an earlier picture are
     redrawn. If nothing can be fetched, a colour card is used.
  3. edge-tts narrates each scene with a Turkish neural voice and reports
     word timings (Google TTS is the fallback, with estimated timings).
  4. FFmpeg renders 1080x1920: slow zoom on each illustration, word-by-word
     captions with the spoken word highlighted, channel/episode header.
  5. YouTube Data API uploads it (resumable upload, refresh-token auth).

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
import subprocess
import sys
import textwrap
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
VOICE = os.getenv("TTS_VOICE", "tr-TR-AhmetNeural")
UA = "merak-kutusu-shorts/2.0 (+https://github.com/furkion67-eng/youtube-autopilot-tr-)"
MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
ART_STYLE = ("flat 2D cartoon illustration, thick clean black outlines, simple cel shading, "
             "bright colors, crisp sharp lines, simple clean background, one clear subject")
# Small, simple faces are what the free image models can draw reliably.
PEOPLE_STYLE = ("at most two people, full body, medium-wide shot, well separated, simple cartoon "
                "faces with two small dot eyes, simple hands")
SAFE_STYLE = ("wide shot, people only as small distant figures seen from behind, no visible faces, "
              "focus on the place and the objects")
NO_PEOPLE = "no people, no faces"
CATEGORIES = [
    "Osmanlı tarihi", "antik uygarlıklar", "uzay ve gökbilim", "insan vücudu",
    "hayvanlar dünyası", "okyanuslar", "icatlar ve mucitler", "dünya tarihi",
    "coğrafya ve ilginç yerler", "kelimelerin kökeni", "bilim tarihi",
    "Türkiye'nin ilginç yerleri", "doğa olayları", "teknolojinin tarihi",
    "ünlü kazalar ve tesadüfler", "kaşifler ve keşifler",
]
PALETTE = [((20, 24, 46), (255, 196, 0)), ((10, 38, 33), (98, 230, 170)),
           ((42, 16, 40), (255, 120, 170)), ((14, 30, 52), (110, 190, 255))]


def log(msg: str) -> None:
    print(f"[merak] {msg}", flush=True)


def tr_upper(text: str) -> str:
    return text.replace("i", "İ").replace("ı", "I").upper()


# ---------------------------------------------------------------- script ----
def _post_json(url: str, payload: dict, headers: dict, timeout: int = 120) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": UA, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode()[:300]}") from None


SYSTEM_PROMPT = textwrap.dedent("""
    Sen "Merak Kutusu" adlı Türkçe YouTube Shorts kanalının hikâye anlatıcısısın.
    Gerçek ve iyi belgelenmiş tek bir olayı, 45-60 saniyelik kısa bir HİKÂYE gibi anlat.

    Doğruluk kuralları (en önemlisi):
    - Sadece ansiklopedilerde yer alan, tartışmasız olaylar. Emin olmadığın rakam,
      tarih veya isim kullanma. Efsaneyi gerçek gibi anlatma.
    - Diyalog ekleyeceksen kısa tut ve gerçekte söylendiği bilinmiyorsa
      sahneyi canlandırma olarak yaz, tarihî alıntı gibi sunma.
    - Peygamberleri, din büyüklerini, yaşayan gerçek kişileri ya da çocukları
      konu alan hikâyeler seçme.

    Anlatım:
    - 1. sahne güçlü bir kanca: en fazla 10 kelime, izleyiciyi ilk 2 saniyede yakalayan
      şaşırtıcı bir iddia ya da soru. Arka plan bilgisiyle ya da tarihle başlama.
      "Merhaba", kanal tanıtımı veya "abone ol" ile başlama.
    - Cevabı/sürprizi en sona sakla; ortada merakı canlı tut.
    - Sonra olayı sırayla anlat: kim, nerede, ne oldu, gerilim, sürpriz son.
    - Son sahne kısa bir ders ya da izleyiciye soru ile bitsin.
    - Sesli okunacağını unutma: bir arkadaşına heyecanla anlatır gibi yaz. Kısa ve uzun
      cümleleri karıştır, virgül ve soru işaretiyle doğal duraklamalar ver,
      ünlem ve gereksiz sıfat yığınından kaçın.
    - Konuşma dilinde, akıcı Türkçe. Toplam 110-150 kelime, 6-8 sahne,
      her sahne 1-2 kısa cümle.

    Her sahne için İngilizce İKİ AYRI görsel tarifi yaz: ilki sahnenin ilk yarısında,
    ikincisi ikinci yarısında görünecek. Görsel, o cümlede anlatılan ŞEYİ göstersin:
    kara delik anlatılıyorsa kara delik, gemi anlatılıyorsa gemi.
    Videodaki hiçbir görsel diğerine benzemesin: her seferinde ana konuyu, mekânı,
    çekim açısını (geniş manzara, yakın plan nesne, kuş bakışı, kesit, harita) ve
    baskın rengi değiştir. Aynı kişiyi aynı duruşta iki kez gösterme.
    İnsan sadece cümle bir kişiyle ilgiliyse olsun. Döneme uygun kıyafet ve mekân
    yaz (antik Babil, Osmanlı, 1900'ler gibi). Tek ve net bir ana konu, sade arka plan.
    Karakterleri her sahnede aynı kelimelerle tarif et. Görselde yazı olmasın.
    Yüz yakın çekimi, kalabalık, birbirine sarılan ya da üst üste duran insanlar yazma:
    bir görselde en fazla iki kişi olsun. Görsellerin en az yarısı insansız olsun; nesneyi,
    yapıyı, haritayı, doğayı ya da hayvanı göster. "people" alanı, görselde insan
    varsa true, yoksa false olsun.
    Ayrıca "hook" alanına ekranda ilk 3 saniye büyük yazılacak 2-4 kelimelik
    çarpıcı bir başlık yaz (örnek: "38 DAKİKALIK SAVAŞ").

    Sadece JSON döndür:
    {"topic": "kısa konu adı",
     "title": "en fazla 60 karakter; cevabı vermeyen, merak boşluğu bırakan başlık",
     "hook": "2-4 kelime, büyük harf",
     "characters": "ana karakterlerin İngilizce, sabit görünüm tarifi",
     "scenes": [{"text": "Türkçe anlatım", "speaker": "konuşan kişi adı ya da boş",
                 "images": [{"image": "English description of picture 1", "people": false},
                            {"image": "English description of picture 2", "people": true}]}],
     "description": "2-3 cümlelik açıklama", "tags": ["5-10 etiket"]}
""").strip()


MIN_WORDS, MAX_WORDS = 90, 160  # about 40-65 seconds of narration
PICTURES_PER_SCENE = 2


def scene_pictures(scene: dict) -> list[dict]:
    """One or two picture descriptions; also reads the older one-picture format."""
    raw = scene.get("images")
    if not isinstance(raw, list) or not raw:
        raw = [{"image": scene.get("image"), "people": scene.get("people")}]
    out = []
    for x in raw:
        x = x if isinstance(x, dict) else {"image": x}
        text = str(x.get("image") or "").strip()
        if text:
            out.append({"image": text, "people": x.get("people") is not False})
    return out[:PICTURES_PER_SCENE] or [{"image": str(scene.get("text") or ""), "people": True}]


def write_script(history: list[str]) -> dict:
    key = os.environ["GROQ_API_KEY"]
    category = random.choice(CATEGORIES)
    recent = "; ".join(history[-80:]) or "yok"
    user = f"Kategori: {category}. Daha önce anlatılan konular (tekrar etme): {recent}"
    last_err, spare, spare_gap = None, None, 0
    for attempt in range(4):
        try:
            data = _post_json(
                "https://api.groq.com/openai/v1/chat/completions",
                {"model": MODEL, "temperature": 0.9, "max_tokens": 6000,
                 "response_format": {"type": "json_object"},
                 "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                              {"role": "user", "content": user}]},
                {"Authorization": f"Bearer {key}"})
        except (RuntimeError, OSError, ValueError) as e:  # rate limit, timeout, bad reply
            last_err = str(e)[:200]
            log(f"script attempt {attempt + 1} failed ({last_err}); waiting 20s")
            time.sleep(20)
            continue
        content = (data.get("choices") or [{}])[0].get("message", {}).get("content") or ""
        try:
            script = json.loads(content)
            scenes = []
            for s in script["scenes"]:
                text = str(s.get("text", "")).strip()
                if text:
                    scenes.append({"text": text, "speaker": str(s.get("speaker") or "").strip(),
                                   "images": scene_pictures(s)})
            if 5 <= len(scenes) <= 9 and script.get("title"):
                script["scenes"] = scenes
                script["category"] = category
                count = sum(len(x["text"].split()) for x in scenes)
                if MIN_WORDS <= count <= MAX_WORDS:
                    return script
                gap = max(MIN_WORDS - count, count - MAX_WORDS)
                if spare is None or gap < spare_gap:
                    spare, spare_gap = script, gap
                last_err = f"{count} words, want {MIN_WORDS}-{MAX_WORDS}"
            else:
                last_err = f"bad shape: {len(scenes)} scenes"
        except Exception as e:  # noqa: BLE001 - retry on any parse problem
            last_err = repr(e)
        log(f"script attempt {attempt + 1} rejected ({last_err}); retrying")
    if spare is not None:  # a slightly long or short story beats no video today
        log(f"using the script closest to the target length ({last_err})")
        return spare
    raise RuntimeError(f"Could not get a valid script: {last_err}")


# ---------------------------------------------------------------- images ----
def fetch_image(prompt: str, seed: int, out: Path, tries: int = 5) -> bool:
    """Pollinations anonymous tier: max 768x768 area, one request per ~45 s."""
    neg = ("photo, photorealistic, 3d render, blurry, deformed face, crossed eyes, merged faces, "
           "close-up face, crowd, extra limbs, extra fingers, text, watermark")
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt, safe="") +
           f"?width=576&height=1024&seed={seed}&negative_prompt=" + urllib.parse.quote(neg, safe=""))
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=180) as r:
                data = r.read()
            out.write_bytes(data)
            with Image.open(out) as im:
                im.verify()
            return True
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get("Retry-After") or 50) if e.code in (402, 429) else 50
            log(f"image HTTP {e.code}; waiting {wait}s")
            time.sleep(min(wait, 120))
        except Exception as e:  # noqa: BLE001
            log(f"image attempt {attempt + 1} failed: {type(e).__name__}")
            time.sleep(20)
    return False


def fetch_image_cf(prompt: str, seed: int, out: Path) -> bool:
    """Cloudflare Workers AI FLUX.2 [klein] 4B, 768x1344, free daily allocation.

    Never send an earlier picture as a reference: this model also edits images, so
    it repaints the reference and the whole video ends up showing one picture."""
    acct, token = os.getenv("CF_ACCOUNT_ID"), os.getenv("CF_API_TOKEN")
    if not (acct and token):
        return False
    import base64, uuid
    boundary = uuid.uuid4().hex
    fields = {"prompt": prompt, "width": "768", "height": "1344", "seed": str(seed)}
    body = b""
    for k, v in fields.items():
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode()
    body += f"--{boundary}--\r\n".encode()
    url = f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, data=body, method="POST", headers={
                "Authorization": f"Bearer {token}", "User-Agent": UA,
                "Content-Type": f"multipart/form-data; boundary={boundary}"})
            with urllib.request.urlopen(req, timeout=180) as r:
                data = r.read()
                ctype = r.headers.get("Content-Type", "")
            if "json" in ctype or data[:1] == b"{":
                js = json.loads(data.decode())
                res = js.get("result", js)
                b64 = res.get("image") if isinstance(res, dict) else None
                if not b64:
                    raise RuntimeError(f"no image in response: {str(js)[:160]}")
                data = base64.b64decode(b64)
            out.write_bytes(data)
            with Image.open(out) as im:
                im.verify()
            return True
        except urllib.error.HTTPError as e:
            log(f"cloudflare image HTTP {e.code}: {e.read().decode()[:160]}")
            if e.code in (400, 401, 403) and attempt:
                return False
            time.sleep(8)
        except Exception as e:  # noqa: BLE001
            log(f"cloudflare image attempt {attempt + 1} failed: {str(e)[:120]}")
            time.sleep(8)
    return False


QC_MODELS = [m for m in os.getenv(
    "GEMINI_QC_MODELS", "gemini-3.1-flash-lite,gemini-2.5-flash").split(",") if m]
QC_PROMPT = textwrap.dedent("""
    You check cartoon illustrations before they are published. Look closely at every face,
    eye, hand and body. Score 0-10 for drawing quality:
    10 = clean; 7 = only tiny flaws; 4 = a viewer would notice something wrong;
    0-3 = merged or misplaced eyes, melted, smeared or blurry faces, fused bodies, extra limbs.
    Also give 4 or less if the picture is blurry overall, has garbled writing, or does not
    show this scene: "{scene}"
    Reply only with JSON: {{"score": 0, "problem": "short reason, empty if clean"}}
""").strip()
QC_PASS = 7
QC_REJECT = 4  # below this, repeating a neighbouring good picture looks better
IMAGE_TRIES = 3
IMAGE_BUDGET = 17 * 60  # seconds; after this each scene gets a single try


def check_image(path: Path, scene: str) -> tuple[int | None, str]:
    """Score a picture with Gemini vision (free tier). None means no check was possible."""
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        return None, "no GEMINI_API_KEY"
    import base64
    import io
    with Image.open(path) as im:
        buf = io.BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=92)
    body = {"contents": [{"role": "user", "parts": [
                {"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}},
                {"text": QC_PROMPT.format(scene=scene[:300])}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    last = ""
    for model in QC_MODELS:
        try:
            data = _post_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              body, {"x-goog-api-key": key}, timeout=45)
            text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
            js = json.loads(text)
            return max(0, min(10, int(js["score"]))), str(js.get("problem") or "")[:100]
        except Exception as e:  # noqa: BLE001 - the check must never stop the video
            last = f"{model}: {str(e)[:120]}"
    return None, last


SAME_LOOK = 0.80  # layout correlation above this reads as "the same picture again"


def layout(path: Path) -> list[float]:
    """Tiny normalised grey thumbnail: enough to tell whether two pictures share a composition."""
    with Image.open(path) as im:
        px = list(im.convert("L").resize((18, 32), Image.BILINEAR).tobytes())
    mean = sum(px) / len(px)
    norm = sum((v - mean) ** 2 for v in px) ** 0.5 or 1.0
    return [(v - mean) / norm for v in px]


def likeness(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def image_prompt(scene: dict, chars: str, attempt: int) -> str:
    """Characters are described only where people belong; the last try hides faces."""
    if not scene.get("people", True):
        return f"{ART_STYLE}, {NO_PEOPLE}. Scene: {scene['image']}"[:900]
    if attempt >= IMAGE_TRIES - 1:
        return f"{ART_STYLE}, {SAFE_STYLE}. Scene: {scene['image']}"[:900]
    who = f". Characters: {chars[:250]}" if chars else ""
    return f"{ART_STYLE}, {PEOPLE_STYLE}. Scene: {scene['image'][:350]}{who}"[:900]


def make_images(script: dict, workdir: Path) -> list[list[Path]]:
    """Return the pictures of each scene, in the order they appear on screen."""
    seed = random.randint(1, 10_000_000)
    chars = str(script.get("characters") or "")
    use_cf = bool(os.getenv("CF_ACCOUNT_ID") and os.getenv("CF_API_TOKEN"))
    log("image engine: " + ("cloudflare flux-2-klein-4b" if use_cf else "pollinations (free tier)"))
    if not use_cf:
        print("::warning::CF_ACCOUNT_ID / CF_API_TOKEN not set: drawings come from the "
              "low-resolution fallback service", flush=True)
    started = time.monotonic()
    last_pollinations = None
    layouts: dict[str, list[float]] = {}  # accepted pictures, by label
    kept: list[list[Path]] = []

    def draw(pic: dict, label: str, name: str, number: int) -> tuple[Path | None, int | None, bool]:
        """Best of up to IMAGE_TRIES drawings: (path, score, is it a near-copy)."""
        nonlocal last_pollinations
        best: tuple[Path | None, int | None, bool] = (None, None, False)
        best_rank = -1
        for attempt in range(IMAGE_TRIES):
            if attempt and time.monotonic() - started > IMAGE_BUDGET:
                break
            p = workdir / f"img_{name}_{attempt}.jpg"
            prompt = image_prompt(pic, chars, attempt)
            # every picture gets its own seed: one shared seed repeats the composition
            s = seed + number * 7919 + attempt * 101
            ok = use_cf and fetch_image_cf(prompt, s, p)
            if not ok:
                if last_pollinations is not None:  # anonymous limit: one picture per ~45 s
                    time.sleep(max(0, 47 - (time.monotonic() - last_pollinations)))
                ok = fetch_image(prompt, s, p)
                last_pollinations = time.monotonic()
            if not ok:
                break
            score, why = check_image(p, pic["image"])
            mine = layout(p)
            twin, like = max(((k, likeness(mine, v)) for k, v in layouts.items()),
                             key=lambda x: x[1], default=("", 0.0))
            copy = like > SAME_LOOK
            log(f"image {label} try {attempt + 1}: "
                f"{'unchecked' if score is None else f'score {score}/10'}{f' ({why})' if why else ''}"
                + (f", closest to {twin}: {like:.2f}{' TOO SIMILAR' if copy else ''}" if twin else ""))
            rank = QC_PASS if score is None else score
            if rank >= QC_REJECT and not copy:
                rank += 20  # a usable new picture beats any near-copy; a broken one does not
            if rank > best_rank:
                best, best_rank = (p, score, copy), rank
            if not copy and (score is None or score >= QC_PASS):
                break
        return best

    number = 0
    for i, scene in enumerate(script["scenes"]):
        pics = scene_pictures(scene)
        if not use_cf:
            pics = pics[:1]  # the fallback service is too slow for two
        good: list[Path] = []
        for k, pic in enumerate(pics):
            if k and good and time.monotonic() - started > IMAGE_BUDGET:
                break
            label = f"{i + 1}{'ab'[k]}"
            path, score, copy = draw(pic, label, f"{i}{'ab'[k]}", number)
            number += 1
            if path is None or (score is not None and score < QC_REJECT):
                log(f"image {label}: not good enough, left out")
            elif copy and good:
                log(f"image {label}: looks like an earlier picture, left out")
            else:
                good.append(path)
                layouts[label] = layout(path)
        kept.append(good)
    filled = [list(g) for g in kept]
    for i, good in enumerate(kept):
        near = sorted((j for j, g in enumerate(kept) if g), key=lambda j: abs(j - i))
        if not good and near:
            log(f"scene {i + 1}: no usable picture, borrowing from scene {near[0] + 1}")
            # the end of an earlier scene or the start of a later one is the closest in the story
            filled[i] = [kept[near[0]][-1 if near[0] < i else 0]]
    distinct = len({p for g in filled for p in g})
    log(f"{distinct} different pictures for {len(filled)} scenes")
    if distinct < len(filled) * 0.6:
        print(f"::warning::only {distinct} different pictures for {len(filled)} scenes", flush=True)
    return filled


def _font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu"]:
        p = Path(d) / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def prepare_frame(src: Path | None, out: Path, colors) -> None:
    """Cover-fit to 1188x2112 (10% headroom for the zoom), drop the bottom strip
    where the free-tier logo sits, and darken the lower third for captions."""
    BW, BH = int(W * 1.1), int(H * 1.1)
    if src is not None:
        im = Image.open(src).convert("RGB")
        im = im.crop((0, 0, im.width, int(im.height * 0.94)))
        scale = max(BW / im.width, BH / im.height)
        im = im.resize((int(im.width * scale) + 1, int(im.height * scale) + 1), Image.LANCZOS)
        left, top = (im.width - BW) // 2, (im.height - BH) // 2
        im = im.crop((left, top, left + BW, top + BH))
        from PIL import ImageEnhance, ImageFilter
        im = im.filter(ImageFilter.UnsharpMask(radius=2.2, percent=35, threshold=3))
        im = ImageEnhance.Color(im).enhance(1.08)
    else:
        bg, _ = colors
        im = Image.new("RGB", (BW, BH), bg)
    shade = Image.new("L", (BW, BH), 0)
    d = ImageDraw.Draw(shade)
    for y in range(int(BH * 0.55), BH):
        d.line([(0, y), (BW, y)], fill=int(150 * (y - BH * 0.55) / (BH * 0.45)))
    for y in range(0, int(BH * 0.14)):
        d.line([(0, y), (BW, y)], fill=int(110 * (1 - y / (BH * 0.14))))
    im = Image.composite(Image.new("RGB", (BW, BH), (0, 0, 0)), im, shade)
    im.save(out, quality=94)


# ----------------------------------------------------------------- voice ----
async def _edge(text: str, out: Path) -> list[tuple[float, float, str]]:
    import edge_tts
    comm = edge_tts.Communicate(text, VOICE, rate=os.getenv("TTS_RATE", "+0%"), boundary="WordBoundary")
    words = []
    with open(out, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append((chunk["offset"] / 1e7, chunk["duration"] / 1e7, chunk["text"]))
    return words


def _gtts(text: str, out: Path) -> None:
    from gtts import gTTS
    gTTS(text=text, lang="tr").save(str(out))


def estimate_words(text: str, dur: float) -> list[tuple[float, float, str]]:
    tokens = text.split()
    total = sum(len(t) + 1 for t in tokens) or 1
    t, out = 0.05, []
    for tok in tokens:
        d = (dur - 0.1) * (len(tok) + 1) / total
        out.append((t, d, tok))
        t += d
    return out


def probe_duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def split_by_scene(texts: list[str], words: list, total: float):
    """Assign each spoken word to its scene by locating it in the joined text."""
    joined, bounds, pos = "", [], 0
    for t in texts:
        start = len(joined)
        joined += t + "\n\n"
        bounds.append((start, len(joined)))
    low = joined.lower()
    per_scene: list[list] = [[] for _ in texts]
    scene = 0
    for (off, dur, w) in words:
        idx = low.find(w.lower(), pos)
        if idx >= 0 and idx - pos < 80:
            pos = idx + len(w)
            while scene + 1 < len(bounds) and idx >= bounds[scene][1]:
                scene += 1
        per_scene[scene].append((off, dur, w))
    starts = [0.0]
    for i in range(1, len(texts)):
        starts.append(per_scene[i][0][0] - 0.12 if per_scene[i] else starts[-1] + 0.5)
    timings = []
    for i in range(len(texts)):
        st = starts[i]
        en = starts[i + 1] if i + 1 < len(texts) else total
        rel = [(o - st, d, w) for (o, d, w) in per_scene[i]]
        timings.append((st, max(en - st, 0.6), rel))
    return timings


GEMINI_TTS_MODELS = [m for m in os.getenv(
    "GEMINI_TTS_MODELS", "gemini-3.8-flash-tts,gemini-3.8-flash-lite-tts,gemini-3.1-flash-tts-preview"
).split(",") if m]
GEMINI_VOICE = os.getenv("GEMINI_VOICE", "Charon")
GEMINI_STYLE = os.getenv("GEMINI_STYLE", "sıcak, samimi ve merak uyandıran bir belgesel anlatıcısı; "
                         "doğal Türkçe tonlama, acele etmeden, cümle aralarında kısa duraklamalar")


def _gemini_tts(text: str, out_wav: Path) -> str:
    """Return the model name that worked. Tries the documented speech_metadata
    style field first, then an inline style instruction."""
    import base64
    key = os.environ["GEMINI_API_KEY"]
    last = None
    for model in GEMINI_TTS_MODELS:
        for variant in ("meta", "inline"):
            part = ({"text": text, "speech_metadata": {"style": GEMINI_STYLE}} if variant == "meta"
                    else {"text": f"Şu metni {GEMINI_STYLE} gibi oku:\n\n{text}"})
            body = {"contents": [{"role": "user", "parts": [part]}],
                    "generationConfig": {"responseModalities": ["AUDIO"],
                                         "speechConfig": {"voiceConfig": {"voice": GEMINI_VOICE}}}}
            if variant == "inline":
                body["generationConfig"]["speechConfig"] = {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_VOICE}}}
            try:
                data = _post_json(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  body, {"x-goog-api-key": key}, timeout=240)
                b64 = data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
                raw = base64.b64decode(b64)
                if raw[:4] == b"RIFF":
                    out_wav.write_bytes(raw)
                else:  # headerless 24 kHz 16-bit mono PCM
                    pcm = out_wav.with_suffix(".pcm")
                    pcm.write_bytes(raw)
                    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                                    "-i", str(pcm), str(out_wav)], check=True)
                if probe_duration(out_wav) < 5:
                    raise RuntimeError("audio too short")
                return f"{model}/{variant}"
            except Exception as e:  # noqa: BLE001
                last = f"{model}/{variant}: {str(e)[:160]}"
                log(f"gemini tts attempt failed ({last})")
    raise RuntimeError(f"Gemini TTS unavailable: {last}")


def silence_points(audio: Path) -> list[float]:
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", str(audio), "-af", "silencedetect=noise=-38dB:d=0.18",
                        "-f", "null", "-"], capture_output=True, text=True)
    pts, start = [], None
    for line in r.stderr.splitlines():
        if "silence_start:" in line:
            start = float(line.split("silence_start:")[1].split()[0])
        elif "silence_end:" in line and start is not None:
            end = float(line.split("silence_end:")[1].split()[0])
            pts.append((start + end) / 2)
            start = None
    return pts


def align_by_silence(texts: list[str], total: float, audio: Path):
    """No word timings from Gemini: put each scene cut on the pause nearest
    to where it should fall by text length, then spread words inside a scene."""
    lens = [len(t) for t in texts]
    cum, acc = [], 0
    for L in lens[:-1]:
        acc += L
        cum.append(total * acc / sum(lens))
    pts = silence_points(audio)
    starts, last = [0.0], 0.0
    for exp in cum:
        cands = [p for p in pts if p > last + 0.8 and abs(p - exp) < 3.0]
        cut = min(cands, key=lambda p: abs(p - exp)) if cands else exp
        starts.append(cut)
        last = cut
    timings = []
    for i, t in enumerate(texts):
        st = starts[i]
        en = starts[i + 1] if i + 1 < len(texts) else total
        dur = max(en - st, 0.6)
        lead = 0.15 if i else 0.05
        words = [(o + lead, d, w) for (o, d, w) in estimate_words(t, max(dur - lead - 0.2, 0.4))]
        timings.append((st, dur, words))
    return timings


def narrate(scenes: list[dict], workdir: Path):
    """Speak the whole story in ONE pass so intonation flows across scenes.
    Order: Gemini (most natural) -> Microsoft Edge neural -> Google Translate TTS.
    Returns (audio file, [(start, duration, words relative to start)] per scene)."""
    texts = [s["text"] for s in scenes]
    if os.getenv("GEMINI_API_KEY"):
        wav = workdir / "voice.wav"
        try:
            used = _gemini_tts("\n\n".join(texts), wav)
            total = probe_duration(wav)
            log(f"narration engine: gemini ({used}, voice {GEMINI_VOICE}), {total:.1f}s")
            return wav, align_by_silence(texts, total, wav)
        except Exception as e:  # noqa: BLE001
            log(f"gemini narration failed ({str(e)[:200]}); falling back to edge-tts")
    else:
        log("GEMINI_API_KEY not set; using edge-tts")
    full = workdir / "voice.mp3"
    try:
        words = asyncio.run(_edge("\n\n".join(texts), full))
        total = probe_duration(full)
        if len(words) >= len(" ".join(texts).split()) * 0.6:
            log(f"narration engine: edge ({VOICE}), {total:.1f}s, {len(words)} word timings")
            return full, split_by_scene(texts, words, total)
        log("edge-tts returned too few word timings; using Google TTS")
    except Exception as e:  # noqa: BLE001
        log(f"edge-tts failed ({type(e).__name__}); using Google TTS")
    parts, timings, t = [], [], 0.0
    for i, text in enumerate(texts):
        mp3 = workdir / f"voice_{i}.mp3"
        _gtts(text, mp3)
        dur = probe_duration(mp3)
        parts.append(mp3)
        timings.append((t, dur, estimate_words(text, dur)))
        t += dur
    (workdir / "gtts.txt").write_text("".join(f"file '{m.name}'\n" for m in parts))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "gtts.txt",
                    "-c:a", "libmp3lame", "-q:a", "3", full.name], cwd=workdir, check=True)
    log("narration engine: gtts")
    return full, timings


# -------------------------------------------------------------- captions ----
def _ass_time(t: float) -> str:
    t = max(t, 0)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def _esc(s: str) -> str:
    return s.replace("\\", "").replace("{", "(").replace("}", ")")


CAP_SIZE = 74
CAP_MAX_W = 700  # px; keeps captions clear of the Shorts buttons on the right


def caption_chunks(words: list) -> list[list]:
    """Group words into on-screen chunks (at most two lines inside the safe
    area) that never run across a sentence or clause boundary."""
    font = _font(int(CAP_SIZE * 1.12))
    measure = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    chunks, cur = [], []
    for w in words:
        trial = " ".join(x[2] for x in cur + [w])
        if cur and (len(cur) >= 4 or measure.textlength(trial, font=font) > 1.7 * CAP_MAX_W):
            chunks.append(cur)
            cur = []
        cur.append(w)
        if w[2][-1:] in ".,!?;:…":
            chunks.append(cur)
            cur = []
    if cur:
        chunks.append(cur)
    return chunks


def build_ass(script: dict, parts, offsets: list[float], episode: int, total: float) -> str:
    head = textwrap.dedent(f"""
        [Script Info]
        ScriptType: v4.00+
        PlayResX: {W}
        PlayResY: {H}
        WrapStyle: 0

        [V4+ Styles]
        Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
        Style: Cap,DejaVu Sans,{CAP_SIZE},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,7,3,2,80,240,640,1
        Style: Hook,DejaVu Sans,86,&H00101010,&H00FFFFFF,&H0000D7FF,&H0000D7FF,1,0,0,0,100,100,1,0,3,18,0,8,60,60,420,1
        Style: Brand,DejaVu Sans,46,&H0000C4FF,&H00FFFFFF,&H00000000,&H64000000,1,0,0,0,100,100,2,0,1,4,0,8,40,40,150,1
        Style: Ep,DejaVu Sans,32,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,3,0,8,40,40,210,1
        Style: Who,DejaVu Sans,42,&H00FFFFFF,&H00FFFFFF,&H00000000,&HC8202020,1,0,0,0,100,100,0,0,3,10,0,2,80,240,760,1

        [Events]
        Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
    """).strip()
    ev = [f"Dialogue: 1,{_ass_time(0)},{_ass_time(total)},Brand,,0,0,0,,MERAK KUTUSU",
          f"Dialogue: 1,{_ass_time(0)},{_ass_time(total)},Ep,,0,0,0,,"
          f"{_esc(tr_upper(script.get('topic', '')))[:34]}  •  #{episode}"]
    hook = tr_upper(str(script.get("hook") or "")).strip()
    if hook:
        ev.append(f"Dialogue: 3,{_ass_time(0.05)},{_ass_time(2.9)},Hook,,0,0,0,,"
                  r"{\fad(120,200)}" + _esc(hook[:40]))
    for scene, (_, dur, words), off in zip(script["scenes"], parts, offsets):
        if scene.get("speaker"):
            ev.append(f"Dialogue: 2,{_ass_time(off)},{_ass_time(off + dur)},Who,,0,0,0,,"
                      f"{_esc(scene['speaker'])}")
        chunks = caption_chunks(words)
        for ci, chunk in enumerate(chunks):
            c_end = chunks[ci + 1][0][0] if ci + 1 < len(chunks) else dur
            for wi, (ws, wd, _) in enumerate(chunk):
                start = off + ws
                end = off + (chunk[wi + 1][0] if wi + 1 < len(chunk) else c_end)
                if end <= start:
                    continue
                txt = []
                for wj, (_, _, w) in enumerate(chunk):
                    w = _esc(w)
                    if wj == wi:
                        txt.append(r"{\c&H0000D7FF&\fscx110\fscy110}" + w + r"{\c&H00FFFFFF&\fscx100\fscy100}")
                    else:
                        txt.append(w)
                ev.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,"
                          + " ".join(txt))
    return head + "\n" + "\n".join(ev) + "\n"


# ---------------------------------------------------------------- render ----
SHOT_MAX = 3.2  # seconds; a new framing at least this often keeps the eye busy


def _shot_filter(kind: int, frames: int) -> str:
    n = max(frames, 1)
    if kind == 0:    # wide, slow push in
        z, x, y = f"1+0.08*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif kind == 1:  # gentle close-up; stronger zooms blur small pictures
        z, x, y = f"1.12+0.06*on/{n}", "iw/2-(iw/zoom/2)", "max(0,ih*0.40-(ih/zoom/2))"
    else:            # slow pan left to right
        z, x, y = "1.12", f"(iw-iw/zoom)*on/{n}", "ih/2-(ih/zoom/2)"
    return (f"scale={int(W*1.1)}:{int(H*1.1)},zoompan=z='{z}':x='{x}':y='{y}':"
            f"d={n}:s={W}x{H}:fps={FPS},format=yuv420p")


def render(script: dict, images: list, audio: Path, timings, workdir: Path, out: Path, episode: int) -> float:
    colors = random.choice(PALETTE)
    audio_len = probe_duration(audio)
    total = audio_len + 0.6
    marks = [int(round(st * FPS)) for (st, _, _) in timings] + [int(round(total * FPS))]
    marks[0] = 0
    clips, kind = [], 0
    for i, pics in enumerate(images):
        frames = max(marks[i + 1] - marks[i], 12)
        pics = pics or [None]
        if frames < 2 * FPS:
            pics = pics[:1]  # too short to show two pictures
        stills = []
        for j, pic in enumerate(pics):
            stills.append(workdir / f"frame_{i}_{j}.jpg")
            prepare_frame(pic, stills[-1], colors)
        shots = max(len(stills), round(frames / (SHOT_MAX * FPS)))
        base, extra = divmod(frames, shots)
        for k in range(shots):
            f = base + (1 if k < extra else 0)
            frame = stills[k * len(stills) // shots]
            clip = workdir / f"clip_{i:02d}_{k}.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", frame.name, "-vf", _shot_filter(kind % 3, f),
                            "-frames:v", str(f), "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "20", clip.name], cwd=workdir, check=True)
            clips.append(clip)
            kind += 1
    (workdir / "video.txt").write_text("".join(f"file '{c.name}'\n" for c in clips))
    parts = [(None, dur, words) for (_, dur, words) in timings]
    offsets = [m / FPS for m in marks[:-1]]
    (workdir / "captions.ass").write_text(build_ass(script, parts, offsets, episode, total), encoding="utf-8")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "video.txt",
                    "-i", audio.name, "-vf", "ass=captions.ass", "-af", f"apad,atrim=0:{total:.3f}",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
                    "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.3f}", "-movflags", "+faststart",
                    str(out.resolve())], cwd=workdir, check=True)
    return total


# ---------------------------------------------------------------- upload ----
def access_token() -> str:
    body = urllib.parse.urlencode({
        "client_id": os.environ["YT_CLIENT_ID"],
        "client_secret": os.environ["YT_CLIENT_SECRET"],
        "refresh_token": os.environ["YT_REFRESH_TOKEN"],
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=body, method="POST",
                                 headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())["access_token"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"OAuth token refresh failed: HTTP {e.code} {e.read().decode()[:200]}") from None


def upload(path: Path, script: dict, privacy: str, episode: int) -> tuple[str, str]:
    """Return the video id and the privacy status YouTube actually applied."""
    token = access_token()
    title = script["title"].strip()[:90]
    if "#shorts" not in title.lower():
        title = f"{title} #shorts"[:100]
    description = (script.get("description", "").strip() +
                   f"\n\nMerak Kutusu #{episode}. Her gün yeni bir merak."
                   "\nBu videonun anlatımı, görselleri ve seslendirmesi yapay zekâ yardımıyla hazırlanmıştır;"
                   " görseller temsilîdir."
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
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size),
                 "User-Agent": UA})
    try:
        with urllib.request.urlopen(init, timeout=60) as r:
            location = r.headers["Location"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Upload init failed: HTTP {e.code} {e.read().decode()[:400]}") from None
    put = urllib.request.Request(location, data=path.read_bytes(), method="PUT",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4",
                                          "User-Agent": UA})
    try:
        with urllib.request.urlopen(put, timeout=600) as r:
            video = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Upload failed: HTTP {e.code} {e.read().decode()[:400]}") from None
    return video["id"], (video.get("status") or {}).get("privacyStatus", "unknown")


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
    episode = len(history) + 2  # episode #1 was the first, card-style upload

    script = (json.loads(Path(args.script_json).read_text()) if args.script_json
              else write_script(history))
    log(f"#{episode} topic: {script.get('topic')} | title: {script['title']} | scenes: {len(script['scenes'])}")
    (out / "script.json").write_text(json.dumps(script, ensure_ascii=False, indent=2))

    audio, timings = narrate(script["scenes"], out)
    images = make_images(script, out)
    if not any(images):
        log("WARNING: no illustrations could be fetched; video uses colour cards")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M")
    video = out / f"merak-kutusu-{stamp}.mp4"
    seconds = render(script, images, audio, timings, out, video, episode)
    log(f"rendered {video.name}: {seconds:.1f}s, {video.stat().st_size // 1024} KB, "
        f"{len({p for pics in images for p in pics})} different pictures")
    if seconds > 175:
        raise RuntimeError("Video longer than the 3-minute Shorts limit")

    if args.no_upload:
        log("upload skipped (--no-upload)")
    else:
        vid, actual = upload(video, script, args.privacy, episode)
        log(f"uploaded: https://youtube.com/shorts/{vid} (privacy={actual})")
        if actual != args.privacy:
            print(f"::warning::asked YouTube for {args.privacy}, it reports {actual}", flush=True)
        (out / "video_id.txt").write_text(vid)

    history.append(script.get("topic") or script["title"])
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    hist_path.write_text(json.dumps(history[-300:], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
