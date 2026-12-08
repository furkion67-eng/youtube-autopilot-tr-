"""End-to-end MP4 renderer: Turkish narration (ElevenLabs) + branded scene cards (FFmpeg)."""
from __future__ import annotations
import os, subprocess, tempfile
from pathlib import Path
from typing import Any
import requests
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(os.getenv("OUTPUT_DIR", "output")).resolve()


def _font(size: int):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _wrap(draw, text: str, font, max_width: int):
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = (line + " " + word).strip()
        if draw.textbbox((0, 0), trial, font=font)[2] <= max_width:
            line = trial
        else:
            if line: lines.append(line)
            line = word
    if line: lines.append(line)
    return lines


def make_card(text: str, path: Path, size=(1080, 1920)) -> None:
    image = Image.new("RGB", size, (12, 20, 38))
    draw = ImageDraw.Draw(image)
    # Simple high-contrast editorial card, deliberately no unlicensed stock imagery.
    draw.rounded_rectangle((54, 260, size[0]-54, size[1]-260), radius=42, fill=(23, 42, 70), outline=(65, 145, 220), width=5)
    font = _font(76)
    lines = _wrap(draw, text, font, size[0]-220)
    line_h = 104
    y = (size[1] - len(lines)*line_h)//2
    for line in lines:
        box = draw.textbbox((0, 0), line, font=font)
        draw.text(((size[0]-(box[2]-box[0]))//2, y), line, font=font, fill=(245, 248, 255))
        y += line_h
    draw.text((70, size[1]-170), "YOUTUBE AUTOPILOT TR", font=_font(28), fill=(130, 190, 245))
    image.save(path, quality=92)


def synthesize_turkish(text: str, output: Path) -> None:
    key, voice = os.getenv("ELEVENLABS_API_KEY"), os.getenv("ELEVENLABS_VOICE_ID")
    if not key or not voice:
        raise RuntimeError("TTS yapılandırılmamış: ELEVENLABS_API_KEY ve ELEVENLABS_VOICE_ID gerekli.")
    response = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
        json={"text": text, "model_id": "eleven_multilingual_v2", "voice_settings": {"stability": 0.48, "similarity_boost": 0.78}},
        timeout=180,
    )
    response.raise_for_status()
    audio_bytes = response.content
    # A successful HTTP response can still contain an HTML/JSON error page or
    # an empty body. Never persist it as an MP3 and let ffprobe fail much later.
    is_mp3 = audio_bytes.startswith(b"ID3") or (
        len(audio_bytes) >= 2 and audio_bytes[0] == 0xFF
        and (audio_bytes[1] & 0xE0) == 0xE0
    )
    if not is_mp3:
        raise RuntimeError("ElevenLabs geçerli MP3 ses verisi döndürmedi.")
    output.write_bytes(audio_bytes)


def write_scene_subtitles(scenes: list[str], duration: float, output: Path) -> Path:
    """Write a UTF-8 SRT sidecar with deterministic scene-aligned captions."""
    if not scenes or duration <= 0:
        raise ValueError("Altyazı için sahne ve pozitif süre gerekli.")
    if any(not isinstance(caption, str) or not caption.strip() for caption in scenes):
        raise ValueError("Her altyazı sahnesi boş olmayan metin içermeli.")
    if duration * 1000 < len(scenes):
        raise ValueError("Her altyazı sahnesine en az 1 ms süre ayrılmalı.")

    def stamp(seconds: float) -> str:
        millis = max(0, round(seconds * 1000))
        hours, millis = divmod(millis, 3_600_000)
        minutes, millis = divmod(millis, 60_000)
        secs, millis = divmod(millis, 1000)
        return f"{hours:02}:{minutes:02}:{secs:02},{millis:03}"

    segment = duration / len(scenes)
    blocks = []
    for index, caption in enumerate(scenes, 1):
        start = (index - 1) * segment
        end = duration if index == len(scenes) else index * segment
        blocks.append(f"{index}\n{stamp(start)} --> {stamp(end)}\n{caption.strip()}\n")
    output.write_text("\n".join(blocks), encoding="utf-8")
    return output


def render_video(title: str, narration: str, scenes: list[str], job_id: int, aspect: str = "9:16") -> dict[str, Any]:
    if not title.strip() or len(narration.strip()) < 30 or not scenes:
        raise ValueError("Başlık, en az 30 karakterlik anlatım ve en az bir sahne gerekli.")
    if aspect not in {"9:16", "16:9"}:
        raise ValueError("aspect yalnızca 9:16 veya 16:9 olabilir.")
    if len(scenes) > 30 or any(len(s) > 180 for s in scenes):
        raise ValueError("En fazla 30 sahne; sahne başına en fazla 180 karakter.")
    ROOT.mkdir(parents=True, exist_ok=True)
    width, height = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        temp = Path(tmp)
        audio = temp / "voice.mp3"
        synthesize_turkish(narration, audio)
        cards = []
        for i, scene in enumerate(scenes):
            card = temp / f"scene_{i:03}.png"
            make_card(scene, card, (width, height))
            cards.append(card)
        duration = float(subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio)],
            check=True, capture_output=True, text=True
        ).stdout.strip())
        each = max(2.0, duration / len(cards))
        concat = temp / "list.txt"
        concat.write_text("".join(f"file '{p.as_posix()}'\nduration {each:.4f}\n" for p in cards) + f"file '{cards[-1].as_posix()}'\n", encoding="utf-8")
        output = ROOT / f"job-{job_id}.mp4"
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat), "-i", str(audio),
            "-vf", f"scale={width}:{height},format=yuv420p", "-c:v", "libx264", "-preset", "medium",
            "-r", "30", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(output)
        ], check=True, capture_output=True, text=True)
    # A zero exit code alone does not prove the requested deliverable is valid.
    from app.youtube_publish import _validate_mp4
    _validate_mp4(output, expected_dimensions=(width, height))
    subtitles = write_scene_subtitles(scenes, duration, output.with_suffix(".srt"))
    return {"path": str(output), "subtitles_path": str(subtitles), "title": title, "duration_seconds": round(duration, 2), "aspect": aspect, "bytes": output.stat().st_size}
