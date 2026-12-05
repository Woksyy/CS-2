"""Komut satırı.

Örnekler:
  python -m cs2klip "https://www.youtube.com/watch?v=VIDEO_ID"
  python -m cs2klip --video yayin.mp4 --chat yayin.live_chat.json
  python -m cs2klip URL --dry-run          # sadece anları listele, kesme (sadece ses iner)
  python -m cs2klip URL --full             # videonun tamamını indir
  python -m cs2klip URL --last 60          # canlı yayının son 60 dakikası
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import load_config
from .pipeline import analyze, fmt_time, make_clips


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="cs2klip", description="YouTube CS2 yayınlarından dikey klip üretir.")
    p.add_argument("url", nargs="?", help="YouTube yayın veya VOD bağlantısı")
    p.add_argument("--video", type=Path, help="İndirilmiş video dosyası (URL yerine)")
    p.add_argument("--chat", type=Path, help="Chat dosyası (.live_chat.json veya basit JSON)")
    p.add_argument("--config", type=Path, help="TOML ayar dosyası")
    p.add_argument("--out", type=Path, help="Çıktı klasörü (varsayılan: output/<video>)")
    p.add_argument("--layout", choices=["blur", "crop", "facecam"], help="Dikey düzen")
    p.add_argument("--max-clips", type=int, help="En fazla klip sayısı")
    p.add_argument("--full", action="store_true",
                   help="Videonun tamamını indir (varsayılan: önce sadece ses, sonra sadece seçilen anların videosu)")
    p.add_argument("--live-from-start", action="store_true", help="Süren canlı yayını baştan kaydet")
    p.add_argument("--last", type=float, metavar="DAKİKA",
                   help="Süren canlı yayının sadece son N dakikasını indir (yayının bitmesini beklemez)")
    p.add_argument("--dry-run", action="store_true", help="Klip kesmeden sadece anları listele")
    p.add_argument("-v", "--verbose", action="store_true")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S",
    )
    log = logging.getLogger("cs2klip")

    cfg = load_config(args.config)
    if args.layout:
        cfg.clip.layout = args.layout
    if args.max_clips:
        cfg.detect.max_clips = args.max_clips

    if not args.url and not args.video:
        build_parser().error("Bir YouTube bağlantısı ya da --video vermelisin.")

    title, source = "", args.url or ""
    fast = False
    if args.video:
        video_path, chat_path = args.video, args.chat
        name = video_path.stem
    else:
        from .download import download_audio, download_live_window, download_stream
        dl_dir = Path(cfg.output_dir) / "downloads"
        fast = not (args.full or args.last or args.live_from_start)
        if fast:
            try:
                dl = download_audio(args.url, dl_dir)
            except RuntimeError as exc:  # canlı yayın
                log.info("%s", exc)
                fast = False
        if fast:
            pass  # ses indirildi, video sonra sadece seçilen anlar için inecek
        elif args.last:
            dl = download_live_window(args.url, dl_dir, cfg.video_format, args.last)
        else:
            dl = download_stream(args.url, dl_dir, cfg.video_format, args.live_from_start)
        video_path, chat_path, title, name = dl.video_path, args.chat or dl.chat_path, dl.title, dl.video_id

    out_dir = args.out or Path(cfg.output_dir) / name
    out_dir.mkdir(parents=True, exist_ok=True)

    if not fast:
        from .clip import ensure_seekable_mp4
        video_path = ensure_seekable_mp4(video_path)

    moments = analyze(video_path, chat_path, cfg)
    if not moments:
        log.warning("Eşiği geçen an bulunamadı. config'de detect.min_score değerini düşürmeyi dene.")
        return 1

    print("\nSeçilen anlar:")
    for i, m in enumerate(moments, 1):
        print(f"  {i:2d}. {fmt_time(m.start)} - {fmt_time(m.end)}  puan {m.score:5.2f}"
              f"  (chat {m.chat_score:5.2f}, ses {m.audio_score:5.2f})")
    print()

    if fast and not args.dry_run:
        from .download import download_sections
        log.info("Sadece seçilen %d anın videosu indiriliyor...", len(moments))
        video_path = download_sections(args.url, Path(cfg.output_dir) / "downloads" / "sections",
                                       cfg.video_format, [(m.start, m.end) for m in moments])

    manifest = make_clips(video_path, moments, out_dir, cfg, title=title, source_url=source, dry_run=args.dry_run)
    print(f"Bitti. Klipler ve manifest: {manifest.parent}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
