# QuietBoost

**A quiet PC by default, full boost only while you play.** QuietBoost is a small Windows tray app that switches
the power plan on its own:

| Mode | When | Power plan (on AC power) | Effect |
|---|---|---|---|
| 🌙 **Quiet** (default) | Whenever you aren't playing | *Power saver*, maximum processor state **99 %** | No CPU boost: background tasks don't send the clocks to the top, so the CPU stays cool and the fans stay slow |
| ☀️ **Performance** | While you play (and, if you turn it on, during sustained CPU load) | *Balanced*, maximum processor state **100 %**, **EPP 0** | Full boost and fast clock ramp-up: smoother games |

It needs no administrator rights, it always goes back to Quiet when it closes or when Windows shuts down, and it uses
about 0.1 % of one CPU thread.

![Settings window](docs/settings.png)

## Why

On many desktops, *Balanced* lets the CPU boost to its top clock for any small background task, so it idles warm
and the fans keep spinning up. Capping the maximum processor state at 99 % turns boost off and keeps the PC cool and
quiet, but you don't want that cap while gaming. Switching plans by hand every time gets old fast; QuietBoost does it
for you, and it is careful not to react to short spikes.

## How it decides

Every 2 seconds it takes a few cheap readings (about 1.5 ms of CPU):

- **the app in the foreground and how much it uses the GPU's 3D engine** (the same number Task Manager shows);
- total CPU load;
- whether a program from your *Always performance* list is open.

It **switches to Performance** when the foreground app keeps using the 3D engine for **20 s** (in at least 80 % of
the samples): at least 30 % in a window, or at least 8 % when it covers the whole monitor (light games at 60 fps can
sit around 20–35 % in menus). It **goes back to Quiet** after **60 s in a row** without a game.

So it **doesn't react to short spikes**: opening Steam, launching an app or a short background task never lasts that
long. Browsers, Steam, Discord, video players and game launchers never count as games (built-in list); they also
draw in a separate process, so their foreground 3D use reads 0 %. An alt-tab while playing doesn't bring it back to
Quiet: as long as the game keeps drawing behind other windows, it still counts.

Optionally, **sustained CPU load** (compiling, rendering, encoding) can also turn on Performance. It is off by default
and ignores antivirus scans, Windows Update and Steam.

## Install

1. Download `QuietBoost-<version>-portable.zip` from the [latest release](../../releases/latest), unzip it anywhere
   (for example `%LOCALAPPDATA%\Programs\`).
2. Open `QuietBoost\QuietBoost.exe`. A moon appears in the tray (next to the clock; Windows may hide new icons behind
   the **^** arrow) and the plan switches to Quiet.
3. Click the moon → **Settings** → turn on **Start with Windows** → **Save**.

To remove it: turn off *Start with Windows*, **Quit** from the tray (it goes back to Quiet), then delete the program
folder and `%LOCALAPPDATA%\QuietBoost`.

Requirements: Windows 10 or 11, 64-bit. If your PC only has the *Balanced* plan (common on laptops with Modern
Standby), QuietBoost uses *Balanced* for both modes: the 99 % cap in Quiet still turns boost off.

## Tray icon

- 🌙 Quiet, ☀️ Performance, gray when the mode is fixed or in *Watch only*.
- **Click**: opens **Settings**.
- **Right-click**: current mode and reason, *Automatic / Always quiet / Always performance*, *Watch only*,
  *Notify on mode change*, *Start with Windows*, *Open log* and *Quit*.

## Settings

A separate window that only loads while it is open (the tray app never keeps it in memory). The top shows the current
mode and why, live.

- **General**: automatic or fixed mode, start with Windows, notifications, watch only, language (automatic follows
  Windows: Spanish or English).
- **Detection**: how long to wait before switching each way, minimum 3D use (windowed and fullscreen), and the
  optional sustained-CPU-load signal.
- **Games**: *Always performance* (games that aren't detected on their own) and *Never count as a game*. **Add…**
  offers the games it already detected and the open windows, or you can type the executable.
- **Plans**: power plan, maximum processor state and EPP for each mode.

**Save** writes `config.json`; the tray app applies it within about 2 seconds.

## Files

In `%LOCALAPPDATA%\QuietBoost\`:

- `quietboost.log`: every mode switch and its reason, for example
  `→ PERFORMANCE · game in the foreground: game.exe (3D 93 %), 20 s in a row · max CPU state 99→100, active plan: Balanced`.
  Once an hour, a summary with the time in each mode and the CPU QuietBoost itself used.
- `config.json`: the same as the Settings window plus a few fine values (`entrar_fraccion`, `gpu_detras_pct`,
  `intervalo_s`). You can edit it by hand; the app reloads it when it changes.
- `estado.json`: the current mode, for the Settings window.

Nothing is sent anywhere: QuietBoost has no network code.

## Good to know

- **No boost even while gaming?** Settings → Plans → *Performance mode* → maximum processor state **99 %** (or
  `"rendimiento": {"max_cpu": 99}` in `config.json`). Games still get *Balanced* with EPP 0 (fast clock ramp-up),
  just without boost: cooler and quieter, with fewer FPS where the CPU is the limit.
- QuietBoost changes the **AC (plugged-in)** values only. On battery, Windows uses each plan's battery values.
- If you change the power plan by hand, QuietBoost respects it until the next mode switch (and notes it in the log).
- [DS HapticLink](https://github.com/SURTUR-00/DS-HapticLink) shows a "Windows is saving power" tip while *Power
  saver* is active. With QuietBoost that is expected outside games: about 20 s into a game it switches to
  *Balanced* and the tip goes away.
- Prefer a fixed list of games instead of detection? Process Lasso's *application power profiles* switch the plan
  when specific programs start.

## Development

```powershell
py -3.14 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m unittest discover -s tests -t .   # detector tests
.venv\Scripts\pythonw.exe -m quietboost                       # run without building
.venv\Scripts\python.exe tools\probe.py                       # see what it detects, without changing anything
.venv\Scripts\python.exe tools\replay.py logs\probe-....csv   # when it would have switched, on a recording
.venv\Scripts\python.exe build.py                             # dist\QuietBoost\QuietBoost.exe + portable zip
```

Set `QUIETBOOST_DATA=C:\some\test\folder` to try it without touching your real settings. To use a modified pystray
(or any other dependency), install it into `.venv` and run `build.py`.

The code comments are in Spanish; the user interface is in English and Spanish (`quietboost/i18n.py`).

## License

MIT. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
