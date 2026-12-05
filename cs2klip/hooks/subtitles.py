"""Faz 2: otomatik altyazı (faster-whisper).

Plan:
  1. faster-whisper ile klibin sesini metne çevir (model: "small", dil: "tr").
  2. Kelime zamanlarıyla .ass altyazı dosyası üret (büyük, ortada, Reels tarzı).
  3. ffmpeg `subtitles=` filtresiyle videoya göm.
"""

from __future__ import annotations

from pathlib import Path


def add_subtitles(clip_path: Path) -> Path:
    """Altyazılı klibin yolunu döner. Şimdilik klibi olduğu gibi geri verir."""
    return clip_path
