
import customtkinter as ctk
from tkinter import ttk, messagebox
import json
from datetime import date
from .database import init_db, get_items, add_item, update_item, delete_item, get_all_settings, set_setting, get_alerts
from .email_alerts import send_alerts

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("MediStock - Gestione Magazzino Ambulatorio v1.0.0")
        self.geometry("1250x750")
        init_db()
        self.create_layout()

    def create_layout(self):
        # sidebar
        self.sidebar = ctk.CTkFrame(self, width=200, corner_radius=0)
        self.sidebar.pack(side="left", fill="y")
        ctk.CTkLabel(self.sidebar, text="MediStock", font=("Inter",22,"bold")).pack(pady=20)
        ctk.CTkLabel(self.sidebar, text="Ambulatorio", font=("Inter",12)).pack()
        self.btn_dash = ctk.CTkButton(self.sidebar, text="Dashboard", command=lambda: self.show_page("dash"))
        self.btn_dash.pack(pady=10, padx=20, fill="x")
        self.btn_mag = ctk.CTkButton(self.sidebar, text="Magazzino", command=lambda: self.show_page("mag"))
        self.btn_mag.pack(pady=5, padx=20, fill="x")
        self.btn_set = ctk.CTkButton(self.sidebar, text="⚙ Impostazioni", fg_color="#334155", command=lambda: self.show_page("set"))
        self.btn_set.pack(side="bottom", pady=20, padx=20, fill="x")

        self.main = ctk.CTkFrame(self, fg_color="#f8fafc")
        self.main.pack(side="right", expand=True, fill="both")

        self.pages = {}
        self.pages["dash"] = ctk.CTkFrame(self.main)
        self.pages["mag"] = ctk.CTkFrame(self.main)
        self.pages["set"] = ctk.CTkFrame(self.main)

        self.build_dashboard()
        self.build_magazzino()
        self.build_settings()

        self.show_page("dash")

    def show_page(self, name):
        for p in self.pages.values():
            p.pack_forget()
        self.pages[name].pack(expand=True, fill="both", padx=20, pady=20)
        if name=="dash":
            self.refresh_dash()
        if name=="mag":
            self.refresh_table()

    def build_dashboard(self):
        f = self.pages["dash"]
        ctk.CTkLabel(f, text="Dashboard", font=("Inter",24,"bold")).pack(anchor="w", pady=10)
        self.kpi_frame = ctk.CTkFrame(f)
        self.kpi_frame.pack(fill="x", pady=10)
        self.kpi_labels = {}
        for i, k in enumerate(["Totale","Scaduti","<30gg","Sotto scorta"]):
            card = ctk.CTkFrame(self.kpi_frame)
            card.grid(row=0, column=i, padx=10, pady=10, sticky="ew")
            ctk.CTkLabel(card, text=k, font=("Inter",12)).pack()
            lbl = ctk.CTkLabel(card, text="0", font=("Inter",24,"bold"))
            lbl.pack()
            self.kpi_labels[k]=lbl
        self.alert_text = ctk.CTkTextbox(f, height=350)
        self.alert_text.pack(fill="both", expand=True, pady=10)

    def refresh_dash(self):
        alerts = get_alerts()
        items = get_items()
        self.kpi_labels["Totale"].configure(text=str(len(items)))
        self.kpi_labels["Scaduti"].configure(text=str(len(alerts["scaduti"])))
        self.kpi_labels["<30gg"].configure(text=str(len(alerts["30gg"])))
        self.kpi_labels["Sotto scorta"].configure(text=str(len(alerts["sotto_scorta"])))
        txt = ""
        for cat, lst in alerts.items():
            txt+= f"\n{cat.upper()} ({len(lst)}):\n"
            for it in lst[:10]:
                txt+= f"  - {it['nome']} | Lotto {it['lotto']} | Qta {it['quantita']} | Scad {it['scadenza']}\n"
        self.alert_text.delete("1.0","end")
        self.alert_text.insert("1.0", txt)

    def build_magazzino(self):
        f = self.pages["mag"]
        top = ctk.CTkFrame(f)
        top.pack(fill="x", pady=5)
        ctk.CTkLabel(top, text="Magazzino", font=("Inter",20,"bold")).pack(side="left", padx=10)
        self.search_var = ctk.StringVar()
        ctk.CTkEntry(top, placeholder_text="Cerca nome/lotto", textvariable=self.search_var, width=200).pack(side="left", padx=10)
        self.cat_var = ctk.StringVar(value="Tutti")
        ctk.CTkOptionMenu(top, values=["Tutti","Farmaco","Materiale Sanitario","Disinfettante","Altro"], variable=self.cat_var).pack(side="left", padx=10)
        ctk.CTkButton(top, text="Cerca", width=80, command=self.refresh_table).pack(side="left", padx=5)
        ctk.CTkButton(top, text="+ Aggiungi", fg_color="#16a34a", command=self.open_add_dialog).pack(side="right", padx=10)

        self.tree_frame = ctk.CTkFrame(f)
        self.tree_frame.pack(fill="both", expand=True, pady=10)
        columns = ("id","nome","categoria","lotto","qta","min","scadenza","stato")
        self.tree = ttk.Treeview(self.tree_frame, columns=columns, show="headings", height=20)
        for col in columns:
            self.tree.heading(col, text=col)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self.on_edit)

    def refresh_table(self):
        for i in self.tree.get_children():
            self.tree.delete(i)
        items = get_items(self.search_var.get(), self.cat_var.get())
        from datetime import date
        oggi = date.today()
        for it in items:
            stato="OK"
            try:
                sc = date.fromisoformat(it["scadenza"]) if it["scadenza"] else None
                if sc:
                    delta=(sc-oggi).days
                    if delta<0: stato="SCADUTO"
                    elif delta<=30: stato="IN SCADENZA"
                if it["quantita"]<=it["scorta_minima"]:
                    stato+= " + SOTTO SCORTA"
            except: pass
            self.tree.insert("", "end", values=(it["id"],it["nome"],it["categoria"],it["lotto"],it["quantita"],it["scorta_minima"],it["scadenza"],stato))

    def open_add_dialog(self):
        AddDialog(self, self.refresh_table)

    def on_edit(self, e):
        sel = self.tree.selection()
        if not sel: return
        vals = self.tree.item(sel[0])["values"]
        EditDialog(self, vals, self.refresh_table)

    def build_settings(self):
        f = self.pages["set"]
        ctk.CTkLabel(f, text="Impostazioni", font=("Inter",22,"bold")).pack(anchor="w")
        scroll = ctk.CTkScrollableFrame(f, height=600)
        scroll.pack(fill="both", expand=True, pady=10)

        self.set_vars = {}
        settings = get_all_settings()

        def add_field(parent, label, key):
            ctk.CTkLabel(parent, text=label).pack(anchor="w", pady=(10,0))
            var = ctk.StringVar(value=settings.get(key,""))
            ctk.CTkEntry(parent, textvariable=var, width=400).pack(anchor="w")
            self.set_vars[key]=var

        sec1 = ctk.CTkFrame(scroll)
        sec1.pack(fill="x", pady=10, padx=10)
        ctk.CTkLabel(sec1, text="Dati Ambulatorio", font=("Inter",16,"bold")).pack(anchor="w")
        add_field(sec1, "Nome Ambulatorio", "nome_ambulatorio")
        add_field(sec1, "Indirizzo", "indirizzo")
        add_field(sec1, "Telefono", "telefono")
        add_field(sec1, "Email Ambulatorio", "email_ambulatorio")

        sec2 = ctk.CTkFrame(scroll)
        sec2.pack(fill="x", pady=10, padx=10)
        ctk.CTkLabel(sec2, text="Responsabile Gestione", font=("Inter",16,"bold")).pack(anchor="w")
        add_field(sec2, "Nominativo addetto", "responsabile")

        sec3 = ctk.CTkFrame(scroll)
        sec3.pack(fill="x", pady=10, padx=10)
        ctk.CTkLabel(sec3, text="Alert Email", font=("Inter",16,"bold")).pack(anchor="w")
        ctk.CTkLabel(sec3, text="Email destinatari (premi Invio per aggiungere)").pack(anchor="w")
        self.email_list_frame = ctk.CTkFrame(sec3)
        self.email_list_frame.pack(fill="x", pady=5)
        self.email_entry = ctk.CTkEntry(sec3, placeholder_text="es. responsabile@ambulatorio.it")
        self.email_entry.pack(fill="x", pady=5)
        self.email_entry.bind("<Return>", self.add_email_chip)
        self.emails = []
        try:
            self.emails = json.loads(settings.get("alert_emails","[]"))
        except: pass
        self.render_email_chips()

        add_field(sec3, "SMTP Host (es. smtp.gmail.com)", "smtp_host")
        add_field(sec3, "SMTP Port", "smtp_port")
        add_field(sec3, "SMTP User", "smtp_user")
        add_field(sec3, "SMTP Password", "smtp_pass")
        add_field(sec3, "SMTP From", "smtp_from")

        sec4 = ctk.CTkFrame(scroll)
        sec4.pack(fill="x", pady=10, padx=10)
        ctk.CTkLabel(sec4, text="Sistema", font=("Inter",16,"bold")).pack(anchor="w")
        ctk.CTkLabel(sec4, text=f"Versione: v1.0.0 - Windows EXE / Android APK").pack(anchor="w")
        ctk.CTkButton(sec4, text="Test Invio Email", command=self.test_email).pack(pady=10, anchor="w")
        ctk.CTkButton(sec4, text="💾 Salva Impostazioni", fg_color="#2563eb", command=self.save_settings).pack(pady=10)

    def add_email_chip(self, e=None):
        mail = self.email_entry.get().strip()
        if mail and mail not in self.emails:
            self.emails.append(mail)
            self.email_entry.delete(0,"end")
            self.render_email_chips()

    def render_email_chips(self):
        for w in self.email_list_frame.winfo_children():
            w.destroy()
        for mail in self.emails:
            row = ctk.CTkFrame(self.email_list_frame)
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=mail).pack(side="left", padx=5)
            ctk.CTkButton(row, text="X", width=30, fg_color="#ef4444", command=lambda m=mail: self.remove_email(m)).pack(side="right")

    def remove_email(self, mail):
        self.emails.remove(mail)
        self.render_email_chips()

    def save_settings(self):
        for k,v in self.set_vars.items():
            set_setting(k, v.get())
        set_setting("alert_emails", json.dumps(self.emails))
        messagebox.showinfo("Salvato","Impostazioni salvate con successo")

    def test_email(self):
        self.save_settings()
        ok, msg = send_alerts(smtp_test=True)
        if ok:
            messagebox.showinfo("Email", msg)
        else:
            messagebox.showerror("Email", msg)

