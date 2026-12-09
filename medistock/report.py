"""Stampe PDF: giacenza completa, «in uso» del mese, rinnovo scorta. In fondo c'è lo spazio per la firma."""
from datetime import date, datetime
from xml.sax.saxutils import escape

from . import db

SEZIONI = {
    "giacenza": "Giacenza completa",
    "in_uso": "In uso nel mese corrente",
    "rinnova": "Rinnova scorta",
}
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre",
        "ottobre", "novembre", "dicembre"]


def righe_giacenza() -> list:
    return [[i["nome"], i["categoria"], i["lotto"], i["quantita"], db.fmt_date(i["scadenza"]), i["ubicazione"]]
            for i in sorted(db.get_items(), key=lambda x: x["nome"])]


def righe_in_uso(oggi: date = None) -> list:
    """Movimenti «In uso» (scarichi) del mese di `oggi`."""
    oggi = oggi or date.today()
    inizio = oggi.replace(day=1).isoformat()
    with db.connect() as c:
        rows = c.execute(
            "SELECT m.created_at, i.nome, i.lotto, -m.delta AS q, m.operatore FROM movimenti m "
            "JOIN items i ON i.id=m.item_id WHERE m.motivo LIKE 'In uso%' AND m.delta<0 AND substr(m.created_at,1,10)>=? "
            "ORDER BY m.created_at", (inizio,)).fetchall()
    out = []
    for r in rows:
        try:
            d = datetime.fromisoformat(str(r["created_at"])).strftime("%d/%m/%Y")
        except ValueError:
            d = str(r["created_at"])[:10]
        out.append([d, r["nome"], r["lotto"], r["q"], r["operatore"]])
    return out


def righe_rinnova() -> list:
    """Articoli sotto scorta minima: quanto manca per raggiungerla."""
    out = []
    for i in sorted(db.get_items(), key=lambda x: x["nome"]):
        if i["scorta_minima"] and i["quantita"] < i["scorta_minima"]:
            out.append([i["nome"], i["categoria"], i["quantita"], i["scorta_minima"], i["scorta_minima"] - i["quantita"]])
    return out


def build_pdf(path: str, scelte: list, oggi: date = None) -> str:
    """Crea il PDF con le sezioni scelte (chiavi di SEZIONI). Restituisce il percorso."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (CondPageBreak, Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)

    oggi = oggi or date.today()
    amb = escape(db.get_setting("nome_ambulatorio") or "Ambulatorio")
    resp = escape(db.get_setting("responsabile") or "")
    st = getSampleStyleSheet()
    cella = ParagraphStyle("cella", parent=st["BodyText"], fontSize=8.5, leading=10.5)
    testa = ParagraphStyle("testa", parent=cella, textColor=colors.white, fontName="Helvetica-Bold")
    h1 = ParagraphStyle("h1", parent=st["Heading1"], fontSize=17, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=st["Heading2"], fontSize=13, spaceBefore=12, spaceAfter=4)

    def tabella(intestazioni, righe, larghezze, vuoto):
        if not righe:
            return Paragraph(vuoto, cella)
        data = [[Paragraph(escape(h), testa) for h in intestazioni]] + \
               [[Paragraph(escape(str(v if v is not None else "")), cella) for v in r] for r in righe]
        t = Table(data, colWidths=[w * mm for w in larghezze], repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return t

    el = [Paragraph(amb, h1),
          Paragraph(f"Stampa del {oggi.strftime('%d/%m/%Y')}", st["BodyText"])]
    if "giacenza" in scelte:
        r = righe_giacenza()
        el += [Paragraph(f"Giacenza completa ({len(r)} articoli)", h2),
               tabella(["Articolo", "Categoria", "Lotto", "Qtà", "Scadenza", "Ubicazione"], r,
                       [62, 28, 24, 12, 22, 32], "Nessun articolo in magazzino.")]
    if "in_uso" in scelte:
        r = righe_in_uso(oggi)
        el += [Paragraph(f"In uso nel mese di {MESI[oggi.month - 1]} {oggi.year} ({sum(x[3] for x in r)} confezioni)", h2),
               tabella(["Data", "Articolo", "Lotto", "Qtà", "Operatore"], r, [24, 82, 28, 12, 34],
                       "Nessun prodotto segnato «in uso» in questo mese.")]
    if "rinnova" in scelte:
        r = righe_rinnova()
        el += [Paragraph(f"Rinnova scorta ({len(r)} articoli sotto la scorta minima)", h2),
               tabella(["Articolo", "Categoria", "Giacenza", "Scorta minima", "Da ordinare"], r, [70, 34, 22, 26, 26],
                       "Tutte le scorte sono sopra il minimo.")]

    firma = Table([[Paragraph(f"Data: {oggi.strftime('%d/%m/%Y')}", st["BodyText"]),
                    Paragraph("Firma" + (f" ({resp})" if resp else "") + ":", st["BodyText"])],
                   ["", ""]], colWidths=[70 * mm, 100 * mm], rowHeights=[8 * mm, 16 * mm])
    firma.setStyle(TableStyle([("LINEBELOW", (1, 1), (1, 1), 0.7, colors.black),
                               ("LINEBELOW", (0, 1), (0, 1), 0.7, colors.black), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))

    class InFondo(Flowable):
        """Occupa lo spazio rimasto e disegna la firma in fondo alla pagina."""
        def wrap(self, aw, ah):
            self.w, self.h = aw, ah
            return aw, ah

        def draw(self):
            w, h = firma.wrap(self.w, self.h)
            firma.drawOn(self.canv, 0, 0)

    el += [Spacer(1, 8 * mm), CondPageBreak(45 * mm), InFondo()]

    def piede(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.grey)
        canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"MediStock - pagina {doc.page}")
        canvas.restoreState()

    SimpleDocTemplate(path, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm,
                      bottomMargin=16 * mm, title=f"{amb} - stampa magazzino").build(el, onFirstPage=piede, onLaterPages=piede)
    return path
