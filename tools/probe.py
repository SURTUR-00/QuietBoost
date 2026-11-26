"""Prototipo: muestra (y guarda en CSV) lo que QuietBoost ve cada 2 s. No cambia nada del sistema.

    py -3.14 tools\\probe.py                 → consola + probe-AAAAMMDD-HHMMSS.csv en la carpeta logs\\
    py -3.14 tools\\probe.py --interval 1

Columnas: cpu = CPU total %, fg = proceso en primer plano (★ si cubre todo el monitor), fg_cpu/fg_gpu = su CPU %
(del total de la máquina) y su uso del motor 3D %, gpu_top = proceso que más usa el 3D, cpu_top = el que más CPU usa,
quns = estado de Windows (d3d_pantalla_completa, ocupado, normal...), idle = segundos sin teclado/ratón,
costo = ms que tardó esta muestra (cota de lo que costaría a QuietBoost).
"""
import argparse
import csv
import ctypes
import sys
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quietboost.sensors import QUNS, Sensors  # noqa: E402

k32 = ctypes.WinDLL("kernel32")
k32.GetCurrentProcess.restype = wintypes.HANDLE
k32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4


def own_cpu_100ns():
    c, e, k, u = (wintypes.FILETIME() for _ in range(4))
    k32.GetProcessTimes(k32.GetCurrentProcess(), ctypes.byref(c), ctypes.byref(e), ctypes.byref(k), ctypes.byref(u))
    f = lambda ft: (ft.dwHighDateTime << 32) | ft.dwLowDateTime  # noqa: E731
    return f(k) + f(u)


def top5(by_name):
    """"nombre:pct;..." de los 5 procesos con más uso (para volver a pasar el registro por el detector)."""
    items = sorted(by_name.items(), key=lambda kv: -kv[1])[:5]
    return ";".join(f"{n}:{v:.1f}" for n, v in items if v >= 0.1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=2.0)
    ap.add_argument("--minutes", type=float, default=0, help="terminar solo después de N minutos (0 = hasta Ctrl+C)")
    args = ap.parse_args()
    logs = ROOT / "logs"
    logs.mkdir(exist_ok=True)
    path = logs / f"probe-{datetime.now():%Y%m%d-%H%M%S}.csv"
    sensors = Sensors()
    print(f"GPU 3D: {'ok' if sensors.gpu.ok else 'NO DISPONIBLE'} · {sensors.ncpu} hilos · guardando en {path}")
    print("Ctrl+C para terminar.\n")
    head = f"{'hora':8} {'cpu':>5} {'fg':28} {'fg_cpu':>6} {'fg_gpu':>6} {'gpu_top':26} {'cpu_top':26} {'quns':22} {'idle':>5} {'costo':>6}"
    fields = ["hora", "cpu", "fg_name", "fg_full", "fg_cpu", "fg_gpu", "gpu_top_name", "gpu_top", "gpu_total",
              "cpu_top_name", "cpu_top", "quns", "idle_s", "costo_ms", "cpu_top5", "gpu_top5"]
    time.sleep(args.interval)
    start_cpu, start_t = own_cpu_100ns(), time.monotonic()
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(fields)
        n = 0
        try:
            while True:
                t0 = time.perf_counter()
                s = sensors.extras(sensors.sample(cpu_detail_above=0))
                cost_ms = (time.perf_counter() - t0) * 1000  # tiempo real de la muestra (cota del costo de CPU)
                hora = datetime.fromtimestamp(s.t).strftime("%H:%M:%S")
                quns = QUNS.get(s.quns, str(s.quns))
                if n % 20 == 0:
                    print(head)
                n += 1
                fg = (("★ " if s.fg_full else "") + (s.fg_name or "-"))[:28]
                print(f"{hora:8} {s.cpu:5.1f} {fg:28} {s.fg_cpu:6.1f} {s.fg_gpu:6.1f} "
                      f"{(s.gpu_top_name + f' {s.gpu_top:.0f}%')[:26]:26} {(s.cpu_top_name + f' {s.cpu_top:.1f}%')[:26]:26} "
                      f"{quns:22} {s.idle_s:5.0f} {cost_ms:6.2f}", flush=True)
                w.writerow([hora, f"{s.cpu:.1f}", s.fg_name, int(s.fg_full), f"{s.fg_cpu:.1f}", f"{s.fg_gpu:.1f}",
                            s.gpu_top_name, f"{s.gpu_top:.1f}", f"{s.gpu_total:.1f}", s.cpu_top_name, f"{s.cpu_top:.1f}",
                            quns, f"{s.idle_s:.0f}", f"{cost_ms:.2f}", top5(s.cpu_by_name), top5(s.gpu_by_name)])
                fh.flush()
                if args.minutes and time.monotonic() - start_t >= args.minutes * 60:
                    break
                time.sleep(max(0.05, args.interval))
        except KeyboardInterrupt:
            pass
    elapsed = max(time.monotonic() - start_t, 1e-3)
    own = (own_cpu_100ns() - start_cpu) / 1e7 / elapsed * 100
    print(f"\nGuardado: {path}")
    print(f"CPU propia promedio: {own:.2f} % de un hilo = {own / sensors.ncpu:.3f} % de la máquina")


if __name__ == "__main__":
    main()
