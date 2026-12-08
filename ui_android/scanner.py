"""Lettura di codici a barre con la fotocamera.

Su Android usa Google Code Scanner (ML Kit): ha una propria schermata di scansione, non richiede il permesso
fotocamera e legge EAN, Code 39, QR e DataMatrix. Richiede Google Play Services.
Sugli altri sistemi (PC di prova) non è disponibile: l'app propone la scelta manuale dall'elenco.
"""
import os

from kivy.clock import Clock
from kivy.logger import Logger

IS_ANDROID = "ANDROID_ARGUMENT" in os.environ
_keep = []  # i listener Java devono restare referenziati finché la scansione è aperta


def available() -> bool:
    return IS_ANDROID


def _set_formats(builder, formats) -> bool:
    """setBarcodeFormats(int, int...) è varargs: si provano tre modi di chiamarlo da pyjnius."""
    first, rest = formats[0], formats[1:]
    attempts = [
        lambda: builder.setBarcodeFormats(first, rest),
        lambda: builder.setBarcodeFormats(first, *rest),
        lambda: builder.setBarcodeFormats(first, _java_int_array(rest)),
    ]
    for f in attempts:
        try:
            f()
            return True
        except Exception as e:  # noqa: BLE001
            Logger.warning(f"MediStock: setBarcodeFormats: {e}")
    return False


def _java_int_array(values):
    from jnius import autoclass
    arr_cls = autoclass("java.lang.reflect.Array")
    arr = arr_cls.newInstance(autoclass("java.lang.Integer").TYPE, len(values))
    for i, v in enumerate(values):
        arr_cls.setInt(arr, i, v)
    return arr


def scan(on_code, on_error):
    """Avvia la scansione. on_code(str) con il valore letto; on_error(str) se non disponibile o fallita.
    Se l'utente chiude lo scanner non viene chiamato nulla. I callback girano nel thread di Kivy."""
    if not IS_ANDROID:
        on_error("La scansione con la fotocamera è disponibile solo sul telefono.")
        return
    try:
        from jnius import PythonJavaClass, autoclass, java_method

        class _Ok(PythonJavaClass):
            __javainterfaces__ = ["com/google/android/gms/tasks/OnSuccessListener"]
            __javacontext__ = "app"

            @java_method("(Ljava/lang/Object;)V")
            def onSuccess(self, barcode):
                try:
                    value = barcode.getRawValue() or barcode.getDisplayValue() or ""
                    if barcode.getFormat() == 128:   # ITF: solo il numero progressivo della confezione
                        Clock.schedule_once(lambda dt: on_error(
                            "Hai letto il codice in basso, che è solo il numero della confezione. "
                            "Inquadra il quadrato DataMatrix a sinistra dell'etichetta."))
                        return
                    if barcode.getFormat() == 2:   # Code 39: sui bollini italiani è il Code 32 dell'AIC (6 caratteri)
                        from medistock import db
                        aic = db.code32_to_aic(value)
                        if aic:
                            value = "A" + aic
                except Exception as e:  # noqa: BLE001
                    err = f"Lettura non riuscita: {e}"
                    Clock.schedule_once(lambda dt: on_error(err))
                    return
                if value:
                    Clock.schedule_once(lambda dt: on_code(str(value)))
                else:
                    Clock.schedule_once(lambda dt: on_error("Codice non leggibile, riprova."))

        class _Fail(PythonJavaClass):
            __javainterfaces__ = ["com/google/android/gms/tasks/OnFailureListener"]
            __javacontext__ = "app"

            @java_method("(Ljava/lang/Exception;)V")
            def onFailure(self, exc):
                msg = str(exc.getMessage() or exc)
                Clock.schedule_once(lambda dt: on_error(
                    "Scanner non disponibile (servono i Google Play Services aggiornati). " + msg))

        class _Cancel(PythonJavaClass):
            __javainterfaces__ = ["com/google/android/gms/tasks/OnCanceledListener"]
            __javacontext__ = "app"

            @java_method("()V")
            def onCanceled(self):
                pass  # chiuso dall'utente

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        builder = autoclass("com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions$Builder")()
        # Formati letti: DataMatrix (bollino: contiene tutta l'etichetta), QR, EAN/UPC, Code 128.
        # Esclusi ITF e Code 39: sul bollino sono i codici lineari sopra/sotto, che portano solo un pezzo di dato.
        formats = [16, 256, 32, 64]   # meno formati = riconoscimento più rapido
        if not _set_formats(builder, formats):
            Logger.warning("MediStock: filtro formati scanner non applicato")
        try:   # zoom automatico: i DataMatrix piccoli dei bollini si riconoscono molto più in fretta
            builder.enableAutoZoom()
        except Exception as e:  # noqa: BLE001
            Logger.warning(f"MediStock: enableAutoZoom: {e}")
        options = builder.build()
        client = autoclass("com.google.mlkit.vision.codescanner.GmsBarcodeScanning").getClient(activity, options)
        ok, fail, cancel = _Ok(), _Fail(), _Cancel()
        _keep[:] = [ok, fail, cancel]
        client.startScan().addOnSuccessListener(ok).addOnFailureListener(fail).addOnCanceledListener(cancel)
    except Exception as e:  # noqa: BLE001
        on_error(f"Impossibile aprire la fotocamera: {e}")
