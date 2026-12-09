import os
import tempfile
from datetime import date, timedelta

import pytest

os.environ["MEDISTOCK_HOME"] = tempfile.mkdtemp()

from medistock import db, alerts, mailer, export  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    p = db.db_path()
    if p.exists():
        p.unlink()
    db.init_db()


def iso(days):
    return (date.today() + timedelta(days=days)).isoformat()


def test_add_and_search():
    db.add_item("Tachipirina 500", "Farmaco", "L1", 10, 5, "31/12/2030", "Armadio A")
    assert db.get_items("tachi")[0]["scadenza"] == "2030-12-31"
    assert db.get_items("armadio")[0]["nome"] == "TACHIPIRINA 500"
    assert db.get_items(categoria="Disinfettante") == []


def test_validation():
    with pytest.raises(ValueError):
        db.add_item("", quantita=1)
    with pytest.raises(ValueError):
        db.add_item("X", quantita="abc")
    with pytest.raises(ValueError):
        db.add_item("X", scadenza="32/13/2030")
    with pytest.raises(ValueError):
        db.add_item("X", quantita=-1)


def test_movements_and_no_negative_stock():
    i = db.add_item("Garze", quantita=10, scorta_minima=2)
    assert db.move_stock(i, -4, "uso ambulatorio") == 6
    assert db.move_stock(i, 20) == 26
    with pytest.raises(ValueError):
        db.move_stock(i, -100)
    assert db.get_item(i)["quantita"] == 26
    assert len(db.get_movements(i)) == 3  # carico iniziale + 2


def test_alert_classification():
    db.add_item("scaduto", quantita=10, scadenza=iso(-1))
    db.add_item("tra10", quantita=10, scadenza=iso(10))
    db.add_item("tra45", quantita=10, scadenza=iso(45))
    db.add_item("ok", quantita=10, scadenza=iso(200))
    db.add_item("senza_scadenza_scorta_bassa", quantita=1, scorta_minima=5)
    a = alerts.get_alerts()
    assert [x["nome"] for x in a["scaduti"]] == ["SCADUTO"]
    assert [x["nome"] for x in a["30gg"]] == ["TRA10"]
    assert [x["nome"] for x in a["60gg"]] == ["TRA45"]
    # regressione: articolo senza scadenza deve comparire comunque sotto scorta
    assert [x["nome"] for x in a["sotto_scorta"]] == ["SENZA_SCADENZA_SCORTA_BASSA"]


def test_email_body_and_missing_config():
    db.add_item("scaduto", quantita=1, scadenza=iso(-3))
    body = mailer.build_email_body(alerts.get_alerts(), db.get_all_settings())
    assert "SCADUTI (1)" in body
    assert mailer.send_alerts()[0] is False  # nessun destinatario
    db.set_alert_emails(["a@b.it"])
    assert "SMTP" in mailer.send_alerts()[1]


def test_update_logs_adjustment_and_csv(tmp_path):
    i = db.add_item("Cerotti", quantita=5)
    db.update_item(i, "Cerotti", "Materiale Sanitario", "", 8, 2, "", "", "")
    assert db.get_movements(i)[0]["delta"] == 3
    n = export.export_items_csv(str(tmp_path / "x.csv"))
    assert n == 1 and "CEROTTI" in (tmp_path / "x.csv").read_text(encoding="utf-8-sig")


def test_delete_cascades_movements():
    i = db.add_item("Y", quantita=3)
    db.delete_item(i)
    assert db.get_movements() == []


# ---------- sincronizzazione ----------
import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import urllib.request  # noqa: E402


def test_apply_push_is_idempotent():
    payload = {"items": [{"uid": "u1", "nome": "Aspirina", "categoria": "Farmaco", "lotto": "L", "scorta_minima": 2,
                          "scadenza": "2030-01-01", "ubicazione": "", "note": ""}],
               "movimenti": [{"uid": "m1", "item_uid": "u1", "delta": 10, "motivo": "Carico iniziale", "operatore": "x"},
                             {"uid": "m2", "item_uid": "u1", "delta": -3, "motivo": "uso", "operatore": "x"}]}
    assert db.apply_push(payload)["movimenti"] == 2
    assert db.apply_push(payload)["movimenti"] == 0  # ritrasmissione: nessun doppio conteggio
    assert db.get_items()[0]["quantita"] == 7


