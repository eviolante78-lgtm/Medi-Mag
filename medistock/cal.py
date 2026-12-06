"""Logica del calendario scadenze, condivisa da Windows e Android."""
import calendar
from datetime import date, timedelta
from typing import Optional

from .alerts import days_to_expiry
from .db import get_items

MESI = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio", "Agosto",
        "Settembre", "Ottobre", "Novembre", "Dicembre"]
GIORNI = ["L", "M", "M", "G", "V", "S", "D"]
SCORCIATOIE = [("+6 mesi", 6), ("+1 anno", 12), ("+2 anni", 24), ("+3 anni", 36)]


def month_weeks(year: int, month: int) -> list:
    """Settimane (lunedì primo) come liste di 7 numeri; 0 = giorno fuori mese."""
    return calendar.Calendar(firstweekday=0).monthdayscalendar(year, month)


def shift_month(year: int, month: int, delta: int) -> tuple:
    idx = year * 12 + (month - 1) + delta
    return idx // 12, idx % 12 + 1


def add_months(d: date, months: int) -> date:
    y, m = shift_month(d.year, d.month, months)
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def end_of_month(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def status_of(iso: str, today: Optional[date] = None) -> str:
    """'scaduto' | '30gg' | 'oltre' in base ai giorni mancanti."""
    d = days_to_expiry(iso, today)
    if d is None:
        return "oltre"
    return "scaduto" if d < 0 else "30gg" if d <= 30 else "oltre"


_RANK = {"scaduto": 0, "30gg": 1, "oltre": 2}


def expiries_by_day(year: int, month: int, today: Optional[date] = None) -> dict:
    """{giorno: {'items': [...], 'status': stato più urgente del giorno}} per il mese."""
    prefix = f"{year:04d}-{month:02d}-"
    out = {}
    for it in get_items():
        if it["scadenza"] and it["scadenza"].startswith(prefix):
            day = int(it["scadenza"][8:10])
            e = out.setdefault(day, {"items": [], "status": "oltre"})
            e["items"].append(it)
            st = status_of(it["scadenza"], today)
            if _RANK[st] < _RANK[e["status"]]:
                e["status"] = st
    return out


def next_expiries(limit: int = 5, today: Optional[date] = None) -> list:
    """Prossime scadenze (comprese quelle già scadute da meno di 1 anno), per riepiloghi."""
    t = today or date.today()
    lo = (t - timedelta(days=365)).isoformat()
    return [i for i in get_items() if i["scadenza"] and i["scadenza"] >= lo][:limit]
