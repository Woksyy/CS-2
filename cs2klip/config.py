"""Ayarlar. Varsayılanlar config.example.toml ile aynıdır."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field, fields
from pathlib import Path


@dataclass
class DetectConfig:
    # Chat, oyundaki olaydan birkaç saniye sonra patlar. Bu kadar saniye geri kaydırılır.
    chat_delay: float = 25.0
    # Chat mesajları bu kadar saniyelik pencerede toplanır.
    chat_window: float = 10.0
    # Ses yüksekliği bu kadar saniyelik pencerede yumuşatılır.
    audio_window: float = 3.0
    chat_weight: float = 0.6
    audio_weight: float = 0.4
    # Chat'te geçince ekstra puan veren kelimeler (küçük harf).
    keywords: list[str] = field(default_factory=lambda: [
        "ace", "clutch", "1v", "wtf", "omg", "kekw", "lol", "xd", "helal",
        "vay", "efsane", "oha", "nasıl", "ez", "gg", "pog", "insane",
    ])
    keyword_bonus: float = 1.0
    # Puanı bunun altında kalan anlar hiç seçilmez (z-skoru).
    min_score: float = 2.0
    # Ayrıca en iyi anın puanının bu oranına ulaşmayan anlar elenir.
    # Böylece sakin yayınlarda sıradan gürültü klip olarak seçilmez.
    relative_min: float = 0.35
    # En fazla kaç klip.
    max_clips: int = 8
    # İki klip arasındaki minimum mesafe (saniye).
    min_gap: float = 60.0
    # Videonun ilk ve son bu kadar saniyesinde an aranmaz (açılış/kapanış, kayıt kesilmesi).
    edge_skip: float = 60.0
    # Klip, heyecanın zirvesine değil başladığı ana göre kesilir (replay'leri atlamak için).
    # Başlangıç: zirveden geriye giderken puanın zirvenin bu oranının altına düştüğü yer.
    onset_frac: float = 0.4
    # Başlangıcı ararken zirveden en fazla bu kadar saniye geriye gidilir.
    max_lookback: float = 90.0


@dataclass
class ClipConfig:
    # Zirveden önce ve sonra alınacak süre.
    pre_roll: float = 20.0
    post_roll: float = 15.0
    min_duration: float = 15.0
    max_duration: float = 60.0
    # Dikey format: "blur" (bulanık arka plan), "crop" (ortadan kes), "facecam" (kamera üstte).
    layout: str = "blur"
    # Facecam bölgesi, kaynak videonun oranı olarak: x, y, genişlik, yükseklik (0-1).
    facecam_box: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.25, 0.3])
    # Facecam düzeninde oyun için ortadan alınacak genişlik oranı.
    game_crop_width: float = 0.6
    width: int = 1080
    height: int = 1920
    fps: int = 30
    crf: int = 20
    preset: str = "veryfast"


@dataclass
class Config:
    output_dir: str = "output"
    # yt-dlp format seçimi. 1080p yeterli, Reels zaten 1080x1920.
    video_format: str = "bv*[height<=1080]+ba/b[height<=1080]/b"
    detect: DetectConfig = field(default_factory=DetectConfig)
    clip: ClipConfig = field(default_factory=ClipConfig)


def _apply(obj, data: dict) -> None:
    names = {f.name for f in fields(obj)}
    for key, value in data.items():
        if key not in names:
            raise ValueError(f"Bilinmeyen ayar: {key}")
        current = getattr(obj, key)
        if isinstance(value, dict) and hasattr(current, "__dataclass_fields__"):
            _apply(current, value)
        else:
            setattr(obj, key, value)


def load_config(path: str | Path | None) -> Config:
    cfg = Config()
    if path:
        with open(path, "rb") as fh:
            _apply(cfg, tomllib.load(fh))
    return cfg
