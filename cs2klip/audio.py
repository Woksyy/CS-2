"""ffmpeg ile sesi okuyup saniye başına ses yüksekliği (dB) çıkarır.

Saatlerce süren yayınlarda belleği şişirmemek için ses parça parça okunur.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

SAMPLE_RATE = 8000  # yükseklik ölçmek için yeterli, hızlı


def probe_duration(path: str | Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout
    return float(json.loads(out)["format"]["duration"])


def loudness_per_second(path: str | Path) -> np.ndarray:
    """Her saniye için RMS ses seviyesi (dBFS)."""
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(path),
        "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    assert proc.stdout is not None
    chunk_bytes = SAMPLE_RATE * 2  # 1 saniye, 16 bit
    values: list[float] = []
    try:
        while True:
            buf = proc.stdout.read(chunk_bytes)
            if not buf:
                break
            samples = np.frombuffer(buf[: len(buf) - len(buf) % 2], dtype=np.int16).astype(np.float64)
            if samples.size == 0:
                break
            rms = np.sqrt(np.mean(samples ** 2)) / 32768.0
            values.append(20 * np.log10(max(rms, 1e-6)))
    finally:
        proc.stdout.close()
        ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg ses okuyamadı (kod {ret}): {path}")
    return np.array(values, dtype=np.float64)
