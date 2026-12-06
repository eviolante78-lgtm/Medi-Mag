"""Esportazione CSV (apribile in Excel con separatore ;)."""
import csv

from .db import fmt_date, get_items
from .alerts import item_status

HEADER = ["Nome", "Categoria", "Lotto", "Quantità", "Scorta minima", "Scadenza", "Ubicazione", "Stato", "Note"]


def export_items_csv(path: str) -> int:
    items = get_items()
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(HEADER)
        for it in items:
            w.writerow([it["nome"], it["categoria"], it["lotto"], it["quantita"], it["scorta_minima"],
                        fmt_date(it["scadenza"]), it["ubicazione"], ", ".join(item_status(it)) or "OK", it["note"]])
    return len(items)
