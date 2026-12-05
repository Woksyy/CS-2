"""ffmpeg ile klip kesme ve Reels için 9:16 dikey formata çevirme."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .config import ClipConfig


def vertical_filter(cfg: ClipConfig) -> str:
    """Seçilen düzene göre ffmpeg filter_complex metni. Çıkış etiketi [v]."""
    W, H = cfg.width, cfg.height
    if cfg.layout == "crop":
        # Ortadan 9:16 kes. Oyunun kenarları (radar, skor) kaybolur.
        return (
            f"[0:v]crop='min(iw,ih*{W}/{H})':ih,scale={W}:{H},setsar=1,fps={cfg.fps},setpts=PTS-STARTPTS[v]"
        )
    if cfg.layout == "facecam":
        fx, fy, fw, fh = cfg.facecam_box
        cam_h = int(H * 0.35) // 2 * 2
        game_h = H - cam_h
        gw = cfg.game_crop_width
        return (
            f"[0:v]split=2[a][b];"
            f"[a]crop=iw*{fw}:ih*{fh}:iw*{fx}:ih*{fy},"
            f"scale={W}:{cam_h}:force_original_aspect_ratio=increase,crop={W}:{cam_h}[cam];"
            f"[b]crop=iw*{gw}:ih:(iw-iw*{gw})/2:0,"
            f"scale={W}:{game_h}:force_original_aspect_ratio=increase,crop={W}:{game_h}[game];"
            f"[cam][game]vstack,setsar=1,fps={cfg.fps},setpts=PTS-STARTPTS[v]"
        )
    if cfg.layout == "blur":
        # Tüm oyun ekranı ortada, arkası aynı görüntünün bulanık hali.
        return (
            f"[0:v]split=2[bg][fg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=20:2[bgb];"
            f"[fg]scale={W}:-2[fgs];"
            f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2,setsar=1,fps={cfg.fps},setpts=PTS-STARTPTS[v]"
        )
    raise ValueError(f"Bilinmeyen düzen: {cfg.layout} (blur, crop, facecam olabilir)")


def ensure_seekable_mp4(src: Path) -> Path:
    """Canlı kayıtlar .mp4 uzantılı ama içi MPEG-TS olabiliyor. TS'de `-ss` ile arama
    sesi doğru yerden, görüntüyü ise bir sonraki anahtar kareden başlatıyor ve klipte
    saniyelerce ses kayması oluşuyor. Bu yüzden önce yeniden kodlamadan gerçek MP4'e çevir."""
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=format_name", "-of", "csv=p=0", str(src)],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    if "mpegts" not in out:
        return src
    dst = src.with_name(src.stem + "_remux.mp4")
    if not dst.exists():
        tmp = dst.with_suffix(".tmp.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-map", "0", "-c", "copy",
                        "-movflags", "+faststart", str(tmp)], check=True)
        tmp.replace(dst)
    return dst


def cut_vertical(src: Path, dst: Path, start: float, end: float, cfg: ClipConfig) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.2f}", "-i", str(src), "-t", f"{end - start:.2f}",
        # Canlı kayıtlarda bağlantı kopmaları zaman damgalarında boşluk bırakabiliyor.
        # Sesi videoya göre yeniden hizala ki klipte ses kayması olmasın.
        "-filter_complex", vertical_filter(cfg) + ";[0:a]aresample=async=1:first_pts=0,asetpts=PTS-STARTPTS[a]",
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", cfg.preset, "-crf", str(cfg.crf), "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-movflags", "+faststart",
        str(dst),
    ]
    subprocess.run(cmd, check=True)
    return dst
