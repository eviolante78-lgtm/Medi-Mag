"""Abbinamento telefono-PC tramite QR code: medistock://pair?url=...&code=..."""
from urllib.parse import parse_qs, quote, urlparse

from . import db, sync


def pairing_uri(url: str = "", code: str = "") -> str:
    url = url or sync.pc_address()
    code = code or db.get_setting("sync_token")
    return f"medistock://pair?url={quote(url, safe='')}&code={quote(code, safe='')}"


def parse_uri(text: str):
    """Restituisce (url, codice) oppure solleva ValueError se il QR non è di MediStock."""
    u = urlparse((text or "").strip())
    if u.scheme != "medistock" or u.netloc != "pair":
        raise ValueError("Questo non è il QR code di MediStock. Usa quello in Impostazioni sul PC.")
    q = parse_qs(u.query)
    url, code = (q.get("url") or [""])[0], (q.get("code") or [""])[0]
    if not url or not code:
        raise ValueError("QR code incompleto: rigeneralo dal PC.")
    return sync.normalize_url(url), code.strip().upper()


def qr_image(text: str):
    """Immagine PIL del QR (richiede il pacchetto «qrcode»)."""
    import qrcode
    qr = qrcode.QRCode(box_size=8, border=2, error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(text)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB")
