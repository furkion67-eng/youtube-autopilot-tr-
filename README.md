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
