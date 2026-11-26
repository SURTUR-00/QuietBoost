"""Lo que QuietBoost "ve" del sistema, solo con lecturas baratas y sin administrador.

Cada muestra (Sensors.sample) cuesta del orden de 1-3 ms de CPU:
- CPU total: GetSystemTimes.
- CPU y nombre de cada proceso: una sola llamada a NtQuerySystemInformation(SystemProcessInformation).
- Ventana en primer plano: proceso dueño y si cubre todo el monitor (pantalla completa exclusiva o sin bordes).
- SHQueryUserNotificationState: Windows marca así las apps D3D en pantalla completa exclusiva.
- Uso del motor 3D de la GPU por proceso: contador "GPU Engine" de PDH (el mismo que usa el Administrador de tareas).
- Segundos desde la última entrada del usuario (teclado, ratón; los mandos XInput no cuentan).
"""
import ctypes
import struct
import time
from ctypes import wintypes

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
ntdll = ctypes.WinDLL("ntdll")
pdh = ctypes.WinDLL("pdh")

# ------------------------------------------------------------------------------------------ CPU total
_FT = wintypes.FILETIME


def _ft(ft):
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


def system_times():
    """(idle, kernel, user) en unidades de 100 ns. kernel incluye idle."""
    idle, kernel, user = _FT(), _FT(), _FT()
    k32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
    return _ft(idle), _ft(kernel), _ft(user)


# ------------------------------------------------------------------------------- procesos (una llamada)
SystemProcessInformation = 5
STATUS_INFO_LENGTH_MISMATCH = 0xC0000004
ntdll.NtQuerySystemInformation.restype = ctypes.c_ulong
ntdll.NtQuerySystemInformation.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
_ENTRY = struct.Struct("<I36xQQH6xQ8xQ")  # Next, (salto), User, Kernel, NameLen, (salto), NamePtr, (salto), Pid


class ProcessSnapshot:
    """Lista de procesos con su tiempo de CPU acumulado. Reutiliza el búfer entre llamadas."""

    def __init__(self):
        self._buf = ctypes.create_string_buffer(1 << 20)
        self._names = {}  # bytes UTF-16 → nombre en minúsculas

    def read(self):
        """{pid: (nombre_en_minúsculas, tiempo_cpu_100ns)}"""
        need = ctypes.c_ulong()
        while True:
            status = ntdll.NtQuerySystemInformation(SystemProcessInformation, self._buf, len(self._buf), ctypes.byref(need))
            if status != STATUS_INFO_LENGTH_MISMATCH:
                break
            self._buf = ctypes.create_string_buffer(max(need.value + (64 << 10), len(self._buf) * 2))
        if status != 0:
            return {}
        # SYSTEM_PROCESS_INFORMATION (x64): +0 NextEntryOffset, +40 UserTime, +48 KernelTime,
        # +56 ImageName.Length, +64 ImageName.Buffer (apunta dentro del mismo búfer), +80 UniqueProcessId.
        base = ctypes.addressof(self._buf)
        mv = memoryview(self._buf).cast("B")  # se lee en el sitio, sin copiar
        unpack = _ENTRY.unpack_from
        names = self._names
        out = {}
        offset = 0
        while True:
            nxt, user, kernel, name_len, name_ptr, pid = unpack(mv, offset)
            if name_ptr:
                start = name_ptr - base
                raw = bytes(mv[start:start + name_len])
                name = names.get(raw)
                if name is None:
                    name = names[raw] = raw.decode("utf-16-le", "replace").lower()
            else:
                name = "idle" if pid == 0 else "system"
            out[pid] = (name, user + kernel)
            if not nxt:
                break
            offset += nxt
        if len(names) > 4096:
            names.clear()
        return out


# ------------------------------------------------------------------------------ ventana en primer plano
class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", wintypes.DWORD)]


user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
SHELL_CLASSES = {"progman", "workerw", "shell_traywnd", "shell_secondarytraywnd"}


