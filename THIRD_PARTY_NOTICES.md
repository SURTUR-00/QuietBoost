# Third-party notices

QuietBoost is released under the [MIT License](LICENSE). The release package also contains, or is built with, the
following third-party components. Each one remains under its own license.

## Redistributed in the release package

| Component | License | Notes |
|---|---|---|
| [Python](https://www.python.org/) 3.14 runtime | PSF License | Compiled into the executable by Nuitka. |
| [pystray](https://github.com/moses-palmer/pystray) | LGPL-3.0 | Tray icon. Its source code is available at the link; you can rebuild QuietBoost with a modified pystray from this repository's source (see *Development* in the README). |
| [Pillow](https://python-pillow.org/) | MIT-CMU (HPND) | Draws the tray icons. |
| [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) | MIT | Settings window. Includes the Roboto font (Apache-2.0). |
| [Tcl/Tk](https://www.tcl.tk/) and Python's tkinter | Tcl/Tk license (BSD-style), PSF | Used by CustomTkinter for the Settings window. |
| [darkdetect](https://github.com/albertosottile/darkdetect), [packaging](https://github.com/pypa/packaging), [six](https://github.com/benjaminp/six) | BSD-3-Clause / Apache-2.0 or BSD-2-Clause / MIT | Dependencies of the packages above. |

The executable is compiled with [Nuitka](https://nuitka.net/) (Apache-2.0; the compiled output is not subject to
Nuitka's license).

## Windows

QuietBoost only uses documented Windows APIs that ship with Windows (`powrprof.dll` for power plans, PDH "GPU Engine"
performance counters, `user32`, `shell32`, `kernel32` and `ntdll`). Nothing from Windows is redistributed.
