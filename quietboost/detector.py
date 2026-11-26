"""Decide entre modo "silencioso" (cotidiano) y "rendimiento" (exigente) con mucha histéresis. Lógica pura: no toca Windows (se prueba sola).

Cada muestra (cada ~2 s) se clasifica en una "señal" (o ninguna):
- "lista":   un proceso de la lista de permitidos está abierto (juegos que no se detectan solos).
- "juego":   la app en primer plano usa el motor 3D de la GPU de forma sostenida (>= gpu_game_pct, o >= gpu_full_pct
             si cubre todo el monitor) y no está en la lista de excluidos. Hay juegos en ventana, por eso no se exige
             pantalla completa; y juegos livianos a 60 fps (algunos marcan 20-35 % en menús), por eso el umbral más bajo a
             pantalla completa. Navegadores, Steam, Discord, etc. dibujan en un proceso aparte: su 3D en primer
             plano es 0 % (medido), así que no cuentan aunque no estuvieran excluidos.
- "cpu":     la CPU total, sin contar procesos excluidos, supera cpu_enter_pct (opcional, apagado por defecto).

Para ENTRAR al modo rendimiento la señal tiene que estar presente en al menos enter_ratio de las muestras de los
últimos enter_s segundos (un pico de 2-6 s al abrir Steam o una app no alcanza). Para VOLVER al silencioso tiene que estar ausente
durante cooldown_s seguidos (un alt-tab o una pantalla de carga no lo devuelven al modo silencioso).
"""
from collections import deque
from dataclasses import dataclass, field

from .i18n import _

EVERYDAY = "silencioso"  # Economizador, sin boost
DEMANDING = "rendimiento"  # Equilibrado al 100 % con EPP 0

# Nunca cuentan como "juego" aunque usen la GPU en primer plano (en minúsculas, con .exe).
DEFAULT_DENY = [
    "explorer.exe", "dwm.exe", "steam.exe", "steamwebhelper.exe", "epicgameslauncher.exe", "eadesktop.exe",
    "ubisoftconnect.exe", "upc.exe", "battle.net.exe", "galaxyclient.exe", "xboxpcapp.exe",
    "chrome.exe", "msedge.exe", "firefox.exe", "opera.exe", "brave.exe", "vivaldi.exe",
    "discord.exe", "spotify.exe", "vlc.exe", "mpc-hc64.exe", "obs64.exe", "nvidia app.exe", "nvcontainer.exe",
    "claude.exe", "code.exe", "applicationframehost.exe", "searchhost.exe", "startmenuexperiencehost.exe",
    "shellexperiencehost.exe", "textinputhost.exe", "lockapp.exe", "dshapticlink.exe", "quietboost.exe",
    "shellhost.exe", "widgets.exe", "msedgewebview2.exe", "hyp.exe", "hyphelper.exe", "riotclientux.exe",
    "riotclientservices.exe", "playnite.desktopapp.exe", "playnite.fullscreenapp.exe", "mpv.exe",
    "potplayermini64.exe", "wmplayer.exe", "microsoft.media.player.exe", "video.ui.exe", "photos.exe",
    "powerpnt.exe",
]
# Nunca cuentan para la carga de CPU (mantenimiento de Windows, antivirus, compilación de shaders de Steam).
DEFAULT_CPU_IGNORE = [
    "msmpeng.exe", "mpdefendercoreservice.exe", "tiworker.exe", "trustedinstaller.exe", "searchindexer.exe",
    "searchprotocolhost.exe", "compattelrunner.exe", "mousocoreworker.exe", "wuauclt.exe", "sihclient.exe",
    "fossilize_replay.exe", "steam.exe", "steamwebhelper.exe", "steamservice.exe", "system", "registry",
    "memory compression", "idle",
]


@dataclass
class Settings:
    gpu_game_pct: float = 30.0  # uso 3D de la app en primer plano para considerarla "juego"
    gpu_full_pct: float = 8.0  # ídem si además cubre todo el monitor (pantalla completa o sin bordes)
    gpu_stay_pct: float = 10.0  # en modo rendimiento, el juego sigue contando si dibuja detrás de otra ventana
    enter_s: float = 20.0  # ventana para entrar
    enter_ratio: float = 0.8  # fracción de muestras con señal dentro de esa ventana
    cooldown_s: float = 60.0  # segundos seguidos sin señal para volver al modo silencioso
    cpu_enabled: bool = False  # carga de CPU sostenida como señal (además de los juegos)
    cpu_enter_pct: float = 30.0
    cpu_stay_pct: float = 20.0  # mínimo para seguir en rendimiento por CPU (ver cpu_stay_limit)
    allow: list = field(default_factory=list)  # procesos que siempre activan el modo rendimiento
    deny: list = field(default_factory=lambda: list(DEFAULT_DENY))
    cpu_ignore: list = field(default_factory=lambda: list(DEFAULT_CPU_IGNORE))

    @property
    def cpu_stay_limit(self):
        """Mientras el modo rendimiento vino por CPU, sigue activo si la CPU supera esto: la mitad del umbral de
        entrada, nunca menos de cpu_stay_pct. En la 0.1.1 era un 10 % fijo y un PC real "en reposo" marca 5-16 %
        (navegador, monitores de hardware, WMI): cada pico reiniciaba la espera y no volvía nunca al silencioso."""
        return max(self.cpu_stay_pct, self.cpu_enter_pct / 2)


