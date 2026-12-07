"""Interfaccia Android (Kivy), semplificata: inserimento articoli/scadenze e invio dei dati al PC.
Le email di alert sono gestite dal PC. Niente emoji: il font predefinito di Kivy non le disegna."""
import threading

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle
from kivy.metrics import dp, sp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput
from kivy.utils import get_color_from_hex as hexc

from datetime import date

from medistock import __version__, cal, db, sync
from medistock.alerts import days_to_expiry
from ui_android import scanner
from medistock.alerts import get_alerts, item_status

Window.softinput_mode = "below_target"
BG, CARD, PRIMARY, DARK = "#f1f5f9", "#ffffff", "#2563eb", "#0f172a"
ST_COLOR = {"scaduto": "#fecaca", "30gg": "#fed7aa", "oltre": "#bfdbfe"}
FLAG_COLOR = {"SCADUTO": "#fecaca", "<30gg": "#fed7aa", "<60gg": "#fef08a", "SOTTO SCORTA": "#bfdbfe"}


def btn(text, cb, color=PRIMARY, h=48, **kw):
    b = Button(text=text, size_hint_y=None, height=dp(h), background_normal="", background_color=hexc(color),
               color=(1, 1, 1, 1), font_size=sp(15), **kw)
    b.bind(on_release=lambda *_: cb())
    return b


def label(text, size=15, bold=False, color=DARK, h=None, **kw):
    kw.setdefault("halign", "left")
    lb = Label(text=text, font_size=sp(size), bold=bold, color=hexc(color), valign="middle", **kw)
    lb.bind(width=lambda w, v: setattr(w, "text_size", (v, None)))
    if h:
        lb.size_hint_y = None
        lb.height = dp(h)
    return lb


def field(text="", hint="", h=44, **kw):
    return TextInput(text=str(text), hint_text=hint, multiline=False, size_hint_y=None, height=dp(h),
                     font_size=sp(15), write_tab=False, **kw)


class Card(BoxLayout):
    def __init__(self, color=CARD, **kw):
        super().__init__(**kw)
        with self.canvas.before:
            self._c = Color(*hexc(color))
            self._r = RoundedRectangle(pos=self.pos, size=self.size, radius=[dp(10)])
        self.bind(pos=self._upd, size=self._upd)

    def _upd(self, *_):
        self._r.pos, self._r.size = self.pos, self.size


def mk_popup(title, content, **kw):
    """Popup chiaro: lo sfondo scuro predefinito di Kivy rendeva illeggibile il testo scuro."""
    return Popup(title=title, content=content, background="", background_color=hexc("#ffffff"),
                 title_color=hexc(DARK), separator_color=hexc(PRIMARY), title_size=sp(17), **kw)


def info(title, msg):
    box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
    lb = label(msg, 15)
    box.add_widget(lb)
    p = mk_popup(title, box, size_hint=(0.88, 0.4))
    box.add_widget(btn("OK", p.dismiss))
    p.open()


def month_grid(year, month, on_day, marks=None, selected=None, head_color="#64748b"):
    """Griglia mensile (lunedì primo). marks = {giorno: stato}; on_day(giorno) al tocco."""
    marks = marks or {}
    box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
    head = GridLayout(cols=7, size_hint_y=None, height=dp(24))
    for g_ in cal.GIORNI:
        head.add_widget(label(g_, 12, color=head_color, halign="center"))
    box.add_widget(head)
    weeks = cal.month_weeks(year, month)
    today = date.today()
    for wk in weeks:
        row = GridLayout(cols=7, size_hint_y=None, height=dp(44), spacing=dp(2))
        for d in wk:
            if not d:
                row.add_widget(Label())
                continue
            is_today = (year, month, d) == (today.year, today.month, today.day)
            bg = "#0f172a" if d == selected else ST_COLOR.get(marks.get(d), "#ffffff")
            fg = "#ffffff" if d == selected else DARK
            b = Button(text=f"[b]{d}[/b]" if (is_today or d in marks) else str(d), markup=True, font_size=sp(15),
                       background_normal="", background_color=hexc(bg), color=hexc(fg))
            b.bind(on_release=lambda _w, d=d: on_day(d))
            row.add_widget(b)
        box.add_widget(row)
    box.height = dp(26) + len(weeks) * dp(46)
    return box


