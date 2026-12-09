"""Interfaccia Windows (CustomTkinter)."""
import customtkinter as ctk
from tkinter import ttk, messagebox, filedialog

import os
import sys
from datetime import date
from pathlib import Path

from medistock import __version__, aifa, cal, db, pairing, providers, report, sync
from medistock.alerts import get_alerts, item_status
from medistock.export import export_items_csv
from medistock.mailer import send_alerts

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

ST_COLOR = {"scaduto": "#fecaca", "30gg": "#fed7aa", "oltre": "#bfdbfe"}
COLORS = {"SCADUTO": "#fecaca", "<30gg": "#fed7aa", "<60gg": "#fef08a", "SOTTO SCORTA": "#bfdbfe"}


def resource_path(rel: str) -> str:
    """Percorso di un file incluso nell'app (anche dentro l'EXE creato da PyInstaller)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return str(base / rel)


class App(ctk.CTk):
    def __init__(self):
        if os.name == "nt":  # raggruppa la finestra sotto l'icona di MediStock nella barra delle applicazioni
            try:
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("it.ambulatorio.medistock")
            except Exception:
                pass
        super().__init__()
        self.after(250, self._set_icon)  # CustomTkinter reimposta la sua icona all'avvio: la si cambia dopo
        self.title(f"MediStock - Magazzino Ambulatorio v{__version__}")
        self.geometry("1280x760")
        self.minsize(1000, 600)
        # CustomTkinter e l'icona ripristinano la dimensione dopo l'avvio: si massimizza dopo, più volte
        for ms in (300, 700, 1200):
            self.after(ms, self._maximize)
        self._full = False
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<F11>", lambda e: self._toggle_full())
        self.bind("<Escape>", lambda e: self._toggle_full(False) if self._full else None)
        db.init_db()
        self._build()
        self.show("dash")
        self.server = sync.start_server()
        self._seen_sync = 0
        self.after(2000, self._poll_sync)

    def _maximize(self):
        if not getattr(self, "_full", False) and not getattr(self, "_user_resized", False):
            try:
                self.state("zoomed")
            except Exception:
                pass

    def _save_cols(self):
        """Ricorda la larghezza delle colonne scelta dall'utente."""
        try:
            for name, tree in (("magazzino", getattr(self, "tree", None)), ("movimenti", getattr(self, "mov_tree", None))):
                if tree is not None:
                    db.set_col_widths(name, {c: tree.column(c, "width") for c in tree["columns"]})
        except Exception:
            pass

    def _on_close(self):
        self._save_cols()
        self.destroy()

    def _toggle_full(self, on=None):
        self._full = (not self._full) if on is None else on
        self.attributes("-fullscreen", self._full)

    # ---------- struttura ----------
    def _build(self):
        side = ctk.CTkFrame(self, width=200, corner_radius=0)
        side.pack(side="left", fill="y")
        ctk.CTkLabel(side, text="MediStock", font=("Segoe UI", 24, "bold")).pack(pady=(24, 2))
        self.lbl_amb = ctk.CTkLabel(side, text="", font=("Segoe UI", 12), wraplength=170)
        self.lbl_amb.pack(pady=(0, 20))
        for key, text in [("dash", "Dashboard"), ("mag", "Magazzino"), ("cal", "Calendario"), ("mov", "Movimenti")]:
            ctk.CTkButton(side, text=text, command=lambda k=key: self.show(k)).pack(pady=6, padx=20, fill="x")
        self.lbl_sync = ctk.CTkLabel(side, text="", font=("Segoe UI", 11), wraplength=170, text_color="#16a34a")
        self.lbl_sync.pack(side="bottom", pady=(0, 6))
        ctk.CTkButton(side, text="⚙ Impostazioni", fg_color="#334155", hover_color="#1e293b",
                      command=lambda: self.show("set")).pack(side="bottom", pady=20, padx=20, fill="x")

        self.main = ctk.CTkFrame(self, fg_color="#f8fafc", corner_radius=0)
        self.main.pack(side="right", expand=True, fill="both")
        self.pages = {k: ctk.CTkFrame(self.main, fg_color="transparent") for k in ("dash", "mag", "cal", "mov", "set")}
        self._build_dash()
        self._build_mag()
        self._build_cal()
        self._build_mov()
        self._build_settings()

    def show(self, name):
        for p in self.pages.values():
            p.pack_forget()
        self.pages[name].pack(expand=True, fill="both", padx=20, pady=20)
        name_ = db.get_setting("nome_ambulatorio")
        self.lbl_amb.configure(text=name_ or "Ambulatorio")
        {"dash": self.refresh_dash, "mag": self.refresh_table, "cal": self.refresh_cal,
         "mov": self.refresh_mov}.get(name, lambda: None)()

    def _set_icon(self):
        try:
            self.iconbitmap(resource_path("assets/icon.ico"))
        except Exception:
            pass

    def _poll_sync(self):
        """Il server gira in un altro thread: la UI controlla ogni 2 s se è arrivato qualcosa dal telefono."""
        st = sync.state
        if st["counter"] != self._seen_sync:
            self._seen_sync = st["counter"]
            self.lbl_sync.configure(text=f"Telefono sincronizzato alle {st['last']:%H:%M}\n{st['summary']}")
            for name, page in self.pages.items():
                if page.winfo_ismapped():
                    self.show(name)
        self.after(2000, self._poll_sync)

    # ---------- dashboard ----------
    def _build_dash(self):
        f = self.pages["dash"]
        ctk.CTkLabel(f, text="Dashboard", font=("Segoe UI", 26, "bold")).pack(anchor="w")
        row = ctk.CTkFrame(f, fg_color="transparent")
        row.pack(fill="x", pady=12)
        self.kpi = {}
        for i, (k, color) in enumerate([("Articoli", "#e2e8f0"), ("Scaduti", COLORS["SCADUTO"]),
                                        ("Entro 30 gg", COLORS["<30gg"]), ("Sotto scorta", COLORS["SOTTO SCORTA"])]):
            card = ctk.CTkFrame(row, fg_color=color)
            card.grid(row=0, column=i, padx=8, sticky="ew")
            row.grid_columnconfigure(i, weight=1)
            ctk.CTkLabel(card, text=k, font=("Segoe UI", 13), text_color="#0f172a").pack(pady=(10, 0))
            lbl = ctk.CTkLabel(card, text="0", font=("Segoe UI", 30, "bold"), text_color="#0f172a")
            lbl.pack(pady=(0, 10))
            self.kpi[k] = lbl
        self.alert_box = ctk.CTkTextbox(f, font=("Consolas", 13))
        self.alert_box.pack(fill="both", expand=True, pady=8)

    def refresh_dash(self):
        a, items = get_alerts(), db.get_items()
        self.kpi["Articoli"].configure(text=str(len(items)))
        self.kpi["Scaduti"].configure(text=str(len(a["scaduti"])))
        self.kpi["Entro 30 gg"].configure(text=str(len(a["30gg"])))
        self.kpi["Sotto scorta"].configure(text=str(len(a["sotto_scorta"])))
        titles = {"scaduti": "SCADUTI", "30gg": "IN SCADENZA ENTRO 30 GIORNI",
                  "60gg": "IN SCADENZA ENTRO 60 GIORNI", "sotto_scorta": "SOTTO SCORTA MINIMA"}
        txt = ""
        for k, lst in a.items():
            if lst:
                txt += f"{titles[k]} ({len(lst)})\n"
                for it in lst:
                    txt += (f"  • {it['nome']}  lotto {it['lotto'] or '-'}  qta {it['quantita']}/{it['scorta_minima']}"
                            f"  scad. {db.fmt_date(it['scadenza']) or '-'}\n")
                txt += "\n"
        self.alert_box.configure(state="normal")
        self.alert_box.delete("1.0", "end")
        self.alert_box.insert("1.0", txt or "✅ Nessun allarme: magazzino OK.")
        self.alert_box.configure(state="disabled")

    # ---------- magazzino ----------
    def _build_mag(self):
        f = self.pages["mag"]
        top = ctk.CTkFrame(f, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text="Magazzino", font=("Segoe UI", 26, "bold")).pack(side="left")

        bar = ctk.CTkFrame(f, fg_color="transparent")
        bar.pack(fill="x", pady=10)
        self.search_var = ctk.StringVar()
        e = ctk.CTkEntry(bar, placeholder_text="Cerca nome, lotto, ubicazione", textvariable=self.search_var, width=280)
        e.pack(side="left")
        self.search_var.trace_add("write", lambda *_: self.refresh_table())
        self.cat_var = ctk.StringVar(value="Tutti")
        ctk.CTkOptionMenu(bar, values=["Tutti"] + db.CATEGORIE, variable=self.cat_var,
                          command=lambda _: self.refresh_table()).pack(side="left", padx=10)
        # i tre pulsanti stanno sulla stessa riga di ricerca e filtro «Tutti»
        ctk.CTkButton(bar, text="Stampa", fg_color="#0f766e", hover_color="#115e59", width=90,
                      command=lambda: PrintDialog(self)).pack(side="right")
        ctk.CTkButton(bar, text="Esporta CSV", fg_color="#475569", width=110, command=self.export_csv).pack(side="right", padx=(0, 8))
        ctk.CTkButton(bar, text="Carico / Scarico", width=130, command=self.move_selected).pack(side="right", padx=8)
        ctk.CTkButton(bar, text="+ Nuovo articolo", fg_color="#16a34a", hover_color="#15803d",
                      command=lambda: ItemDialog(self, None, self.refresh_table)).pack(side="right")

        cols = [("nome", "Nome", 260), ("categoria", "Categoria", 140), ("lotto", "Lotto", 100), ("qta", "Qtà", 60),
                ("min", "Min", 60), ("scad", "Scadenza", 100), ("ubic", "Ubicazione", 140), ("stato", "Stato", 160)]
        wrap = ctk.CTkFrame(f)
        wrap.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(wrap, columns=[c[0] for c in cols], show="headings")
        saved = db.get_col_widths("magazzino")
        for key, title, w in cols:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=saved.get(key, w), anchor="center" if key in ("qta", "min", "scad") else "w")
        for flag, color in COLORS.items():
            self.tree.tag_configure(flag, background=color)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<ButtonRelease-1>", lambda e: self._save_cols(), add="+")   # dopo il trascinamento di una colonna
        self.tree.bind("<Double-1>", self._on_row_click)   # doppio clic sul prodotto = modifica
        ttk.Style().configure("Treeview", rowheight=28, font=("Segoe UI", 11))

    def refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        for it in db.get_items(self.search_var.get(), self.cat_var.get()):
            flags = item_status(it)
            tag = flags[0] if flags else ""
            self.tree.insert("", "end", iid=str(it["id"]), tags=(tag,), values=(
                it["nome"], it["categoria"], it["lotto"], it["quantita"], it["scorta_minima"],
                db.fmt_date(it["scadenza"]), it["ubicazione"], ", ".join(flags) or "OK"))

    def _selected_id(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Magazzino", "Seleziona prima un articolo dalla tabella.")
            return None
        return int(sel[0])

    def _on_row_click(self, event):
        if self.tree.identify_region(event.x, event.y) != "cell":
            return   # clic sull'intestazione o sulla barra di scorrimento
        row = self.tree.identify_row(event.y)
        if row:
            self.tree.selection_set(row)
            ItemDialog(self, int(row), self.refresh_table)

    def edit_selected(self):
        i = self._selected_id()
        if i:
            ItemDialog(self, i, self.refresh_table)

    def move_selected(self):
        i = self._selected_id()
        if i:
            MoveDialog(self, i, self.refresh_table)

    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            initialfile="magazzino.csv")
        if path:
            n = export_items_csv(path)
            messagebox.showinfo("Esporta", f"Esportati {n} articoli in\n{path}")

    # ---------- calendario ----------
    def _build_cal(self):
        f = self.pages["cal"]
        t = date.today()
        self.cal_y, self.cal_m, self.cal_sel = t.year, t.month, None
        ctk.CTkLabel(f, text="Calendario scadenze", font=("Segoe UI", 26, "bold")).pack(anchor="w")
        body = ctk.CTkFrame(f, fg_color="transparent")
        body.pack(fill="both", expand=True, pady=10)
        left = ctk.CTkFrame(body)
        left.pack(side="left", fill="y", padx=(0, 16))
        nav = ctk.CTkFrame(left, fg_color="transparent")
        nav.pack(fill="x", padx=10, pady=10)
        ctk.CTkButton(nav, text="<", width=40, fg_color="#475569", command=lambda: self._cal_shift(-1)).pack(side="left")
        ctk.CTkButton(nav, text=">", width=40, fg_color="#475569", command=lambda: self._cal_shift(1)).pack(side="right")
        self.cal_title = ctk.CTkLabel(nav, text="", font=("Segoe UI", 18, "bold"))
        self.cal_title.pack(expand=True)
        self.cal_grid = ctk.CTkFrame(left, fg_color="transparent")
        self.cal_grid.pack(padx=10, pady=(0, 10))
        leg = ctk.CTkFrame(left, fg_color="transparent")
        leg.pack(fill="x", padx=10, pady=(0, 12))
        for text, st in [("Scaduto", "scaduto"), ("Entro 30 gg", "30gg"), ("Oltre 30 gg", "oltre")]:
            ctk.CTkLabel(leg, text=text, fg_color=ST_COLOR[st], text_color="#0f172a", corner_radius=6,
                         width=90).pack(side="left", padx=3)
        right = ctk.CTkFrame(body, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)
        self.cal_list_title = ctk.CTkLabel(right, text="", font=("Segoe UI", 16, "bold"))
        self.cal_list_title.pack(anchor="w")
        self.cal_list = ctk.CTkTextbox(right, font=("Consolas", 13))
        self.cal_list.pack(fill="both", expand=True, pady=6)

    def _cal_shift(self, n):
        self.cal_y, self.cal_m = cal.shift_month(self.cal_y, self.cal_m, n)
        self.cal_sel = None
        self.refresh_cal()

    def _cal_pick(self, day):
        self.cal_sel = None if self.cal_sel == day else day
        self.refresh_cal()

    def refresh_cal(self):
        data = cal.expiries_by_day(self.cal_y, self.cal_m)
        self.cal_title.configure(text=f"{cal.MESI[self.cal_m - 1]} {self.cal_y}")
        build_month_grid(self.cal_grid, self.cal_y, self.cal_m, self._cal_pick,
                         {d: v["status"] for d, v in data.items()}, self.cal_sel)
        if self.cal_sel:
            items = data.get(self.cal_sel, {}).get("items", [])
            self.cal_list_title.configure(text=f"Scadono il {self.cal_sel:02d}/{self.cal_m:02d}/{self.cal_y}")
        else:
            items = [it for d in sorted(data) for it in data[d]["items"]]
            self.cal_list_title.configure(text=f"Scadenze di {cal.MESI[self.cal_m - 1].lower()} ({len(items)})")
        txt = "".join(f"• {it['nome']}  lotto {it['lotto'] or '-'}  qta {it['quantita']}  scad. {db.fmt_date(it['scadenza'])}\n"
                      for it in items) or "Nessuna scadenza."
        self.cal_list.configure(state="normal")
        self.cal_list.delete("1.0", "end")
        self.cal_list.insert("1.0", txt)
        self.cal_list.configure(state="disabled")

    # ---------- movimenti ----------
    def _build_mov(self):
        f = self.pages["mov"]
        ctk.CTkLabel(f, text="Storico movimenti", font=("Segoe UI", 26, "bold")).pack(anchor="w", pady=(0, 10))
        cols = [("data", "Data", 150), ("nome", "Articolo", 280), ("lotto", "Lotto", 100),
                ("delta", "Movimento", 90), ("motivo", "Motivo", 260), ("op", "Operatore", 140)]
        self.mov_tree = ttk.Treeview(f, columns=[c[0] for c in cols], show="headings")
        saved = db.get_col_widths("movimenti")
        for key, title, w in cols:
            self.mov_tree.heading(key, text=title)
            self.mov_tree.column(key, width=saved.get(key, w), anchor="center" if key == "delta" else "w")
        self.mov_tree.bind("<ButtonRelease-1>", lambda e: self._save_cols(), add="+")
        self.mov_tree.pack(fill="both", expand=True)

    def refresh_mov(self):
        self.mov_tree.delete(*self.mov_tree.get_children())
        for m in db.get_movements():
            self.mov_tree.insert("", "end", values=(m["created_at"], m["nome"], m["lotto"],
                                                    f"{m['delta']:+d}", m["motivo"], m["operatore"]))

    # ---------- impostazioni ----------
    def _build_settings(self):
        f = self.pages["set"]
        ctk.CTkLabel(f, text="Impostazioni", font=("Segoe UI", 26, "bold")).pack(anchor="w")
        scroll = ctk.CTkScrollableFrame(f)
        scroll.pack(fill="both", expand=True, pady=10)
        s = db.get_all_settings()
        self.set_vars = {}
        # Ritmo verticale: sezioni = riquadri chiari separati da 16, gruppi di una sezione 16,
        # voci 8, etichetta e campo 2.
        GAP_SECTION, GAP_GROUP, GAP_ITEM, GAP_LABEL, INNER = 16, 16, 8, 2, 16

        first = [True]

        def section(title):
            box = ctk.CTkFrame(scroll, fg_color="#f8fafc", corner_radius=10)
            box.pack(fill="x", padx=6, pady=(4 if first[0] else 0, GAP_SECTION))
            first[0] = False
            ctk.CTkLabel(box, text=title, font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=INNER, pady=(INNER - 2, GAP_ITEM))
            body = ctk.CTkFrame(box, fg_color="transparent")
            body.pack(fill="x", padx=INNER, pady=(0, INNER - GAP_ITEM))
            return body

        def group(parent, title):
            ctk.CTkLabel(parent, text=title, font=("Segoe UI", 13, "bold")).pack(anchor="w", pady=(GAP_GROUP - GAP_ITEM, GAP_ITEM))

        def field(parent, label, key, show=None):
            row = ctk.CTkFrame(parent, fg_color="transparent")
            row.pack(fill="x", pady=(0, GAP_ITEM))
            ctk.CTkLabel(row, text=label, font=("Segoe UI", 12)).pack(anchor="w", pady=(0, GAP_LABEL))
            v = ctk.StringVar(value=s.get(key, ""))
            ctk.CTkEntry(row, textvariable=v, width=420, show=show).pack(anchor="w")
            self.set_vars[key] = v

        def note(parent, text, **kw):
            ctk.CTkLabel(parent, text=text, font=("Segoe UI", 12), justify="left", wraplength=520, **kw).pack(
                anchor="w", pady=(0, GAP_ITEM))

        a = section("Dati ambulatorio")
        for lbl, k in [("Nome ambulatorio", "nome_ambulatorio"), ("Indirizzo", "indirizzo"),
                       ("Telefono", "telefono"), ("Email ambulatorio", "email_ambulatorio")]:
            field(a, lbl, k)

        b = section("Responsabile gestione magazzino")
        field(b, "Nominativo addetto", "responsabile")

        c = section("Alert email")
        group(c, "Destinatari")
        self.chips = ctk.CTkFrame(c, fg_color="transparent", height=1)  # senza height=1 resta alto 200 quando è vuoto
        self.chips.pack(fill="x")
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", pady=(0, GAP_ITEM))
        ctk.CTkLabel(row, text="Aggiungi indirizzo (scrivi e premi Invio)", font=("Segoe UI", 12)).pack(anchor="w", pady=(0, GAP_LABEL))
        er = ctk.CTkFrame(row, fg_color="transparent", height=1)
        er.pack(anchor="w")
        self.email_entry = ctk.CTkEntry(er, placeholder_text="es. responsabile@ambulatorio.it", width=420)
        self.email_entry.pack(side="left")
        ctk.CTkButton(er, text="Aggiungi", width=90, command=self._add_email).pack(side="left", padx=(8, 0))
        self.email_entry.bind("<Return>", lambda e: self._add_email())
        self.emails = db.get_alert_emails()
        self._render_chips()
        group(c, "Account di invio")
        note(c, "Scegli il tuo gestore di posta: server e porta si impostano da soli. "
                "Ti servono solo l'indirizzo email e la password.")
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x", pady=(0, GAP_ITEM))
        ctk.CTkLabel(row, text="Gestore di posta", font=("Segoe UI", 12)).pack(anchor="w", pady=(0, GAP_LABEL))
        cur = providers.current(s.get("smtp_host", ""), s.get("smtp_port", ""))
        if cur == providers.CUSTOM and not s.get("smtp_host"):
            cur = providers.guess_from_email(s.get("smtp_user", ""))
        self.prov_var = ctk.StringVar(value=cur)
        ctk.CTkOptionMenu(row, variable=self.prov_var, values=list(providers.PROVIDERS), width=420,
                          command=self._on_provider).pack(anchor="w")
        self.prov_note = ctk.CTkLabel(c, text="", font=("Segoe UI", 12), justify="left", wraplength=520,
                                      text_color="#475569")
        self.prov_note.pack(anchor="w", pady=(0, GAP_ITEM))
        field(c, "Indirizzo email (nome utente)", "smtp_user")
        field(c, "Password (Gmail/Yahoo/iCloud: password per le app)", "smtp_pass", show="•")
        self.adv = ctk.CTkFrame(c, fg_color="transparent", height=1)
        field(self.adv, "Server SMTP (host)", "smtp_host")
        field(self.adv, "Porta (465 SSL, 587 STARTTLS)", "smtp_port")
        field(self.adv, "Mittente (vuoto = indirizzo email)", "smtp_from")
        self.test_btn = ctk.CTkButton(c, text="Invia email di prova", fg_color="#475569", command=self._test_email)
        self.test_btn.pack(anchor="w", pady=(GAP_ITEM, GAP_ITEM))
        self._on_provider(cur, keep=True)

        e = section("Sincronizzazione con il telefono")
        note(e, "Sul telefono (stesso Wi-Fi del PC) apri MediStock > Impostazioni e premi \"Scansiona il QR code del PC\": "
                "inquadra il codice qui sotto e il collegamento si fa da solo, senza scrivere nulla.")
        self.lbl_qr = ctk.CTkLabel(e, text="")
        self.lbl_qr.pack(anchor="w", pady=(0, GAP_ITEM))
        note(e, "Solo se il QR non funziona, inserisci a mano questi due dati sul telefono:")
        self.lbl_addr = ctk.CTkLabel(e, text="", font=("Consolas", 16, "bold"), justify="left")
        self.lbl_addr.pack(anchor="w", pady=(0, GAP_ITEM))
        self._show_pairing()
        ctk.CTkButton(e, text="Genera nuovo codice", fg_color="#475569", width=160,
                      command=self._new_code).pack(anchor="w", pady=(0, GAP_ITEM))
        note(e, "Alla prima apertura Windows può chiedere di consentire MediStock sulle reti private: "
                "scegli \"Consenti\".")

        u = section("Ubicazioni")
        note(u, "Elenco dei posti dove tieni i prodotti (es. ARMADIO A, FRIGORIFERO). Nella scheda di un articolo "
                "l'ubicazione si sceglie da un menu a tendina con queste voci.")
        ur = ctk.CTkFrame(u, fg_color="transparent", height=1)
        ur.pack(anchor="w", pady=(0, GAP_ITEM))
        self.ubic_entry = ctk.CTkEntry(ur, placeholder_text="es. ARMADIO A - RIPIANO 2", width=420)
        self.ubic_entry.pack(side="left")
        ctk.CTkButton(ur, text="Aggiungi", width=90, command=self._add_ubic).pack(side="left", padx=(8, 0))
        self.ubic_entry.bind("<Return>", lambda e: self._add_ubic())
        self.ubic_chips = ctk.CTkFrame(u, fg_color="transparent", height=1)
        self.ubic_chips.pack(fill="x")
        self._render_ubic()

        g_ = section("Archivio farmaci AIFA")
        self.lbl_aifa = ctk.CTkLabel(g_, text="", font=("Segoe UI", 12), justify="left", wraplength=520)
        self.lbl_aifa.pack(anchor="w", pady=(0, GAP_ITEM))
        self._show_aifa()
        note(g_, "Dal codice del bollino il nome del farmaco si compila da solo. Per aggiornare l'elenco scarica "
                 "«Confezioni» da aifa.gov.it > Open data (file CSV, anche compresso in .zip) e importalo qui.")
        ctk.CTkButton(g_, text="Importa file AIFA...", fg_color="#475569", command=self._import_aifa).pack(anchor="w", pady=(0, GAP_ITEM))

        d = section("Sistema")
        note(d, f"Versione {__version__}\nDati salvati in: {db.db_path()}")
        ctk.CTkButton(f, text="💾 Salva impostazioni", fg_color="#2563eb", command=self._save_settings).pack(anchor="e")

    def _show_aifa(self):
        n = aifa.count()
        self.lbl_aifa.configure(text=f"{n:,} confezioni in archivio".replace(",", ".") +
                                " (fonte: AIFA, open data CC-BY 4.0)" if n else "Archivio non disponibile")

    def _import_aifa(self):
        path = filedialog.askopenfilename(title="File AIFA «Confezioni»",
                                          filetypes=[("CSV o ZIP", "*.csv *.zip *.gz"), ("Tutti i file", "*.*")])
        if not path:
            return
        try:
            if path.lower().endswith(".zip"):
                import tempfile
                import zipfile
                with zipfile.ZipFile(path) as z, tempfile.TemporaryDirectory() as tmp:
                    name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
                    n = aifa.import_csv(z.extract(name, tmp))
            else:
                n = aifa.import_csv(path)
        except Exception as e:
            messagebox.showerror("AIFA", f"Importazione non riuscita: {e}")
            return
        self._show_aifa()
        messagebox.showinfo("AIFA", f"Importate {n} confezioni.")

    def _on_provider(self, name, keep=False):
        host, port, hint = providers.get(name)
        if name != providers.CUSTOM and not keep:
            self.set_vars["smtp_host"].set(host)
            self.set_vars["smtp_port"].set(str(port))
        self.prov_note.configure(text=hint)
        if name == providers.CUSTOM:
            self.adv.pack(fill="x", before=self.test_btn)
        else:
            self.adv.pack_forget()

    def _show_pairing(self):
        try:
            img = pairing.qr_image(pairing.pairing_uri())
            self._qr_img = ctk.CTkImage(light_image=img, size=(220, 220))
            self.lbl_qr.configure(image=self._qr_img, text="")
        except Exception as ex:  # pacchetto qrcode assente: resta il codice scritto
            self.lbl_qr.configure(image="", text=f"QR non disponibile ({type(ex).__name__}: {ex})")
        err = sync.state["error"]
        self.lbl_addr.configure(text=(f"Indirizzo: {sync.pc_address()}\nCodice:    {db.get_setting('sync_token')}"
                                      + (f"\n⚠ {err}" if err else "")))

    def _new_code(self):
        db.set_setting("sync_token", db.new_token())
        self._show_pairing()
        messagebox.showinfo("Sincronizzazione", "Nuovo codice generato: il telefono dovrà inserire quello nuovo.")

    def _add_email(self, quiet=False):
        m = self.email_entry.get().strip()
        if not m:
            return
        if "@" not in m or "." not in m.split("@")[-1]:
            if not quiet:
                messagebox.showwarning("Email", "Indirizzo email non valido")
            return
        if m not in self.emails:
            self.emails.append(m)
        self.email_entry.delete(0, "end")
        self._render_chips()

    def _add_ubic(self):
        v = self.ubic_entry.get().strip().upper()
        if v:
            db.set_ubicazioni(db.get_ubicazioni() + [v])   # si salva subito
        self.ubic_entry.delete(0, "end")
        self._render_ubic()

    def _render_ubic(self):
        for w in self.ubic_chips.winfo_children():
            w.destroy()
        for m in db.get_ubicazioni():
            r = ctk.CTkFrame(self.ubic_chips)
            r.pack(fill="x", pady=(0, 4))
            ctk.CTkLabel(r, text=m).pack(side="left", padx=8)
            ctk.CTkButton(r, text="✕", width=30, fg_color="#ef4444", hover_color="#dc2626",
                          command=lambda x=m: (db.set_ubicazioni([u for u in db.get_ubicazioni() if u != x]),
                                               self._render_ubic())).pack(side="right", padx=4, pady=2)

    def _render_chips(self):
        for w in self.chips.winfo_children():
            w.destroy()
        for m in self.emails:
            r = ctk.CTkFrame(self.chips)
            r.pack(fill="x", pady=(0, 4))
            ctk.CTkLabel(r, text=m).pack(side="left", padx=8)
            ctk.CTkButton(r, text="✕", width=30, fg_color="#ef4444", hover_color="#dc2626",
                          command=lambda x=m: (self.emails.remove(x), self._render_chips())).pack(side="right", padx=4, pady=2)

    def _save_settings(self, quiet=False):
        self._add_email(quiet=True)   # un indirizzo scritto ma non confermato non va perso
        for k, v in self.set_vars.items():
            db.set_setting(k, v.get().strip())
        db.set_alert_emails(self.emails)
        self.lbl_amb.configure(text=self.set_vars["nome_ambulatorio"].get() or "Ambulatorio")
        if not quiet:
            messagebox.showinfo("Salvato", "Impostazioni salvate")

    def _test_email(self):
        self._save_settings(quiet=True)
        ok, msg = send_alerts(test=True)
        (messagebox.showinfo if ok else messagebox.showerror)("Email", msg)


