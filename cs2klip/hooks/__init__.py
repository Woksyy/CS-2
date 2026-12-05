"""Faz 2 için bağlantı noktaları.

Pipeline her klipten sonra `post_process` adımlarını, en sonda da `publish`
adımını çağırır. Şu an ikisi de boş; altyazı ve Instagram eklendiğinde
sadece bu klasördeki dosyalar doldurulacak, pipeline'a dokunmak gerekmeyecek.
"""

from .subtitles import add_subtitles
from .instagram import publish_reel

__all__ = ["add_subtitles", "publish_reel"]