def foreground():
    """(pid, cubre_todo_el_monitor) de la ventana activa; (0, False) si no hay o es el escritorio."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, False
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value.lower() in SHELL_CLASSES:
        return 0, False
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    rect = RECT()
    full = False
    if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(mi)):  # MONITOR_DEFAULTTONEAREST
            m = mi.rcMonitor
            full = rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom
    return pid.value, full


# QUERY_USER_NOTIFICATION_STATE
QUNS = {1: "no_presente", 2: "ocupado", 3: "d3d_pantalla_completa", 4: "presentacion", 5: "normal", 6: "horas_quietas",
        7: "app_tienda"}


def notification_state():
    state = ctypes.c_int()
    if shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
        return 0
    return state.value


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


k32.GetTickCount.restype = wintypes.DWORD


def idle_seconds():
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0.0
    return ((k32.GetTickCount() - lii.dwTime) & 0xFFFFFFFF) / 1000.0


# ----------------------------------------------------------------------------------- GPU 3D por proceso
PDH_FMT_DOUBLE = 0x00000200
PDH_FMT_NOCAP100 = 0x00008000
PDH_MORE_DATA = 0x800007D2
PDH_CSTATUS_VALID_DATA = 0
PDH_CSTATUS_NEW_DATA = 1


class _FmtValue(ctypes.Structure):
    _fields_ = [("CStatus", wintypes.DWORD), ("doubleValue", ctypes.c_double)]


class _FmtItem(ctypes.Structure):
    _fields_ = [("szName", wintypes.LPWSTR), ("FmtValue", _FmtValue)]


pdh.PdhOpenQueryW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
pdh.PdhOpenQueryW.restype = ctypes.c_ulong
pdh.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
pdh.PdhAddEnglishCounterW.restype = ctypes.c_ulong
pdh.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
pdh.PdhCollectQueryData.restype = ctypes.c_ulong
pdh.PdhGetFormattedCounterArrayW.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                                             ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
pdh.PdhGetFormattedCounterArrayW.restype = ctypes.c_ulong
pdh.PdhCloseQuery.argtypes = [ctypes.c_void_p]


class Gpu3D:
    """Uso del motor 3D por PID (%), sumando los motores 3D de cada proceso.

    El comodín se expande al recolectar, pero por las dudas la consulta se rehace cada REOPEN_S segundos."""
    COUNTER = r"\GPU Engine(*engtype_3D)\Utilization Percentage"
    REOPEN_S = 300

    def __init__(self):
        self._q = None
        self._c = None
        self._opened = 0.0
        self._buf = ctypes.create_string_buffer(64 << 10)
        self.ok = self._open()

    def _open(self):
        self.close()
        q, c = ctypes.c_void_p(), ctypes.c_void_p()
        if pdh.PdhOpenQueryW(None, None, ctypes.byref(q)) != 0:
            return False
        if pdh.PdhAddEnglishCounterW(q, self.COUNTER, None, ctypes.byref(c)) != 0:
            pdh.PdhCloseQuery(q)
            return False
        self._q, self._c = q, c
        pdh.PdhCollectQueryData(q)  # primera muestra: la tasa sale en la siguiente
        self._opened = time.monotonic()
        return True

    def close(self):
        if self._q:
            pdh.PdhCloseQuery(self._q)
        self._q = self._c = None

    def read(self):
        """{pid: porcentaje_3d} desde la lectura anterior. {} si no hay contador."""
        if not self._q:
            return {}
        if time.monotonic() - self._opened > self.REOPEN_S:
            if not self._open():
                return {}
            time.sleep(0.05)
        if pdh.PdhCollectQueryData(self._q) != 0:
            return {}
        size, count = wintypes.DWORD(len(self._buf)), wintypes.DWORD()
        rc = pdh.PdhGetFormattedCounterArrayW(self._c, PDH_FMT_DOUBLE | PDH_FMT_NOCAP100, ctypes.byref(size),
                                              ctypes.byref(count), self._buf)
        if rc == PDH_MORE_DATA:
            self._buf = ctypes.create_string_buffer(size.value + 4096)
            size = wintypes.DWORD(len(self._buf))
            rc = pdh.PdhGetFormattedCounterArrayW(self._c, PDH_FMT_DOUBLE | PDH_FMT_NOCAP100, ctypes.byref(size),
                                                  ctypes.byref(count), self._buf)
        if rc != 0:
            return {}
        items = ctypes.cast(self._buf, ctypes.POINTER(_FmtItem))
        out = {}
        for i in range(count.value):
            it = items[i]
            if it.FmtValue.CStatus not in (PDH_CSTATUS_VALID_DATA, PDH_CSTATUS_NEW_DATA):
                continue
            name = it.szName or ""
            if not name.startswith("pid_"):
                continue
            try:
                pid = int(name[4:name.index("_", 4)])
            except ValueError:
                continue
            v = it.FmtValue.doubleValue
            if v > 0:
                out[pid] = out.get(pid, 0.0) + v
        return out


# ------------------------------------------------------------------------------------------- muestra
class Sample:
    __slots__ = ("t", "cpu", "fg_pid", "fg_name", "fg_full", "fg_cpu", "fg_gpu", "quns", "gpu_top_name", "gpu_top",
                 "gpu_total", "cpu_top_name", "cpu_top", "idle_s", "names", "cpu_by_name", "gpu_by_name")


k32.OpenProcess.restype = wintypes.HANDLE
k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def process_name(pid):
    """Nombre del ejecutable en minúsculas ("" si no se puede abrir el proceso)."""
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return ""
    try:
        buf, size = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
        if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return ""
        return buf.value.rsplit("\\", 1)[-1].lower()
    finally:
        k32.CloseHandle(h)


class Sensors:
    """La lista completa de procesos (lo más caro: ~5 ms de kernel porque trae todos los hilos) se lee cada
    SNAPSHOT_S segundos, o en cada muestra si se pide el detalle de CPU. Entre medio, el nombre de la app en primer
    plano y de los procesos que usan la GPU se busca por PID y queda en caché."""
    SNAPSHOT_S = 10.0

    def __init__(self):
        self.ncpu = k32.GetActiveProcessorCount(0xFFFF) or 1
        self.procs = ProcessSnapshot()
        self.gpu = Gpu3D()
        self._prev_sys = system_times()
        self._prev_proc = self.procs.read()
        self._snap_t = time.monotonic()
        self._names = {pid: v[0] for pid, v in self._prev_proc.items()}
        self._cpu_by_pid = {}
        self._cpu_by_name = {}

    def _name(self, pid):
        if not pid:
            return ""
        name = self._names.get(pid)
        if name is None:
            name = self._names[pid] = process_name(pid)
        return name

    def _snapshot(self, now):
        procs = self.procs.read()
        wall = max(now - self._snap_t, 1e-3) * 1e7 * self.ncpu  # 100 ns de todos los núcleos
        self._snap_t = now
        cpu_by_pid = {}
        for pid, (name, t) in procs.items():
            prev = self._prev_proc.get(pid)
            if pid == 0 or prev is None or prev[0] != name:
                continue
            d = t - prev[1]
            if d > 0:
                cpu_by_pid[pid] = 100.0 * d / wall
        self._prev_proc = procs
        self._names = {pid: v[0] for pid, v in procs.items()}
        by_name = {}
        for pid, v in cpu_by_pid.items():
            n = self._names[pid]
            by_name[n] = by_name.get(n, 0.0) + v
        self._cpu_by_pid, self._cpu_by_name = cpu_by_pid, by_name

    def sample(self, cpu_detail_above=None):
        """cpu_detail_above: si la CPU total supera este %, se lee la lista de procesos en esta muestra (para
        descontar los procesos ignorados). 0 = siempre (probe.py); None = solo cada SNAPSHOT_S."""
        s = Sample()
        s.t = time.time()
        now = time.monotonic()
        idle, kernel, user = system_times()
        pi, pk, pu = self._prev_sys
        busy_total = (kernel - pk) + (user - pu)
        s.cpu = 100.0 * (busy_total - (idle - pi)) / busy_total if busy_total > 0 else 0.0
        self._prev_sys = (idle, kernel, user)

        if now - self._snap_t >= self.SNAPSHOT_S or (cpu_detail_above is not None and s.cpu >= cpu_detail_above):
            self._snapshot(now)
        s.names = self._names
        s.cpu_by_name = self._cpu_by_name
        s.cpu_top_name, s.cpu_top = max(s.cpu_by_name.items(), key=lambda kv: kv[1], default=("", 0.0))

        gpu = self.gpu.read()
        s.gpu_total = sum(gpu.values())
        gpu_by_name = {}
        for pid, v in gpu.items():
            if v >= 0.5:
                n = self._name(pid)
                gpu_by_name[n] = gpu_by_name.get(n, 0.0) + v
        s.gpu_by_name = gpu_by_name
        gtop = max(gpu.items(), key=lambda kv: kv[1], default=(0, 0.0))
        s.gpu_top_name, s.gpu_top = self._name(gtop[0]), gtop[1]

        s.fg_pid, s.fg_full = foreground()
        s.fg_name = self._name(s.fg_pid)
        s.fg_cpu = self._cpu_by_pid.get(s.fg_pid, 0.0)
        s.fg_gpu = gpu.get(s.fg_pid, 0.0)
        return s

    def extras(self, s):
        """Datos solo para el registro de prueba (no se usan para decidir)."""
        s.quns = notification_state()
        s.idle_s = idle_seconds()
        return s
