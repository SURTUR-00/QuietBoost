"""Ventana de Ajustes (CustomTkinter). Es un proceso aparte (QuietBoost.exe --ajustes): la app de la bandeja nunca
carga la interfaz, así que su consumo en reposo no cambia. Guarda config.json; la bandeja lo relee en ~2 s."""
import copy
import time

import customtkinter as ctk

from . import power, winsys
from .config import DEFAULTS, Config
from .detector import DEMANDING, EVERYDAY
from .i18n import _, set_lang
from .icon import make_icon, save_ico
from .version import APP_NAME, VERSION

SETTINGS_MUTEX = "Local\\QuietBoost.Ajustes"
TEAL, TEAL_HOVER, AMBER = "#14B8A6", "#0F9488", "#F59E0B"
MUTED = ("#6B7280", "#9CA3AF")
CARD = ("#F3F4F6", "#1F2430")
FORCE_LABELS = {"auto": "Automático", EVERYDAY: "Siempre silencioso", DEMANDING: "Siempre rendimiento"}
LANGS = {"auto": "Automático (Windows)", "es": "Español", "en": "English"}


def title():
    return _("{app} · Ajustes", app=APP_NAME)


def font(size=13, weight="normal"):
    return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)


def fmt_s(v):
    v = int(round(v))
    if v < 60:
        return f"{v} s"
    m, s = divmod(v, 60)
    return f"{m} min" + (f" {s} s" if s else "")


def fmt_pct(v):
    return f"{int(round(v))} %"


class SliderRow(ctk.CTkFrame):
    def __init__(self, master, label, lo, hi, step, value, fmt=fmt_pct, hint=None):
        super().__init__(master, fg_color="transparent")
        self.fmt, self.lo, self.step = fmt, lo, step
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text=label, font=font(13)).pack(side="left")
        self.value_label = ctk.CTkLabel(top, text="", font=font(13, "bold"))
        self.value_label.pack(side="right")
        self.slider = ctk.CTkSlider(self, from_=lo, to=hi, number_of_steps=max(1, int(round((hi - lo) / step))),
                                    command=self._changed, button_color=TEAL, button_hover_color=TEAL_HOVER,
                                    progress_color=TEAL)
        self.slider.pack(fill="x", pady=(2, 0))
        if hint:
            ctk.CTkLabel(self, text=hint, font=font(11), text_color=MUTED, justify="left", anchor="w",
                         wraplength=520).pack(fill="x")
        self.set(value)

    def _changed(self, v):
        self.value_label.configure(text=self.fmt(v))

    def set(self, v):
        self.slider.set(v)
        self._changed(v)

    def get(self):
        return round(self.lo + round((self.slider.get() - self.lo) / self.step) * self.step, 3)

    def enable(self, on):
        self.slider.configure(state="normal" if on else "disabled",
                              button_color=TEAL if on else ("#9CA3AF", "#4B5563"),
                              progress_color=TEAL if on else ("#9CA3AF", "#4B5563"))