def build_month_grid(parent, year, month, on_day, marks=None, selected=None):
    """Disegna il mese (lunedì primo) in 'parent'. marks = {giorno: stato}."""
    marks = marks or {}
    for w in parent.winfo_children():
        w.destroy()
    for c, name in enumerate(cal.GIORNI):
        ctk.CTkLabel(parent, text=name, width=52, text_color="#64748b").grid(row=0, column=c, padx=2, pady=2)
    today = date.today()
    for r, week in enumerate(cal.month_weeks(year, month), start=1):
        for c, d in enumerate(week):
            if not d:
                continue
            bold = (year, month, d) == (today.year, today.month, today.day) or d in marks
            bg = "#0f172a" if d == selected else ST_COLOR.get(marks.get(d), "#ffffff")
            fg = "#ffffff" if d == selected else "#0f172a"
            ctk.CTkButton(parent, text=str(d), width=52, height=40, fg_color=bg, hover_color="#cbd5e1",
                          text_color=fg, border_width=1, border_color="#e2e8f0",
                          font=("Segoe UI", 14, "bold" if bold else "normal"),
                          command=lambda d=d: on_day(d)).grid(row=r, column=c, padx=2, pady=2)


class DatePicker(ctk.CTkToplevel):
    """Finestra con calendario e scorciatoie. on_pick riceve mese e anno (mm/aaaa)."""

    def __init__(self, parent, initial_iso, on_pick):
        super().__init__(parent)
        self.title("Scegli la scadenza")
        self.transient(parent)
        self.on_pick = on_pick
        try:
            start = date.fromisoformat(initial_iso) if initial_iso else date.today()
        except ValueError:
            start = date.today()
        self.y, self.m = start.year, start.month
        nav = ctk.CTkFrame(self, fg_color="transparent")
        nav.pack(fill="x", padx=12, pady=(12, 4))
        ctk.CTkButton(nav, text="<", width=40, fg_color="#475569", command=lambda: self._shift(-1)).pack(side="left")
        ctk.CTkButton(nav, text=">", width=40, fg_color="#475569", command=lambda: self._shift(1)).pack(side="right")
        self.title_lbl = ctk.CTkLabel(nav, text="", font=("Segoe UI", 16, "bold"))
        self.title_lbl.pack(expand=True)
        self.grid_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.grid_frame.pack(padx=12, pady=4)
        chips = ctk.CTkFrame(self, fg_color="transparent")
        chips.pack(pady=(4, 12))
        for text, n in cal.SCORCIATOIE:
            ctk.CTkButton(chips, text=text, width=80, fg_color="#7c3aed",
                          command=lambda n=n: self._choose(cal.add_months(date.today(), n))).pack(side="left", padx=3)
        ctk.CTkButton(self, text="Fine del mese mostrato", fg_color="#475569",
                      command=lambda: self._choose(cal.end_of_month(self.y, self.m))).pack(pady=(0, 12))
        self._draw()
        self.after(150, self.grab_set)

    def _shift(self, n):
        self.y, self.m = cal.shift_month(self.y, self.m, n)
        self._draw()

    def _draw(self):
        self.title_lbl.configure(text=f"{cal.MESI[self.m - 1]} {self.y}")
        build_month_grid(self.grid_frame, self.y, self.m, lambda d: self._choose(date(self.y, self.m, d)))

    def _choose(self, d):
        self.on_pick(d.strftime("%m/%Y"))
        self.destroy()


