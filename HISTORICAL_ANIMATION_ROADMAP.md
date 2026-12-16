# Tarihî Animasyon Shorts — Uygulama Planı

Durum: Plan hazırlandı; uygulama ve canlı yayın henüz yapılmadı.
Hedef depo: `furkion67-eng/youtube-autopilot-tr-`
Referans: Kullanıcının paylaştığı birinci video (tarihî anlatım, 3D animasyon estetiği).
Hedef format: Türkçe, 9:16, 1080×1920 YouTube Shorts.

## Ürün hedefi

Mevcut FastAPI tabanlı YouTube Autopilot prototipini, tarihî hikâyeleri sahne sahne görselleştiren ve incelenebilir MP4 çıktısı hazırlayan bir üretim hattına dönüştürmek. Kanal bağlantısı kullanıcı tarafından mevcut olarak bildirildi; OAuth erişimi, kanal kimliği ve gerçek yükleme yetkisi uygulama ortamında ayrıca doğrulanmadan başarılı kabul edilmeyecek.

## Mevcut durum (depo incelemesi)

- FastAPI uygulaması, iş kuyruğu/worker, senaryo üretimi, ElevenLabs seslendirme, Pillow + FFmpeg metin-kartı render ve onay kapılı YouTube yükleme kodu mevcut.
- `POST /api/create`, `POST /api/render`, `POST /api/publish` akışları bulunuyor.
- Render hattı şu an örnek videodaki gerçek 3D karakter animasyonunu üretmiyor; görsel sahne sağlayıcısı ve sahne hareket sistemi eklenmeli.
- Depoda günlük Shorts workflow dosyası var; gerçek sağlayıcı sırları, kalıcı depolama ve YouTube yüklemesi canlı ortamda doğrulanmalı.
- 16 Aralık 2026 tarihli son görünen CI çalışması başarılı; bu, canlı YouTube uçtan uca testinin yapıldığı anlamına gelmez.

## Hedef üretim hattı

1. **Konu ve kaynak araştırma:** Tarihî konu seçimi; birincil/ güvenilir kaynak bağlantıları; iddialar için kaynak kaydı.
2. **Senaryo ajanı:** 30–60 saniyelik Türkçe anlatı; ilk 2–3 saniyede merak uyandıran giriş; sade dil; sahne başına anlatım.
3. **Tarihî doğruluk kontrolü:** İsim, tarih, olay ve alıntı kontrolü. Kaynağı bulunmayan iddia otomatik yayınlanmaz; belirsizlik senaryoda açıkça işaretlenir.
4. **Storyboard ajanı:** Her sahne için süre, mekân, karakter, kamera, ışık, hareket, anlatım ve altyazı metni içeren JSON manifest.
5. **Görsel/animasyon ajanı:** Öncelik, tutarlı karakter tasarımı ve sahne devamlılığı. Seçilecek sağlayıcıya göre image-to-video veya video-generation; sağlayıcı yoksa açıkça işaretlenmiş statik/parallax yedek. Sahte hareketli video sonucu gösterilmez.
6. **Ses ajanı:** Türkçe TTS, telaffuz sözlüğü, sahne zamanlaması ve müzik ducking. Müzik yalnızca lisans/izin kaydı olan kaynaklardan.
7. **Kurgu/render ajanı:** FFmpeg tabanlı 9:16 kompozisyon, sahne geçişleri, altyazı, ses miksajı ve kapak.
8. **Kalite ajanı:** MP4 decode, çözünürlük/süre, ses seviyesi, boş/siyah kare, altyazı taşması, sahne sürekliliği ve kaynak/izin kontrolü.
9. **Yayın ajanı:** Mevcut YouTube OAuth bağlantısını kullan; önce private/unlisted test ve kullanıcı onayı. Otomatik yayın ancak kanal bazlı açık ayarla.
10. **Analiz ajanı:** YouTube Analytics verileri geldikçe izlenme tutma ve etkileşim sonuçlarını ölç; veri yoksa tahmin üretme.

## Uygulama aşamaları

