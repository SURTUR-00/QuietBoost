"""Windows: instancia única, inicio con Windows (clave Run del usuario, sin administrador), carpeta de datos."""
import ctypes
import os
import subprocess
import sys
import winreg
from ctypes import wintypes
from pathlib import Path

from .version import APP_ID

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateMutexW.restype = wintypes.HANDLE
k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
k32.GetCurrentProcess.restype = wintypes.HANDLE  # pseudo-handle -1: sin esto se trunca a 32 bits y falla
k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
k32.CloseHandle.argtypes = [wintypes.HANDLE]
ERROR_ALREADY_EXISTS = 183
MUTEX_NAME = f"Local\\{APP_ID}.App"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = APP_ID


def data_dir():
    # QUIETBOOST_DATA: carpeta alternativa (pruebas, sin tocar la configuración real)
    override = os.environ.get("QUIETBOOST_DATA")
    d = Path(override) if override else Path(os.environ.get("LOCALAPPDATA") or Path.home()) / APP_ID
    d.mkdir(parents=True, exist_ok=True)
    return d


def frozen():
    import __main__
    return getattr(sys, "frozen", False) or hasattr(__main__, "__compiled__")


def app_command(*args):
    """El .exe compilado, o pythonw -m quietboost en desarrollo."""
    if frozen():
        return subprocess.list2cmdline([str(Path(sys.argv[0]).resolve()), *args])
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else Path(sys.executable)
    return subprocess.list2cmdline([str(exe), "-m", "quietboost", *args])


def single_instance(name=MUTEX_NAME):
    """True si somos la primera instancia (el mutex vive mientras viva el proceso)."""
    global _mutex
    _mutex = k32.CreateMutexW(None, False, name)
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def app_running():
    """¿Está abierta la app de la bandeja? (su mutex existe)"""
    k32.OpenMutexW.restype = wintypes.HANDLE
    k32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
    h = k32.OpenMutexW(0x00100000, False, MUTEX_NAME)  # SYNCHRONIZE
    if h:
        k32.CloseHandle(h)
        return True
    return False


def settings_args():
    """Comando para abrir la ventana de ajustes (otro proceso: la bandeja nunca carga la interfaz)."""
    if frozen():
        return [str(Path(sys.argv[0]).resolve()), "--ajustes"]
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    return [str(pythonw if pythonw.exists() else sys.executable), "-m", "quietboost", "--ajustes"]


def open_settings():
    subprocess.Popen(settings_args(), close_fds=True, creationflags=0x08000000)  # CREATE_NO_WINDOW


def focus_window(title):
    user32 = ctypes.WinDLL("user32")
    user32.FindWindowW.restype = wintypes.HWND
    user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    hwnd = user32.FindWindowW(None, title)
    if hwnd:
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
    return bool(hwnd)


def visible_apps():
    """[(exe, título)] de las ventanas visibles con título (para elegir juegos en los ajustes)."""
    from .sensors import process_name
    user32 = ctypes.WinDLL("user32")
    dwm = ctypes.WinDLL("dwmapi")
    out, seen = [], set()
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.GetWindowLongW.restype = ctypes.c_long
    user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n <= 0 or user32.GetWindowLongW(hwnd, -20) & 0x80:  # GWL_EXSTYLE & WS_EX_TOOLWINDOW
            return True
        cloaked = wintypes.DWORD()
        dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED
        if cloaked.value:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = process_name(pid.value)
        if name and name not in seen:
            seen.add(name)
            out.append((name, buf.value))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


_mutex = None


def release_instance():
    """Suelta el mutex antes de terminar (para que otra instancia pueda arrancar enseguida)."""
    global _mutex
    if _mutex:
        k32.CloseHandle(_mutex)
        _mutex = None


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, RUN_VALUE)
            return bool(value)
    except OSError:
        return False


def autostart_command():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, RUN_VALUE)[0]
    except OSError:
        return None


def set_autostart(enabled):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, app_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_VALUE)
            except FileNotFoundError:
                pass


def process_cpu_seconds():
    c, e, k, u = (wintypes.FILETIME() for _ in range(4))
    k32.GetProcessTimes(k32.GetCurrentProcess(), ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u))
    return sum((ft.dwHighDateTime << 32 | ft.dwLowDateTime) for ft in (k, u)) / 1e7


def open_file(path):
    os.startfile(str(path))


def message_box(text, title):
    ctypes.WinDLL("user32").MessageBoxW(None, text, title, 0x40)  # MB_ICONINFORMATION
