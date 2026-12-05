"""Faz 2: Instagram Reels yükleme (Instagram Graph API).

Gerekenler:
  - Instagram Business veya Creator hesabı ve ona bağlı bir Facebook sayfası
  - Meta geliştirici uygulaması, `instagram_content_publish` izni
  - Uzun ömürlü erişim jetonu (INSTAGRAM_ACCESS_TOKEN) ve hesap kimliği (INSTAGRAM_USER_ID)

Akış: video herkese açık bir URL'de olmalı (ya da resumable upload kullanılmalı),
sonra /media (media_type=REELS) ile konteyner oluşturulur, durumu FINISHED olunca
/media_publish çağrılır.

Güvenlik için yükleme her zaman manifest.json'da `approved: true` olan kliplerle
sınırlı olacak; script kendi kendine paylaşım yapmayacak.
"""

from __future__ import annotations

from pathlib import Path


def publish_reel(clip_path: Path, caption: str) -> str:
    raise NotImplementedError("Instagram yüklemesi faz 2'de eklenecek.")
