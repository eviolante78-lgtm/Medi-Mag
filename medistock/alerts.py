"""Calcolo di scadenze e scorte minime."""
from datetime import date
from typing import Optional

from .db import get_items


def days_to_expiry(scadenza: Optional[str], today: Optional[date] = None) -> Optional[int]:
    if not scadenza:
        return None
    try:
        return (date.fromisoformat(scadenza) - (today or date.today())).days
    except ValueError:
        return None


def item_status(item: dict, today: Optional[date] = None) -> list:
    """Elenco di etichette di stato: SCADUTO, <30gg, <60gg, SOTTO SCORTA (vuoto = OK)."""
    flags = []
    d = days_to_expiry(item.get("scadenza"), today)
    if d is not None:
        if d < 0:
            flags.append("SCADUTO")
        elif d <= 30:
            flags.append("<30gg")
        elif d <= 60:
            flags.append("<60gg")
    if item["quantita"] <= item["scorta_minima"]:
        flags.append("SOTTO SCORTA")
    return flags


def get_alerts(today: Optional[date] = None) -> dict:
    out = {"scaduti": [], "30gg": [], "60gg": [], "sotto_scorta": []}
    keymap = {"SCADUTO": "scaduti", "<30gg": "30gg", "<60gg": "60gg", "SOTTO SCORTA": "sotto_scorta"}
    for it in get_items():
        for f in item_status(it, today):
            out[keymap[f]].append(it)
    return out
