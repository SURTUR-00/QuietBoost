"""Pasa un registro de probe.py por el detector y muestra cuándo QuietBoost habría cambiado de modo (no toca nada).

    py -3.14 tools\\replay.py logs\\probe-20261126-125225.csv
    py -3.14 tools\\replay.py logs\\probe-....csv --gpu 20 --enter 20 --cooldown 60 --cpu
"""
import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quietboost.detector import DEMANDING, EVERYDAY, Detector, Settings  # noqa: E402


class Row:
    pass


def parse_top(text):
    out = {}
    for part in (text or "").split(";"):
        if ":" in part:
            n, v = part.rsplit(":", 1)
            out[n] = float(v)
    return out


def rows(path):
    with open(path, encoding="utf-8") as fh:
        prev = None
        day = 0
        for r in csv.DictReader(fh):
            t = datetime.strptime(r["hora"], "%H:%M:%S")
            secs = t.hour * 3600 + t.minute * 60 + t.second + day
            if prev is not None and secs < prev:
                day += 86400
                secs += 86400
            prev = secs
            s = Row()
            s.t = secs
            s.hora = r["hora"]
            s.cpu = float(r["cpu"])
            s.fg_name = r["fg_name"]
            s.fg_full = r["fg_full"] == "1"
            s.fg_gpu = float(r["fg_gpu"])
            s.fg_cpu = float(r["fg_cpu"])
            s.cpu_by_name = parse_top(r.get("cpu_top5")) or {r["cpu_top_name"]: float(r["cpu_top"])}
            s.gpu_by_name = parse_top(r.get("gpu_top5")) or {r["gpu_top_name"]: float(r["gpu_top"])}
            s.names = {i: n for i, n in enumerate({s.fg_name, *s.cpu_by_name, *s.gpu_by_name})}
            yield s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--gpu", type=float, default=Settings.gpu_game_pct)
    ap.add_argument("--enter", type=float, default=Settings.enter_s)
    ap.add_argument("--cooldown", type=float, default=Settings.cooldown_s)
    ap.add_argument("--cpu", action="store_true", help="activar también la señal de CPU sostenida")
    ap.add_argument("--allow", nargs="*", default=[])
    a = ap.parse_args()
    det = Detector(Settings(gpu_game_pct=a.gpu, enter_s=a.enter, cooldown_s=a.cooldown, cpu_enabled=a.cpu,
                            allow=a.allow))
    first = last = None
    time_in = {EVERYDAY: 0.0, DEMANDING: 0.0}
    for s in rows(a.csv):
        if first is None:
            first = s
        elif last is not None:
            time_in[det.mode] += s.t - last.t
        d = det.update(s)
        if d.changed:
            print(f"{s.hora}  → {d.mode.upper():9}  {d.reason}")
        last = s
    total = max(sum(time_in.values()), 1)
    print(f"\n{first.hora}–{last.hora}: silencioso {time_in[EVERYDAY] / 60:.1f} min, rendimiento "
          f"{time_in[DEMANDING] / 60:.1f} min ({100 * time_in[DEMANDING] / total:.0f} %)")


if __name__ == "__main__":
    main()
