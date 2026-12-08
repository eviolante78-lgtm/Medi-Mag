"""Database SQLite: articoli, movimenti di magazzino, impostazioni."""
import calendar
import json
import re
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from typing import Optional

from .paths import db_path

CATEGORIE = ["Farmaco", "Materiale Sanitario", "Disinfettante", "Dispositivo", "Altro"]

DEFAULT_SETTINGS = {
    "nome_ambulatorio": "",
    "indirizzo": "",
    "telefono": "",
    "email_ambulatorio": "",
    "responsabile": "",
    "alert_emails": "[]",
    "ubicazioni": "[]",
    "col_widths": "{}",
    "smtp_host": "",
    "smtp_port": "587",
    "smtp_user": "",
    "smtp_pass": "",
    "smtp_from": "",
    "sync_token": "",       # PC: codice di abbinamento
    "sync_port": "8765",    # PC: porta del server di sincronizzazione
    "sync_url": "",         # telefono: indirizzo del PC
    "sync_code": "",        # telefono: codice di abbinamento
    "last_sync": "",
}


@contextmanager
def connect():
    conn = sqlite3.connect(db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as c:
        c.execute("""
        CREATE TABLE IF NOT EXISTS items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            categoria TEXT NOT NULL DEFAULT 'Farmaco',
            lotto TEXT DEFAULT '',
            quantita INTEGER NOT NULL DEFAULT 0 CHECK (quantita >= 0),
            scorta_minima INTEGER NOT NULL DEFAULT 5,
            scadenza TEXT,
            ubicazione TEXT DEFAULT '',
            note TEXT DEFAULT '',
            barcode TEXT DEFAULT '',
            uid TEXT,
            synced INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        c.execute("""
        CREATE TABLE IF NOT EXISTS movimenti (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
            delta INTEGER NOT NULL,
            motivo TEXT DEFAULT '',
            operatore TEXT DEFAULT '',
            uid TEXT,
            synced INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""")
        c.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)")
        c.execute("CREATE TABLE IF NOT EXISTS deleted (uid TEXT PRIMARY KEY, ts INTEGER NOT NULL)")
        # migrazione da v1.0.0 (colonna ubicazione assente)
        cols = {r["name"] for r in c.execute("PRAGMA table_info(items)")}
        if "ubicazione" not in cols:
            c.execute("ALTER TABLE items ADD COLUMN ubicazione TEXT DEFAULT ''")
        if "barcode" not in cols:  # v1.2: codici a barre associati all'articolo (separati da |)
            c.execute("ALTER TABLE items ADD COLUMN barcode TEXT DEFAULT ''")
        if "updated_at" not in cols:  # v1.2: ultima modifica della scheda (ms), per la sincronizzazione bidirezionale
            c.execute("ALTER TABLE items ADD COLUMN updated_at INTEGER NOT NULL DEFAULT 0")
            c.execute("UPDATE items SET updated_at=?", (now_ms(),))
        # migrazione a v1.1: identificatori univoci per la sincronizzazione
        for table in ("items", "movimenti"):
            cols = {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}
            for col, ddl in (("uid", "TEXT"), ("synced", "INTEGER NOT NULL DEFAULT 0")):
                if col not in cols:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")
            for r in c.execute(f"SELECT id FROM {table} WHERE uid IS NULL").fetchall():
                c.execute(f"UPDATE {table} SET uid=? WHERE id=?", (new_uid(), r["id"]))
            c.execute(f"CREATE UNIQUE INDEX IF NOT EXISTS idx_{table}_uid ON {table}(uid)")
        for k, v in DEFAULT_SETTINGS.items():
            c.execute("INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)", (k, v))
        if not c.execute("SELECT value FROM settings WHERE key='sync_token'").fetchone()["value"]:
            c.execute("UPDATE settings SET value=? WHERE key='sync_token'", (new_token(),))


def now_ms() -> int:
    import time
    return int(time.time() * 1000)


def new_uid() -> str:
    return uuid.uuid4().hex


def new_token() -> str:
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # senza caratteri ambigui (0/O, 1/I)
    t = "".join(secrets.choice(alphabet) for _ in range(8))
    return t[:4] + "-" + t[4:]


# ---------- date ----------
def parse_date(text: Optional[str]) -> Optional[str]:
    """Accetta mm/aaaa (scade a fine mese), mm/aa, gg/mm/aaaa o aaaa-mm-gg; restituisce ISO o None se vuoto."""
    text = (text or "").strip()
    if not text:
        return None
    m = re.fullmatch(r"(\d{1,2})\s*[/.-]\s*(\d{4}|\d{2})", text)
    if m:
        mese, anno = int(m.group(1)), int(m.group(2))
        if anno < 100:
            anno += 2000
        if 1 <= mese <= 12:
            return date(anno, mese, calendar.monthrange(anno, mese)[1]).isoformat()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"Data non valida: '{text}' (scrivi mm/aaaa, es. 03/2027)")


def parse_date_safe(text: Optional[str]) -> Optional[str]:
    """Come parse_date ma restituisce None se il testo non è una data valida."""
    try:
        return parse_date(text)
    except ValueError:
        return None


def fmt_date(iso: Optional[str]) -> str:
    if not iso:
        return ""
    try:
        return date.fromisoformat(iso).strftime("%m/%Y")  # le scadenze si mostrano come mm/aaaa
    except ValueError:
        return iso


# ---------- impostazioni ----------
def get_setting(key: str) -> str:
    with connect() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else DEFAULT_SETTINGS.get(key, "")


def set_setting(key: str, value: str) -> None:
    with connect() as c:
        c.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, value))


def get_all_settings() -> dict:
    with connect() as c:
        rows = c.execute("SELECT key,value FROM settings").fetchall()
    return {r["key"]: r["value"] for r in rows}


def get_alert_emails() -> list:
    try:
        v = json.loads(get_setting("alert_emails") or "[]")
        return [str(x) for x in v] if isinstance(v, list) else []
    except json.JSONDecodeError:
        return []


def set_alert_emails(emails: list) -> None:
    set_setting("alert_emails", json.dumps(list(dict.fromkeys(emails))))


def get_ubicazioni() -> list:
    """Elenco delle ubicazioni scelte nelle Impostazioni (per il menu a tendina)."""
    try:
        v = json.loads(get_setting("ubicazioni") or "[]")
        return [str(x) for x in v] if isinstance(v, list) else []
    except json.JSONDecodeError:
        return []


def set_ubicazioni(voci: list) -> None:
    pulite = [str(x).strip().upper() for x in voci if str(x).strip()]
    set_setting("ubicazioni", json.dumps(list(dict.fromkeys(pulite)), ensure_ascii=False))


def get_col_widths(tabella: str) -> dict:
    try:
        v = json.loads(get_setting("col_widths") or "{}").get(tabella, {})
        return {k: int(w) for k, w in v.items()}
    except (json.JSONDecodeError, ValueError, AttributeError):
        return {}


def set_col_widths(tabella: str, larghezze: dict) -> None:
    try:
        tutte = json.loads(get_setting("col_widths") or "{}")
    except json.JSONDecodeError:
        tutte = {}
    tutte[tabella] = {k: int(w) for k, w in larghezze.items()}
    set_setting("col_widths", json.dumps(tutte))


# ---------- codici a barre ----------
_C32 = "0123456789BCDFGHJKLMNPQRSTUVWXYZ"   # alfabeto del Code 32 (codice farmaceutico italiano)


def code32_to_aic(chars: str) -> Optional[str]:
    """Code 32 (6 caratteri) -> codice AIC di 9 cifre; None se non è un Code 32 valido."""
    chars = (chars or "").strip().upper()
    if len(chars) != 6 or any(c not in _C32 for c in chars):
        return None
    n = 0
    for c in chars:
        n = n * 32 + _C32.index(c)
    return str(n).zfill(9) if n < 10 ** 9 else None


def parse_bollino(raw: str) -> dict:
    """Bollino farmaceutico italiano: il DataMatrix è 10 cifre di numero progressivo (seriale della confezione)
    + 6 caratteri Code 32 del codice AIC. Restituisce {'aic','code','seriale'} oppure {}.
    Riconosce anche il Code 32 stampato in chiaro (A + 9 cifre)."""
    raw = (raw or "").strip().upper()
    if len(raw) == 16 and raw[:10].isdigit():
        aic = code32_to_aic(raw[10:])
        if aic:
            return {"aic": aic, "code": "A" + aic, "seriale": raw[:10]}
    if len(raw) == 10 and raw[0] == "A" and raw[1:].isdigit():
        return {"aic": raw[1:], "code": raw, "seriale": ""}
    return {}


def norm_code(raw: str) -> str:
    """Normalizza un codice letto: EAN/UPC/GTIN -> solo cifre senza zeri iniziali (così EAN-13 e GTIN-14
    coincidono); DataMatrix GS1 -> si estrae il GTIN (AI 01); altro (es. Code 39 AIC) -> maiuscolo."""
    raw = (raw or "").strip()
    bol = parse_bollino(raw)
    if bol:   # bollino: DataMatrix e Code 32 danno lo stesso codice prodotto (A + AIC)
        return bol["code"]
    if raw.startswith("]d2") or raw.startswith("]C1"):
        raw = raw[3:]
    if len(raw) >= 16 and raw.startswith("01") and raw[2:16].isdigit():
        raw = raw[2:16]
    if raw.isdigit():
        return raw.lstrip("0") or "0"
    return raw.upper()


def serial_used(seriale: str) -> bool:
    """True se la confezione con questo numero progressivo di bollino è già stata segnata «in uso»."""
    if not seriale:
        return False
    with connect() as c:
        return c.execute("SELECT 1 FROM movimenti WHERE motivo LIKE ?", (f"%conf. {seriale}%",)).fetchone() is not None


def parse_gs1(raw: str) -> dict:
    """Legge un DataMatrix/GS1-128: GTIN (01), scadenza (17, gg=00 = fine mese), lotto (10).
    Restituisce solo i campi trovati; per un codice a barre semplice il dizionario è vuoto."""
    raw = (raw or "").strip()
    for prefix in ("]d2", "]C1"):
        if raw.startswith(prefix):
            raw = raw[len(prefix):]
    out, i = {}, 0
    fixed = {"01": 14, "02": 14, "11": 6, "13": 6, "15": 6, "17": 6}
    while i + 2 <= len(raw):
        if raw[i] == "\x1d":  # separatore di gruppo tra i campi
            i += 1
            continue
        ai = raw[i:i + 2]
        i += 2
        if ai in fixed:
            val, i = raw[i:i + fixed[ai]], i + fixed[ai]
            if len(val) != fixed[ai] or not val.isdigit():
                return {}
        elif ai in ("10", "21", "30"):
            end = raw.find("\x1d", i)
            end = len(raw) if end < 0 else end
            val, i = raw[i:end], end + 1
        else:
            break
        if ai == "01":
            out["gtin"] = val
        elif ai == "17":
            yy, mm, dd = int(val[:2]), int(val[2:4]), int(val[4:])
            try:
                if dd == 0:
                    import calendar
                    dd = calendar.monthrange(2000 + yy, mm)[1]
                out["scadenza"] = date(2000 + yy, mm, dd).isoformat()
            except ValueError:
                pass
        elif ai == "10":
            out["lotto"] = val
    return out


def _codes(item: dict) -> set:
    return {c for c in (item.get("barcode") or "").split("|") if c}


def find_by_barcode(raw: str) -> list:
    """Articoli con quel codice: prima quelli disponibili, poi per scadenza più vicina (primo a scadere)."""
    code = norm_code(raw)
    if not code:
        return []
    found = [it for it in get_items() if code in _codes(it)]
    found.sort(key=lambda i: i["quantita"] <= 0)  # ordinamento stabile: la scadenza resta quella di get_items
    return found


def lots_for(item: dict) -> list:
    """Tutte le schede disponibili dello stesso prodotto (stesso codice a barre), la scadenza più vicina per prima.
    Senza codici, solo l'articolo stesso."""
    codes = _codes(item)
    lots = [it for it in get_items() if it["quantita"] > 0 and (it["id"] == item["id"] or (codes & _codes(it)))]
    return lots or [item]


def add_barcode(item_id: int, raw: str) -> None:
    code = norm_code(raw)
    it = get_item(item_id)
    if not it or not code:
        raise ValueError("Articolo o codice non validi")
    codes = _codes(it) | {code}
    with connect() as c:
        c.execute("UPDATE items SET barcode=?, synced=0, updated_at=? WHERE id=?", ("|".join(sorted(codes)), now_ms(), item_id))


# ---------- articoli ----------
def _clean_item(nome, categoria, lotto, quantita, scorta_minima, scadenza, ubicazione, note, barcode=""):
    nome = (nome or "").strip().upper()   # i prodotti si scrivono sempre in maiuscolo
    if not nome:
        raise ValueError("Il nome è obbligatorio")
    try:
        quantita = int(quantita or 0)
        scorta_minima = int(scorta_minima if str(scorta_minima).strip() != "" else 5)
    except ValueError:
        raise ValueError("Quantità e scorta minima devono essere numeri interi")
    if quantita < 0 or scorta_minima < 0:
        raise ValueError("Quantità e scorta minima non possono essere negative")
    return (nome, categoria or "Farmaco", (lotto or "").strip().upper(), quantita, scorta_minima,
            parse_date(scadenza), (ubicazione or "").strip().upper(), (note or "").strip(),
            "|".join(dict.fromkeys(norm_code(c) for c in (barcode or "").replace(";", "|").split("|") if c.strip())))


def add_item(nome, categoria="Farmaco", lotto="", quantita=0, scorta_minima=5,
             scadenza="", ubicazione="", note="", operatore="", barcode="") -> int:
    vals = _clean_item(nome, categoria, lotto, quantita, scorta_minima, scadenza, ubicazione, note, barcode)
    with connect() as c:
        cur = c.execute(
            "INSERT INTO items(nome,categoria,lotto,quantita,scorta_minima,scadenza,ubicazione,note,barcode,uid,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)", vals + (new_uid(), now_ms()))
        item_id = cur.lastrowid
        if vals[3] > 0:
            _log_move(c, item_id, vals[3], "Carico iniziale", operatore)
    return item_id


def update_item(item_id, nome, categoria, lotto, quantita, scorta_minima,
                scadenza, ubicazione, note, operatore="", barcode="") -> None:
    vals = _clean_item(nome, categoria, lotto, quantita, scorta_minima, scadenza, ubicazione, note, barcode)
    with connect() as c:
        old = c.execute("SELECT quantita FROM items WHERE id=?", (item_id,)).fetchone()
        if not old:
            raise ValueError("Articolo non trovato")
        c.execute("UPDATE items SET nome=?,categoria=?,lotto=?,quantita=?,scorta_minima=?,"
                  "scadenza=?,ubicazione=?,note=?,barcode=?,synced=0,updated_at=? WHERE id=?", vals + (now_ms(), item_id))
        if vals[3] != old["quantita"]:
            _log_move(c, item_id, vals[3] - old["quantita"], "Rettifica manuale", operatore)


def delete_item(item_id) -> None:
    with connect() as c:
        r = c.execute("SELECT uid FROM items WHERE id=?", (item_id,)).fetchone()
        if r:
            c.execute("INSERT OR REPLACE INTO deleted(uid,ts) VALUES(?,?)", (r["uid"], now_ms()))
        c.execute("DELETE FROM items WHERE id=?", (item_id,))


def get_item(item_id) -> Optional[dict]:
    with connect() as c:
        r = c.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def get_items(search: str = "", categoria: str = "") -> list:
    q, p = "SELECT * FROM items WHERE 1=1", []
    if search:
        q += " AND (nome LIKE ? OR lotto LIKE ? OR ubicazione LIKE ? OR barcode LIKE ?)"
        p += [f"%{search}%"] * 4
    if categoria and categoria != "Tutti":
        q += " AND categoria=?"
        p.append(categoria)
    q += " ORDER BY (scadenza IS NULL), scadenza ASC, nome ASC"
    with connect() as c:
        return [dict(r) for r in c.execute(q, p)]


# ---------- movimenti ----------
def move_stock(item_id, delta, motivo="", operatore="") -> int:
    """Carico (delta>0) o scarico (delta<0). Restituisce la nuova quantità."""
    delta = int(delta)
    if delta == 0:
        raise ValueError("La quantità del movimento deve essere diversa da zero")
    with connect() as c:
        row = c.execute("SELECT quantita FROM items WHERE id=?", (item_id,)).fetchone()
        if not row:
            raise ValueError("Articolo non trovato")
        new = row["quantita"] + delta
        if new < 0:
            raise ValueError(f"Scorta insufficiente: disponibili {row['quantita']}")
        c.execute("UPDATE items SET quantita=? WHERE id=?", (new, item_id))
        _log_move(c, item_id, delta, motivo, operatore)
    return new


def _log_move(c, item_id, delta, motivo, operatore):
    c.execute("INSERT INTO movimenti(item_id,delta,motivo,operatore,uid) VALUES(?,?,?,?,?)",
              (item_id, delta, motivo, operatore, new_uid()))


def get_movements(item_id=None, limit=200) -> list:
    q = ("SELECT m.*, i.nome, i.lotto FROM movimenti m JOIN items i ON i.id=m.item_id")
    p = []
    if item_id:
        q += " WHERE m.item_id=?"
        p.append(item_id)
    q += " ORDER BY m.id DESC LIMIT ?"
    p.append(limit)
    with connect() as c:
        return [dict(r) for r in c.execute(q, p)]


# ---------- sincronizzazione bidirezionale PC <-> telefono ----------
# Regola: vale l'ultima modifica (updated_at). Le quantità viaggiano solo come movimenti.
ITEM_FIELDS = ("nome", "categoria", "lotto", "scorta_minima", "scadenza", "ubicazione", "note", "barcode")


def pending_count() -> int:
    with connect() as c:
        n = c.execute("SELECT (SELECT COUNT(*) FROM items WHERE synced=0)"
                      " + (SELECT COUNT(*) FROM movimenti WHERE synced=0)"
                      " + (SELECT COUNT(*) FROM deleted)").fetchone()[0]
    return n


def build_push_payload() -> dict:
    """Telefono: modifiche non ancora inviate (schede, movimenti, eliminazioni)."""
    with connect() as c:
        items = [dict(uid=r["uid"], updated_at=r["updated_at"], **{k: r[k] for k in ITEM_FIELDS})
                 for r in c.execute("SELECT * FROM items WHERE synced=0")]
        movs = [dict(uid=r["uid"], item_uid=r["item_uid"], delta=r["delta"], motivo=r["motivo"],
                     operatore=r["operatore"], created_at=r["created_at"])
                for r in c.execute("SELECT m.*, i.uid AS item_uid FROM movimenti m "
                                   "JOIN items i ON i.id=m.item_id WHERE m.synced=0 ORDER BY m.id")]
        dele = [r["uid"] for r in c.execute("SELECT uid FROM deleted")]
    return {"items": items, "movimenti": movs, "deleted": dele}


def mark_pushed(payload: dict) -> None:
    """Segna come inviato solo ciò che non è stato modificato mentre l'invio era in corso."""
    with connect() as c:
        c.executemany("UPDATE items SET synced=1 WHERE uid=? AND updated_at=?",
                      [(i["uid"], i.get("updated_at", 0)) for i in payload["items"]])
        c.executemany("UPDATE movimenti SET synced=1 WHERE uid=?", [(m["uid"],) for m in payload["movimenti"]])
        c.executemany("DELETE FROM deleted WHERE uid=?", [(u,) for u in payload.get("deleted", [])])


def apply_push(payload: dict) -> dict:
    """PC: applica in modo idempotente quanto inviato dal telefono (vince la modifica più recente)."""
    added = updated = moves = removed = 0
    with connect() as c:
        for uid in payload.get("deleted", []):
            if c.execute("DELETE FROM items WHERE uid=?", (uid,)).rowcount:
                removed += 1
        for it in payload.get("items", []):
            if not (it.get("nome") or "").strip():
                continue
            ts = int(it.get("updated_at") or now_ms())
            row = c.execute("SELECT id,updated_at FROM items WHERE uid=?", (it["uid"],)).fetchone()
            vals = [it.get(k) for k in ITEM_FIELDS]
            if row:
                if ts < row["updated_at"]:
                    continue  # sul PC la scheda è stata modificata più di recente
                c.execute("UPDATE items SET nome=?,categoria=?,lotto=?,scorta_minima=?,scadenza=?,"
                          "ubicazione=?,note=?,barcode=COALESCE(?,barcode),synced=1,updated_at=? WHERE uid=?",
                          vals + [ts, it["uid"]])
                updated += 1
            else:  # la quantità arriva dai movimenti
                vals[-1] = vals[-1] or ""
                c.execute("INSERT INTO items(nome,categoria,lotto,scorta_minima,scadenza,ubicazione,note,barcode,"
                          "quantita,uid,synced,updated_at) VALUES(?,?,?,?,?,?,?,?,0,?,1,?)", vals + [it["uid"], ts])
                added += 1
        for m in payload.get("movimenti", []):
            if c.execute("SELECT 1 FROM movimenti WHERE uid=?", (m["uid"],)).fetchone():
                continue  # già ricevuto (ritrasmissione)
            item = c.execute("SELECT id,quantita FROM items WHERE uid=?", (m["item_uid"],)).fetchone()
            if not item:
                continue
            c.execute("UPDATE items SET quantita=? WHERE id=?", (max(0, item["quantita"] + int(m["delta"])), item["id"]))
            c.execute("INSERT INTO movimenti(item_id,delta,motivo,operatore,uid,synced,created_at)"
                      " VALUES(?,?,?,?,?,1,COALESCE(?,CURRENT_TIMESTAMP))",
                      (item["id"], int(m["delta"]), m.get("motivo", ""), m.get("operatore", "") or "telefono",
                       m["uid"], m.get("created_at")))
            moves += 1
    return {"added": added, "updated": updated, "movimenti": moves, "removed": removed}


def snapshot() -> list:
    with connect() as c:
        return [dict(uid=r["uid"], quantita=r["quantita"], updated_at=r["updated_at"],
                     **{k: r[k] for k in ITEM_FIELDS}) for r in c.execute("SELECT * FROM items")]


def apply_snapshot(items: list) -> int:
    """Telefono: allinea l'elenco a quello del PC. Restituisce quante schede sono cambiate."""
    uids, changed = set(), 0
    with connect() as c:
        for it in items:
            uids.add(it["uid"])
            ts = int(it.get("updated_at") or 0)
            row = c.execute("SELECT id,synced,updated_at,quantita FROM items WHERE uid=?", (it["uid"],)).fetchone()
            vals = [it.get(k) for k in ITEM_FIELDS]
            if row:
                pend = c.execute("SELECT COALESCE(SUM(delta),0) FROM movimenti WHERE item_id=? AND synced=0",
                                 (row["id"],)).fetchone()[0]
                qty = max(0, it["quantita"] + pend)
                # scheda ancora da inviare e più recente di quella del PC: non si tocca
                keep_local = (not row["synced"]) and row["updated_at"] > ts
                if keep_local:
                    c.execute("UPDATE items SET quantita=? WHERE uid=?", (qty, it["uid"]))
                else:
                    c.execute("UPDATE items SET nome=?,categoria=?,lotto=?,scorta_minima=?,scadenza=?,ubicazione=?,"
                              "note=?,barcode=COALESCE(?,barcode),quantita=?,updated_at=?,synced=1 WHERE uid=?",
                              vals + [qty, ts, it["uid"]])
                if qty != row["quantita"] or (not keep_local and ts != row["updated_at"]):
                    changed += 1
            else:
                vals[-1] = vals[-1] or ""
                c.execute("INSERT INTO items(nome,categoria,lotto,scorta_minima,scadenza,ubicazione,note,barcode,"
                          "quantita,uid,synced,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,1,?)",
                          vals + [it["quantita"], it["uid"], ts])
                changed += 1
        for r in c.execute("SELECT id,uid FROM items WHERE synced=1").fetchall():
            if r["uid"] not in uids:  # eliminato sul PC
                c.execute("DELETE FROM items WHERE id=?", (r["id"],))
                changed += 1
    return changed
