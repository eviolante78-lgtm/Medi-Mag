
import sqlite3, json, os, datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "medistock.db"

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
    CREATE TABLE IF NOT EXISTS items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        nome TEXT NOT NULL,
        categoria TEXT NOT NULL,
        lotto TEXT,
        quantita INTEGER NOT NULL DEFAULT 0,
        scorta_minima INTEGER NOT NULL DEFAULT 5,
        scadenza DATE,
        note TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    c.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT
    )
    """)
    # default settings
    defaults = {
        "nome_ambulatorio": "",
        "indirizzo": "",
        "telefono": "",
        "email_ambulatorio": "",
        "responsabile": "",
        "alert_emails": "[]",
        "alert_scadenza": "1",
        "alert_scorta": "1",
        "smtp_host": "",
        "smtp_port": "587",
        "smtp_user": "",
        "smtp_pass": "",
        "smtp_from": "",
        "versione": "v1.0.0"
    }
    for k,v in defaults.items():
        c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k,v))
    conn.commit()
    conn.close()

def get_setting(key):
    conn = get_conn()
    row = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    conn.close()
    return row["value"] if row else ""

def set_setting(key, value):
    conn = get_conn()
    conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key,value))
    conn.commit()
    conn.close()

def get_all_settings():
    conn = get_conn()
    rows = conn.execute("SELECT key,value FROM settings").fetchall()
    conn.close()
    return {r["key"]: r["value"] for r in rows}

def add_item(nome,categoria,lotto,quantita,scorta_minima,scadenza,note=""):
    conn = get_conn()
    conn.execute("INSERT INTO items(nome,categoria,lotto,quantita,scorta_minima,scadenza,note) VALUES(?,?,?,?,?,?,?)",
                 (nome,categoria,lotto,quantita,scorta_minima,scadenza,note))
    conn.commit()
    conn.close()

def update_item(id_, **kwargs):
    conn = get_conn()
    fields = []
    vals = []
    for k,v in kwargs.items():
        fields.append(f"{k}=?")
        vals.append(v)
    vals.append(id_)
    conn.execute(f"UPDATE items SET {', '.join(fields)} WHERE id=?", vals)
    conn.commit()
    conn.close()

def delete_item(id_):
    conn = get_conn()
    conn.execute("DELETE FROM items WHERE id=?", (id_,))
    conn.commit()
    conn.close()

def get_items(search="", categoria_filter=""):
    conn = get_conn()
    q = "SELECT * FROM items WHERE 1=1"
    params = []
    if search:
        q += " AND (nome LIKE ? OR lotto LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    if categoria_filter and categoria_filter != "Tutti":
        q += " AND categoria=?"
        params.append(categoria_filter)
    q += " ORDER BY scadenza ASC"
    rows = conn.execute(q, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_alerts():
    from datetime import date, timedelta
    items = get_items()
    oggi = date.today()
    in_scadenza_30 = []
    in_scadenza_60 = []
    scaduti = []
    sotto_scorta = []
    for it in items:
        if not it["scadenza"]:
            continue
        try:
            sc = date.fromisoformat(it["scadenza"])
        except:
            continue
        delta = (sc - oggi).days
        if delta < 0:
            scaduti.append(it)
        elif delta <= 30:
            in_scadenza_30.append(it)
        elif delta <= 60:
            in_scadenza_60.append(it)
        if it["quantita"] <= it["scorta_minima"]:
            sotto_scorta.append(it)
    return {"scaduti": scaduti, "30gg": in_scadenza_30, "60gg": in_scadenza_60, "sotto_scorta": sotto_scorta}
