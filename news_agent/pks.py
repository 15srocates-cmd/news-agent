from __future__ import annotations

import logging

from .config import Config
from .fetcher import Article, normalisasi

log = logging.getLogger(__name__)


def _kata(items: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(k for k in (normalisasi(item) for item in items) if k)


def _teks(artikel: Article) -> str:
    # Sumber tidak dipakai: nama media tidak boleh membuat artikel lolos.
    return normalisasi(f"{artikel.title} {artikel.summary}")


def deteksi(artikel: Article, cfg: Config) -> bool:
    """True bila artikel membahas PKS tingkat Kota Sukabumi (bukan kabupaten).

    Artikel dari feed khusus PKS (`tag="pks"`) sudah dipastikan lewat kueri
    Google News, jadi cukup disaring dari penanda Kabupaten Sukabumi.
    Artikel dari feed umum harus menyebut PKS sekaligus penanda Kota Sukabumi.
    """
    teks = _teks(artikel)
    if any(k in teks for k in _kata(cfg.pks_kabupaten)):
        return False

    if artikel.tag == "pks":
        return True

    if not any(k in teks for k in _kata(cfg.pks_kata)):
        return False
    return any(k in teks for k in _kata(cfg.pks_kota))


def bonus(artikel: Article, cfg: Config) -> int:
    """Tambah skor penting untuk berita DPD PKS Kota Sukabumi."""
    return 3 if deteksi(artikel, cfg) else 0
