
import smtplib, json
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from .database import get_all_settings, get_alerts
from datetime import date

def build_email_body(alerts, settings):
    nome_amb = settings.get("nome_ambulatorio","Ambulatorio")
    resp = settings.get("responsabile","")
    body = f"""MediStock - Report automatico magazzino
Ambulatorio: {nome_amb}
Responsabile: {resp}
Data: {date.today().isoformat()}

"""
    if alerts["scaduti"]:
        body += f"\n⛔ SCADUTI ({len(alerts['scaduti'])}):\n"
        for it in alerts["scaduti"]:
            body += f" - {it['nome']} (Lotto {it['lotto']}) Qta {it['quantita']} - Scaduto il {it['scadenza']}\n"
    if alerts["30gg"]:
        body += f"\n⚠️ IN SCADENZA <30gg ({len(alerts['30gg'])}):\n"
        for it in alerts["30gg"]:
            body += f" - {it['nome']} Lotto {it['lotto']} Qta {it['quantita']} - Scade {it['scadenza']}\n"
    if alerts["60gg"]:
        body += f"\nℹ️ IN SCADENZA <60gg ({len(alerts['60gg'])}):\n"
        for it in alerts["60gg"]:
            body += f" - {it['nome']} Lotto {it['lotto']} Qta {it['quantita']} - Scade {it['scadenza']}\n"
    if alerts["sotto_scorta"]:
        body += f"\n📦 SOTTO SCORTA MINIMA ({len(alerts['sotto_scorta'])}):\n"
        for it in alerts["sotto_scorta"]:
            body += f" - {it['nome']} Qta {it['quantita']} / Min {it['scorta_minima']} (Lotto {it['lotto']})\n"
    
    if not any(alerts.values()):
        body += "\n✅ Nessun allarme, magazzino OK."
    
    body += "\n\n--\nMediStock v1.0.0 - Sistema gestione magazzino ambulatorio"
    return body

def send_alerts(smtp_test=False):
    settings = get_all_settings()
    import json
    try:
        emails = json.loads(settings.get("alert_emails","[]"))
    except:
        emails = []
    if not emails:
        return False, "Nessuna email impostata nelle Impostazioni"
    
    alerts = get_alerts()
    # se non c'è nulla e non è test, non inviare
    if not smtp_test and not any(alerts.values()):
        return True, "Nessun alert da inviare (magazzino OK)"
    
    body = build_email_body(alerts, settings)
    
    host = settings.get("smtp_host")
    port = int(settings.get("smtp_port") or 587)
    user = settings.get("smtp_user")
    pwd = settings.get("smtp_pass")
    from_addr = settings.get("smtp_from") or user

    if not host or not user:
        return False, "Configura SMTP nelle impostazioni"

    msg = MIMEMultipart()
    msg["From"] = from_addr
    msg["To"] = ", ".join(emails)
    msg["Subject"] = f"[MediStock] Alert magazzino {settings.get('nome_ambulatorio','')} - {date.today().isoformat()}"
    msg.attach(MIMEText(body, "plain"))

    try:
        with smtplib.SMTP(host, port) as server:
            server.starttls()
            server.login(user, pwd)
            server.sendmail(from_addr, emails, msg.as_string())
        return True, f"Inviato a {', '.join(emails)}"
    except Exception as e:
        return False, f"Errore invio: {e}"
