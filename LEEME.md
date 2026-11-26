# QuietBoost

**PC silencioso por defecto, boost completo solo mientras juegas.** Ícono en la bandeja de Windows que cambia el plan
de energía solo:

| Modo | Cuándo | Plan (enchufado) | Efecto |
|---|---|---|---|
| 🌙 **Silencioso** (por defecto) | Siempre que no estés jugando | *Economizador*, estado máximo del procesador **99 %** | Sin boost: las tareas de fondo no suben el reloj al máximo, la CPU se mantiene fresca y el ventilador quieto |
| ☀️ **Rendimiento** | Mientras juegas (y, si lo activas, con carga de CPU sostenida) | *Equilibrado*, estado máximo **100 %**, **EPP 0** | Boost completo y el reloj sube enseguida: juegos más fluidos |

No necesita permisos de administrador, siempre vuelve al silencioso al cerrarse o al apagar Windows, y gasta
alrededor del 0,1 % de un hilo de la CPU.

## Cómo decide

Cada 2 segundos mira, con lecturas muy baratas (~1,5 ms de CPU): la app en primer plano y cuánto usa el motor 3D de
la GPU (el mismo dato del Administrador de tareas), la carga total de la CPU y si hay abierto algún programa de tu
lista *Siempre en rendimiento*.

**Pasa a rendimiento** cuando la app en primer plano usa el 3D de forma sostenida durante **20 s** (en al menos el
80 % de las muestras): ≥ 30 % en ventana, o ≥ 8 % si cubre todo el monitor. **Vuelve al silencioso** tras **60 s
seguidos** sin juego.

Por eso **no reacciona a picos cortos**: abrir Steam, lanzar una app o una tarea de fondo de unos segundos no
alcanza. Navegadores, Steam, Discord, reproductores y lanzadores nunca cuentan como juego (y además dibujan en otro
proceso: su 3D en primer plano marca 0 %). Un alt-tab durante el juego no lo saca del modo rendimiento mientras el
juego siga dibujando detrás.

Opcional: la **carga de CPU sostenida** (compilar, renderizar) también activa el modo rendimiento. Viene apagada y no
cuenta antivirus, Windows Update ni Steam.

## Instalación

1. Descomprime `QuietBoost-<versión>-portable.zip` donde quieras (por ejemplo `%LOCALAPPDATA%\Programs\`).
2. Abre `QuietBoost\QuietBoost.exe`: aparece una luna en la bandeja (junto al reloj; Windows puede esconderla detrás
   de la flecha **^**) y el plan pasa a silencioso.
3. Clic en la luna → **Ajustes** → activa **Iniciar con Windows** → **Guardar**.

Para quitarlo: desactiva *Iniciar con Windows*, **Salir** desde la bandeja (vuelve al silencioso) y borra la carpeta
del programa y `%LOCALAPPDATA%\QuietBoost`.

## Ícono y Ajustes

- 🌙 silencioso, ☀️ rendimiento, gris si el modo está fijado o en *Solo observar*.
- **Clic**: abre **Ajustes**. **Clic derecho**: modo y motivo, *Automático / Siempre silencioso / Siempre
  rendimiento*, *Solo observar*, *Avisar al cambiar de modo*, *Iniciar con Windows*, *Ver registro* y *Salir*.
- **Ajustes** (ventana aparte, solo se carga al abrirla): *General* (modo, inicio con Windows, avisos, solo observar,
  idioma), *Detección* (tiempos y umbrales), *Juegos* (siempre en rendimiento / nunca cuentan; "Añadir…" ofrece los
  juegos detectados y las ventanas abiertas) y *Planes* (plan, estado máximo y EPP de cada modo). **Guardar** se
  aplica en unos 2 segundos.

## Archivos

En `%LOCALAPPDATA%\QuietBoost\`: `quietboost.log` (cada cambio de modo con su motivo y un resumen por hora),
`config.json` (lo mismo que Ajustes, editable a mano) y `estado.json` (el modo actual, para Ajustes). QuietBoost no se
conecta a internet.

## Bueno saber

- **¿Sin boost ni siquiera al jugar?** Ajustes → Planes → *Modo rendimiento* → estado máximo **99 %** (o
  `"rendimiento": {"max_cpu": 99}` en `config.json`). El juego sigue con *Equilibrado* y EPP 0 (el reloj sube
  enseguida), solo que sin boost: más fresco y silencioso, con menos FPS donde la CPU es el límite.
- Solo cambia los valores **enchufado (CA)**; con batería Windows usa los valores de batería de cada plan.
- Si cambias el plan a mano, QuietBoost lo respeta hasta el próximo cambio de modo (y lo anota en el registro).
- Si el PC solo tiene el plan *Equilibrado* (muchos portátiles), lo usa para los dos modos: el tope del 99 % sigue
  apagando el boost.
- DS HapticLink muestra el aviso "Windows está ahorrando energía" mientras el plan es Economizador: con QuietBoost
  es lo esperado fuera de los juegos; a los ~20 s de juego pasa a Equilibrado y el aviso desaparece.

Más detalles (en inglés) en [README.md](README.md).

**Ojo al probar desde la terminal de la app de Claude:** esa terminal corre dentro del contenedor de la app (MSIX).
Lo que QuietBoost escriba desde ahí en `%LOCALAPPDATA%` y en `HKCU` queda virtualizado y no lo ven el Bloc de notas,
el Explorador ni el inicio de Windows. Para la prueba real, abrirlo desde el Explorador o Win+R.
