# YouTube Autopilot TR

Türkçe içerik üretimi için modüler YouTube otomasyon altyapısı. Bu depo, JARVIS ve CONTENT-FACTORY projelerinden bağımsızdır.

## Hedef iş akışı

1. Konu ve kanal hedefini belirle
2. Araştırma ve kaynak toplama
3. Türkçe senaryo üretimi
4. Başlık, açıklama ve etiket hazırlama
5. Seslendirme üretimi
6. Görsel/video varlıklarını hazırlama
7. FFmpeg ile MP4 render
8. Önizleme ve kullanıcı onayı
9. YouTube'a yükleme ve zamanlama
10. Performans metriklerini raporlama

## Mevcut durum

İlk commit, güvenli bir FastAPI servis iskeleti ve kalıcı iş kuyruğu başlangıcını içerir. Harici sağlayıcı entegrasyonları (LLM, TTS, medya üretimi ve YouTube Data API) henüz yapılandırılmamıştır; bu nedenle sistem henüz otomatik video üretip yayınladığını iddia etmez.

## Gereksinimler

- Python 3.11+
- FFmpeg (render aşaması eklendiğinde)
- YouTube Data API OAuth istemci bilgileri (yayınlama aşaması için)

## Kurulum

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

API: http://127.0.0.1:8000  
Swagger: http://127.0.0.1:8000/docs

## Güvenlik

- Gerçek API anahtarlarını, OAuth tokenlarını veya `.env` dosyasını Git'e yüklemeyin.
- YouTube yayınlama işlemi OAuth 2.0 yetkilendirmesi gerektirir.
- İlk sürümde otomatik yayınlama kapalıdır; yayınlama öncesi kullanıcı onayı zorunlu tutulacaktır.

## Yol haritası

- [x] Proje iskeleti ve sağlık kontrolü
- [x] SQLite tabanlı temel iş kaydı
- [ ] LLM araştırma ve senaryo sağlayıcısı
- [ ] TTS sağlayıcı adaptörleri
- [ ] Görsel/video varlık üretim adaptörleri
- [ ] FFmpeg render hattı
- [ ] YouTube OAuth ve yükleme
- [ ] Zamanlama, yeniden deneme ve hata yönetimi
- [ ] Analitik ve performans raporları
- [ ] CI ve otomatik test kapsamı


## Working Shorts pipeline

The API now includes:

- `POST /api/create`: creates a Turkish Shorts script via an OpenAI-compatible chat API, synthesizes Turkish narration through ElevenLabs, and renders a vertical MP4 with FFmpeg scene cards.
- `POST /api/render`: render a supplied narration and scene list.
- `POST /api/publish`: upload an existing MP4 through YouTube Data API OAuth. Requires explicit `approved: true`; defaults to private visibility.

Required environment:
- `MODEL_API_KEY`, optionally `MODEL_BASE_URL` and `MODEL_NAME`
- `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`
- `YOUTUBE_CLIENT_SECRETS` pointing to a Google OAuth Desktop/Web client JSON file for publishing

Install FFmpeg on the host and configure Google YouTube Data API OAuth consent and credentials. Never commit OAuth client files, token files, or API keys. The first working renderer uses branded text scene cards rather than stock footage; visual asset search/generation and fully automated cloud deployment remain separate integrations.
