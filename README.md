# cs2-klip

YouTube'daki CS2 yayınlarından en heyecanlı anları otomatik bulur, 15-60 saniyelik
**dikey (9:16) Reels klipleri** keser.

Nasıl çalışır:

1. **İndirme:** `yt-dlp` ile önce sadece yayının **sesini** ve chat tekrarını indirir
   (12 saatlik yayında ~0,7 GB). Anlar bulunduktan sonra sadece o anların videosu iner.
   Videonun tamamını indirmek için `--full` kullan.
2. **Analiz:** İki sinyal saniye saniye çıkarılır:
   - **Chat yoğunluğu:** Mesaj sayısı patlayan anlar. "ace", "clutch", "wtf", "helal" gibi
     kelimeler ve BÜYÜK HARFLE yazılan mesajlar ekstra puan alır. Chat, olaydan birkaç saniye
     sonra patladığı için sinyal `chat_delay` kadar geri kaydırılır.
   - **Ses yüksekliği:** Bağırma, patlama, yüksek ses anları.
3. **Puanlama:** İki sinyal normalize edilip ağırlıklı toplanır, en iyi anlar seçilir.
   Birbirine çok yakın anlar tek klip sayılır.
4. **Kesme:** `ffmpeg` ile her an 1080x1920, 30 fps, H.264 + AAC olarak kesilir
   (Instagram Reels formatı).
5. **Manifest:** `manifest.json` içine her klibin zamanı, puanı ve önerilen açıklaması yazılır.

## Kurulum

Gerekenler: **Python 3.11+** ve **ffmpeg**.

```bash
# ffmpeg
# Windows:  winget install ffmpeg
# macOS:    brew install ffmpeg
# Linux:    sudo apt install ffmpeg

git clone https://github.com/Woksyy/CS-2.git
cd CS-2
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Kullanım

```bash
# Bitmiş bir yayından klip çıkar
python -m cs2klip "https://www.youtube.com/watch?v=VIDEO_ID"

# Önce sadece anları gör, klip kesme
python -m cs2klip "https://www.youtube.com/watch?v=VIDEO_ID" --dry-run

# Kamera sol üstteyse: kamera üstte, oyun altta
python -m cs2klip "URL" --layout facecam

# Süren bir canlı yayının sadece son 60 dakikası (yayının bitmesini beklemez)
python -m cs2klip "URL" --last 60

# Süren bir canlı yayını baştan kaydet (yayın bitince analiz başlar)
python -m cs2klip "URL" --live-from-start

# Zaten indirdiğin bir dosyayla
python -m cs2klip --video yayin.mp4 --chat yayin.live_chat.json

# Kendi ayarlarınla
cp config.example.toml config.toml
python -m cs2klip "URL" --config config.toml
```

Çıktı:

```
output/
  downloads/VIDEO_ID.mp4, VIDEO_ID.live_chat.json
  VIDEO_ID/
    clips/klip_01_1-23-45.mp4 ...
    manifest.json
```

### Dikey düzenler

| `layout`  | Ne yapar |
|-----------|----------|
| `blur`    | Oyun ekranının tamamı ortada, arka plan aynı görüntünün bulanık hali. Varsayılan, her yayında çalışır. |
| `crop`    | Ekranın ortasından 9:16 keser. Tam ekran görüntü ama radar ve skor tablosu kaybolur. |
| `facecam` | Kamera üstte (%35), oyunun orta kısmı altta. Kameranın yerini `facecam_box` ile ayarla. |

`facecam_box = [x, y, genişlik, yükseklik]` videonun oranı olarak verilir. Örneğin kamera sağ
altta, ekranın dörtte biri kadarsa: `[0.75, 0.7, 0.25, 0.3]`.

## Ayar ipuçları

- **Çok fazla sıradan an seçiliyor:** `min_score` veya `relative_min` değerini artır.
- **Hiç an bulunamıyor:** `min_score` değerini düşür (örneğin 1.5).
- **Klipler olaydan sonra başlıyor:** `pre_roll` değerini artır ya da `chat_delay`'i büyüt.
- **Chat'i az olan yayın:** `chat_weight = 0.3`, `audio_weight = 0.7` yap.
- **`--last` ile canlı yayın:** Canlıyken geçmiş chat mesajlarına ulaşılamıyor, bu yüzden
  anlar sadece sese göre bulunur. En iyi sonuç için yayın bitince normal şekilde çalıştır.
- **Chat tekrarı yoksa** (yayıncı kapattıysa) script otomatik olarak sadece sese göre çalışır.

## Testler

```bash
pip install -r requirements-dev.txt
pytest
```

Testler sahte bir yayın videosu ve chat üretip tüm akışı üç düzende de çalıştırır.

## Sonraki adımlar (faz 2)

Bağlantı noktaları `cs2klip/hooks/` içinde hazır:

- **Altyazı** (`hooks/subtitles.py`): `faster-whisper` ile Türkçe konuşmayı metne çevirip
  Reels tarzı altyazı gömmek.
- **Instagram** (`hooks/instagram.py`): Instagram Graph API ile Reels yüklemek. Business ya da
  Creator hesabı ve bir Meta uygulaması gerekir. Sadece `manifest.json` içinde
  `"approved": true` yaptığın klipler paylaşılacak.
- **Otomasyon:** Kanalın yeni yayınlarını takip edip bittiğinde scripti kendiliğinden çalıştırmak.
- **Oyun içi sinyal:** Kill feed'den ace ve clutch tespiti.

## Not

Yayın sana ait değilse klip paylaşmadan önce yayıncıdan izin al.
