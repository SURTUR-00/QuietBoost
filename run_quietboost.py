r"""Punto de entrada para Nuitka (QuietBoost.exe). En desarrollo: .venv\Scripts\pythonw.exe -m quietboost

La app no tiene consola: si algo falla al iniciar, el detalle queda en %LOCALAPPDATA%\QuietBoost\error.txt y se avisa."""
import os
import traceback
from pathlib import Path


def _fatal():
    text = traceback.format_exc()
    folder = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "QuietBoost"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "error.txt").write_text(text, encoding="utf-8")
    except OSError:
        pass
    import ctypes
    message = f"QuietBoost no pudo iniciar.\n\n{text[-700:]}\n\nDetalle en {folder / 'error.txt'}"
    try:
        from quietboost.i18n import _
        message = _("QuietBoost no pudo iniciar.\n\n{text}\n\nDetalle en {path}", text=text[-700:],
                    path=folder / "error.txt")
    except Exception:
        pass
    ctypes.WinDLL("user32").MessageBoxW(None, message, "QuietBoost", 0x10)


if __name__ == "__main__":
    try:
        from quietboost.app import main
        main()
    except Exception:
        _fatal()