def test_end_to_end_phone_to_pc(tmp_path):
    """Un 'PC' reale in un processo separato, il 'telefono' in questo processo."""
    from medistock import sync
    pc_home = tmp_path / "pc"
    port = 18765
    code = ("from medistock import db, sync; db.init_db(); db.set_setting('sync_token','TEST-CODE'); "
            f"sync.start_server({port}); import time; time.sleep(30)")
    proc = subprocess.Popen([sys.executable, "-c", code],
                            env={**os.environ, "MEDISTOCK_HOME": str(pc_home), "PYTHONPATH": os.getcwd()})
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=1)
            except urllib.error.HTTPError:
                break  # 403 = server attivo
            except Exception:
                time.sleep(0.1)
        db.set_setting("sync_url", f"127.0.0.1:{port}")
        db.set_setting("sync_code", "WRONG")
        db.add_item("Garze", quantita=20, scadenza="01/06/2030")
        with pytest.raises(RuntimeError, match="Codice errato"):
            sync.push_to_pc()
        assert db.pending_count() > 0
        db.set_setting("sync_code", "test-code")  # case-insensitive
        i = db.get_items()[0]["id"]
        db.move_stock(i, -5, "uso")
        assert "3 inviati al PC" in sync.push_to_pc()[0]
        assert db.pending_count() == 0 and db.get_items()[0]["quantita"] == 15
        # il PC ora ha l'articolo con la giacenza giusta
        r = urllib.request.Request(f"http://127.0.0.1:{port}/sync", data=b'{}', headers={"X-Code": "TEST-CODE"})
        pc_items = json.loads(urllib.request.urlopen(r).read())["items"]
        assert pc_items[0]["nome"] == "GARZE" and pc_items[0]["quantita"] == 15
        db.move_stock(i, 2, "reso")
        sync.push_to_pc()
        pc_items = json.loads(urllib.request.urlopen(r).read())["items"]
        assert pc_items[0]["quantita"] == 17
    finally:
        proc.kill()


# ---------- calendario ----------
def test_calendar_helpers():
    from medistock import cal
    from datetime import date
    assert cal.shift_month(2026, 12, 1) == (2027, 1) and cal.shift_month(2026, 1, -1) == (2025, 12)
    assert cal.add_months(date(2026, 8, 31), 6) == date(2027, 2, 28)  # fine mese: nessun errore
    assert cal.add_months(date(2026, 12, 6), 12) == date(2027, 12, 6)
    w = cal.month_weeks(2026, 12)
    assert w[0][:2] == [0, 1] and sum(1 for wk in w for d in wk if d) == 31  # 1 dic 2026 = martedì
    assert cal.end_of_month(2028, 2) == date(2028, 2, 29)


def test_expiries_by_day():
    from medistock import cal
    from datetime import date
    db.add_item("A", quantita=1, scadenza="02/12/2026")
    db.add_item("B", quantita=1, scadenza="15/12/2026")
    db.add_item("C", quantita=1, scadenza="15/12/2026")
    db.add_item("D", quantita=1, scadenza="20/01/2027")
    e = cal.expiries_by_day(2026, 12, today=date(2026, 12, 6))
    assert set(e) == {2, 15}
    assert e[2]["status"] == "scaduto" and e[15]["status"] == "30gg" and len(e[15]["items"]) == 2
    assert cal.status_of("2027-03-01", date(2026, 12, 6)) == "oltre"


# ---------- codici a barre ----------
def test_norm_code():
    assert db.norm_code("8033218472005") == db.norm_code("08033218472005") == "8033218472005"   # EAN-13 = GTIN-14
    assert db.norm_code("]d2010803321847200517261231\x1d10AB123") == "8033218472005"            # DataMatrix GS1
    assert db.norm_code("010803321847200517261231") == "8033218472005"
    assert db.norm_code(" a012345678 ") == "A012345678"                                          # Code 39 (AIC)
    assert db.norm_code("") == ""


def test_find_and_associate_barcode():
    a = db.add_item("Tachipirina lotto vecchio", quantita=2, scadenza="01/02/2027", barcode="8033218472005")
    b = db.add_item("Tachipirina lotto nuovo", quantita=5, scadenza="01/09/2028", barcode="08033218472005")
    c = db.add_item("Garze", quantita=9)
    assert [i["id"] for i in db.find_by_barcode("8033218472005")] == [a, b]  # prima a scadere per primo
    db.move_stock(a, -2, "uso")
    assert [i["id"] for i in db.find_by_barcode("8033218472005")] == [b, a]  # esaurito in fondo
    assert db.find_by_barcode("999") == []
    db.add_barcode(c, "]d2010999000011122217271231")  # associazione di un codice nuovo
    assert db.find_by_barcode("09990000111222")[0]["id"] == c       # stesso GTIN scritto come GTIN-14
    db.add_barcode(c, "A012345678")
    assert db.get_item(c)["barcode"] == "9990000111222|A012345678"
    assert db.get_items("A012345")[0]["id"] == c  # ricerca anche per codice


