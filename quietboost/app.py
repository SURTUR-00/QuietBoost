"""QuietBoost: ícono en la bandeja que cambia el plan de energía según lo que se está haciendo.

- Silencioso (por defecto): Economizador con estado máximo 99 % en CA → sin boost, CPU fría y ventilador quieto.
- Rendimiento: Equilibrado con estado máximo 100 % y EPP 0 en CA, solo mientras hay un juego (o carga sostenida).
Al salir vuelve siempre al silencioso. Cada cambio queda en %LOCALAPPDATA%\\QuietBoost\\quietboost.log con su motivo.
"""
import json
import logging
import platform
import sys
import threading
import time
from logging.handlers import RotatingFileHandler

import pystray

from . import power, winsys
from .config import Config
from .detector import DEMANDING, EVERYDAY, Detector
from .i18n import _, set_lang
from .icon import make_icon
from .sensors import Sensors
from .version import APP_ID, APP_NAME, VERSION

log = logging.getLogger("quietboost")

LABEL = {EVERYDAY: "Silencioso", DEMANDING: "Rendimiento"}  # se traducen al usar: _(LABEL[mode])
MANUAL_CHECK_TICKS = 15  # cada ~30 s: ¿alguien cambió el plan por fuera?
STATS_EVERY_S = 3600


def setup_logging(path):
    handler = RotatingFileHandler(path, maxBytes=512 * 1024, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)


