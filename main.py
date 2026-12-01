from __future__ import annotations

import logging
import sys
from dataclasses import replace
from datetime import datetime, timezone

from news_agent import classifier, digest, fetcher, scraper, storage, store, wilayah
from news_agent.config import Config
from news_agent.telegram import Telegram

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("main")


def jalankan(cfg: Config) -> int:
    cfg.validate()
    started_at = datetime.now(timezone.utc)
    log.info(
        "Model: %s | feed: %d | jendela: %d jam",
        cfg.ollama_model,
        len(cfg.feeds),
        cfg.lookback_hours,
    )

    artikel = fetcher.gabungkan(
        [fetcher.ambil_semua(cfg), scraper.ambil_semua_halaman(cfg)]
    )
    log.info("Total artikel terambil: %d", len(artikel))
    total_artikel = len(artikel)

    artikel = wilayah.saring(artikel, cfg)[: cfg.max_articles]
    relevan_count = len(artikel)
    log.info("Artikel relevan diproses: %d", len(artikel))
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
        tambahan = wilayah.bonus(a, cfg)
        if tambahan:
            hasil = replace(hasil, penting=min(10, hasil.penting + tambahan))
        label.append(hasil)

    pesan = digest.susun(baru, label, cfg)
    log.info("Pesan Telegram: %d bagian", len(pesan))

    if not Telegram(cfg).kirim_semua(pesan):
        log.error("Pengiriman gagal; state tidak disimpan agar bisa dicoba lagi.")
        storage.append_run(
            "sukabumi", None, started_at, datetime.now(timezone.utc), "failure",
            total_artikel, relevan_count, len(baru), 0, "Telegram gagal",
        )
        return 1

    store.simpan(cfg.state_file, seen, [a.uid for a in baru])
    storage.append_artikel("sukabumi", baru, label)
    storage.simpan_json("sukabumi", baru, label)
    storage.append_run(
        "sukabumi", None, started_at, datetime.now(timezone.utc), "success",
        total_artikel, relevan_count, len(baru), len(pesan), "",
    )
    log.info("Selesai. %d artikel disimpan ke state.", len(baru))
    return 0


if __name__ == "__main__":
    sys.exit(jalankan(Config()))
