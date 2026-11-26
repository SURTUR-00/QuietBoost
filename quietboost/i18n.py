"""Español / inglés. El texto en español es la clave; EN tiene su traducción.

Idioma: "auto" (el de Windows: español si la interfaz de Windows está en español, inglés en cualquier otro caso),
"es" o "en" (config.json → "idioma", o Ajustes → General).
"""
import ctypes

_lang = None


def detect():
    try:
        lid = ctypes.WinDLL("kernel32").GetUserDefaultUILanguage()
    except (OSError, AttributeError):
        return "en"
    return "es" if (lid & 0x3FF) == 0x0A else "en"  # LANG_SPANISH, cualquier país


def set_lang(pref):
    global _lang
    _lang = pref if pref in ("es", "en") else detect()


def lang():
    return _lang or detect()


def _(text, **kw):
    out = text if lang() == "es" else EN.get(text, text)
    return out.format(**kw) if kw else out


EN = {
    # ------------------------------------------------------------------ modos y estado
    "Silencioso": "Quiet",
    "Rendimiento": "Performance",
    "Modo silencioso": "Quiet mode",
    "Modo rendimiento": "Performance mode",
    "SILENCIOSO": "QUIET",
    "RENDIMIENTO": "PERFORMANCE",
    "Modo {mode}: {reason}": "{mode} mode: {reason}",
    "{app} · {mode} ({detail}){extra}": "{app} · {mode} ({detail}){extra}",
    "{plan}, máx. {max} %": "{plan}, max {max} %",
    "sin cambiar el plan": "not changing the plan",
    " · forzado": " · fixed",
    "Motivo: {reason}": "Reason: {reason}",
    "{app} ya está funcionando: búscalo en la bandeja del sistema (junto al reloj).":
        "{app} is already running: look for it in the system tray (next to the clock).",
    "No se pudo cambiar el plan de energía: {error}": "Couldn't change the power plan: {error}",
    # ------------------------------------------------------------------ menú de la bandeja
    "Automático": "Automatic",
    "Siempre silencioso": "Always quiet",
    "Siempre rendimiento": "Always performance",
    "Solo observar (no cambia el plan)": "Watch only (doesn't change the plan)",
    "Avisar al cambiar de modo": "Notify on mode change",
    "Iniciar con Windows": "Start with Windows",
    "Ajustes…": "Settings…",
    "Ver registro": "Open log",
    "Salir": "Quit",
    # ------------------------------------------------------------------ registro
    "──── %s %s · Windows %s · plan al iniciar: %s · inicio con Windows: %s":
        "──── %s %s · Windows %s · plan at start: %s · start with Windows: %s",
    "sí": "yes",
    "no": "no",
    "no se pudo leer el uso de la GPU (contador GPU Engine): solo funcionarán la lista de permitidos y la carga de CPU":
        "couldn't read GPU usage (GPU Engine counter): only the always-performance list and CPU load will work",
    "modo SOLO OBSERVAR: registra lo que haría, pero no cambia el plan":
        "WATCH-ONLY mode: logs what it would do, but doesn't change the plan",
    "inicio de QuietBoost": "QuietBoost started",
    "cierre inesperado": "unexpected exit",
    "%s: el detector no respondió, se restaura igual": "%s: the detector didn't respond, restoring anyway",
    "no se pudo enganchar el aviso de apagado de Windows": "couldn't hook the Windows shutdown notice",
    "Windows se apaga o cierra la sesión": "Windows is shutting down or signing out",
    "──── fin (apagado)": "──── end (shutdown)",
    "apagado cancelado: QuietBoost sigue funcionando": "shutdown cancelled: QuietBoost keeps running",
    "salida de QuietBoost": "QuietBoost closed",
    "al salir": "on exit",
    "──── fin": "──── end",
    "inicio con Windows actualizado a la ubicación nueva": "start with Windows updated to the new location",
    "error en el detector (sigue funcionando)": "detector error (still running)",
    "forzado desde el menú": "set from the menu",
    "última hora": "last hour",
    "configuración recargada": "settings reloaded",
    "solo observar activado": "watch only turned on",
    "configuración guardada": "settings saved",
    "forzado en Ajustes": "set in Settings",
    "[solo observar] pasaría a %s · %s": "[watch only] would switch to %s · %s",
    "no se pudo pasar a %s: %s": "couldn't switch to %s: %s",
    "ya estaba así": "already set",
    "el plan cambió por fuera de QuietBoost (ahora: %s): se respeta hasta el próximo cambio de modo":
        "the plan was changed outside QuietBoost (now: %s): kept until the next mode switch",
    "resumen (%s): silencioso %.0f min, rendimiento %.0f min, %d cambios · CPU propia %.2f %% de un hilo":
        "summary (%s): quiet %.0f min, performance %.0f min, %d switches · own CPU %.2f %% of one thread",
    "menú: %s": "menu: %s",
    "automático": "automatic",
    "siempre silencioso": "always quiet",
    "siempre rendimiento": "always performance",
    "menú: solo observar %s": "menu: watch only %s",
    "menú: inicio con Windows %s": "menu: start with Windows %s",
    "activado": "on",
    "desactivado": "off",
    "el plan %s no existe en este PC: uso Equilibrado": "plan %s doesn't exist on this PC: using Balanced",
    "config.json no se pudo leer (%s): sigo con la configuración anterior":
        "config.json couldn't be read (%s): keeping the previous settings",
    # ------------------------------------------------------------------ motivos (detector, planes)
    "juego en primer plano": "game in the foreground",
    "proceso de la lista abierto": "listed program open",
    "carga de CPU sostenida": "sustained CPU load",
    "{what}: {detail}, {secs} s seguidos": "{what}: {detail}, {secs} s in a row",
    "sin juego ni carga durante {secs} s (antes: {was})": "no game or load for {secs} s (before: {was})",
    "{game} detrás (3D {pct} %)": "{game} in the background (3D {pct} %)",
    "plan activo: {name}": "active plan: {name}",
    "estado máx. CPU": "max CPU state",
    "{name} (máx. {mx} %, EPP {epp})": "{name} (max {mx} %, EPP {epp})",
    # ------------------------------------------------------------------ config.json (_ayuda)
    "plan (GUID), max_cpu = estado máximo del procesador en CA (%), epp = preferencia de rendimiento energético en CA "
    "(0 = rendimiento, 100 = ahorro; null = no tocar)":
        "plan (GUID), max_cpu = maximum processor state on AC (%), epp = energy performance preference on AC "
        "(0 = performance, 100 = saving; null = leave as is)",
    "auto (detección), silencioso o rendimiento": "auto (detection), silencioso (quiet) or rendimiento (performance)",
    "true = registra lo que haría pero no cambia el plan": "true = logs what it would do but doesn't change the plan",
    "procesos (ej. \"juego.exe\") que activan el modo rendimiento mientras estén abiertos":
        "programs (e.g. \"game.exe\") that turn on performance mode while they're open",
    "procesos que nunca cuentan como juego (se suman a una lista interna: navegadores, Steam, Discord...)":
        "programs that never count as a game (added to a built-in list: browsers, Steam, Discord...)",
    "procesos que no cuentan para la carga de CPU (se suman a una lista interna: antivirus, Windows Update...)":
        "programs that don't count toward CPU load (added to a built-in list: antivirus, Windows Update...)",
    "uso 3D de la app en primer plano para considerarla juego": "3D use of the foreground app to count it as a game",
    "ídem si la app cubre todo el monitor (pantalla completa o sin bordes)":
        "same, when the app covers the whole monitor (fullscreen or borderless)",
    "segundos seguidos con juego/carga para pasar a rendimiento": "seconds in a row with a game/load before performance",
    "segundos seguidos sin juego/carga para volver a silencioso": "seconds in a row without a game/load before quiet",
    "true = la carga de CPU sostenida también activa el modo rendimiento":
        "true = sustained CPU load also turns on performance mode",
    "mínimo para seguir en rendimiento por CPU (se usa la mitad de cpu_entrar_pct si es mayor)":
        "minimum CPU load to stay in performance (half of cpu_entrar_pct is used if that's higher)",
    "los últimos juegos que activaron el modo rendimiento (los anota la app; para elegir en Ajustes)":
        "the last games that turned on performance mode (noted by the app; offered in Settings)",
    "auto (el idioma de Windows), es o en": "auto (Windows language), es or en",
    # ------------------------------------------------------------------ ventana de Ajustes
    "{app} · Ajustes": "{app} · Settings",
    "General": "General",
    "Detección": "Detection",
    "Juegos": "Games",
    "Planes": "Plans",
    "Modo": "Mode",
    "Automático cambia solo según lo que hagas. Los otros dos lo fijan (el ícono se pone gris).":
        "Automatic switches on its own based on what you're doing. The other two fix it (the icon turns gray).",
    "Avisar al cambiar de modo (notificación de Windows)": "Notify on mode change (Windows notification)",
    "Solo observar (anota lo que haría, sin cambiar el plan)":
        "Watch only (logs what it would do, without changing the plan)",
    "Carpeta de datos": "Data folder",
    "Idioma": "Language",
    "Automático (Windows)": "Automatic (Windows)",
    "Pasar a rendimiento tras": "Switch to performance after",
    "Tiempo seguido jugando antes de cambiar. Abrir Steam, una app o una tarea corta no llega a este tiempo.":
        "How long you need to be playing before it switches. Opening Steam, an app or a short task doesn't last "
        "that long.",
    "Volver a silencioso tras": "Back to quiet after",
    "Tiempo seguido sin juego antes de volver. Un alt-tab o una pantalla de carga no lo devuelven.":
        "How long without a game before it switches back. An alt-tab or a loading screen doesn't bring it back.",
    "Uso 3D mínimo de un juego en ventana": "Minimum 3D use for a windowed game",
    "Navegadores, Steam y Discord marcan 0 % (dibujan en otro proceso).":
        "Browsers, Steam and Discord show 0 % (they draw in another process).",
    "Uso 3D mínimo a pantalla completa": "Minimum 3D use in fullscreen",
    "Más bajo, para juegos livianos a 60 fps (algunos marcan 20–35 % en menús).":
        "Lower, for light games at 60 fps (some sit at 20–35 % in menus).",
    "También con carga de CPU sostenida (compilar, renderizar…)": "Also on sustained CPU load (compiling, rendering…)",
    "CPU mínima": "Minimum CPU",
    "Sin contar antivirus, Windows Update ni Steam. Apagado por defecto: así una tarea de fondo larga no calienta "
    "el PC.":
        "Not counting antivirus, Windows Update or Steam. Off by default, so a long background task doesn't heat "
        "up the PC.",
    "detectado como juego": "detected as a game",
    "Siempre en rendimiento": "Always performance",
    "Juegos que no se detectan solos (muy livianos o en ventana pequeña): mientras estén abiertos, modo "
    "rendimiento.":
        "Games that aren't detected on their own (very light or in a small window): performance mode while they're "
        "open.",
    "Nunca cuentan como juego": "Never count as a game",
    "Apps 3D que no quieres que activen el modo (además de la lista interna: navegadores, Steam, Discord, "
    "reproductores…).":
        "3D apps you don't want to trigger it (on top of the built-in list: browsers, Steam, Discord, players…).",
    "Añadir…": "Add…",
    "Añadir": "Add",
    "Quitar": "Remove",
    "(vacía)": "(empty)",
    "Añadir programa": "Add a program",
    "Elige un programa abierto o un juego detectado": "Pick an open program or a detected game",
    "No hay sugerencias: escribe el nombre abajo.": "No suggestions: type the name below.",
    "o escribe el ejecutable, p. ej. juego.exe": "or type the executable, e.g. game.exe",
    "Plan de energía": "Power plan",
    "Estado máximo del procesador": "Maximum processor state",
    "99 % apaga el boost (CPU más fresca); 100 % lo permite (máxima frecuencia).":
        "99 % turns boost off (cooler CPU); 100 % allows it (highest clocks).",
    "Fijar EPP (preferencia de rendimiento energético)": "Set EPP (energy performance preference)",
    "0 = sube el reloj enseguida (más fluido); 100 = lo más lento posible (ahorro).":
        "0 = clocks up right away (smoother); 100 = as slow as possible (saving).",
    "(otro)": "(other)",
    "Restablecer": "Reset",
    "Cancelar": "Cancel",
    "Guardar": "Save",
    "Valores por defecto: pulsa Guardar para aplicarlos.": "Defaults loaded: press Save to apply them.",
    "Guardado. Se aplica en unos segundos.": "Saved. It applies in a few seconds.",
    "Guardado. QuietBoost no está abierto: se aplicará al abrirlo.":
        "Saved. QuietBoost isn't running: it will apply when it opens.",
    "{app} no está abierto": "{app} isn't running",
    "Los ajustes se guardan igual y se aplican al abrir QuietBoost.":
        "Settings are still saved and apply when QuietBoost opens.",
    "Modo silencioso desde las {time}": "Quiet mode since {time}",
    "Modo rendimiento desde las {time}": "Performance mode since {time}",
    " · solo observando": " · watching only",
    " · fijado": " · fixed",
    # ------------------------------------------------------------------ error al iniciar
    "QuietBoost no pudo iniciar.\n\n{text}\n\nDetalle en {path}": "QuietBoost couldn't start.\n\n{text}\n\nDetails in {path}",
}
