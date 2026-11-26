"""Planes de energía con powrprof.dll, sin administrador (los planes y "activar plan" dan escritura a Usuarios).

Verificado el 2026-11-26 en Windows 11 26300 como usuario normal: PowerWriteACValueIndex y PowerSetActiveScheme
devuelven 0 y el SDDL de los planes y de ActionSetActive es (A;CI;KRKW;;;BU).
"""
import ctypes
from ctypes import wintypes

from .i18n import _

pp = ctypes.WinDLL("powrprof")
k32 = ctypes.WinDLL("kernel32")

POWER_SAVER = "a1841308-3541-4fab-bc81-f71556f20b4a"  # Economizador
BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"  # Equilibrado
SUB_PROCESSOR = "54533251-82be-4824-96c1-47b60b740d00"
PROCTHROTTLEMAX = "bc5038f7-23e0-4960-96da-33abaf5935ec"  # Estado máximo del procesador (%)
PERFEPP = "36687f9e-e3a5-4dbf-b1dc-15eb381c6863"  # Preferencia de rendimiento energético (EPP, oculta)
OVERLAYS = {"961cc777-2547-4f9d-8174-7d86181b8a7a": "mejor eficiencia", "00000000-0000-0000-0000-000000000000": "equilibrado",
            "ded574b5-45a0-4f42-8737-46345c09c238": "mejor rendimiento"}


class GUID(ctypes.Structure):
    _fields_ = [("b", ctypes.c_ubyte * 16)]

    # Sin el módulo uuid: arrastra hashlib → libcrypto (5 MB) en la build.
    @classmethod
    def of(cls, text):
        p = text.strip("{}").split("-")
        raw = (int(p[0], 16).to_bytes(4, "little") + int(p[1], 16).to_bytes(2, "little")
               + int(p[2], 16).to_bytes(2, "little") + bytes.fromhex(p[3] + p[4]))
        g = cls()
        ctypes.memmove(g.b, raw, 16)
        return g

    def __str__(self):
        b = bytes(self.b)
        return (f"{int.from_bytes(b[0:4], 'little'):08x}-{int.from_bytes(b[4:6], 'little'):04x}-"
                f"{int.from_bytes(b[6:8], 'little'):04x}-{b[8:10].hex()}-{b[10:16].hex()}")


class PowerError(Exception):
    pass


def _check(rc, what):
    if rc != 0:
        raise PowerError(f"{what}: error {rc} ({ctypes.FormatError(rc).strip()})")


def active_scheme():
    p = ctypes.POINTER(GUID)()
    _check(pp.PowerGetActiveScheme(None, ctypes.byref(p)), "PowerGetActiveScheme")
    g = GUID()
    ctypes.memmove(g.b, p.contents.b, 16)
    k32.LocalFree(p)
    return str(g)


def scheme_name(scheme):
    buf, size = (ctypes.c_ubyte * 512)(), wintypes.DWORD(512)
    if pp.PowerReadFriendlyName(None, ctypes.byref(GUID.of(scheme)), None, None, buf, ctypes.byref(size)) != 0:
        return scheme
    return bytes(buf[:size.value]).decode("utf-16-le", "replace").rstrip("\0")


def read_ac(scheme, setting, sub=SUB_PROCESSOR):
    v = wintypes.DWORD()
    _check(pp.PowerReadACValueIndex(None, ctypes.byref(GUID.of(scheme)), ctypes.byref(GUID.of(sub)),
                                    ctypes.byref(GUID.of(setting)), ctypes.byref(v)), "PowerReadACValueIndex")
    return v.value


def write_ac(scheme, setting, value, sub=SUB_PROCESSOR):
    _check(pp.PowerWriteACValueIndex(None, ctypes.byref(GUID.of(scheme)), ctypes.byref(GUID.of(sub)),
                                     ctypes.byref(GUID.of(setting)), wintypes.DWORD(value)), "PowerWriteACValueIndex")


def set_active(scheme):
    _check(pp.PowerSetActiveScheme(None, ctypes.byref(GUID.of(scheme))), "PowerSetActiveScheme")


def overlay():
    """Modo de energía de Windows 11 (deslizador de Configuración) que se aplica sobre Equilibrado."""
    g = GUID()
    getter = getattr(pp, "PowerGetEffectiveOverlayScheme", None)
    if getter is None or getter(ctypes.byref(g)) != 0:
        return "?"
    return OVERLAYS.get(str(g), str(g))


def apply(scheme, values):
    """Escribe los valores AC que difieran y activa el plan. values: {setting_guid: valor}.
    Devuelve la lista de cambios hechos (vacía si ya estaba todo así)."""
    changes = []
    for setting, value in values.items():
        if value is None:
            continue
        current = read_ac(scheme, setting)
        if current != value:
            write_ac(scheme, setting, value)
            changes.append(f"{_(SETTING_NAMES.get(setting, setting))} {current}→{value}")
    if active_scheme() != scheme or changes:
        set_active(scheme)  # también vuelve a aplicar los valores si el plan ya estaba activo
        changes.append(_("plan activo: {name}", name=scheme_name(scheme)))
    return changes


SETTING_NAMES = {PROCTHROTTLEMAX: "estado máx. CPU", PERFEPP: "EPP"}


def describe():
    """Plan activo con sus valores, para el registro y el menú."""
    scheme = active_scheme()
    try:
        mx, epp = read_ac(scheme, PROCTHROTTLEMAX), read_ac(scheme, PERFEPP)
        return _("{name} (máx. {mx} %, EPP {epp})", name=scheme_name(scheme), mx=mx, epp=epp)
    except PowerError:
        return scheme_name(scheme)


ACCESS_SCHEME = 16
ERROR_NO_MORE_ITEMS = 259
pp.PowerEnumerate.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, wintypes.ULONG,
                              ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]


def list_schemes():
    """[(guid, nombre)] de los planes de energía instalados."""
    out = []
    i = 0
    while True:
        g, size = GUID(), wintypes.DWORD(16)
        rc = pp.PowerEnumerate(None, None, None, ACCESS_SCHEME, i, ctypes.byref(g), ctypes.byref(size))
        if rc != 0:
            break
        out.append((str(g), scheme_name(str(g))))
        i += 1
    return out