def test_sync_carries_barcode_and_old_payload_keeps_it():
    pay = {"items": [{"uid": "u9", "nome": "X", "categoria": "Farmaco", "lotto": "", "scorta_minima": 1,
                      "scadenza": None, "ubicazione": "", "note": "", "barcode": "12345"}],
           "movimenti": []}
    db.apply_push(pay)
    assert db.get_items()[0]["barcode"] == "12345"
    del pay["items"][0]["barcode"]           # telefono con versione vecchia: non deve azzerare il codice
    pay["items"][0]["nome"] = "X2"
    db.apply_push(pay)
    it = db.get_items()[0]
    assert it["nome"] == "X2" and it["barcode"] == "12345"


def test_parse_gs1_and_lots():
    g = db.parse_gs1("]d2010803321847200517261231\x1d10AB123")
    assert g == {"gtin": "08033218472005", "scadenza": "2026-12-31", "lotto": "AB123"}
    assert db.parse_gs1("0108033218472005172612001021XYZ")["scadenza"] == "2026-12-31"    # gg=00: fine mese
    assert db.parse_gs1("8033218472005") == {} and db.parse_gs1("") == {}                 # EAN semplice
    a = db.add_item("T", quantita=2, scadenza="01/05/2027", barcode="777")
    b = db.add_item("T", quantita=4, scadenza="01/02/2027", barcode="777")
    db.add_item("T", quantita=0, scadenza="01/01/2027", barcode="777")                 # esaurito: ignorato
    assert [i["id"] for i in db.lots_for(db.get_item(a))] == [b, a]


# ---------- sincronizzazione bidirezionale ----------
class _Dev:
    """Simula due dispositivi (PC e telefono) con due database separati."""
    def __init__(self, name):
        self.home = tempfile.mkdtemp()
    def use(self):
        os.environ["MEDISTOCK_HOME"] = self.home
        db.init_db()


def _round(pc, ph):
    """Un giro di sincronizzazione come push_to_pc, ma in-process."""
    ph.use(); payload = db.build_push_payload()
    pc.use(); db.apply_push(payload); snap = db.snapshot()
    ph.use(); db.mark_pushed(payload); return db.apply_snapshot(snap)


def test_two_way_sync_names_and_stock():
    import time
    pc, ph = _Dev("pc"), _Dev("ph")
    try:
        ph.use(); i = db.add_item("Garze", quantita=10, scadenza="01/06/2030")
        _round(pc, ph)
        pc.use(); assert db.get_items()[0]["nome"] == "GARZE"
        # nome modificato sul PC -> arriva sul telefono
        time.sleep(0.01); it = db.get_items()[0]
        db.update_item(it["id"], "Garze sterili", it["categoria"], it["lotto"], it["quantita"], it["scorta_minima"],
                       "01/06/2030", "", "")
        db.move_stock(it["id"], -3, "uso pc")
        assert _round(pc, ph) >= 1
        ph.use(); got = db.get_items()[0]
        assert got["nome"] == "GARZE STERILI" and got["quantita"] == 7 and got["synced"] == 1
        # nome modificato sul telefono -> arriva sul PC
        time.sleep(0.01)
        db.update_item(got["id"], "Garze 10x10", got["categoria"], got["lotto"], got["quantita"], got["scorta_minima"],
                       "01/06/2030", "", "")
        _round(pc, ph); pc.use(); assert db.get_items()[0]["nome"] == "GARZE 10X10"
    finally:
        os.environ["MEDISTOCK_HOME"] = _BASE


def test_two_way_sync_conflict_and_deletes():
    import time
    pc, ph = _Dev("pc"), _Dev("ph")
    try:
        ph.use(); db.add_item("A", quantita=1); db.add_item("B", quantita=1)
        _round(pc, ph)
        # modifica sul telefono, poi (più tardi) sul PC: vince il PC
        ph.use(); a = db.get_items(search="A")[0]
        db.update_item(a["id"], "A-tel", a["categoria"], "", 1, 5, "", "", "")
        time.sleep(0.01)
        pc.use(); a = db.get_items(search="A")[0]
        db.update_item(a["id"], "A-pc", a["categoria"], "", 1, 5, "", "", "")
        _round(pc, ph); ph.use(); assert {i["nome"] for i in db.get_items()} == {"A-PC", "B"}
        # eliminazione sul PC -> sparisce dal telefono
        pc.use(); db.delete_item(db.get_items(search="B")[0]["id"])
        _round(pc, ph); ph.use(); assert [i["nome"] for i in db.get_items()] == ["A-PC"]
        # eliminazione sul telefono -> sparisce dal PC
        db.delete_item(db.get_items()[0]["id"]); assert db.pending_count() == 1
        _round(pc, ph); pc.use(); assert db.get_items() == []
        ph.use(); assert db.pending_count() == 0
    finally:
        os.environ["MEDISTOCK_HOME"] = _BASE