def nav_header(year, month, on_shift, color=DARK):
    row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
    row.add_widget(btn("<", lambda: on_shift(-1), "#475569", 44, size_hint_x=None, width=dp(52)))
    row.add_widget(label(f"{cal.MESI[month - 1]} {year}", 17, True, color=color, halign="center"))
    row.add_widget(btn(">", lambda: on_shift(1), "#475569", 44, size_hint_x=None, width=dp(52)))
    return row


def pick_date(initial_iso, on_pick):
    """Popup con calendario e scorciatoie (+6 mesi, +1 anno...). on_pick riceve la data in gg/mm/aaaa."""
    try:
        start = date.fromisoformat(initial_iso) if initial_iso else date.today()
    except ValueError:
        start = date.today()
    st = {"y": start.year, "m": start.month}
    box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
    holder = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(4))
    p = mk_popup("Scegli la scadenza", box, size_hint=(0.96, 0.9))

    def choose(d):
        on_pick(date(d.year, d.month, d.day).strftime("%d/%m/%Y"))
        p.dismiss()

    def shift(n):
        st["y"], st["m"] = cal.shift_month(st["y"], st["m"], n)
        draw()

    def draw():
        holder.clear_widgets()
        grid = month_grid(st["y"], st["m"], lambda d: choose(date(st["y"], st["m"], d)), head_color="#64748b")
        holder.add_widget(nav_header(st["y"], st["m"], shift))
        holder.add_widget(grid)
        holder.height = dp(44) + dp(4) + grid.height

    draw()
    box.add_widget(holder)
    box.add_widget(Label())  # spazio elastico sotto il calendario
    chips = GridLayout(cols=4, size_hint_y=None, height=dp(44), spacing=dp(4))
    for text, n in cal.SCORCIATOIE:
        chips.add_widget(btn(text, lambda n=n: choose(cal.add_months(date.today(), n)), "#7c3aed", 44))
    box.add_widget(chips)
    box.add_widget(btn("Fine mese (a fine " + cal.MESI[st["m"] - 1].lower() + ")",
                       lambda: choose(cal.end_of_month(st["y"], st["m"])), "#475569"))
    box.add_widget(btn("Annulla", p.dismiss, "#94a3b8"))
    p.open()


