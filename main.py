"""Punto d'ingresso unico.

- Android: avvia l'app Kivy
- Windows: avvia l'app CustomTkinter; con --alert invia solo l'email di alert (per l'attivita' pianificata)
"""
import os
import sys

if "ANDROID_ARGUMENT" in os.environ or "--android-ui" in sys.argv:
    from ui_android.app import MediStockApp
    MediStockApp().run()
elif "--alert" in sys.argv:
    from medistock.run_alert import main
    main()
else:
    from ui_windows.app import App
    App().mainloop()
