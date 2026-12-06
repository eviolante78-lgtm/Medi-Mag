
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.uix.gridlayout import GridLayout
import json, os, sys
# add parent to path
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
from database import init_db, get_items, add_item, get_alerts, get_all_settings, set_setting
from email_alerts import send_alerts
from datetime import date

class MediStockAndroidApp(App):
    def build(self):
        init_db()
        self.title="MediStock"
        root=BoxLayout(orientation="vertical")
        self.status=Label(text="MediStock - Dashboard", size_hint_y=0.1)
        root.add_widget(self.status)

        self.scroll=ScrollView()
        self.grid=GridLayout(cols=1, size_hint_y=None, spacing=10, padding=10)
        self.grid.bind(minimum_height=self.grid.setter('height'))
        self.scroll.add_widget(self.grid)
        root.add_widget(self.scroll)

        btn_box=BoxLayout(size_hint_y=0.15, spacing=5)
        btn_box.add_widget(Button(text="Dashboard", on_press=lambda x: self.show_dashboard()))
        btn_box.add_widget(Button(text="Magazzino", on_press=lambda x: self.show_magazzino()))
        btn_box.add_widget(Button(text="Impostazioni", on_press=lambda x: self.show_settings()))
        btn_box.add_widget(Button(text="Test Alert", on_press=lambda x: self.test_alert()))
        root.add_widget(btn_box)

        self.show_dashboard()
        return root

    def clear_grid(self):
        self.grid.clear_widgets()

    def show_dashboard(self):
        self.clear_grid()
        alerts=get_alerts()
        items=get_items()
        self.grid.add_widget(Label(text=f"Totale articoli: {len(items)}", size_hint_y=None, height=40))
        self.grid.add_widget(Label(text=f"Scaduti: {len(alerts['scaduti'])} | <30gg: {len(alerts['30gg'])} | Sotto scorta: {len(alerts['sotto_scorta'])}", size_hint_y=None, height=40))
        for cat,lst in alerts.items():
            if lst:
                self.grid.add_widget(Label(text=f"--- {cat.upper()} ({len(lst)}) ---", size_hint_y=None, height=30))
                for it in lst[:10]:
                    self.grid.add_widget(Label(text=f"{it['nome']} L:{it['lotto']} Q:{it['quantita']} Scad:{it['scadenza']}", size_hint_y=None, height=30))

    def show_magazzino(self):
        self.clear_grid()
        self.grid.add_widget(Button(text="+ Aggiungi articolo demo", size_hint_y=None, height=50, on_press=lambda x: self.add_demo()))
        for it in get_items()[:50]:
            self.grid.add_widget(Label(text=f"{it['nome']} | {it['categoria']} | Q:{it['quantita']}/{it['scorta_minima']} | Scad:{it['scadenza']}", size_hint_y=None, height=40))

    def add_demo(self):
        add_item("Tachipirina 500mg","Farmaco","LT-DEMO",10,5,str(date.today()),"demo android")
        self.show_magazzino()

    def show_settings(self):
        self.clear_grid()
        settings=get_all_settings()
        self.set_inputs={}
        for key in ["nome_ambulatorio","indirizzo","telefono","email_ambulatorio","responsabile"]:
            self.grid.add_widget(Label(text=key, size_hint_y=None, height=30))
            ti=TextInput(text=settings.get(key,""), size_hint_y=None, height=40, multiline=False)
            self.set_inputs[key]=ti
            self.grid.add_widget(ti)
        self.grid.add_widget(Label(text="Alert emails (separate da virgola)", size_hint_y=None, height=30))
        self.alert_emails_input=TextInput(text=settings.get("alert_emails","[]"), size_hint_y=None, height=60)
        self.grid.add_widget(self.alert_emails_input)
        self.grid.add_widget(Label(text="Versione: v1.0.0 APK", size_hint_y=None, height=30))
        self.grid.add_widget(Button(text="Salva Impostazioni", size_hint_y=None, height=50, on_press=lambda x: self.save_set()))

    def save_set(self):
        for k,ti in self.set_inputs.items():
            set_setting(k, ti.text)
        # emails
        txt=self.alert_emails_input.text
        try:
            # se utente ha messo lista separata da virgola
            if "," in txt and not txt.strip().startswith("["):
                emails=[e.strip() for e in txt.split(",") if e.strip()]
                txt=json.dumps(emails)
            set_setting("alert_emails", txt)
        except:
            set_setting("alert_emails", txt)
        self.status.text="Impostazioni salvate"

    def test_alert(self):
        ok,msg=send_alerts(smtp_test=True)
        self.status.text=msg

if __name__=="__main__":
    MediStockAndroidApp().run()
