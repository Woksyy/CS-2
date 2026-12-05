import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from cs2klip import audio, chat, scoring
from cs2klip.cli import main
from cs2klip.config import ClipConfig, Config, DetectConfig

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def test_ytdlp_chat_parsing(tmp_path):
    lines = [
        {"replayChatItemAction": {"videoOffsetTimeMsec": "12500", "actions": [{"addChatItemAction": {"item": {
            "liveChatTextMessageRenderer": {"message": {"runs": [{"text": "ACE "}, {"emoji": {"shortcuts": [":fire:"]}}]}}
        }}}]}},
        {"replayChatItemAction": {"videoOffsetTimeMsec": "-500", "actions": []}},
        "not json",
    ]
    p = tmp_path / "c.live_chat.json"
    p.write_text("\n".join(x if isinstance(x, str) else json.dumps(x) for x in lines))
    msgs = chat.load_chat(p)
    assert len(msgs) == 1
    assert msgs[0].t == 12.5 and msgs[0].text == "ACE :fire:"


def test_chat_signal_keyword_bonus():
    msgs = [chat.ChatMessage(3, "ace!!"), chat.ChatMessage(3, "hello"), chat.ChatMessage(99, "out")]
    sig = chat.chat_signal(msgs, 10, ["ace"], 1.0)
    assert sig[3] == 3.0 and sig.sum() == 3.0


def test_pick_moments_respects_gap_and_bounds():
    n = 600
    rng = np.random.default_rng(0)
    audio_sig = rng.normal(-30, 1, n)
    audio_sig[100:104] = -5
    audio_sig[110:114] = -5  # aynı olay, ayrı klip olmamalı
    audio_sig[400:404] = -5
    audio_sig[2:4] = -5      # en başta: açılış sayılır, seçilmemeli
    det = DetectConfig(min_gap=45)
    clip = ClipConfig()
    total, cz, az = scoring.combine(None, audio_sig, det)
    moments = scoring.pick_moments(total, cz, az, det, clip)
    peaks = sorted(m.peak for m in moments)
    assert len(moments) == 2
    assert all(p > 20 for p in peaks)
    assert any(95 <= p <= 115 for p in peaks) and any(395 <= p <= 405 for p in peaks)
    for m in moments:
        assert m.start >= 0 and m.end <= n
        assert clip.min_duration <= m.duration <= clip.max_duration


def test_chat_delay_shifts_peak_earlier():
    n = 300
    chat_sig = np.zeros(n)
    chat_sig[150:160] = 20  # chat 150. saniyede patlıyor
    det = DetectConfig(chat_delay=6, chat_weight=1, audio_weight=0)
    total, _, _ = scoring.combine(chat_sig, np.zeros(n), det)
    assert 140 <= int(np.argmax(total)) <= 152


def _make_stream(path: Path, seconds: int = 180, loud_at=(60, 140)):
    """Sessiz bir test videosu, belirli saniyelerde yüksek ses patlamaları."""
    expr = "0.02*sin(2*PI*440*t)" + "".join(
        f"+0.9*between(t,{t},{t + 3})*sin(2*PI*880*t)" for t in loud_at
    )
    subprocess.run([
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"testsrc2=size=640x360:rate=30:duration={seconds}",
        "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=44100:d={seconds}",
        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(path),
    ], check=True)


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg yok")
def test_loudness_finds_bursts(tmp_path):
    v = tmp_path / "s.mp4"
    _make_stream(v, 30, loud_at=(10,))
    loud = audio.loudness_per_second(v)
    assert 29 <= len(loud) <= 31
    assert int(np.argmax(loud)) in (10, 11, 12)


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg yok")
@pytest.mark.parametrize("layout", ["blur", "crop", "facecam"])
def test_end_to_end(tmp_path, layout):
    v = tmp_path / "stream.mp4"
    _make_stream(v)
    # Chat, olaydan (60. sn) varsayılan gecikme kadar (25 sn) sonra patlıyor.
    msgs = [{"t": 85 + i * 0.1, "text": "ACE WTF"} for i in range(40)]
    msgs += [{"t": float(t), "text": "selam"} for t in range(0, 180, 7)]
    c = tmp_path / "chat.json"
    c.write_text(json.dumps(msgs))
    out = tmp_path / "out"

    rc = main(["--video", str(v), "--chat", str(c), "--out", str(out), "--layout", layout])
    assert rc == 0

    manifest = json.loads((out / "manifest.json").read_text())
    clips = manifest["clips"]
    assert len(clips) >= 2
    peaks = [c["peak"] for c in clips]
    assert any(50 <= p <= 66 for p in peaks), peaks
    assert any(130 <= p <= 146 for p in peaks), peaks

    first = out / clips[0]["file"]
    info = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=width,height,codec_type",
         "-show_entries", "format=duration", "-of", "json", str(first)],
        capture_output=True, text=True, check=True).stdout)
    vstream = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (vstream["width"], vstream["height"]) == (1080, 1920)
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    assert 14 <= float(info["format"]["duration"]) <= 61