class _Dialog(ctk.CTkToplevel):
    def __init__(self, parent, title, size):
        super().__init__(parent)
        self.title(title)
        w, h = (int(x) for x in size.split("x"))
        h = min(h, self.winfo_screenheight() - 120)   # mai più alta dello schermo
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        self.geometry(f"{w}x{h}+{x}+20")
        self.transient(parent)
        self.after(150, self.grab_set)

    def row(self, label, var, values=None):
        ctk.CTkLabel(self, text=label).pack(anchor="w", padx=30, pady=(4, 0))
        w = (ctk.CTkOptionMenu(self, values=values, variable=var, width=340) if values
             else ctk.CTkEntry(self, textvariable=var, width=340))
        w.pack(padx=30)


class ItemDialog(_Dialog):
    def row_date(self, label, var):
        ctk.CTkLabel(self, text=label).pack(anchor="w", padx=30, pady=(4, 0))
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(padx=30, anchor="w")
        ctk.CTkEntry(r, textvariable=var, width=250, placeholder_text="es. 03/2027").pack(side="left")
        ctk.CTkButton(r, text="Calendario", width=82, fg_color="#7c3aed",
                      command=lambda: DatePicker(self, db.parse_date_safe(var.get()), var.set)).pack(side="left", padx=(8, 0))

    FIELDS = [("Nome *", "nome"), ("Categoria", "categoria"), ("Lotto", "lotto"), ("Quantità", "quantita"),
              ("Scorta minima", "scorta_minima"), ("Scadenza (mm/aaaa)", "scadenza"),
              ("Ubicazione", "ubicazione"),
              ("Codice a barre (anche più codici separati da |)", "barcode"), ("Note", "note")]

    def __init__(self, parent, item_id, on_save):
        super().__init__(parent, "Modifica articolo" if item_id else "Nuovo articolo", "440x640")
        self.item_id, self.on_save = item_id, on_save
        it = db.get_item(item_id) if item_id else {"categoria": "Farmaco", "quantita": 0, "scorta_minima": 5}
        self.vars = {}
        for label, key in self.FIELDS:
            val = it.get(key) or ""
            if key == "scadenza":
                val = db.fmt_date(val)
            v = ctk.StringVar(value=str(val) if (val or key != "ubicazione") else "(nessuna)")
            self.vars[key] = v
            if key in ("nome", "lotto"):   # sempre in maiuscolo
                v.trace_add("write", lambda *_, v=v: v.get() == v.get().upper() or v.set(v.get().upper()))
            if key == "scadenza":
                self.row_date(label, v)
            else:
                self.row(label, v, db.CATEGORIE if key == "categoria" else
                         (self._ubic_values(v.get()) if key == "ubicazione" else None))
            if key == "barcode":   # lettore USB / digitazione: al termine si cerca il farmaco nell'elenco AIFA
                self.bc_entry = self.winfo_children()[-1]
                self.bc_entry.bind("<Return>", lambda e: self._lookup_barcode())
                self.bc_entry.bind("<FocusOut>", lambda e: self._lookup_barcode())
        # tutti i pulsanti sulla stessa riga, così la finestra resta interamente visibile
        bt = ctk.CTkFrame(self, fg_color="transparent", height=1)
        bt.pack(pady=(14, 10))
        ctk.CTkButton(bt, text="Salva", width=100, command=self.save).pack(side="left", padx=4)
        if item_id:
            ctk.CTkButton(bt, text="Carico / Scarico", width=120, fg_color="#475569",
                          command=lambda: MoveDialog(parent, item_id, self._after_move)).pack(side="left", padx=4)
            ctk.CTkButton(bt, text="Elimina", width=90, fg_color="#ef4444", hover_color="#dc2626",
                          command=self.delete).pack(side="left", padx=4)

    @staticmethod
    def _ubic_values(current):
        """Voci del menu a tendina: «nessuna», quelle impostate e, se diversa, quella già salvata sull'articolo."""
        voci = db.get_ubicazioni()
        if current and current != "(nessuna)" and current not in voci:
            voci = [current] + voci
        return ["(nessuna)"] + voci

    def _lookup_barcode(self):
        if self.vars["nome"].get().strip():
            return
        for code in self.vars["barcode"].get().replace(";", "|").split("|"):
            med = aifa.lookup(code)
            if med:
                self.vars["nome"].set(med["titolo"])
                return

    def _after_move(self):
        self.on_save()
        self.destroy()

    def save(self):
        v = {k: x.get() for k, x in self.vars.items()}
        if v.get("ubicazione") == "(nessuna)":
            v["ubicazione"] = ""
        try:
            if self.item_id:
                db.update_item(self.item_id, **v)
            else:
                db.add_item(**v)
        except ValueError as e:
            messagebox.showerror("Errore", str(e), parent=self)
            return
        self.on_save()
        self.destroy()

    def delete(self):
        if messagebox.askyesno("Elimina", "Eliminare definitivamente l'articolo e il suo storico?", parent=self):
            db.delete_item(self.item_id)
            self.on_save()
            self.destroy()


