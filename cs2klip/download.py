"""YouTube yayınını (VOD) ve chat tekrarını yt-dlp ile indirir."""

from __future__ import annotations

import itertools
import logging
import math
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
        info = ydl.extract_info(url, download=False)
        if info.get("live_status") == "is_live":
            # Canlı yayında yt-dlp chat'i videodan önce ve yayın bitene kadar indirir;
            # bu da videonun kaçmasına yol açar. Canlıda chat'i atla, sadece ses kullan.
            log.warning("Yayın canlı: %s kaydediliyor, yayın bitince analiz başlayacak. "
                        "Canlıda chat alınamıyor, anlar sese göre bulunacak.",
                        "baştan itibaren" if live_from_start else "şu andan itibaren")
            info["requested_subtitles"] = None
        ydl.process_info(info)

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


def _last_window(orig_gen, seconds: float, frag_duration: float):
    """Canlı yayın parça üreticisini sarar: sadece son `seconds` saniyeyi verir, sonra durur.

    yt-dlp'nin --live-from-start üreticisi ilk turda yayının başından şu ana kadarki
    tüm parçaları (0..fragment_count-1) sırayla verir. Biz sadece son N parçayı alıp
    "şu an"a gelince bırakıyoruz; böylece indirme yayının bitmesini beklemiyor.
    """
    def gen(ctx):
        it = orig_gen(ctx)
        first = next(it)
        total = first["fragment_count"]
        start = max(0, total - math.ceil(seconds / frag_duration))
        log.info("Canlı yayın: toplam %d parça (%.1f sn), son %d parça indirilecek.",
                 total, frag_duration, total - start)
        for i, frag in enumerate(itertools.chain([first], it)):
            if i >= start:
                yield frag
            if i >= total - 1:
                return
    return gen


def download_live_window(url: str, out_dir: Path, video_format: str, minutes: float) -> Download:
    """Süren bir canlı yayının son `minutes` dakikasını indirir ve hemen döner.

    Canlıyken geçmiş chat mesajlarına ulaşılamadığı için chat indirilmez;
    analiz sadece sese göre yapılır.
    """
    import yt_dlp

    out_dir.mkdir(parents=True, exist_ok=True)
    opts = {
        "format": video_format,
        "merge_output_format": "mp4",
        "outtmpl": str(out_dir / f"%(id)s_son{int(minutes)}dk.%(ext)s"),
        "live_from_start": True,
        "concurrent_fragment_downloads": 8,
        "quiet": False,
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False, process=False)
        info = ydl.process_ie_result(info, download=False)
        if info.get("live_status") != "is_live":
            raise RuntimeError("Bu yayın şu an canlı değil. --last yerine normal indirmeyi kullan.")
        for fmt in info.get("requested_formats") or [info]:
            if fmt.get("protocol") != "http_dash_segments_generator":
                raise RuntimeError(f"Beklenmeyen format protokolü: {fmt.get('protocol')}")
            frag_duration = float(fmt.get("target_duration") or 5)
            fmt["fragments"] = _last_window(fmt["fragments"], minutes * 60, frag_duration)
        ydl.process_info(info)
        video_path = Path(ydl.prepare_filename(info)).with_suffix(".mp4")

    video_id = info["id"]
    if not video_path.exists():
        candidates = [p for p in out_dir.glob(f"{video_id}_son*") if p.suffix == ".mp4"]
        if not candidates:
            raise FileNotFoundError(f"İndirilen video bulunamadı: {video_id}")
        video_path = candidates[0]
    return Download(video_id=f"{video_id}_son{int(minutes)}dk", title=info.get("title", video_id),
                    video_path=video_path, chat_path=None)