def test_last_window_takes_tail_and_stops():
    from cs2klip.download import _last_window

    def orig(ctx):
        total = 100
        for i in range(total):
            yield {"url": f"u{i}", "fragment_count": total}
        raise AssertionError("şu ana gelince durmalıydı")

    frags = list(_last_window(orig, seconds=50, frag_duration=5)({}))
    assert [f["url"] for f in frags] == [f"u{i}" for i in range(90, 100)]


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg yok")
def test_mpegts_source_is_remuxed(tmp_path):
    from cs2klip.clip import ensure_seekable_mp4
    mp4 = tmp_path / "a.mp4"
    _make_stream(mp4, 20, loud_at=(5,))
    ts = tmp_path / "live.mp4"  # canlı kayıt gibi: uzantı mp4, içi TS
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp4), "-c", "copy", "-f", "mpegts", str(ts)], check=True)
    out = ensure_seekable_mp4(ts)
    assert out != ts and out.exists()
    fmt = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=format_name", "-of", "csv=p=0", str(out)],
                         capture_output=True, text=True).stdout
    assert "mp4" in fmt
    assert ensure_seekable_mp4(mp4) == mp4


@pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg yok")
def test_fast_mode_uses_sections(tmp_path, monkeypatch):
    """Hızlı mod: analiz sadece ses dosyasıyla, klipler bölüm dosyalarından kesilir."""
    import cs2klip.download as dlmod

    src = tmp_path / "stream.mp4"
    _make_stream(src, 180)
    audio = tmp_path / "x.audio.m4a"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-vn", "-c:a", "copy", str(audio)], check=True)

    monkeypatch.setattr(dlmod, "download_audio",
                        lambda url, out: dlmod.Download("x", "Test", audio, None))

    def fake_sections(url, out_dir, fmt, ranges):
        out_dir.mkdir(parents=True, exist_ok=True)
        res = {}
        for s, e in ranges:
            p = out_dir / f"x_{int(s)}-{int(e)}.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(s), "-i", str(src), "-t", str(e - s),
                            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(p)], check=True)
            res[(s, e)] = p
        return res
    monkeypatch.setattr(dlmod, "download_sections", fake_sections)

    out = tmp_path / "out"
    monkeypatch.chdir(tmp_path)
    assert main(["https://youtube.com/watch?v=x", "--out", str(out)]) == 0
    clips = json.loads((out / "manifest.json").read_text())["clips"]
    assert len(clips) >= 2
    for c in clips:
        assert (out / c["file"]).exists()


def test_clip_anchored_at_onset_not_replay_peak():
    """Chat 100. sn'de patlamaya başlıyor, replay sırasında 140'ta zirve yapıyor.
    Klip canlı anı (100 civarı) içermeli, replay zirvesini değil."""
    n = 600
    rng = np.random.default_rng(1)
    chat_sig = rng.poisson(1, n).astype(float)
    chat_sig[100:150] += np.linspace(5, 30, 50)  # olay -> replay boyunca artan coşku
    det = DetectConfig(chat_delay=0, chat_weight=1, audio_weight=0)
    clip = ClipConfig()
    total, cz, az = scoring.combine(chat_sig, np.zeros(n), det)
    moments = scoring.pick_moments(total, cz, az, det, clip)
    m = max(moments, key=lambda m: m.score)
    assert m.start <= 100 <= m.end
    assert m.end < 140
