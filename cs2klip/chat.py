"""Chat tekrarını okur ve saniye başına yoğunluk sinyaline çevirir."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np


@dataclass
class ChatMessage:
    t: float  # videonun başından itibaren saniye
    text: str


def _runs_to_text(runs: list[dict]) -> str:
    parts = []
    for run in runs:
        if "text" in run:
            parts.append(run["text"])
        elif "emoji" in run:
            shortcuts = run["emoji"].get("shortcuts") or []
            parts.append(shortcuts[0] if shortcuts else "")
    return "".join(parts)


def load_ytdlp_chat(path: str | Path) -> list[ChatMessage]:
    """yt-dlp'nin yazdığı .live_chat.json dosyasını okur (her satır bir JSON)."""
    messages: list[ChatMessage] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            replay = entry.get("replayChatItemAction")
            if not replay:
                continue
            offset_ms = replay.get("videoOffsetTimeMsec")
            if offset_ms is None:
                continue
            t = int(offset_ms) / 1000.0
            for action in replay.get("actions", []):
                item = action.get("addChatItemAction", {}).get("item", {})
                renderer = item.get("liveChatTextMessageRenderer") or item.get("liveChatPaidMessageRenderer")
                if not renderer:
                    continue
                text = _runs_to_text(renderer.get("message", {}).get("runs", []))
                messages.append(ChatMessage(t=t, text=text))
    return messages


def load_simple_chat(path: str | Path) -> list[ChatMessage]:
    """Basit format: [{"t": 12.3, "text": "..."}]. Test ve başka kaynaklar için."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return [ChatMessage(t=float(m["t"]), text=str(m.get("text", ""))) for m in data]


def load_chat(path: str | Path) -> list[ChatMessage]:
    with open(path, encoding="utf-8") as fh:
        first = fh.read(1)
    return load_simple_chat(path) if first == "[" else load_ytdlp_chat(path)


def chat_signal(
    messages: list[ChatMessage],
    duration: float,
    keywords: list[str],
    keyword_bonus: float,
) -> np.ndarray:
    """Saniye başına chat ağırlığı. Anahtar kelime içeren mesaj daha çok sayılır."""
    n = int(np.ceil(duration)) + 1
    signal = np.zeros(n, dtype=np.float64)
    kws = [k.lower() for k in keywords]
    for msg in messages:
        idx = int(msg.t)
        if idx < 0 or idx >= n:
            continue
        weight = 1.0
        lower = msg.text.lower()
        if any(k in lower for k in kws):
            weight += keyword_bonus
        # Büyük harfle bağırma ve "!!!!" de heyecan işareti.
        letters = [c for c in msg.text if c.isalpha()]
        if len(letters) >= 4 and sum(c.isupper() for c in letters) / len(letters) > 0.7:
            weight += 0.5
        signal[idx] += weight
    return signal
