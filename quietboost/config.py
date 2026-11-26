"""config.json en %LOCALAPPDATA%\\QuietBoost. Se puede editar a mano: la app lo vuelve a leer al guardarlo."""
import copy
import json
import logging

from . import power
from .detector import DEFAULT_CPU_IGNORE, DEFAULT_DENY, DEMANDING, EVERYDAY, Settings
from .i18n import _

log = logging.getLogger("quietboost")

HELP = {
    "silencioso / rendimiento": "plan (GUID), max_cpu = estado máximo del procesador en CA (%), epp = preferencia de "
                                "rendimiento energético en CA (0 = rendimiento, 100 = ahorro; null = no tocar)",
    "forzar": "auto (detección), silencioso o rendimiento",
    "solo_observar": "true = registra lo que haría pero no cambia el plan",
    "permitidos": "procesos (ej. \"juego.exe\") que activan el modo rendimiento mientras estén abiertos",
    "excluidos": "procesos que nunca cuentan como juego (se suman a una lista interna: navegadores, Steam, Discord...)",
    "ignorar_cpu": "procesos que no cuentan para la carga de CPU (se suman a una lista interna: antivirus, Windows Update...)",
    "gpu_juego_pct": "uso 3D de la app en primer plano para considerarla juego",
    "gpu_pantalla_completa_pct": "ídem si la app cubre todo el monitor (pantalla completa o sin bordes)",
    "entrar_s": "segundos seguidos con juego/carga para pasar a rendimiento",
    "volver_s": "segundos seguidos sin juego/carga para volver a silencioso",
    "cpu_activa": "true = la carga de CPU sostenida también activa el modo rendimiento",
    "cpu_seguir_pct": "mínimo para seguir en rendimiento por CPU (se usa la mitad de cpu_entrar_pct si es mayor)",
    "juegos_detectados": "los últimos juegos que activaron el modo rendimiento (los anota la app; para elegir en Ajustes)",
    "idioma": "auto (el idioma de Windows), es o en",
}

DEFAULTS = {
    "_ayuda": HELP,
    EVERYDAY: {"plan": power.POWER_SAVER, "max_cpu": 99, "epp": None},
    DEMANDING: {"plan": power.BALANCED, "max_cpu": 100, "epp": 0},
    "forzar": "auto",
    "solo_observar": False,
    "avisar": False,
    "intervalo_s": 2.0,
    "permitidos": [],
    "excluidos": [],
    "ignorar_cpu": [],
    "gpu_juego_pct": Settings.gpu_game_pct,
    "gpu_pantalla_completa_pct": Settings.gpu_full_pct,
    "gpu_detras_pct": Settings.gpu_stay_pct,
    "entrar_s": Settings.enter_s,
    "entrar_fraccion": Settings.enter_ratio,
    "volver_s": Settings.cooldown_s,
    "cpu_activa": Settings.cpu_enabled,
    "cpu_entrar_pct": Settings.cpu_enter_pct,
    "cpu_seguir_pct": Settings.cpu_stay_pct,
    "juegos_detectados": [],
    "idioma": "auto",
}


class Config:
    def __init__(self, path):
        self.path = path
        self.data = copy.deepcopy(DEFAULTS)
        self.mtime = None
        self._missing_logged = None
        self.load()

    def load(self):
        """Lee el archivo (y lo crea con los valores por defecto si no existe). Devuelve False si estaba mal escrito."""
        if not self.path.exists():
            self.save()
            return True
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            log.warning(_("config.json no se pudo leer (%s): sigo con la configuración anterior"), e)
            self.mtime = self._stat()
            return False
        data = copy.deepcopy(DEFAULTS)
        for k, v in raw.items():
            if k in (EVERYDAY, DEMANDING) and isinstance(v, dict):
                data[k].update(v)
            elif k != "_ayuda":
                data[k] = v
        self.data = data
        self.mtime = self._stat()
        return True

    def save(self):
        self.data["_ayuda"] = {k: _(v) for k, v in HELP.items()}
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)
        self.mtime = self._stat()

    def _stat(self):
        try:
            return self.path.stat().st_mtime_ns
        except OSError:
            return None

    def changed_on_disk(self):
        return self._stat() != self.mtime

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v
        self.save()

    def detector_settings(self):
        d = self.data
        low = lambda names: [str(n).lower() for n in names]  # noqa: E731
        return Settings(gpu_game_pct=float(d["gpu_juego_pct"]), gpu_full_pct=float(d["gpu_pantalla_completa_pct"]),
                        gpu_stay_pct=float(d["gpu_detras_pct"]),
                        enter_s=float(d["entrar_s"]), enter_ratio=float(d["entrar_fraccion"]),
                        cooldown_s=float(d["volver_s"]), cpu_enabled=bool(d["cpu_activa"]),
                        cpu_enter_pct=float(d["cpu_entrar_pct"]), cpu_stay_pct=float(d["cpu_seguir_pct"]),
                        allow=low(d["permitidos"]), deny=DEFAULT_DENY + low(d["excluidos"]),
                        cpu_ignore=DEFAULT_CPU_IGNORE + low(d["ignorar_cpu"]))

    def mode_values(self, mode):
        """(plan, {setting: valor}) para power.apply. Si el plan no existe en este PC (muchos portátiles con
        Modern Standby solo tienen Equilibrado), usa Equilibrado con los mismos valores."""
        m = self.data[mode]
        plan = m["plan"]
        try:
            installed = {g for g, _n in power.list_schemes()}
        except Exception:
            installed = set()
        if installed and plan not in installed:
            if self._missing_logged != plan:
                log.warning(_("el plan %s no existe en este PC: uso Equilibrado"), plan)
                self._missing_logged = plan
            plan = power.BALANCED
        return plan, {power.PROCTHROTTLEMAX: m.get("max_cpu"), power.PERFEPP: m.get("epp")}