class AddDialog(ctk.CTkToplevel):
    def __init__(self, parent, on_save):
        super().__init__(parent)
        self.on_save=on_save
        self.title("Aggiungi articolo")
        self.geometry("400x500")
        self.vars={}
        for label,key in [("Nome","nome"),("Categoria","categoria"),("Lotto","lotto"),("Quantità","quantita"),("Scorta minima","scorta_minima"),("Scadenza YYYY-MM-DD","scadenza"),("Note","note")]:
            ctk.CTkLabel(self, text=label).pack(pady=2)
            var=ctk.StringVar()
            if key=="categoria":
                ctk.CTkOptionMenu(self, values=["Farmaco","Materiale Sanitario","Disinfettante","Altro"], variable=var).pack()
            else:
                ctk.CTkEntry(self, textvariable=var).pack()
            self.vars[key]=var
        ctk.CTkButton(self, text="Salva", command=self.save).pack(pady=20)
    def save(self):
        try:
            add_item(self.vars["nome"].get(), self.vars["categoria"].get() or "Farmaco", self.vars["lotto"].get(), int(self.vars["quantita"].get() or 0), int(self.vars["scorta_minima"].get() or 5), self.vars["scadenza"].get(), self.vars["note"].get())
            self.on_save()
            self.destroy()
        except Exception as e:
            messagebox.showerror("Errore", str(e))

