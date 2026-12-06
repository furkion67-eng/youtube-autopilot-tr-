"""Generate a Turkish YouTube script and scene cards using an OpenAI-compatible chat API."""
import json, os, re
import requests


def generate_content(topic: str, audience: str = "Türkiye'deki genel izleyici", target_seconds: int = 45) -> dict:
    key = os.getenv("MODEL_API_KEY")
    base = os.getenv("MODEL_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("MODEL_NAME", "gpt-4o-mini")
    if not key:
        raise RuntimeError("MODEL_API_KEY yapılandırılmamış.")
    system = (
        "Sen deneyimli bir Türkçe YouTube Shorts yapımcısısın. Yalnızca geçerli JSON döndür. "
        "Uydurma istatistik, kaynak, alıntı veya doğrulanmamış iddia kullanma. "
        "Bilinmeyen güncel bilgileri kesin gerçek gibi anlatma."
    )
    user = f"""Konu: {topic}
Hedef izleyici: {audience}
Hedef süre: {target_seconds} saniye.
Türkçe, doğal konuşma dilinde özgün bir Shorts hazırla.
JSON şeması: {{ "title": "...", "description": "...", "tags": ["..."], "narration": "seslendirilecek tam metin", "scenes": ["dikey kartta görünecek kısa metin", "..."] }}
Anlatım 30-12000 karakter olsun; sahne sayısı 4-10; her sahne 180 karakteri geçmesin.
Başlık 100 karakteri geçmesin. Çıktıda Markdown veya kod bloğu kullanma."""
    response = requests.post(
        f"{base}/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={"model": model, "temperature": 0.7, "response_format": {"type": "json_object"},
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
        timeout=120,
    )
    response.raise_for_status()
    data = response.json()
    raw = data["choices"][0]["message"]["content"]
    result = json.loads(raw)
    if not isinstance(result.get("scenes"), list) or not result["scenes"] or not result.get("narration"):
        raise ValueError("Model yanıtı gerekli narration/scenes alanlarını içermiyor.")
    result["title"] = str(result.get("title", topic))[:100]
    result["description"] = str(result.get("description", ""))[:5000]
    result["tags"] = [str(x)[:40] for x in result.get("tags", [])[:30]]
    result["scenes"] = [str(x)[:180] for x in result["scenes"][:30]]
    return result
