"""Chat ve ses sinyallerini birleştirip en iyi anları seçer."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import ClipConfig, DetectConfig

Z_CAP = 25.0


@dataclass
class Moment:
    peak: float   # en heyecanlı saniye
    start: float
    end: float
    score: float
    chat_score: float
    audio_score: float

    @property
    def duration(self) -> float:
        return self.end - self.start


def rolling_mean(x: np.ndarray, window: int) -> np.ndarray:
    window = max(1, int(window))
    if x.size == 0:
        return x
    # Kenarları sıfırla değil kendi değeriyle doldur. Ses dB cinsinden negatif olduğu için
    # sıfır dolgu videonun başını ve sonunu sahte bir "yüksek ses" anı gibi gösterirdi.
    left = (window - 1) // 2
    padded = np.pad(x, (left, window - 1 - left), mode="edge")
    kernel = np.ones(window) / window
    return np.convolve(padded, kernel, mode="valid")


def robust_z(x: np.ndarray) -> np.ndarray:
    """Medyan ve MAD ile z-skoru. Saatlerce sessiz kısım olan yayınlarda ortalamadan daha sağlam."""
    if x.size == 0:
        return x
    med = np.median(x)
    mad = np.median(np.abs(x - med)) * 1.4826
    if mad < 1e-9:
        std = x.std()
        mad = std if std > 1e-9 else 1.0
    return (x - med) / mad


def shift_earlier(x: np.ndarray, seconds: float) -> np.ndarray:
    """Sinyali geri kaydırır: t anındaki değer, t - seconds anına taşınır."""
    s = int(round(seconds))
    if s <= 0 or x.size == 0:
        return x
    out = np.zeros_like(x)
    out[: max(0, x.size - s)] = x[s:]
    return out


def combine(
    chat: np.ndarray | None,
    audio: np.ndarray | None,
    cfg: DetectConfig,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(toplam, chat_z, ses_z) dizileri döner. Eksik sinyal sıfır kabul edilir."""
    n = max(x.size for x in (chat, audio) if x is not None)

    def fit(x: np.ndarray | None) -> np.ndarray:
        if x is None:
            return np.zeros(n)
        if x.size < n:
            x = np.pad(x, (0, n - x.size))
        return x[:n]

    chat_z = np.zeros(n)
    audio_z = np.zeros(n)
    w_chat, w_audio = cfg.chat_weight, cfg.audio_weight

    if chat is not None and chat.sum() > 0:
        c = rolling_mean(fit(chat), int(cfg.chat_window))
        c = shift_earlier(c, cfg.chat_delay)
        # Uzun yayınlarda chat çoğunlukla sakin olduğu için z-skorları çok büyüyor ve
        # tavana vuruyor; o zaman bütün patlamalar eşit görünüyor. log ile sıkıştır.
        chat_z = robust_z(np.log1p(c))
    else:
        w_chat, w_audio = 0.0, 1.0

    if audio is not None:
        a = rolling_mean(fit(audio), int(cfg.audio_window))
        audio_z = robust_z(a)
    else:
        w_chat, w_audio = 1.0, 0.0

    # Tek bir sinyal diğerini tamamen ezmesin diye z-skorlarını sınırla.
    chat_z = np.clip(chat_z, -5.0, Z_CAP)
    audio_z = np.clip(audio_z, -5.0, Z_CAP)
    total = (w_chat * chat_z + w_audio * audio_z) / max(w_chat + w_audio, 1e-9)
    return total, chat_z, audio_z


def pick_moments(
    total: np.ndarray,
    chat_z: np.ndarray,
    audio_z: np.ndarray,
    detect: DetectConfig,
    clip: ClipConfig,
) -> list[Moment]:
    """En yüksek puanlı zirveleri seçer, birbirine yakın olanları eler, klip aralığını hesaplar."""
    n = total.size
    order = np.argsort(total)[::-1]
    if n == 0:
        return []
    # Kısa videolarda kenar payı videonun %5'ini geçmesin.
    edge = min(detect.edge_skip, 0.05 * n)
    floor = max(detect.min_score, float(total[order[0]]) * detect.relative_min)
    taken: list[int] = []
    for idx in order:
        if total[idx] < floor or len(taken) >= detect.max_clips:
            break
        if idx < edge or idx > n - edge:
            continue
        if any(abs(int(idx) - t) < detect.min_gap for t in taken):
            continue
        taken.append(int(idx))

    moments = []
    for peak in taken:
        # Chat ve spikerler en çok olaydan SONRA, tekrar (replay) gösterilirken coşuyor.
        # Zirveye göre kesmek klibi replay'e düşürüyor. Bunun yerine heyecanın BAŞLADIĞI
        # anı bul (zirveden geriye, puan zirvenin belli bir oranının altına inene kadar):
        # canlı olay oradadır.
        level = float(total[peak]) * detect.onset_frac
        anchor = peak
        lookback_limit = max(0, peak - int(detect.max_lookback))
        while anchor > lookback_limit and total[anchor - 1] >= level:
            anchor -= 1
        start = anchor - clip.pre_roll
        end = anchor + clip.post_roll
        if end - start < clip.min_duration:
            end = start + clip.min_duration
        if end - start > clip.max_duration:
            end = start + clip.max_duration
        # Video sınırlarına oturt.
        if start < 0:
            end -= start
            start = 0.0
        end = min(end, float(n))
        moments.append(Moment(
            peak=float(anchor), start=float(start), end=float(end),
            score=float(total[peak]), chat_score=float(chat_z[peak]), audio_score=float(audio_z[peak]),
        ))
    moments.sort(key=lambda m: m.start)
    return moments
