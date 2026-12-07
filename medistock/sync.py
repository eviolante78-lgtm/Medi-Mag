"""Sincronizzazione telefono -> PC sulla rete locale (Wi-Fi), protetta da codice di abbinamento."""
import hmac
import json
import socket
import threading
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import db

MAX_BODY = 5 * 1024 * 1024
state = {"last": None, "summary": "", "counter": 0, "error": ""}  # letto dalla UI del PC


def local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # nessun pacchetto inviato: serve solo a scegliere l'interfaccia
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def pc_address() -> str:
    return f"http://{local_ip()}:{db.get_setting('sync_port') or '8765'}"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silenzioso
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self) -> bool:
        sent = (self.headers.get("X-Code") or "").strip().upper()
        real = db.get_setting("sync_token").upper()
        return bool(real) and hmac.compare_digest(sent, real)

    def do_GET(self):
        if self.path != "/ping":
            return self._send(404, {"ok": False})
        if not self._authorized():
            return self._send(403, {"ok": False, "error": "Codice errato"})
        self._send(200, {"ok": True, "ambulatorio": db.get_setting("nome_ambulatorio")})

    def do_POST(self):
        if self.path != "/sync":
            return self._send(404, {"ok": False})
        if not self._authorized():
            return self._send(403, {"ok": False, "error": "Codice errato"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                return self._send(413, {"ok": False, "error": "Dati troppo grandi"})
            payload = json.loads(self.rfile.read(n))
            res = db.apply_push(payload)
        except Exception as e:
            state["error"] = str(e)
            return self._send(400, {"ok": False, "error": f"Dati non validi: {e}"})
        state.update(last=datetime.now(), error="", counter=state["counter"] + 1,
                     summary=f"{res['added']} nuovi articoli, {res['updated']} aggiornati, {res['movimenti']} movimenti, {res['removed']} eliminati")
        self._send(200, {"ok": True, "applied": res, "items": db.snapshot()})


def start_server(port=None):
    """Avvia il server in un thread (PC). Restituisce il server oppure None se la porta è occupata."""
    port = int(port or db.get_setting("sync_port") or 8765)
    try:
        srv = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    except OSError as e:
        state["error"] = f"Porta {port} non disponibile: {e}"
        return None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def _request(url, code, path, data=None, timeout=15):
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"X-Code": code, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error")
        except Exception:
            msg = None
        raise RuntimeError(msg or f"Errore del PC ({e.code})")
    except (urllib.error.URLError, socket.timeout, OSError):
        raise RuntimeError("PC non raggiungibile: controlla che sia acceso, con MediStock aperto, "
                           "e che telefono e PC siano sullo stesso Wi-Fi")


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if url and not url.startswith("http"):
        url = "http://" + url
    if url and url.count(":") < 2:  # manca la porta
        url += ":8765"
    return url


def test_connection(url, code):
    r = _request(normalize_url(url), code, "/ping")
    return r.get("ambulatorio", "")


_lock = threading.Lock()


def configured() -> bool:
    return bool(db.get_setting("sync_url") and db.get_setting("sync_code"))


def push_to_pc():
    """Telefono: sincronizza nei due sensi (invia le novità, riceve quelle del PC).
    Restituisce (messaggio, numero di schede cambiate dal PC)."""
    url, code = normalize_url(db.get_setting("sync_url")), db.get_setting("sync_code")
    if not url or not code:
        raise RuntimeError("Imposta indirizzo e codice del PC in Impostazioni")
    with _lock:
        payload = db.build_push_payload()
        r = _request(url, code, "/sync", payload, timeout=30)
        db.mark_pushed(payload)
        changed = db.apply_snapshot(r["items"])
        db.set_setting("last_sync", datetime.now().strftime("%d/%m/%Y %H:%M"))
    a = r["applied"]
    sent = a["added"] + a["updated"] + a["movimenti"] + a.get("removed", 0)
    return f"Sincronizzato: {sent} inviati al PC, {changed} aggiornati dal PC", changed
