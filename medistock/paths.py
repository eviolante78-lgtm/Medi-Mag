"""Dove salvare il database, in modo corretto su Windows, Android e Linux/Mac."""
import os
from pathlib import Path


def data_dir() -> Path:
    override = os.environ.get("MEDISTOCK_HOME")
    if override:
        p = Path(override)
    elif "ANDROID_ARGUMENT" in os.environ:  # app Kivy/p4a su Android
        try:
            from android.storage import app_storage_path  # type: ignore
            p = Path(app_storage_path())
        except Exception:
            p = Path.home() / ".medistock"
    elif os.name == "nt":
        p = Path(os.environ.get("APPDATA", str(Path.home()))) / "MediStock"
    else:
        p = Path.home() / ".medistock"
    p.mkdir(parents=True, exist_ok=True)
    return p


def db_path() -> Path:
    return data_dir() / "medistock.db"
