"""Invio del report alert via SMTP."""
import smtplib
import ssl
from datetime import date
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from . import __version__
from .alerts import get_alerts
from .db import fmt_date, get_alert_emails, get_all_settings


def build_email_body(alerts: dict, settings: dict) -> str:
    lines = [
        "MediStock - Report automatico magazzino",
        f"Ambulatorio: {settings.get('nome_ambulatorio') or '-'}",
        f"Responsabile: {settings.get('responsabile') or '-'}",
        f"Data: {fmt_date(date.today().isoformat())}",
        "",
    ]
    sections = [
        ("scaduti", "SCADUTI"),
        ("30gg", "IN SCADENZA entro 30 giorni"),
        ("60gg", "IN SCADENZA entro 60 giorni"),
        ("sotto_scorta", "SOTTO SCORTA MINIMA"),
    ]
    for key, title in sections:
        if not alerts[key]:
            continue
        lines.append(f"{title} ({len(alerts[key])}):")
        for it in alerts[key]:
            lines.append(
                f" - {it['nome']} | lotto {it['lotto'] or '-'} | qta {it['quantita']}"
                f" (min {it['scorta_minima']}) | scad. {fmt_date(it['scadenza']) or '-'}")
        lines.append("")
    if not any(alerts.values()):
        lines.append("Nessun allarme: magazzino OK.")
    lines += ["", f"-- MediStock v{__version__}"]
    return "\n".join(lines)


def send_alerts(test: bool = False):
    """Invia il report. Restituisce (ok, messaggio). Con test=True invia anche se non ci sono alert."""
    s = get_all_settings()
    emails = get_alert_emails()
    host, user = s.get("smtp_host"), s.get("smtp_user")
    if not emails and test and user and "@" in user:
        emails = [user]   # prova: senza destinatari la mail arriva all'indirizzo dell'account
    if not emails:
        return False, "Nessun destinatario: scrivi un indirizzo in «Alert email» e premi «Aggiungi»"
    if not host or not user:
        return False, "Configura il server SMTP nelle Impostazioni"
    alerts = get_alerts()
    if not test and not any(alerts.values()):
        return True, "Nessun alert da inviare (magazzino OK)"

    from_addr = s.get("smtp_from") or user
    msg = MIMEMultipart()
    msg["From"], msg["To"] = from_addr, ", ".join(emails)
    msg["Subject"] = f"[MediStock] Alert magazzino {s.get('nome_ambulatorio', '')} - {fmt_date(date.today().isoformat())}"
    msg.attach(MIMEText(build_email_body(alerts, s), "plain", "utf-8"))
    try:
        port = int(s.get("smtp_port") or 587)
        ctx = ssl.create_default_context()
        if port == 465:
            server = smtplib.SMTP_SSL(host, port, context=ctx, timeout=30)
        else:
            server = smtplib.SMTP(host, port, timeout=30)
            server.starttls(context=ctx)
        with server:
            server.login(user, s.get("smtp_pass", ""))
            server.sendmail(from_addr, emails, msg.as_string())
        return True, "Inviato a " + ", ".join(emails)
    except Exception as e:  # rete, credenziali, ecc.
        return False, f"Errore invio: {e}"