class ProcessList(ctk.CTkFrame):
    """Lista de ejecutables con _("Quitar") y un _("Añadir…") que ofrece juegos detectados y ventanas abiertas."""

    def __init__(self, master, title, hint, items, suggestions):
        super().__init__(master, fg_color=CARD, corner_radius=10)
        self.items = list(items)
        self.suggestions = suggestions  # función → [(exe, descripción)]
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=12, pady=(10, 0))
        ctk.CTkLabel(head, text=title, font=font(14, "bold")).pack(side="left")
        ctk.CTkButton(head, text=_("Añadir…"), width=90, height=28, font=font(12), fg_color=TEAL,
                      hover_color=TEAL_HOVER, command=self._add_dialog).pack(side="right")
        ctk.CTkLabel(self, text=hint, font=font(11), text_color=MUTED, justify="left", anchor="w",
                     wraplength=500).pack(fill="x", padx=12)
        self.rows = ctk.CTkFrame(self, fg_color="transparent")
        self.rows.pack(fill="x", padx=12, pady=(4, 10))
        self._render()

    def _render(self):
        for w in self.rows.winfo_children():
            w.destroy()
        if not self.items:
            ctk.CTkLabel(self.rows, text=_("(vacía)"), font=font(12), text_color=MUTED).pack(anchor="w")
        for exe in self.items:
            row = ctk.CTkFrame(self.rows, fg_color="transparent")
            row.pack(fill="x", pady=1)
            ctk.CTkLabel(row, text=exe, font=font(13)).pack(side="left")
            ctk.CTkButton(row, text=_("Quitar"), width=64, height=24, font=font(11), fg_color="transparent",
                          border_width=1, border_color=("#D1D5DB", "#4B5563"), text_color=("#374151", "#D1D5DB"),
                          hover_color=("#E5E7EB", "#374151"), command=lambda e=exe: self._remove(e)).pack(side="right")

    def _remove(self, exe):
        self.items = [i for i in self.items if i != exe]
        self._render()

    def add(self, exe):
        exe = exe.strip().lower()
        if not exe:
            return
        if not exe.endswith(".exe"):
            exe += ".exe"
        if exe not in self.items:
            self.items.append(exe)
            self._render()

    def set_items(self, items):
        self.items = list(items)
        self._render()

    def _add_dialog(self):
        AddDialog(self.winfo_toplevel(), self, self.suggestions())


class AddDialog(ctk.CTkToplevel):
    def __init__(self, parent, target, suggestions):
        super().__init__(parent)
        self.target = target
        self.title(_("Añadir programa"))
        self.geometry("460x480")
        self.transient(parent)
        self.after(50, self.grab_set)
        ctk.CTkLabel(self, text=_("Elige un programa abierto o un juego detectado"), font=font(14, "bold")).pack(
            anchor="w", padx=16, pady=(14, 4))
        box = ctk.CTkScrollableFrame(self, fg_color=CARD)
        box.pack(fill="both", expand=True, padx=16, pady=4)
        if not suggestions:
            ctk.CTkLabel(box, text=_("No hay sugerencias: escribe el nombre abajo."), font=font(12),
                         text_color=MUTED).pack(anchor="w", pady=6)
        for exe, desc in suggestions:
            text = f"{exe}   ·   {desc}" if desc else exe
            ctk.CTkButton(box, text=text[:70], anchor="w", height=30, font=font(12), fg_color="transparent",
                          text_color=("#111827", "#E5E7EB"), hover_color=("#E5E7EB", "#374151"),
                          command=lambda e=exe: self._pick(e)).pack(fill="x", pady=1)
        manual = ctk.CTkFrame(self, fg_color="transparent")
        manual.pack(fill="x", padx=16, pady=(6, 14))
        self.entry = ctk.CTkEntry(manual, placeholder_text=_("o escribe el ejecutable, p. ej. juego.exe"), font=font(12))
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda _: self._pick(self.entry.get()))
        ctk.CTkButton(manual, text=_("Añadir"), width=80, fg_color=TEAL, hover_color=TEAL_HOVER, font=font(12),
                      command=lambda: self._pick(self.entry.get())).pack(side="left", padx=(8, 0))

    def _pick(self, exe):
        if exe.strip():
            self.target.add(exe)
            self.destroy()