class MediStockApp(App):
    title = "MediStock"

    def build(self):
        db.init_db()
        Window.clearcolor = hexc(BG)
        root = BoxLayout(orientation="vertical")
        self.header = label("", 18, True, "#ffffff", h=52, padding=(dp(14), 0))
        hb = Card(color=PRIMARY, size_hint_y=None, height=dp(52))
        hb.add_widget(self.header)
        root.add_widget(hb)
        self.body = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(8))
        root.add_widget(self.body)
        nav = BoxLayout(size_hint_y=None, height=dp(54), spacing=dp(2))
        for name, fn in [("Dashboard", self.show_dash), ("Magazzino", self.show_mag),
                         ("Calendario", self.show_cal), ("Impostazioni", self.show_settings)]:
            nav.add_widget(btn(name, fn, DARK, 54))
        root.add_widget(nav)
        self.search_text, self.cat = "", "Tutti"
        self.show_dash()
        return root

    def _scroll(self):
        sv = ScrollView()
        g = GridLayout(cols=1, size_hint_y=None, spacing=dp(8), padding=(0, 0, 0, dp(8)))
        g.bind(minimum_height=g.setter("height"))
        sv.add_widget(g)
        return sv, g

    def _set(self, title, *widgets):
        self.header.text = title
        self.body.clear_widgets()
        for w in widgets:
            self.body.add_widget(w)

    # ---------- dashboard ----------
    def show_dash(self):
        a, items = get_alerts(), db.get_items()
        sv, g = self._scroll()
        kpis = GridLayout(cols=2, size_hint_y=None, height=dp(180), spacing=dp(8))
        for name, n, color in [("Articoli", len(items), "#e2e8f0"), ("Scaduti", len(a["scaduti"]), FLAG_COLOR["SCADUTO"]),
                               ("Entro 30 gg", len(a["30gg"]), FLAG_COLOR["<30gg"]),
                               ("Sotto scorta", len(a["sotto_scorta"]), FLAG_COLOR["SOTTO SCORTA"])]:
            c = Card(color=color, orientation="vertical", padding=dp(8))
            c.add_widget(label(str(n), 30, True))
            c.add_widget(label(name, 14))
            kpis.add_widget(c)
        g.add_widget(self._uso_button())
        g.add_widget(kpis)
        titles = {"scaduti": "SCADUTI", "30gg": "SCADENZA ENTRO 30 GIORNI", "60gg": "SCADENZA ENTRO 60 GIORNI",
                  "sotto_scorta": "SOTTO SCORTA MINIMA"}
        for k, lst in a.items():
            if not lst:
                continue
            g.add_widget(label(f"{titles[k]} ({len(lst)})", 14, True, h=30))
            for it in lst:
                g.add_widget(self._item_card(it, compact=True))
        if not any(a.values()):
            g.add_widget(label("Nessun allarme: magazzino OK.", 16, h=40))
        self._set(self._amb_name(), sv)

    def _amb_name(self):
        return db.get_setting("nome_ambulatorio") or "MediStock"

    # ---------- in uso (scansione) ----------
    def _uso_button(self):
        return btn("IN USO: scansiona il prodotto iniziato", self.start_in_uso, "#ea580c", 54)

    def start_in_uso(self):
        scanner.scan(self._on_scanned, self._scan_failed)

    def _scan_failed(self, msg):
        # senza fotocamera si sceglie il prodotto dall'elenco
        info("Scansione non riuscita", msg + "\n\nScegli il prodotto dall'elenco.")
        Clock.schedule_once(lambda dt: self.pick_item("Quale prodotto è in uso?", self.confirm_in_uso), 0.3)

    def _on_scanned(self, raw):
        found = db.find_by_barcode(raw)
        if not found:
            return self.unknown_code(raw)
        available = [i for i in found if i["quantita"] > 0]
        if not available:
            return info("Esaurito", f"{found[0]['nome']}: giacenza 0, nulla da scaricare.")
        # se il codice contiene scadenza/lotto (DataMatrix) si individua la confezione che hai in mano
        gs1 = db.parse_gs1(raw)
        held = next((i for i in available if gs1.get("scadenza") and i["scadenza"] == gs1["scadenza"]
                     and (not gs1.get("lotto") or not i["lotto"] or i["lotto"] == gs1["lotto"])), None)
        self.confirm_in_uso(held or available[0], available, gs1 if held else None)

    def unknown_code(self, raw):
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(label(f"Codice non in archivio:\n{db.norm_code(raw)}\n\nAssocialo a un articolo già presente: "
                             "le prossime volte verrà riconosciuto da solo.", 15))
        p = mk_popup("Prodotto sconosciuto", box, size_hint=(0.92, 0.55))

        def associate():
            p.dismiss()
            self.pick_item("A quale articolo appartiene?", lambda it: (db.add_barcode(it["id"], raw), self.confirm_in_uso(it)))

        box.add_widget(btn("Associa a un articolo", associate, "#2563eb"))
        box.add_widget(btn("Annulla", p.dismiss, "#94a3b8"))
        p.open()

    def pick_item(self, title, on_pick):
        """Elenco con ricerca per scegliere un articolo."""
        box = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))
        search = field("", "Cerca nome, lotto, codice")
        box.add_widget(search)
        sv, g = self._scroll()
        box.add_widget(sv)
        p = mk_popup(title, box, size_hint=(0.95, 0.9))

        def choose(it):
            p.dismiss()
            on_pick(it)

        def fill(*_):
            g.clear_widgets()
            for it in db.get_items(search.text.strip())[:40]:
                b = Button(text=f"{it['nome']}\nQtà {it['quantita']}  |  Lotto {it['lotto'] or '-'}  |  Scad. {db.fmt_date(it['scadenza']) or '-'}",
                           size_hint_y=None, height=dp(64), halign="left", valign="middle", background_normal="",
                           background_color=hexc("#e2e8f0"), color=hexc(DARK), font_size=sp(14))
                b.bind(size=lambda w, v: setattr(w, "text_size", (v[0] - dp(16), v[1])))
                b.bind(on_release=lambda _w, it=it: choose(it))
                g.add_widget(b)
            if not g.children:
                g.add_widget(label("Nessun articolo trovato.", 14, h=30))

        search.bind(text=fill)
        fill()
        box.add_widget(btn("Annulla", p.dismiss, "#94a3b8"))
        p.open()

    @staticmethod
    def _when(iso):
        d = days_to_expiry(iso)
        if d is None:
            return "senza scadenza"
        return f"{db.fmt_date(iso)}  ({'scaduta da ' + str(-d) + ' giorni' if d < 0 else 'scade oggi' if d == 0 else 'tra ' + str(d) + ' giorni'})"

    def confirm_in_uso(self, it, lots=None, scanned=None):
        """Conferma di uso. Mostra la scadenza più prossima del prodotto per verificare di aver preso
        la confezione giusta; con un DataMatrix confronta anche quella scansionata."""
        it = db.get_item(it["id"])
        if it["quantita"] <= 0:
            return info("Esaurito", f"{it['nome']}: giacenza 0, nulla da scaricare.")
        lots = [db.get_item(x["id"]) for x in (lots or db.lots_for(it))]
        lots = [x for x in lots if x and x["quantita"] > 0]
        dated = [x for x in lots if x["scadenza"]]
        nearest = dated[0] if dated else None
        expired = bool(nearest and days_to_expiry(nearest["scadenza"]) < 0)
        later = bool(scanned and nearest and it["scadenza"] and it["scadenza"] > nearest["scadenza"])

        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(label(it["nome"], 17, True, h=30))
        if nearest:
            warn = expired or later
            c = Card(color="#fecaca" if warn else "#bbf7d0", orientation="vertical", size_hint_y=None,
                     height=dp(118 if warn else 96), padding=dp(10), spacing=dp(2))
            if later:
                c.add_widget(label("ATTENZIONE: questa confezione scade dopo un'altra", 14, True, "#991b1b", h=22))
            elif expired:
                c.add_widget(label("ATTENZIONE: scadenza superata, non usare", 14, True, "#991b1b", h=22))
            c.add_widget(label("Scadenza più prossima in magazzino", 13, h=20))
            c.add_widget(label(self._when(nearest["scadenza"]), 17, True, h=26))
            c.add_widget(label(f"Lotto {nearest['lotto'] or '-'}  |  Qtà {nearest['quantita']}"
                               + (f"  |  {nearest['ubicazione']}" if nearest["ubicazione"] else ""), 13, h=20))
            box.add_widget(c)
            if later:
                box.add_widget(label(f"Confezione scansionata: scade il {db.fmt_date(it['scadenza'])}. "
                                     "Prendi prima quella con la scadenza più vicina.", 13, h=48))
            elif scanned or len(lots) > 1:
                box.add_widget(label("Verifica che la confezione abbia questa scadenza." if not scanned
                                     else "La confezione scansionata è quella che scade per prima.", 13, h=24))
            else:
                box.add_widget(label("Verifica che la confezione abbia questa scadenza.", 13, h=24))
            others = [x for x in dated if x["id"] != nearest["id"]][:3]
            if others:
                box.add_widget(label("Altri lotti:  " + "   ".join(f"{db.fmt_date(x['scadenza'])} (qtà {x['quantita']})" for x in others),
                                     12, color="#475569", h=36))
        else:
            box.add_widget(label("Nessuna scadenza registrata per questo prodotto.", 14, h=30))
        box.add_widget(label(f"Giacenza di questo lotto: {it['quantita']}  >  {it['quantita'] - 1}", 14, True, h=28))
        p = mk_popup("Segna come IN USO", box, size_hint=(0.94, 0.78))

        def ok():
            try:
                db.move_stock(it["id"], -1, "In uso", db.get_setting("responsabile"))
            except ValueError as e:
                p.dismiss()
                return info("Errore", str(e))
            p.dismiss()
            self._after_in_uso(db.get_item(it["id"]))

        box.add_widget(Label())
        box.add_widget(btn("Conferma: in uso", ok, "#ea580c"))
        box.add_widget(btn("Annulla", p.dismiss, "#94a3b8"))
        p.open()

    def _after_in_uso(self, it):
        self._refresh_current()
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        low = it["quantita"] <= it["scorta_minima"]
        box.add_widget(label(f"{it['nome']}\nRimasti in magazzino: {it['quantita']}"
                             + ("\nSotto la scorta minima." if low else ""), 16, True))
        p = mk_popup("Registrato", box, size_hint=(0.92, 0.42))
        box.add_widget(btn("Scansiona un altro", lambda: (p.dismiss(), self.start_in_uso()), "#ea580c"))
        box.add_widget(btn("Chiudi", p.dismiss, "#94a3b8"))
        p.open()

    # ---------- calendario ----------
    def show_cal(self, year=None, month=None, day=None):
        t = date.today()
        self.cal_ym = (year or t.year, month or t.month)
        y, m = self.cal_ym
        data = cal.expiries_by_day(y, m)
        sv, g = self._scroll()
        g.add_widget(nav_header(y, m, lambda n: self.show_cal(*cal.shift_month(y, m, n))))
        g.add_widget(month_grid(y, m, lambda d: self.show_cal(y, m, d), {d: v["status"] for d, v in data.items()}, day))
        leg = BoxLayout(size_hint_y=None, height=dp(24), spacing=dp(6))
        for text, st in [("Scaduto", "scaduto"), ("Entro 30 gg", "30gg"), ("Oltre 30 gg", "oltre")]:
            c = Card(color=ST_COLOR[st], padding=(dp(6), 0))
            c.add_widget(label(text, 12))
            leg.add_widget(c)
        g.add_widget(leg)
        if day:
            items = data.get(day, {}).get("items", [])
            g.add_widget(label(f"Scadono il {day:02d}/{m:02d}/{y}", 14, True, h=30))
        else:
            items = [it for d in sorted(data) for it in data[d]["items"]]
            g.add_widget(label(f"Scadenze di {cal.MESI[m - 1].lower()} ({len(items)})", 14, True, h=30))
        for it in items:
            g.add_widget(self._item_card(it, compact=True))
        if not items:
            g.add_widget(label("Nessuna scadenza.", 14, h=30))
        self._set("Calendario scadenze", sv)

    # ---------- magazzino ----------
    def show_mag(self):
        top = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
        self.search_in = field(self.search_text, "Cerca nome, lotto, ubicazione")
        self.search_in.bind(text=lambda w, v: self._on_search(v))
        top.add_widget(self.search_in)
        top.add_widget(btn("+", lambda: self.item_form(None), "#16a34a", 44, size_hint_x=None, width=dp(52)))
        cats = Spinner(text=self.cat, values=["Tutti"] + db.CATEGORIE, size_hint_y=None, height=dp(44), font_size=sp(15))
        cats.bind(text=lambda w, v: self._on_cat(v))
        self.list_sv, self.list_g = self._scroll()
        self.sync_btn = btn("", self.do_sync, "#7c3aed", 46)
        self._set("Magazzino", top, cats, self._uso_button(), self.list_sv, self.sync_btn)
        self._update_sync_btn()
        self._fill_list()

    def _update_sync_btn(self):
        n = db.pending_count()
        self.sync_btn.text = f"Invia al PC ({n} da inviare)" if n else "Invia al PC (tutto sincronizzato)"

    def do_sync(self):
        self.sync_btn.text = "Invio in corso..."
        self.sync_btn.disabled = True

        def work():
            try:
                msg, ok = sync.push_to_pc(), True
            except Exception as e:
                msg, ok = str(e), False
            Clock.schedule_once(lambda dt: done(msg, ok))

        def done(msg, ok):
            self.sync_btn.disabled = False
            info("Sincronizzazione" if ok else "Non riuscita", msg)
            self._refresh_current()

        threading.Thread(target=work, daemon=True).start()

    def _on_search(self, v):
        self.search_text = v
        self._fill_list()

    def _on_cat(self, v):
        self.cat = v
        self._fill_list()

    def _fill_list(self):
        self.list_g.clear_widgets()
        items = db.get_items(self.search_text, self.cat)
        for it in items[:300]:
            self.list_g.add_widget(self._item_card(it))
        if not items:
            self.list_g.add_widget(label("Nessun articolo. Tocca + per aggiungerne uno.", 15, h=40))
        elif len(items) > 300:
            self.list_g.add_widget(label("Mostrati i primi 300: affina la ricerca.", 13, h=30))

    def _item_card(self, it, compact=False):
        flags = item_status(it)
        c = Card(color=FLAG_COLOR[flags[0]] if flags else CARD, orientation="vertical",
                 size_hint_y=None, height=dp(70 if compact else 86), padding=dp(10))
        c.add_widget(label(it["nome"], 16, True, h=24))
        c.add_widget(label(f"Qtà {it['quantita']} (min {it['scorta_minima']})  |  Lotto {it['lotto'] or '-'}  |  "
                           f"Scad. {db.fmt_date(it['scadenza']) or '-'}", 13, h=20))
        if not compact:
            c.add_widget(label((", ".join(flags) or "OK") + (f"  |  {it['ubicazione']}" if it["ubicazione"] else ""), 12, h=18))
        c.bind(on_touch_up=lambda w, t, i=it["id"]: self._tap(w, t, i))
        return c

    def _tap(self, widget, touch, item_id):
        # apre il dettaglio solo con un tocco (non durante lo scorrimento della lista)
        moved = abs(touch.pos[0] - touch.opos[0]) + abs(touch.pos[1] - touch.opos[1])
        if widget.collide_point(*touch.pos) and moved < dp(10):
            self.item_detail(item_id)

    # ---------- dettaglio / movimenti ----------
    def item_detail(self, item_id):
        it = db.get_item(item_id)
        if not it:
            return
        box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        box.add_widget(label(f"{it['nome']}\nGiacenza: {it['quantita']}   (min {it['scorta_minima']})", 16, True, h=60))
        qty = field("1", "Quantità", input_filter="int")
        box.add_widget(qty)
        motivo = field("", "Motivo (opz.)")
        box.add_widget(motivo)
        p = mk_popup("Carico / Scarico", box, size_hint=(0.92, 0.7))

        def do(sign):
            try:
                q = int(qty.text or 0)
                if q <= 0:
                    raise ValueError("Inserisci una quantità maggiore di zero")
                db.move_stock(item_id, sign * q, motivo.text, db.get_setting("responsabile"))
            except ValueError as e:
                info("Errore", str(e))
                return
            p.dismiss()
            self._refresh_current()

        row = BoxLayout(size_hint_y=None, height=dp(48), spacing=dp(8))
        row.add_widget(btn("Scarico -", lambda: do(-1), "#dc2626"))
        row.add_widget(btn("Carico +", lambda: do(1), "#16a34a"))
        box.add_widget(row)
        box.add_widget(btn("Modifica scheda", lambda: (p.dismiss(), self.item_form(item_id)), "#475569"))
        box.add_widget(btn("Chiudi", p.dismiss, "#94a3b8"))
        p.open()

    def _refresh_current(self):
        if self.header.text == "Magazzino":
            self._update_sync_btn()
            self._fill_list()
        else:
            self.show_dash()

    def item_form(self, item_id):
        it = db.get_item(item_id) if item_id else {}
        sv = ScrollView()
        g = GridLayout(cols=1, size_hint_y=None, spacing=dp(6), padding=dp(10))
        g.bind(minimum_height=g.setter("height"))
        sv.add_widget(g)
        ins = {}
        for lbl, key, default in [("Nome materiale *", "nome", ""), ("Scadenza (gg/mm/aaaa)", "scadenza", ""),
                                  ("Quantità", "quantita", "1"), ("Lotto (facoltativo)", "lotto", "")]:
            g.add_widget(label(lbl, 13, h=22))
            val = it.get(key, default)
            if key == "scadenza":
                val = db.fmt_date(val)
            ins[key] = field(val if val is not None else "", input_filter="int" if key == "quantita" else None)
            if key == "scadenza":
                row = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(6))
                row.add_widget(ins[key])
                row.add_widget(btn("Calendario", lambda: pick_date(db.parse_date_safe(ins["scadenza"].text),
                                                                   lambda v: setattr(ins["scadenza"], "text", v)),
                                   "#7c3aed", 44, size_hint_x=None, width=dp(110)))
                g.add_widget(row)
            else:
                g.add_widget(ins[key])
        g.add_widget(label("Categoria", 13, h=22))
        cat = Spinner(text=it.get("categoria", "Farmaco"), values=db.CATEGORIE, size_hint_y=None, height=dp(44))
        g.add_widget(cat)
        p = mk_popup("Modifica articolo" if item_id else "Nuovo articolo", sv, size_hint=(0.95, 0.92))

        def save():
            v = {k: w.text for k, w in ins.items()}
            # campi gestiti dal PC: sul telefono si conservano i valori esistenti
            v.update(scorta_minima=it.get("scorta_minima", 5), ubicazione=it.get("ubicazione", ""), note=it.get("note", ""),
                     barcode=it.get("barcode", ""))
            try:
                if item_id:
                    db.update_item(item_id, categoria=cat.text, **v)
                else:
                    db.add_item(categoria=cat.text, **v)
            except ValueError as e:
                info("Errore", str(e))
                return
            p.dismiss()
            self._refresh_current()

        def delete():
            db.delete_item(item_id)
            p.dismiss()
            self._refresh_current()

        g.add_widget(btn("Salva", save, "#16a34a"))
        if item_id:
            g.add_widget(self._hold_delete(delete))
        g.add_widget(btn("Annulla", p.dismiss, "#94a3b8"))
        p.open()

    def _hold_delete(self, cb):
        b = Button(text="Elimina articolo (tieni premuto 1s)", size_hint_y=None, height=dp(48), background_normal="",
                   background_color=hexc("#ef4444"), color=(1, 1, 1, 1), font_size=sp(15))
        from kivy.clock import Clock
        ev = {}
        b.bind(on_press=lambda *_: ev.update(e=Clock.schedule_once(lambda dt: cb(), 1.0)))
        b.bind(on_release=lambda *_: ev["e"].cancel() if "e" in ev else None)
        return b

    # ---------- impostazioni ----------
    def show_settings(self):
        s = db.get_all_settings()
        sv, g = self._scroll()
        self.set_in = {}

        def add(lbl, key, **kw):
            g.add_widget(label(lbl, 13, h=22))
            w = field(s.get(key, ""), **kw)
            self.set_in[key] = w
            g.add_widget(w)

        g.add_widget(label("Collegamento al PC", 16, True, h=30))
        g.add_widget(label("Sul PC apri MediStock > Impostazioni > Sincronizzazione: troverai indirizzo e codice. "
                           "Telefono e PC devono essere sullo stesso Wi-Fi.", 13, h=64))
        add("Indirizzo del PC (es. 192.168.1.20:8765)", "sync_url")
        add("Codice di abbinamento", "sync_code")
        add("Il tuo nome (registrato nei movimenti)", "responsabile")
        g.add_widget(btn("Salva e verifica collegamento", self.save_settings, "#16a34a"))
        g.add_widget(label(f"Ultimo invio: {s.get('last_sync') or 'mai'}\nMediStock v{__version__}", 13, h=44))
        self._set("Impostazioni", sv)

    def save_settings(self):
        for k, w in self.set_in.items():
            db.set_setting(k, w.text.strip())
        url, code = db.get_setting("sync_url"), db.get_setting("sync_code")
        if not url or not code:
            info("Salvato", "Impostazioni salvate. Inserisci indirizzo e codice per collegarti al PC.")
            return

        def work():
            try:
                name = sync.test_connection(url, code)
                msg, ok = "Collegato al PC" + (f" ({name})" if name else ""), True
            except Exception as e:
                msg, ok = str(e), False
            Clock.schedule_once(lambda dt: info("Collegamento" if ok else "Non riuscito", msg))

        threading.Thread(target=work, daemon=True).start()