class MoveDialog(_Dialog):
    def __init__(self, parent, item_id, on_save):
        super().__init__(parent, "Carico / Scarico", "420x420")
        self.item_id, self.on_save = item_id, on_save
        it = db.get_item(item_id)
        ctk.CTkLabel(self, text=f"{it['nome']}\nGiacenza attuale: {it['quantita']}",
                     font=("Segoe UI", 15, "bold")).pack(pady=14)
        self.tipo = ctk.StringVar(value="Scarico")
        sel = ctk.CTkFrame(self, fg_color="transparent", height=1)
        sel.pack()
        self._tb = {}
        for nome in ("Carico", "Scarico"):   # due pulsanti separati (il controllo segmentato mostrava una linea verticale)
            b = ctk.CTkButton(sel, text=nome, width=110, command=lambda n=nome: self._set_tipo(n))
            b.pack(side="left", padx=4)
            self._tb[nome] = b
        self._set_tipo("Scarico")
        self.qta, self.motivo, self.op = ctk.StringVar(value="1"), ctk.StringVar(), ctk.StringVar(value=db.get_setting("responsabile"))
        self.row("Quantità", self.qta)
        self.row("Motivo (es. consegna fornitore, uso ambulatorio)", self.motivo)
        self.row("Operatore", self.op)
        ctk.CTkButton(self, text="Registra", command=self.save).pack(pady=20)

    def _set_tipo(self, nome):
        self.tipo.set(nome)
        for n, b in self._tb.items():
            on = n == nome
            b.configure(fg_color="#2563eb" if on else "#cbd5e1", hover_color="#1d4ed8" if on else "#94a3b8",
                        text_color="#ffffff" if on else "#0f172a")

    def save(self):
        try:
            q = int(self.qta.get())
            if q <= 0:
                raise ValueError("Inserisci una quantità maggiore di zero")
            db.move_stock(self.item_id, q if self.tipo.get() == "Carico" else -q, self.motivo.get(), self.op.get())
        except ValueError as e:
            messagebox.showerror("Errore", str(e), parent=self)
            return
        self.on_save()
        self.destroy()