@dataclass
class Decision:
    mode: str
    changed: bool
    reason: str  # texto para el registro
    signal: str  # "lista", "juego", "cpu" o "" en esta muestra
    detail: str  # proceso o cifra que dio la señal


class Detector:
    def __init__(self, settings=None):
        self.s = settings or Settings()
        self.mode = EVERYDAY
        self.cause = ""  # señal que trajo el modo rendimiento (para el registro)
        self.cause_detail = ""
        self._window = deque()  # (t, bool) de los últimos enter_s
        self._last_signal_t = None
        self._game = ""  # último proceso que dio la señal "juego"

    @property
    def game(self):
        """Proceso que dio la última señal de juego."""
        return self._game

    def _norm(self, names):
        return {n.lower() for n in names}

    def classify(self, s):
        """(señal, detalle) de una muestra de sensors.Sample (o cualquier objeto con los mismos campos)."""
        allow, deny = self._norm(self.s.allow), self._norm(self.s.deny)
        if allow:
            running = allow.intersection(s.names.values())
            if running:
                return "lista", sorted(running)[0]
        fg = (s.fg_name or "").lower()
        limit = self.s.gpu_full_pct if getattr(s, "fg_full", False) else self.s.gpu_game_pct
        if fg and fg not in deny and s.fg_gpu >= limit:
            self._game = fg
            return "juego", f"{fg} (3D {s.fg_gpu:.0f} %)"
        if self.mode == DEMANDING and self.cause == "juego" and self._game:
            # alt-tab: el juego que activó el modo sigue dibujando detrás de otra ventana
            behind = s.gpu_by_name.get(self._game, 0.0)
            if behind >= self.s.gpu_stay_pct:
                return "juego", _("{game} detrás (3D {pct} %)", game=self._game, pct=f"{behind:.0f}")
        if self.s.cpu_enabled:
            ignore = self._norm(self.s.cpu_ignore)
            ncpu_total = s.cpu  # % del total de la máquina
            ignored = sum(v for n, v in s.cpu_by_name.items() if n in ignore)
            load = max(0.0, ncpu_total - ignored)
            limit = self.s.cpu_stay_limit if (self.mode == DEMANDING and self.cause == "cpu") else self.s.cpu_enter_pct
            if load >= limit:
                top = max(((n, v) for n, v in s.cpu_by_name.items() if n not in ignore), key=lambda kv: kv[1],
                          default=("", 0.0))
                return "cpu", f"CPU {load:.0f} % ({top[0]})"
        return "", ""

    def update(self, s, t=None):
        t = s.t if t is None else t
        signal, detail = self.classify(s)
        active = bool(signal)
        self._window.append((t, active))
        while self._window and t - self._window[0][0] > self.s.enter_s:
            self._window.popleft()
        if active:
            self._last_signal_t = t

        if self.mode == EVERYDAY:
            span = t - self._window[0][0] if self._window else 0
            hits = sum(1 for _, a in self._window if a)
            # ventana llena (al menos enter_s menos una muestra) y con señal casi todo el tiempo
            if active and span >= self.s.enter_s * 0.9 and hits >= self.s.enter_ratio * len(self._window):
                self.mode, self.cause, self.cause_detail = DEMANDING, signal, detail
                return Decision(DEMANDING, True, self._enter_reason(signal, detail), signal, detail)
        else:
            if active:
                if signal != self.cause and (signal in ("juego", "lista") or self.cause == "cpu"):
                    self.cause, self.cause_detail = signal, detail  # un juego "gana" sobre la CPU
            elif self._last_signal_t is None or t - self._last_signal_t >= self.s.cooldown_s:
                was = self.cause_detail
                self.mode, self.cause, self.cause_detail, self._game = EVERYDAY, "", "", ""
                self._window.clear()
                return Decision(EVERYDAY, True, _("sin juego ni carga durante {secs} s (antes: {was})",
                                                  secs=f"{self.s.cooldown_s:.0f}", was=was),
                                signal, detail)
        return Decision(self.mode, False, "", signal, detail)

    def _enter_reason(self, signal, detail):
        what = _({"lista": "proceso de la lista abierto", "juego": "juego en primer plano",
                  "cpu": "carga de CPU sostenida"}[signal])
        return _("{what}: {detail}, {secs} s seguidos", what=what, detail=detail, secs=f"{self.s.enter_s:.0f}")