class App:
    def __init__(self):
        self.dir = winsys.data_dir()
        self.log_path = self.dir / "quietboost.log"
        setup_logging(self.log_path)
        self.cfg = Config(self.dir / "config.json")
        set_lang(self.cfg["idioma"])
        self.detector = Detector(self.cfg.detector_settings())
        self.sensors = Sensors()
        self.applied = None  # modo que QuietBoost aplicó (o habría aplicado, si solo observa)
        self.reason = "inicio"
        self.since = time.time()
        self.ending = False  # Windows avisó que se apaga: el detector ya no cambia el plan
        self.expected_scheme = None
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.time_in = {EVERYDAY: 0.0, DEMANDING: 0.0}
        self.switches = 0
        self._stats_t = time.monotonic()
        self._stats_cpu = winsys.process_cpu_seconds()
        self.icon = pystray.Icon(APP_ID, make_icon(EVERYDAY), APP_NAME, menu=self._menu())
        self.worker = threading.Thread(target=self._loop, name="detector", daemon=True)

    # ------------------------------------------------------------------------------------- arranque/salida
    def run(self):
        log.info(_("──── %s %s · Windows %s · plan al iniciar: %s · inicio con Windows: %s"), APP_NAME, VERSION,
                 platform.version(), self._describe(), _("sí") if winsys.autostart_enabled() else _("no"))
        if not self.sensors.gpu.ok:
            log.warning(_("no se pudo leer el uso de la GPU (contador GPU Engine): solo funcionarán la lista de "
                          "permitidos y la carga de CPU"))
        if self.cfg["solo_observar"]:
            log.info(_("modo SOLO OBSERVAR: registra lo que haría, pero no cambia el plan"))
        self._keep_autostart_current()
        self._apply(self._target(), _("inicio de QuietBoost"))
        self._hook_session_end()
        try:
            self.icon.run(setup=self._setup)
        finally:
            if not self.stop.is_set():  # salió sin pasar por "Salir" (error): nunca dejar el boost puesto
                self.stop.set()
                self._restore(_("cierre inesperado"))

    def _setup(self, icon):
        icon.visible = True
        self.worker.start()

    def _restore(self, reason, ui=True, wait=3):
        acquired = self.lock.acquire(timeout=wait)
        if not acquired:
            log.warning(_("%s: el detector no respondió, se restaura igual"), reason)
        try:
            if not self.cfg["solo_observar"]:
                self._apply(EVERYDAY, reason, ui=ui)
        finally:
            if acquired:
                self.lock.release()

    def _hook_session_end(self):
        """Al apagar o cerrar sesión, Windows avisa a la ventana oculta de pystray (es de nivel superior): se vuelve
        al silencioso para que el próximo arranque no empiece con el boost puesto.

        Se hace en el PRIMER aviso (WM_QUERYENDSESSION), cuando la barra de tareas todavía existe, y sin tocar el
        ícono: en la 0.1.0 se hacía en WM_ENDSESSION actualizando el ícono, y en un reinicio real no quedó ni la
        línea del registro (lo más probable: Shell_NotifyIcon bloqueado con el Explorador cerrándose)."""
        handlers = getattr(self.icon, "_message_handlers", None)
        if not isinstance(handlers, dict):
            log.warning(_("no se pudo enganchar el aviso de apagado de Windows"))
            return
        WM_QUERYENDSESSION, WM_ENDSESSION = 0x0011, 0x0016

        def on_query(wparam, lparam):
            if not self.ending:
                self.ending = True
                log.info(_("Windows se apaga o cierra la sesión"))
                self._restore(_("Windows se apaga o cierra la sesión"), ui=False, wait=1)
            return 1  # no impedimos el apagado

        def on_end(wparam, lparam):
            if wparam:  # la sesión termina de verdad
                self.stop.set()
                log.info(_("──── fin (apagado)"))
            else:  # otra app canceló el apagado
                self.ending = False
                log.info(_("apagado cancelado: QuietBoost sigue funcionando"))
            return 0

        handlers[WM_QUERYENDSESSION] = on_query
        handlers[WM_ENDSESSION] = on_end

    def quit(self, *_args):
        self.stop.set()
        self.worker.join(timeout=5)
        self._restore(_("salida de QuietBoost"))
        self._log_stats(_("al salir"))
        log.info(_("──── fin"))
        self.icon.stop()

    def _keep_autostart_current(self):
        """Si la carpeta se movió, la clave Run apunta al .exe viejo: se corrige sola."""
        current = winsys.autostart_command()
        if current and current != winsys.app_command():
            winsys.set_autostart(True)
            log.info(_("inicio con Windows actualizado a la ubicación nueva"))

    # ------------------------------------------------------------------------------------------- bucle
    def _loop(self):
        tick = 0
        while not self.stop.wait(max(0.5, float(self.cfg["intervalo_s"]))):
            tick += 1
            try:
                with self.lock:
                    self._tick(tick)
            except Exception:
                log.exception(_("error en el detector (sigue funcionando)"))

    def _tick(self, tick):
        if self.ending:
            return
        interval = float(self.cfg["intervalo_s"])
        if self.applied:
            self.time_in[self.applied] += interval
        if self.cfg.changed_on_disk():  # guardado desde Ajustes (o a mano): un stat cada 2 s
            self._reload_config()
        ds = self.detector.s
        s = self.sensors.sample(cpu_detail_above=min(ds.cpu_stay_limit, ds.cpu_enter_pct) if ds.cpu_enabled else None)
        d = self.detector.update(s, t=time.monotonic())  # inmune a cambios de hora
        if d.changed:
            self.reason = d.reason
            if d.mode == DEMANDING and d.signal == "juego" and self.detector.game:
                self._remember_game(self.detector.game)
        target = self._target()
        if target != self.applied:
            self._apply(target, self.reason if self.cfg["forzar"] == "auto" else _("forzado desde el menú"))
        if tick % MANUAL_CHECK_TICKS == 0:
            self._check_manual_change()
        if time.monotonic() - self._stats_t >= STATS_EVERY_S:
            self._log_stats(_("última hora"))

    def _reload_config(self):
        was_observing, was_applied = self.cfg["solo_observar"], self.applied
        if not self.cfg.load():
            return
        self.detector.s = self.cfg.detector_settings()
        set_lang(self.cfg["idioma"])
        log.info(_("configuración recargada"))
        if self.cfg["solo_observar"] and not was_observing and was_applied != EVERYDAY:
            self.cfg.data["solo_observar"] = False  # nunca dejar el boost puesto sin control
            self._apply(EVERYDAY, _("solo observar activado"))
            self.cfg.data["solo_observar"] = True
        self.applied = None  # vuelve a aplicar el modo actual con los valores nuevos
        self._apply(self._target(), _("configuración guardada") if self.cfg["forzar"] == "auto" else _("forzado en Ajustes"))

    def _remember_game(self, exe):
        seen = [g for g in self.cfg["juegos_detectados"] if g != exe]
        self.cfg["juegos_detectados"] = [exe] + seen[:14]

    def _target(self):
        forced = self.cfg["forzar"]
        return forced if forced in (EVERYDAY, DEMANDING) else self.detector.mode

    # ------------------------------------------------------------------------------------- aplicar plan
    def _apply(self, mode, reason, ui=True):
        """ui=False: sin tocar el ícono ni estado.json (al apagar Windows, el Explorador puede no responder)."""
        previous = self.applied
        self.applied = mode
        if self.cfg["solo_observar"]:
            if previous != mode:
                log.info(_("[solo observar] pasaría a %s · %s"), _(LABEL[mode].upper()), reason)
            if ui:
                self._refresh(previous != mode, reason)
            return
        scheme, values = self.cfg.mode_values(mode)
        try:
            changes = power.apply(scheme, values)
        except power.PowerError as e:
            log.error(_("no se pudo pasar a %s: %s"), _(LABEL[mode].upper()), e)
            self.applied = previous
            if ui:
                self._notify(_("No se pudo cambiar el plan de energía: {error}", error=e))
            return
        self.expected_scheme = scheme
        if changes or previous != mode:
            self.switches += previous is not None and previous != mode
            log.info("→ %s · %s · %s", _(LABEL[mode].upper()), reason, ", ".join(changes) or _("ya estaba así"))
        if ui:
            self._refresh(previous is not None and previous != mode, reason)

    def _check_manual_change(self):
        if self.cfg["solo_observar"] or self.expected_scheme is None:
            return
        try:
            now = power.active_scheme()
        except power.PowerError:
            return
        if now != self.expected_scheme:
            log.info(_("el plan cambió por fuera de QuietBoost (ahora: %s): se respeta hasta el próximo cambio de modo"),
                     self._describe())
            self.expected_scheme = now

    def _describe(self):
        try:
            return power.describe()
        except power.PowerError as e:
            return f"? ({e})"

    def _log_stats(self, label):
        now, cpu = time.monotonic(), winsys.process_cpu_seconds()
        elapsed = max(now - self._stats_t, 1e-3)
        own = 100 * (cpu - self._stats_cpu) / elapsed
        log.info(_("resumen (%s): silencioso %.0f min, rendimiento %.0f min, %d cambios · CPU propia %.2f %% de un hilo"),
                 label, self.time_in[EVERYDAY] / 60, self.time_in[DEMANDING] / 60, self.switches, own)
        self._stats_t, self._stats_cpu = now, cpu
        self.time_in = {EVERYDAY: 0.0, DEMANDING: 0.0}
        self.switches = 0

    # ------------------------------------------------------------------------------------------- bandeja
    def _refresh(self, changed, reason):
        mode = self.applied or EVERYDAY
        if changed:
            self.since = time.time()
        self._write_state(mode, reason)
        muted = self.cfg["solo_observar"] or self.cfg["forzar"] != "auto"
        self.icon.icon = make_icon(mode, muted=muted)
        self.icon.title = self._status_text()[:127]
        try:
            self.icon.update_menu()
        except Exception:
            pass
        if changed and self.cfg["avisar"]:
            self._notify(_("Modo {mode}: {reason}", mode=_(LABEL[mode]), reason=reason))

    def _write_state(self, mode, reason):
        """estado.json: lo lee la ventana de Ajustes para mostrar el modo actual."""
        state = {"modo": mode, "motivo": reason, "desde": self.since, "estado": self._status_text(),
                 "solo_observar": self.cfg["solo_observar"], "forzar": self.cfg["forzar"]}
        try:
            tmp = self.dir / "estado.tmp"
            tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.dir / "estado.json")
        except OSError:
            pass

    def _notify(self, text):
        try:
            self.icon.notify(text[:250], APP_NAME)
        except Exception:
            log.debug("no se pudo mostrar el aviso", exc_info=True)

    def _status_text(self, *_args):
        mode = self.applied or EVERYDAY
        m = self.cfg[mode]
        observing = self.cfg["solo_observar"]
        plan = power.scheme_name(m["plan"]) if not observing else _("sin cambiar el plan")
        extra = "" if self.cfg["forzar"] == "auto" else _(" · forzado")
        detail = _("{plan}, máx. {max} %", plan=plan, max=m["max_cpu"]) if not observing else plan
        return _("{app} · {mode} ({detail}){extra}", app=APP_NAME, mode=_(LABEL[mode]), detail=detail, extra=extra)

    def _reason_text(self, *_args):
        return _("Motivo: {reason}", reason=self.reason)[:120]

    def _set_force(self, value):
        def action(*_args):
            with self.lock:
                self.cfg["forzar"] = value
                log.info(_("menú: %s"), {"auto": _("automático"), EVERYDAY: _("siempre silencioso"),
                                      DEMANDING: _("siempre rendimiento")}[value])
                self.reason = _("forzado desde el menú") if value != "auto" else _("automático")
                self._apply(self._target(), self.reason)
        return action

    def _toggle_observe(self, *_args):
        with self.lock:
            turning_on = not self.cfg["solo_observar"]
            if turning_on and self.applied != EVERYDAY:
                self._apply(EVERYDAY, _("solo observar activado"))  # nunca dejar el boost puesto sin control
            self.cfg["solo_observar"] = turning_on
            log.info(_("menú: solo observar %s"), _("activado") if turning_on else _("desactivado"))
            self.applied = None if not turning_on else self.applied
            self._apply(self._target(), self.reason)

    def _toggle_notify(self, *_args):
        self.cfg["avisar"] = not self.cfg["avisar"]

    def _toggle_autostart(self, *_args):
        enabled = not winsys.autostart_enabled()
        winsys.set_autostart(enabled)
        log.info(_("menú: inicio con Windows %s"), _("activado") if enabled else _("desactivado"))

    def _show_status(self, *_args):
        self._notify(f"{self._status_text()}\n{self._reason_text()}")

    def _menu(self):
        M, SEP = pystray.MenuItem, pystray.Menu.SEPARATOR
        forced = lambda v: (lambda item: self.cfg["forzar"] == v)  # noqa: E731
        return pystray.Menu(
            M(self._status_text, self._show_status),
            M(self._reason_text, None, enabled=False),
            SEP,
            M(lambda i: _("Automático"), self._set_force("auto"), checked=forced("auto"), radio=True),
            M(lambda i: _("Siempre silencioso"), self._set_force(EVERYDAY), checked=forced(EVERYDAY), radio=True),
            M(lambda i: _("Siempre rendimiento"), self._set_force(DEMANDING), checked=forced(DEMANDING), radio=True),
            SEP,
            M(lambda i: _("Solo observar (no cambia el plan)"), self._toggle_observe, checked=lambda i: self.cfg["solo_observar"]),
            M(lambda i: _("Avisar al cambiar de modo"), self._toggle_notify, checked=lambda i: self.cfg["avisar"]),
            M(lambda i: _("Iniciar con Windows"), self._toggle_autostart, checked=lambda i: winsys.autostart_enabled()),
            SEP,
            M(lambda i: _("Ajustes…"), lambda *_args: winsys.open_settings(), default=True),
            M(lambda i: _("Ver registro"), lambda *_args: winsys.open_file(self.log_path)),
            M(lambda i: _("Salir"), self.quit),
        )


def main():
    if "--ajustes" in sys.argv[1:]:
        from .settings_ui import main as settings_main
        settings_main()
        return
    if not winsys.single_instance():
        from .config import Config as _Config
        set_lang(_Config(winsys.data_dir() / "config.json")["idioma"])
        winsys.message_box(_("{app} ya está funcionando: búscalo en la bandeja del sistema (junto al reloj).",
                             app=APP_NAME), APP_NAME)
        return
    App().run()
