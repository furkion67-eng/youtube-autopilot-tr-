# YouTube Autopilot TR

Türkçe YouTube Shorts üretim servisi. JARVIS ve CONTENT-FACTORY projelerinden bağımsızdır.

## Şu an depoda bulunan akış

1. `POST /api/create` — OpenAI uyumlu bir LLM sağlayıcısından Türkçe senaryo, başlık, açıklama, etiket ve sahne metinleri üretir.
2. ElevenLabs — Türkçe seslendirmeyi MP3 olarak üretir.
3. Pillow + FFmpeg — sahne kartlarını ve seslendirmeyi dikey MP4'e dönüştürür.
4. `POST /api/publish` — YouTube Data API OAuth ile MP4 yükler. Açık onay olmadan yükleme reddedilir; varsayılan gizlilik `private` değeridir.

İlk render sürümü lisanslı stok video aramaz veya üretken görsel modeli çağırmaz; markalı metin kartları üretir. Video dosyası yerel/container `output/` klasörüne yazılır. Bu nedenle dağıtım ortamında kalıcı disk bağlanmalıdır.

## Kurulum

Python 3.11+, FFmpeg ve DejaVu fontları gerekir.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Docker ile:

```bash
docker build -t youtube-autopilot-tr .
docker run --rm -p 8000:8000 --env-file .env -v yt-data:/app/data -v yt-output:/app/output youtube-autopilot-tr
```

Swagger: `/docs`; sağlık kontrolü: `/health`.

## Gerekli ortam değişkenleri

- `MODEL_API_KEY`, `MODEL_BASE_URL`, `MODEL_NAME`: senaryo üretimi
- `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`: Türkçe seslendirme
- `YOUTUBE_CLIENT_SECRETS`: Google OAuth istemci JSON dosyası
- `YOUTUBE_TOKEN_FILE`: OAuth token dosyası (varsayılan `token.json`)
- `OUTPUT_DIR`: MP4 çıktı klasörü
- `DATABASE_PATH`: SQLite veritabanı yolu

Anahtarları veya OAuth dosyalarını GitHub'a yüklemeyin. Google Cloud Console'da YouTube Data API v3'ü etkinleştirip OAuth istemcisini hazırlayın.

## API örnekleri

Senaryo + ses + MP4:

```json
POST /api/create
{
  "topic": "Türkiye'de yapay zekânın günlük hayattaki kullanımı",
  "audience": "Türkiye'deki genel izleyici",
  "target_seconds": 45
}
```

Yükleme (açık onay gerekir):

```json
POST /api/publish
{
  "path": "output/job-1.mp4",
  "title": "Yapay zekâ günlük hayatı nasıl değiştiriyor?",
  "description": "Kısa bir Türkçe anlatım.",
  "tags": ["yapay zeka", "shorts"],
  "privacy": "private",
  "approved": true
}
```

OAuth ilk yetkilendirmesi sunucu ortamına göre etkileşim gerektirebilir. OAuth tamamlanmadan gerçek YouTube yüklemesi doğrulanmış sayılmaz.

## Yardımcı analiz araçları

`tools/README.md` dosyasında senaryo hook puanlama, başlık kontrolü, sessizlik/tekrar tespiti, bölüm çıkarımı, izleyici tutma CSV analizi ve viral video kıyaslama komutları bulunur.

## Doğrulama durumu

Kod ve test dosyaları depoya eklenmiştir. GitHub Actions koşusu, checkout aşamasında commit referansını bulamadığı için test adımlarına ulaşamamıştır. Dolayısıyla testlerin geçtiği iddia edilmez. Gerçek LLM/TTS/YouTube API anahtarları olmadan uçtan uca sağlayıcı testi de yapılamaz.
