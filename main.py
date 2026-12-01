from __future__ import annotations

import logging
import sys
from dataclasses import replace

from news_agent import classifier, digest, fetcher, pks, scraper, store, wilayah
from news_agent.config import Config
from news_agent.telegram import Telegram

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("main")


def jalankan(cfg: Config) -> int:
    cfg.validate()
    log.info(
        "Model: %s | feed: %d (+%d PKS) | jendela: %d jam (%d jam PKS)",
        cfg.ollama_model,
        len(cfg.feeds),
        len(cfg.pks_feeds),
        cfg.lookback_hours,
        cfg.pks_lookback_hours,
    )

    artikel = fetcher.gabungkan(
        [
            fetcher.ambil_semua(
                cfg, feeds=cfg.pks_feeds, jam=cfg.pks_lookback_hours, tag="pks"
            ),
            fetcher.ambil_semua(cfg),
            scraper.ambil_semua_halaman(cfg),
        ]
    )
    log.info("Total artikel terambil: %d", len(artikel))

    artikel_pks = [a for a in artikel if pks.deteksi(a, cfg)]
    relevan = wilayah.saring(artikel, cfg)[: cfg.max_articles]
    dipilih = {a.uid for a in relevan}
    # Berita DPD PKS Kota Sukabumi tidak boleh tergusur kuota MAX_ARTICLES.
    tambahan_pks = [a for a in artikel_pks if a.uid not in dipilih]
    artikel = fetcher.urutkan(relevan + tambahan_pks)
    log.info(
        "Artikel relevan diproses: %d (termasuk %d DPD PKS Kota Sukabumi)",
        len(artikel),
        sum(1 for a in artikel if pks.deteksi(a, cfg)),
    )
    if not artikel:
        log.info("Tidak ada artikel yang relevan dengan wilayah. Selesai.")
        return 0

    seen = store.muat(cfg.state_file)
    baru = [a for a in artikel if a.uid not in seen]
    log.info("Artikel baru: %d", len(baru))
    if not baru:
        log.info("Semua artikel sudah pernah dikirim. Selesai.")
        return 0

    klasi = classifier.Klasifikator(cfg)
    if not klasi.sehat():
        raise RuntimeError(f"Ollama tidak dapat diakses di {cfg.ollama_host}")

    label = []
    for i, a in enumerate(baru, 1):
        log.info("[%d/%d] %s", i, len(baru), a.title[:70])
        hasil = klasi.klasifikasikan(a)
        tambahan = wilayah.bonus(a, cfg) + pks.bonus(a, cfg)
        if tambahan:
            hasil = replace(hasil, penting=min(10, hasil.penting + tambahan))
        label.append(hasil)

    pesan = digest.susun(baru, label, cfg)
    log.info("Pesan Telegram: %d bagian", len(pesan))

    if not Telegram(cfg).kirim_semua(pesan):
        log.error("Pengiriman gagal; state tidak disimpan agar bisa dicoba lagi.")
        return 1

    store.simpan(cfg.state_file, seen, [a.uid for a in baru])
    log.info("Selesai. %d artikel disimpan ke state.", len(baru))
    return 0


if __name__ == "__main__":
    sys.exit(jalankan(Config()))
