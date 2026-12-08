"""Archivio farmaci AIFA: dal codice AIC (letto dal bollino) al nome del medicinale.

Fonte: «Confezioni» (open data AIFA, licenza CC-BY 4.0, https://www.aifa.gov.it/open-data).
Nel pacchetto c'è una copia compatta (medistock/data/aifa.csv.gz); al primo uso diventa un piccolo database
locale. Dal PC si può aggiornare importando il CSV scaricato da AIFA.
"""
import csv
import gzip
import sqlite3
from pathlib import Path
from typing import Optional

from . import db
from .paths import data_dir

BUNDLED = Path(__file__).parent / "data" / "aifa.csv.gz"
FIELDS = ("CODICE_AIC", "DENOMINAZIONE", "DESCRIZIONE", "RAGIONE_SOCIALE")


def _path() -> Path:
    return Path(data_dir()) / "aifa.db"


def _rows(reader):
    for r in reader:
        aic = (r.get("CODICE_AIC") or "").strip()
        if len(aic) == 9 and aic.isdigit():
            yield (aic, (r.get("DENOMINAZIONE") or "").strip(), (r.get("DESCRIZIONE") or "").strip(),
                   (r.get("RAGIONE_SOCIALE") or "").strip())


def compact_csv(src_csv: str, dest_gz: str) -> int:
    """Riduce il CSV AIFA alle sole colonne utili; restituisce il numero di confezioni."""
    with open(src_csv, encoding="utf-8-sig", newline="") as f, gzip.open(dest_gz, "wt", encoding="utf-8", newline="") as g:
        w = csv.writer(g, delimiter=";")
        n = 0
        for row in _rows(csv.DictReader(f, delimiter=";")):
            w.writerow(row)
            n += 1
    return n


def _build(rows) -> int:
    tmp = _path().with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    con.execute("CREATE TABLE farmaci (aic TEXT PRIMARY KEY, nome TEXT, descr TEXT, ditta TEXT) WITHOUT ROWID")
    con.executemany("INSERT OR REPLACE INTO farmaci VALUES(?,?,?,?)", rows)
    n = con.execute("SELECT COUNT(*) FROM farmaci").fetchone()[0]
    con.commit()
    con.close()
    tmp.replace(_path())
    return n


def import_csv(path: str) -> int:
    """Importa il CSV scaricato da AIFA (confezioni_fornitura.csv) o la copia compatta .gz."""
    p = str(path)
    if p.endswith(".gz"):
        with gzip.open(p, "rt", encoding="utf-8", newline="") as f:
            return _build(_rows(csv.DictReader(f, fieldnames=FIELDS, delimiter=";")))
    with open(p, encoding="utf-8-sig", newline="") as f:
        return _build(_rows(csv.DictReader(f, delimiter=";")))


def ensure() -> None:
    """Prepara il database locale dalla copia compatta, se manca."""
    if not _path().exists() and BUNDLED.exists():
        import_csv(str(BUNDLED))


def count() -> int:
    try:
        ensure()
        with sqlite3.connect(_path()) as c:
            return c.execute("SELECT COUNT(*) FROM farmaci").fetchone()[0]
    except Exception:
        return 0


def to_aic(raw: str) -> Optional[str]:
    """Estrae il codice AIC (9 cifre) da bollino/Code 32/AIC scritto in chiaro."""
    b = db.parse_bollino(raw)
    if b:
        return b["aic"]
    raw = (raw or "").strip()
    return raw if len(raw) == 9 and raw.isdigit() else None


def lookup(raw: str) -> Optional[dict]:
    """Restituisce {'aic','nome','descr','ditta','titolo'} oppure None se il codice non è un AIC noto."""
    aic = to_aic(raw)
    if not aic:
        return None
    try:
        ensure()
        with sqlite3.connect(_path()) as c:
            r = c.execute("SELECT nome,descr,ditta FROM farmaci WHERE aic=?", (aic,)).fetchone()
    except Exception:
        return None
    if not r:
        return None
    nome, descr, ditta = r
    return {"aic": aic, "nome": nome, "descr": descr, "ditta": ditta,
            "titolo": " ".join(x for x in (nome, descr) if x).upper()}