class PrintDialog(_Dialog):
    """Scelta di cosa stampare (elenco con caselle da spuntare) e creazione del PDF."""
    def __init__(self, parent):
        super().__init__(parent, "Stampa", "440x400")
        ctk.CTkLabel(self, text="Cosa vuoi stampare?", font=("Segoe UI", 16, "bold")).pack(anchor="w", padx=30, pady=(20, 8))
        self.checks = {}
        desc = {"giacenza": "Giacenza completa\nTutti gli articoli con quantità, scadenza e ubicazione",
                "in_uso": "In uso nel mese corrente\nProdotti segnati «in uso» dal primo del mese",
                "rinnova": "Rinnova scorta\nMateriale mancante per raggiungere la scorta minima"}
        for key in report.SEZIONI:
            v = ctk.BooleanVar(value=key == "giacenza")
            ctk.CTkCheckBox(self, text=desc[key], variable=v, font=("Segoe UI", 13)).pack(anchor="w", padx=30, pady=8)
            self.checks[key] = v
        ctk.CTkLabel(self, text="Il PDF finisce con lo spazio per data e firma.", font=("Segoe UI", 12),
                     text_color="#475569").pack(anchor="w", padx=30, pady=(8, 0))
        bt = ctk.CTkFrame(self, fg_color="transparent", height=1)
        bt.pack(pady=18)
        ctk.CTkButton(bt, text="Crea PDF", width=120, command=self.crea).pack(side="left", padx=4)
        ctk.CTkButton(bt, text="Annulla", width=100, fg_color="#94a3b8", command=self.destroy).pack(side="left", padx=4)

    def crea(self):
        scelte = [k for k, v in self.checks.items() if v.get()]
        if not scelte:
            messagebox.showwarning("Stampa", "Spunta almeno una voce.", parent=self)
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
                                            initialfile=f"stampa-magazzino-{date.today():%Y-%m-%d}.pdf")
        if not path:
            return
        try:
            report.build_pdf(path, scelte)
        except Exception as e:
            messagebox.showerror("Stampa", f"PDF non creato: {e}", parent=self)
            return
        self.destroy()
        try:
            os.startfile(path)   # si apre nel lettore PDF predefinito, da dove si stampa
        except Exception:
            messagebox.showinfo("Stampa", f"PDF creato:\n{path}")