### Aşama 0 — Güvenli temel
- Mevcut endpoint ve testleri koru.
- Yapılandırma doğrulaması ve sağlayıcı arayüzleri ekle.
- Her iş için idempotency, retry sınırı ve durum kaydı.
- API anahtarları yalnızca sunucu sırlarında; loglarda maskeleme.

### Aşama 1 — Sahne manifesti
- `Scene` şeması: scene_id, duration, narration, visual_prompt, negative_prompt, camera_motion, transition, subtitle, source_refs, asset_rights.
- Bir senaryodan storyboard üret; JSON şema doğrulaması ve süre toplamı testi.
- Referans videonun görsel dili için özgün bir stil kılavuzu; belirli bir içerik üreticisinin filigranı/markası kopyalanmaz.

### Aşama 2 — Görsel üretim adaptörü
- Sağlayıcıdan bağımsız `ImageVideoProvider` arayüzü.
- Üretim sağlayıcısı seçilmeden maliyet ve kalite varsayımı yapılmaz.
- Her asset için provider/model, prompt, oluşturulma zamanı, kaynak ve kullanım hakkı metadata'sı.
- Karakter tutarlılığı için karakter referans kartı ve sahne bazlı continuity kontrolü.

### Aşama 3 — Render ve kalite
- Sahne kliplerini birleştir; Türkçe altyazı ve ses zamanlamasını eşleştir.
- Gerçek FFmpeg smoke render + MP4 decode testi.
- Placeholder, eksik veya çözülemeyen klip yayınlanamaz.

### Aşama 4 — İnceleme ve YouTube
- Dashboard'da önizleme, senaryo, kaynaklar, haklar, başlık ve görünürlük.
- İlk canlı deneme private olarak; yükleme sonucu YouTube API'den okunarak doğrulanır.
- Kullanıcı onayı olmadan public yayın yok.

### Aşama 5 — Bulut zamanlama
- Mevcut GitHub Actions ve worker düzeni incelenerek tek bir zamanlayıcı seçilir.
- Kalıcı medya depolama ve veritabanı doğrulanır.
- Günlük üretim için kota/maliyet limiti, başarısızlık bildirimi ve durdurma anahtarı.
- Zamanlayıcı yalnızca kalite ve yayın kapılarından geçen işleri işler.

## Kabul kriterleri

- 9:16, 1080×1920, oynatılabilir gerçek MP4.
- En az 3 farklı sahne; ses ve altyazı senkronu.
- Tarihî iddiaların kaynak kayıtları ve yayın öncesi doğruluk kontrolü.
- Her görsel/video/müzik varlığının hak/provenance bilgisi.
- Gerçek sağlayıcı yoksa iş başarısız/eksik olarak işaretlenir; demo çıktı gerçek üretim diye sunulmaz.
- Unit, provider-contract ve FFmpeg smoke testleri geçer.
- YouTube yüklemesi API'den geri okunarak doğrulanır; CI başarısı tek başına yayın başarısı sayılmaz.
- İlk sürümde yayın varsayılanı private ve kullanıcı onaylıdır.

## Açık kararlar / gereken girdiler

- İki örnek videodan yalnızca birinci tarihî animasyon tarzı hedeflenir.
- Görsel üretim/video üretim sağlayıcısı ve bütçe henüz seçilmedi.
- Günlük video adedi ve yayın saati henüz belirlenmedi.
- Kanalın OAuth bağlantısı kullanıcı tarafından mevcut olarak bildirildi; sunucudaki token/kanal erişimi canlı readiness testiyle teyit edilmeli.

## Sonraki teknik iş sırası

1. `app/pipeline_schemas.py` içine storyboard/scene manifest şemaları.
2. `app/content_generation.py` içinde kaynaklı tarihî senaryo + storyboard çıktısı.
3. Yeni `app/media_providers/` adaptörleri ve mock testleri.
4. `app/video_pipeline.py` içinde sahne klibi montajı, altyazı ve ses miksajı.
5. Kalite kapıları ve FFmpeg smoke testleri.
6. Dashboard önizleme/onay, ardından private YouTube test yüklemesi.