class PlanBox(ctk.CTkFrame):
    def __init__(self, master, mode, values, schemes):
        super().__init__(master, fg_color=CARD, corner_radius=10)
        self.schemes = schemes  # [(guid, nombre)]
        color = TEAL if mode == EVERYDAY else AMBER
        ctk.CTkLabel(self, text=_("Modo silencioso" if mode == EVERYDAY else "Modo rendimiento"), font=font(14, "bold"), text_color=color).pack(
            anchor="w", padx=12, pady=(10, 2))
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=2)
        ctk.CTkLabel(row, text=_("Plan de energía"), font=font(13)).pack(side="left")
        self.plan = ctk.CTkOptionMenu(row, values=[n for __, n in schemes] or ["?"], width=200, font=font(12),
                                      fg_color=("#E5E7EB", "#2B3240"), button_color=("#D1D5DB", "#374151"),
                                      button_hover_color=("#9CA3AF", "#4B5563"), text_color=("#111827", "#E5E7EB"))
        self.plan.pack(side="right")
        self.max_cpu = SliderRow(self, _("Estado máximo del procesador"), 50, 100, 1, 100,
                                 hint=_("99 % apaga el boost (CPU más fresca); 100 % lo permite (máxima frecuencia)."))
        self.max_cpu.pack(fill="x", padx=12, pady=(6, 2))
        epp_row = ctk.CTkFrame(self, fg_color="transparent")
        epp_row.pack(fill="x", padx=12, pady=(6, 0))
        self.epp_on = ctk.CTkSwitch(epp_row, text=_("Fijar EPP (preferencia de rendimiento energético)"), font=font(13),
                                    progress_color=TEAL, command=self._epp_toggled)
        self.epp_on.pack(side="left")
        self.epp = SliderRow(self, "EPP", 0, 100, 5, 0, fmt=lambda v: str(int(round(v))),
                             hint=_("0 = sube el reloj enseguida (más fluido); 100 = lo más lento posible (ahorro)."))
        self.epp.pack(fill="x", padx=12, pady=(2, 10))
        self.set(values)

    def _epp_toggled(self):
        self.epp.enable(bool(self.epp_on.get()))

    def set(self, values):
        guid = values.get("plan")
        name = next((n for g, n in self.schemes if g == guid), None)
        if name is None and guid:
            name = _("(otro)") + f" {guid[:8]}…"
            self.schemes.append((guid, name))
            self.plan.configure(values=[n for __, n in self.schemes])
        self.plan.set(name or "")
        self.max_cpu.set(values.get("max_cpu") or 100)
        epp = values.get("epp")
        (self.epp_on.select if epp is not None else self.epp_on.deselect)()
        self.epp.set(epp if epp is not None else 0)
        self._epp_toggled()

    def get(self):
        name = self.plan.get()
        guid = next((g for g, n in self.schemes if n == name), None)
        return {"plan": guid, "max_cpu": int(self.max_cpu.get()), "epp": int(self.epp.get()) if self.epp_on.get() else None}


