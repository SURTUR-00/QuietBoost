# Changelog

## 0.1.2 — 2026-11-26

- **Fix: Performance mode triggered by CPU load now ends.** With the optional CPU signal on, a long compile switched
  to Performance as expected, but QuietBoost stayed there afterwards: it kept Performance while total CPU load was
  above a fixed 10 %, and a real PC "at rest" sits around 5–16 % (browser, hardware monitors, WMI), so every small
  spike restarted the 60-second wait. Now it stays only while the load is above half the entry threshold (never
  below 20 %), and goes back to Quiet about 60 s after the load ends. Game detection was not affected.

## 0.1.1 — 2026-11-26 (first public release)

- **Automatic power plan:** *Quiet* (Power saver, 99 % maximum processor state: no boost) by default, and
  *Performance* (Balanced, 100 %, EPP 0) only while you play. No administrator rights needed.
- **Game detection with strong hysteresis:** the foreground app's use of the GPU 3D engine, sustained for 20 s (30 %
  in a window, 8 % when it covers the monitor); back to Quiet after 60 s without a game. Browsers, launchers, chat
  apps and video players never count, and alt-tabbing out of a game that keeps drawing doesn't end Performance.
  Tested on real play sessions: opening Steam, downloads, browsing and fullscreen video never switched the mode.
- **Optional CPU signal:** sustained CPU load can also turn on Performance (off by default; ignores antivirus,
  Windows Update and Steam).
- **Settings window:** mode, start with Windows, notifications, watch-only mode, timings and thresholds,
  *Always performance* / *Never count as a game* lists (with suggestions from detected games and open windows),
  and the plan, maximum processor state and EPP of each mode. Live status at the top.
- **Tray icon:** moon (Quiet), sun (Performance), gray when the mode is fixed or watch-only.
- **Always back to Quiet** when QuietBoost closes (also after an error) and when Windows shuts down or signs out.
- **Log** of every switch and its reason, with an hourly summary of the time in each mode and QuietBoost's own CPU use.
- **English and Spanish**, following the Windows language (or chosen in Settings).
- Works on PCs that only have the *Balanced* plan.
