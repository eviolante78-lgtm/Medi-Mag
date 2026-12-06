"""Invio alert da riga di comando (per Utilità di pianificazione di Windows)."""
from datetime import datetime

from .db import init_db
from .mailer import send_alerts
from .paths import data_dir


def main():
    init_db()
    ok, msg = send_alerts()
    print(msg)
    with open(data_dir() / "alert_log.txt", "a", encoding="utf-8") as f:
        f.write(f"{datetime.now().isoformat(timespec='seconds')} {'OK' if ok else 'ERR'} {msg}\n")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