class SettingsWindow(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("dark-blue")
        super().__init__()
        self.dir = winsys.data_dir()
        self.cfg = Config(self.dir / "config.json")
        set_lang(self.cfg["idioma"])
        self.title(title())
        self.geometry("640x700")
        self.minsize(560, 560)
        ico = self.dir / "quietboost.ico"
        if not ico.exists():
            try:
                save_ico(ico)
            except OSError:
                pass
        if ico.exists():
            self.after(300, lambda: self.iconbitmap(str(ico)))  # CTk pone su ícono a los 200 ms

        self._build_header()
        tabs = ctk.CTkTabview(self, segmented_button_selected_color=TEAL,
                              segmented_button_selected_hover_color=TEAL_HOVER)
        tabs.pack(fill="both", expand=True, padx=16, pady=(4, 0))
        tabs._segmented_button.configure(font=font(13), height=32)
        self._build_general(tabs.add(_("General")))
        self._build_detection(tabs.add(_("Detección")))
        self._build_games(tabs.add(_("Juegos")))
        self._build_plans(tabs.add(_("Planes")))
        self._build_footer()
        self._load(self.cfg.data)
        self._refresh_state()

    # --------------------------------------------------------------------------------------------- partes
    def _build_header(self):
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(16, 4))
        self._icons = {m: ctk.CTkImage(make_icon(m, size=96), size=(44, 44)) for m in (EVERYDAY, DEMANDING)}
        self._icons["gris"] = ctk.CTkImage(make_icon(EVERYDAY, muted=True, size=96), size=(44, 44))
        self.icon_label = ctk.CTkLabel(head, text="", image=self._icons[EVERYDAY])
        self.icon_label.pack(side="left")
        text = ctk.CTkFrame(head, fg_color="transparent")
        text.pack(side="left", fill="x", expand=True, padx=(12, 0))
        self.state_label = ctk.CTkLabel(text, text=APP_NAME, font=font(18, "bold"), anchor="w")
        self.state_label.pack(fill="x")
        self.reason_label = ctk.CTkLabel(text, text="", font=font(12), text_color=MUTED, anchor="w", justify="left",
                                         wraplength=520)
        self.reason_label.pack(fill="x")

    def _build_general(self, tab):
        ctk.CTkLabel(tab, text=_("Modo"), font=font(14, "bold")).pack(anchor="w", padx=8, pady=(8, 2))
        self.force = ctk.CTkSegmentedButton(tab, values=[_(v) for v in FORCE_LABELS.values()], font=font(12),
                                            selected_color=TEAL, selected_hover_color=TEAL_HOVER)
        self.force.pack(fill="x", padx=8)
        ctk.CTkLabel(tab, text=_("Automático cambia solo según lo que hagas. Los otros dos lo fijan (el ícono se pone gris)."),
                     font=font(11), text_color=MUTED, wraplength=540, justify="left", anchor="w").pack(
            fill="x", padx=8, pady=(2, 12))
        self.autostart = ctk.CTkSwitch(tab, text=_("Iniciar con Windows"), font=font(13), progress_color=TEAL)
        self.autostart.pack(anchor="w", padx=8, pady=6)
        self.notify = ctk.CTkSwitch(tab, text=_("Avisar al cambiar de modo (notificación de Windows)"), font=font(13),
                                    progress_color=TEAL)
        self.notify.pack(anchor="w", padx=8, pady=6)
        self.observe = ctk.CTkSwitch(tab, text=_("Solo observar (anota lo que haría, sin cambiar el plan)"), font=font(13),
                                     progress_color=TEAL)
        self.observe.pack(anchor="w", padx=8, pady=6)
        lang_row = ctk.CTkFrame(tab, fg_color="transparent")
        lang_row.pack(anchor="w", padx=8, pady=(10, 0))
        ctk.CTkLabel(lang_row, text=_("Idioma"), font=font(13)).pack(side="left", padx=(0, 12))
        self.lang = ctk.CTkOptionMenu(lang_row, values=[_(v) for v in LANGS.values()], width=190, font=font(12),
                                      fg_color=("#E5E7EB", "#2B3240"), button_color=("#D1D5DB", "#374151"),
                                      button_hover_color=("#9CA3AF", "#4B5563"), text_color=("#111827", "#E5E7EB"))
        self.lang.pack(side="left")
        row = ctk.CTkFrame(tab, fg_color="transparent")
        row.pack(anchor="w", padx=8, pady=(18, 4))
        for text, cmd in ((_("Ver registro"), lambda: winsys.open_file(self.dir / "quietboost.log")),
                          (_("Carpeta de datos"), lambda: winsys.open_file(self.dir))):
            ctk.CTkButton(row, text=text, width=140, font=font(12), fg_color="transparent", border_width=1,
                          border_color=("#D1D5DB", "#4B5563"), text_color=("#374151", "#D1D5DB"),
                          hover_color=("#E5E7EB", "#374151"), command=cmd).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(tab, text=f"{APP_NAME} {VERSION}", font=font(11), text_color=MUTED).pack(side="bottom", anchor="e",
                                                                                            padx=8, pady=4)

    def _build_detection(self, tab):
        box = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        box.pack(fill="both", expand=True)
        d = DEFAULTS
        self.enter = SliderRow(box, _("Pasar a rendimiento tras"), 10, 60, 5, d["entrar_s"], fmt_s,
                               _("Tiempo seguido jugando antes de cambiar. Abrir Steam, una app o una tarea corta "
                                 "no llega a este tiempo."))
        self.back = SliderRow(box, _("Volver a silencioso tras"), 30, 300, 15, d["volver_s"], fmt_s,
                              _("Tiempo seguido sin juego antes de volver. Un alt-tab o una pantalla de carga no "
                                "lo devuelven."))
        self.gpu = SliderRow(box, _("Uso 3D mínimo de un juego en ventana"), 10, 80, 5, d["gpu_juego_pct"], fmt_pct,
                             _("Navegadores, Steam y Discord marcan 0 % (dibujan en otro proceso)."))
        self.gpu_full = SliderRow(box, _("Uso 3D mínimo a pantalla completa"), 3, 40, 1, d["gpu_pantalla_completa_pct"],
                                  fmt_pct, _("Más bajo, para juegos livianos a 60 fps (algunos marcan 20–35 % en menús)."))
        for w in (self.enter, self.back, self.gpu, self.gpu_full):
            w.pack(fill="x", padx=8, pady=8)
        self.cpu_on = ctk.CTkSwitch(box, text=_("También con carga de CPU sostenida (compilar, renderizar…)"),
                                    font=font(13), progress_color=TEAL, command=self._cpu_toggled)
        self.cpu_on.pack(anchor="w", padx=8, pady=(12, 2))
        self.cpu = SliderRow(box, _("CPU mínima"), 15, 80, 5, d["cpu_entrar_pct"], fmt_pct,
                             _("Sin contar antivirus, Windows Update ni Steam. Apagado por defecto: así una tarea de "
                               "fondo larga no calienta el PC."))
        self.cpu.pack(fill="x", padx=8, pady=(2, 8))

    def _cpu_toggled(self):
        self.cpu.enable(bool(self.cpu_on.get()))

    def _suggestions(self):
        seen = [(g, _("detectado como juego")) for g in self.cfg["juegos_detectados"]]
        names = {g for g, __ in seen}
        try:
            apps = [(exe, t) for exe, t in winsys.visible_apps() if exe not in names and t != title()]
        except Exception:
            apps = []
        return seen + apps

    def _build_games(self, tab):
        box = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        box.pack(fill="both", expand=True)
        self.allow = ProcessList(box, _("Siempre en rendimiento"),
                                 _("Juegos que no se detectan solos (muy livianos o en ventana pequeña): mientras "
                                   "estén abiertos, modo rendimiento."), [], self._suggestions)
        self.allow.pack(fill="x", padx=4, pady=(4, 10))
        self.deny = ProcessList(box, _("Nunca cuentan como juego"),
                                _("Apps 3D que no quieres que activen el modo (además de la lista interna: "
                                  "navegadores, Steam, Discord, reproductores…)."), [], self._suggestions)
        self.deny.pack(fill="x", padx=4, pady=(0, 4))

    def _build_plans(self, tab):
        box = ctk.CTkScrollableFrame(tab, fg_color="transparent")
        box.pack(fill="both", expand=True)
        try:
            schemes = power.list_schemes()
        except Exception:
            schemes = []
        self.plan_every = PlanBox(box, EVERYDAY, DEFAULTS[EVERYDAY], list(schemes))
        self.plan_every.pack(fill="x", padx=4, pady=(4, 10))
        self.plan_demand = PlanBox(box, DEMANDING, DEFAULTS[DEMANDING], list(schemes))
        self.plan_demand.pack(fill="x", padx=4, pady=(0, 4))

    def _build_footer(self):
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=12)
        ctk.CTkButton(foot, text=_("Restablecer"), width=110, font=font(12), fg_color="transparent", border_width=1,
                      border_color=("#D1D5DB", "#4B5563"), text_color=("#374151", "#D1D5DB"),
                      hover_color=("#E5E7EB", "#374151"), command=lambda: self._load(DEFAULTS, defaults=True)).pack(
            side="left")
        self.saved = ctk.CTkLabel(foot, text="", font=font(12), text_color=TEAL)
        self.saved.pack(side="left", padx=12)
        ctk.CTkButton(foot, text=_("Guardar"), width=110, font=font(13, "bold"), fg_color=TEAL, hover_color=TEAL_HOVER,
                      command=self._save).pack(side="right")
        ctk.CTkButton(foot, text=_("Cancelar"), width=100, font=font(12), fg_color="transparent", border_width=1,
                      border_color=("#D1D5DB", "#4B5563"), text_color=("#374151", "#D1D5DB"),
                      hover_color=("#E5E7EB", "#374151"), command=self.destroy).pack(side="right", padx=8)

    # ---------------------------------------------------------------------------------- cargar / guardar
    def _load(self, data, defaults=False):
        self.force.set(_(FORCE_LABELS.get(data["forzar"], "Automático")))
        self.lang.set(_(LANGS.get(data.get("idioma", "auto"), LANGS["auto"])))
        if not defaults:
            (self.autostart.select if winsys.autostart_enabled() else self.autostart.deselect)()
        for switch, key in ((self.notify, "avisar"), (self.observe, "solo_observar"), (self.cpu_on, "cpu_activa")):
            (switch.select if data[key] else switch.deselect)()
        self.enter.set(data["entrar_s"])
        self.back.set(data["volver_s"])
        self.gpu.set(data["gpu_juego_pct"])
        self.gpu_full.set(data["gpu_pantalla_completa_pct"])
        self.cpu.set(data["cpu_entrar_pct"])
        self._cpu_toggled()
        self.allow.set_items(data["permitidos"])
        self.deny.set_items(data["excluidos"])
        self.plan_every.set(copy.deepcopy(data[EVERYDAY]))
        self.plan_demand.set(copy.deepcopy(data[DEMANDING]))
        self.saved.configure(text=_("Valores por defecto: pulsa Guardar para aplicarlos.") if defaults else "")

    def _save(self):
        self.cfg.load()  # por si la bandeja cambió algo mientras tanto (juegos detectados, menú)
        d = self.cfg.data
        d["forzar"] = next(k for k, v in FORCE_LABELS.items() if _(v) == self.force.get())
        old_lang = d.get("idioma", "auto")
        d["idioma"] = next(k for k, v in LANGS.items() if _(v) == self.lang.get())
        d["avisar"] = bool(self.notify.get())
        d["solo_observar"] = bool(self.observe.get())
        d["entrar_s"] = self.enter.get()
        d["volver_s"] = self.back.get()
        d["gpu_juego_pct"] = self.gpu.get()
        d["gpu_pantalla_completa_pct"] = self.gpu_full.get()
        d["cpu_activa"] = bool(self.cpu_on.get())
        d["cpu_entrar_pct"] = self.cpu.get()
        d["permitidos"] = list(self.allow.items)
        d["excluidos"] = list(self.deny.items)
        for mode, box in ((EVERYDAY, self.plan_every), (DEMANDING, self.plan_demand)):
            values = box.get()
            if values["plan"]:
                d[mode].update(values)
        self.cfg.save()
        want = bool(self.autostart.get())
        if want != winsys.autostart_enabled():
            winsys.set_autostart(want)
        running = winsys.app_running()
        self.saved.configure(text=_("Guardado. Se aplica en unos segundos.") if running else
                             _("Guardado. QuietBoost no está abierto: se aplicará al abrirlo."),
                             text_color=TEAL if running else AMBER)
        if d["idioma"] != old_lang:
            self.after(500, self._restart)  # la ventana se vuelve a abrir en el idioma nuevo

    def _restart(self):
        winsys.release_instance()
        winsys.open_settings()
        self.destroy()

    # ------------------------------------------------------------------------------------- estado en vivo
    def _refresh_state(self):
        state = None
        try:
            import json
            path = self.dir / "estado.json"
            if winsys.app_running() and path.exists():
                state = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            state = None
        if state is None:
            self.icon_label.configure(image=self._icons["gris"])
            self.state_label.configure(text=_("{app} no está abierto", app=APP_NAME))
            self.reason_label.configure(text=_("Los ajustes se guardan igual y se aplican al abrir QuietBoost."))
        else:
            mode = state.get("modo", EVERYDAY)
            muted = state.get("solo_observar") or state.get("forzar") != "auto"
            self.icon_label.configure(image=self._icons["gris" if muted else mode])
            since = time.strftime("%H:%M", time.localtime(state.get("desde", time.time())))
            extra = _(" · solo observando") if state.get("solo_observar") else (
                _(" · fijado") if state.get("forzar") != "auto" else "")
            key = "Modo silencioso desde las {time}" if mode == EVERYDAY else "Modo rendimiento desde las {time}"
            self.state_label.configure(text=_(key, time=since) + extra)
            detail = state.get("estado", "").split("(", 1)[-1].rstrip(")") if "(" in state.get("estado", "") else ""
            self.reason_label.configure(text=f"{detail} — {state.get('motivo', '')}" if detail else state.get("motivo", ""))
        self.after(2000, self._refresh_state)


def main():
    if not winsys.single_instance(SETTINGS_MUTEX):
        set_lang(Config(winsys.data_dir() / "config.json")["idioma"])
        winsys.focus_window(title())
        return
    SettingsWindow().mainloop()
