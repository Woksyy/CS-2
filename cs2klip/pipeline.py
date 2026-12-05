"""Uçtan uca akış: indir, analiz et, puanla, kes, manifest yaz."""

from __future__ import annotations

import json
import logging
from dataclasses import asdict
from pathlib import Path

from . import audio, chat, clip, scoring
from .config import Config
from .hooks import add_subtitles

log = logging.getLogger(__name__)


def fmt_time(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def analyze(video_path: Path, chat_path: Path | None, cfg: Config) -> list[scoring.Moment]:
    duration = audio.probe_duration(video_path)
    log.info("Video süresi: %s", fmt_time(duration))

    log.info("Ses analizi yapılıyor...")
    loud = audio.loudness_per_second(video_path)

    chat_sig = None
    if chat_path:
        messages = chat.load_chat(chat_path)
        log.info("%d chat mesajı okundu.", len(messages))
        chat_sig = chat.chat_signal(messages, duration, cfg.detect.keywords, cfg.detect.keyword_bonus)

    total, chat_z, audio_z = scoring.combine(chat_sig, loud, cfg.detect)
    moments = scoring.pick_moments(total, chat_z, audio_z, cfg.detect, cfg.clip)
    log.info("%d an seçildi.", len(moments))
    return moments


def make_clips(
    video_path: Path | dict,
    moments: list[scoring.Moment],
    out_dir: Path,
    cfg: Config,
    title: str = "",
    source_url: str = "",
    dry_run: bool = False,
) -> Path:
    clips_dir = out_dir / "clips"
    entries = []
    for i, m in enumerate(moments, 1):
        name = f"klip_{i:02d}_{fmt_time(m.peak).replace(':', '-')}.mp4"
        path = clips_dir / name
        log.info("[%d/%d] %s - %s (puan %.2f) -> %s", i, len(moments),
                 fmt_time(m.start), fmt_time(m.end), m.score, name)
        if not dry_run:
            if isinstance(video_path, dict):
                # Hızlı mod: her an için ayrı indirilmiş bölüm, 0'dan başlıyor.
                src = clip.ensure_seekable_mp4(video_path[(m.start, m.end)])
                clip.cut_vertical(src, path, 0.0, m.end - m.start, cfg.clip)
            else:
                clip.cut_vertical(video_path, path, m.start, m.end, cfg.clip)
            path = add_subtitles(path)
        entries.append({
            "file": str(path.relative_to(out_dir)) if path.is_relative_to(out_dir) else str(path),
            "start": fmt_time(m.start),
            "end": fmt_time(m.end),
            "duration": round(m.duration, 1),
            **{k: round(v, 2) for k, v in asdict(m).items()},
            "caption": f"{title} #cs2 #counterstrike #csgo #gaming".strip(),
            # Instagram'a sadece elle onaylanan klipler gidecek (faz 2).
            "approved": False,
        })

    manifest = out_dir / "manifest.json"
    manifest.write_text(json.dumps({
        "source": source_url or str(video_path if not isinstance(video_path, dict) else ""),
        "title": title,
        "layout": cfg.clip.layout,
        "clips": entries,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Manifest yazıldı: %s", manifest)
    return manifest