_BASE = os.environ["MEDISTOCK_HOME"]


# ---------- abbinamento QR e provider email ----------
def test_pairing_uri_roundtrip():
    from medistock import pairing
    uri = pairing.pairing_uri("http://192.168.1.20:8765", "k7m2-9qxa")
    assert pairing.parse_uri(uri) == ("http://192.168.1.20:8765", "K7M2-9QXA")
    with pytest.raises(ValueError):
        pairing.parse_uri("https://example.com")
    with pytest.raises(ValueError):
        pairing.parse_uri("medistock://pair?url=http%3A%2F%2Fx")


def test_pairing_qr_decodes():
    cv2 = pytest.importorskip("cv2")
    import numpy as np
    from medistock import pairing
    uri = pairing.pairing_uri("http://192.168.1.20:8765", "K7M2-9QXA")
    img = np.array(pairing.qr_image(uri))
    text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    assert text == uri


def test_providers():
    from medistock import providers
    assert providers.get("Libero")[:2] == ("smtp.libero.it", 465)
    assert providers.guess_from_email("mario@gmail.com") == "Gmail"
    assert providers.guess_from_email("x@studio.it") == providers.CUSTOM
    assert providers.current("smtp.gmail.com", "465") == "Gmail"


def test_scadenza_mese_anno_e_maiuscolo():
    assert db.parse_date("03/2027") == "2027-03-31"
    assert db.parse_date("2/28") == "2028-02-29"
    assert db.parse_date("15/03/2027") == "2027-03-15"
    assert db.fmt_date("2027-03-31") == "03/2027"
    with pytest.raises(ValueError):
        db.parse_date("13/2027")
    i = db.add_item("garze sterili", lotto="ab12", ubicazione="armadio a", scadenza="06/2030")
    it = db.get_item(i)
    assert (it["nome"], it["lotto"], it["ubicazione"], it["scadenza"]) == ("GARZE STERILI", "AB12", "ARMADIO A", "2030-06-30")


def test_bollino_italiano():
    dm = "00496748350ZV877"          # DataMatrix: progressivo (10 cifre) + AIC in Code 32
    b = db.parse_bollino(dm)
    assert b == {"aic": "033399015", "code": "A033399015", "seriale": "0049674835"}
    assert db.code32_to_aic("0ZV877") == "033399015"
    assert db.norm_code(dm) == db.norm_code("A033399015") == "A033399015"
    i = db.add_item("Lattulosio EG", barcode="A033399015")
    assert db.find_by_barcode(dm)[0]["id"] == i          # DataMatrix e Code 32 trovano lo stesso prodotto
    assert not db.serial_used("0049674835")
    db.move_stock(i, 1, "carico"); db.move_stock(i, -1, "In uso (conf. 0049674835)")
    assert db.serial_used("0049674835")


def test_aifa_lookup_dal_bollino():
    from medistock import aifa
    assert aifa.count() > 100000
    m = aifa.lookup("00496748350ZV877")            # DataMatrix del bollino
    assert m["aic"] == "033399015" and m["nome"] == "LATTULOSIO EG" and m["ditta"] == "EG S.P.A."
    assert aifa.lookup("A033399015")["titolo"].startswith("LATTULOSIO EG 66,7")
    assert aifa.lookup("033399015")["aic"] == "033399015"
    assert aifa.lookup("8033218472005") is None     # EAN di un prodotto non farmaceutico


def test_ubicazioni_e_larghezze_colonne():
    db.set_ubicazioni(["armadio a", "Frigo", "ARMADIO A", " "])
    assert db.get_ubicazioni() == ["ARMADIO A", "FRIGO"]
    db.set_col_widths("magazzino", {"nome": 321, "lotto": 88})
    db.set_col_widths("movimenti", {"data": 99})
    assert db.get_col_widths("magazzino") == {"nome": 321, "lotto": 88}
    assert db.get_col_widths("movimenti") == {"data": 99} and db.get_col_widths("altra") == {}


def test_report_pdf(tmp_path):
    from medistock import report
    a = db.add_item("Garze", "Materiale", "L1", 2, 10, "12/2030", "Armadio A")
    b = db.add_item("Cerotti", "Materiale", "L2", 20, 5, "12/2030", "Armadio B")
    db.move_stock(b, -1, "In uso (conf. 123)")
    assert [r for r in report.righe_rinnova()]
    out = tmp_path / "r.pdf"
    report.build_pdf(str(out), ["giacenza", "in_uso", "rinnova"])
    data = out.read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 1500