class EditDialog(ctk.CTkToplevel):
    def __init__(self, parent, values, on_save):
        super().__init__(parent)
        self.id=values[0]
        self.on_save=on_save
        self.title(f"Modifica {values[1]}")
        self.geometry("400x550")
        # preload current
        from .database import get_conn
        conn=get_conn()
        row=conn.execute("SELECT * FROM items WHERE id=?", (self.id,)).fetchone()
        conn.close()
        self.vars={}
        for label,key in [("Nome","nome"),("Categoria","categoria"),("Lotto","lotto"),("Quantità","quantita"),("Scorta minima","scorta_minima"),("Scadenza YYYY-MM-DD","scadenza"),("Note","note")]:
            ctk.CTkLabel(self, text=label).pack(pady=2)
            var=ctk.StringVar(value=str(row[key] or ""))
            ctk.CTkEntry(self, textvariable=var).pack()
            self.vars[key]=var
        ctk.CTkButton(self, text="Aggiorna", command=self.save).pack(pady=10)
        ctk.CTkButton(self, text="Elimina", fg_color="#ef4444", command=self.delete).pack(pady=5)
    def save(self):
        update_item(self.id, nome=self.vars["nome"].get(), categoria=self.vars["categoria"].get(), lotto=self.vars["lotto"].get(), quantita=int(self.vars["quantita"].get() or 0), scorta_minima=int(self.vars["scorta_minima"].get() or 5), scadenza=self.vars["scadenza"].get(), note=self.vars["note"].get())
        self.on_save()
        self.destroy()
    def delete(self):
        delete_item(self.id)
        self.on_save()
        self.destroy()

if __name__=="__main__":
    app=App()
    app.mainloop()
