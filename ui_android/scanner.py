"""Lettura di codici a barre con la fotocamera.

Su Android usa Google Code Scanner (ML Kit): ha una propria schermata di scansione, non richiede il permesso
fotocamera e legge EAN, Code 39, QR e DataMatrix. Richiede Google Play Services.
Sugli altri sistemi (PC di prova) non è disponibile: l'app propone la scelta manuale dall'elenco.
"""
import os

from kivy.clock import Clock

IS_ANDROID = "ANDROID_ARGUMENT" in os.environ
_keep = []  # i listener Java devono restare referenziati finché la scansione è aperta


def available() -> bool:
    return IS_ANDROID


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
        try:   # niente ITF: sul bollino è solo il numero progressivo della confezione e farebbe sbagliare il prodotto
            #        EAN-13, EAN-8, UPC-A/E, Code 128, Code 39 (AIC), DataMatrix, QR
            builder.setBarcodeFormats(32, [64, 512, 1024, 1, 2, 16, 256])
        except Exception:  # noqa: BLE001
            pass   # in caso di problemi si usano tutti i formati
        options = builder.build()
        client = autoclass("com.google.mlkit.vision.codescanner.GmsBarcodeScanning").getClient(activity, options)
        ok, fail, cancel = _Ok(), _Fail(), _Cancel()
        _keep[:] = [ok, fail, cancel]
        client.startScan().addOnSuccessListener(ok).addOnFailureListener(fail).addOnCanceledListener(cancel)
    except Exception as e:  # noqa: BLE001
        on_error(f"Impossibile aprire la fotocamera: {e}")
