"""YouTube yayınını (VOD) ve chat tekrarını yt-dlp ile indirir."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)


@dataclass
class Download:
    video_id: str
    title: str
    video_path: Path
    chat_path: Path | None


def download_stream(url: str, out_dir: Path, video_format: str, live_from_start: bool = False) -> Download:
    """Videoyu ve varsa canlı chat tekrarını indirir.

    Yayın bittiyse normal VOD indirmesi yapılır. Yayın hâlâ sürüyorsa
    live_from_start=True ile baştan kaydedilir; yt-dlp yayın bitene kadar bekler.
    """
    import yt_dlp  # ağır import, sadece gerektiğinde

    out_dir.mkdir(parents=True, exist_ok=True)
    opts = {
        "format": video_format,
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / "%(id)s.%(ext)s"),
        # Chat tekrarı yt-dlp'de "live_chat" adlı bir altyazı olarak gelir.
        "writesubtitles": True,
        "subtitleslangs": ["live_chat"],
        "live_from_start": live_from_start,
        "noprogress": False,
        "quiet": False,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)

    video_id = info["id"]
    video_path = out_dir / f"{video_id}.mp4"
    if not video_path.exists():
        # Birleştirme farklı uzantı ürettiyse bul.
        candidates = [p for p in out_dir.glob(f"{video_id}.*") if p.suffix not in (".json", ".part")]
        if not candidates:
            raise FileNotFoundError(f"İndirilen video bulunamadı: {video_id}")
        video_path = candidates[0]

    chat_path = out_dir / f"{video_id}.live_chat.json"
    if not chat_path.exists():
        log.warning("Chat tekrarı bulunamadı; sadece ses analizi kullanılacak.")
        chat_path = None

    return Download(video_id=video_id, title=info.get("title", video_id), video_path=video_path, chat_path=chat_path)
