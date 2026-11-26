"""Histéresis del detector con muestras sintéticas cada 2 s.

    py -3.14 -m unittest discover -s tests -t .
"""
import unittest

from quietboost.detector import DEMANDING, EVERYDAY, Detector, Settings


class S:
    def __init__(self, t, fg="", fg_gpu=0.0, cpu=2.0, gpu_by_name=None, cpu_by_name=None, running=(), full=False):
        self.t = t
        self.fg_name = fg
        self.fg_gpu = fg_gpu
        self.fg_full = full
        self.cpu = cpu
        self.gpu_by_name = gpu_by_name if gpu_by_name is not None else ({fg: fg_gpu} if fg else {})
        self.cpu_by_name = cpu_by_name or {}
        self.names = {i: n for i, n in enumerate({fg, *running, *self.gpu_by_name, *self.cpu_by_name} - {""})}


def run(det, start, seconds, **kw):
    """Muestras cada 2 s; devuelve los instantes (relativos a start) en que cambió el modo."""
    changes = []
    for t in range(start, start + seconds, 2):
        d = det.update(S(t, **kw))
        if d.changed:
            changes.append((t - start, d.mode))
    return changes


class DetectorTest(unittest.TestCase):
    def test_game_enters_after_about_20s(self):
        det = Detector()
        changes = run(det, 0, 40, fg="biggame.exe", fg_gpu=93)
        self.assertEqual(len(changes), 1)
        when, mode = changes[0]
        self.assertEqual(mode, DEMANDING)
        self.assertTrue(18 <= when <= 22, when)

    def test_short_spike_does_not_switch(self):
        det = Detector()
        run(det, 0, 60, fg="explorer.exe")
        # una app cualquiera con GPU alta durante 12 s (abrir algo, una animación)
        self.assertEqual(run(det, 60, 12, fg="someapp.exe", fg_gpu=80), [])
        self.assertEqual(run(det, 72, 60, fg="explorer.exe"), [])
        self.assertEqual(det.mode, EVERYDAY)

    def test_launchers_and_browsers_never_count(self):
        det = Detector()
        for fg in ("steamwebhelper.exe", "steam.exe", "chrome.exe", "msedge.exe", "discord.exe"):
            self.assertEqual(run(det, 0, 120, fg=fg, fg_gpu=60, cpu=70), [], fg)

    def test_brief_dips_during_game_do_not_block_entry(self):
        det = Detector()
        changes = []
        for i, t in enumerate(range(0, 40, 2)):
            gpu = 5 if i == 4 else 90  # una pantalla de carga de 2 s
            d = det.update(S(t, fg="game.exe", fg_gpu=gpu))
            if d.changed:
                changes.append(t)
        self.assertEqual(len(changes), 1)

    def test_leaves_only_after_cooldown(self):
        det = Detector()
        run(det, 0, 60, fg="game.exe", fg_gpu=90)
        self.assertEqual(det.mode, DEMANDING)
        changes = run(det, 60, 90, fg="explorer.exe")  # cierra el juego
        self.assertEqual(len(changes), 1)
        when, mode = changes[0]
        self.assertEqual(mode, EVERYDAY)
        self.assertTrue(56 <= when <= 62, when)

    def test_alt_tab_with_game_rendering_behind_stays(self):
        det = Detector()
        run(det, 0, 60, fg="game.exe", fg_gpu=90)
        # dos minutos en Discord con el juego dibujando detrás
        self.assertEqual(run(det, 60, 120, fg="discord.exe", gpu_by_name={"game.exe": 40}), [])
        self.assertEqual(det.mode, DEMANDING)

    def test_alt_tab_shorter_than_cooldown_stays_even_if_game_pauses(self):
        det = Detector()
        run(det, 0, 60, fg="game.exe", fg_gpu=90)
        self.assertEqual(run(det, 60, 40, fg="discord.exe", gpu_by_name={}), [])
        self.assertEqual(run(det, 100, 30, fg="game.exe", fg_gpu=90), [])
        self.assertEqual(det.mode, DEMANDING)

    def test_allow_list_process_running_anywhere(self):
        det = Detector(Settings(allow=["LightGame.exe"]))
        changes = run(det, 0, 30, fg="explorer.exe", running=("lightgame.exe",))
        self.assertEqual([m for _, m in changes], [DEMANDING])

    def test_deny_list_blocks_game_signal(self):
        det = Detector(Settings(deny=["blender.exe"]))
        self.assertEqual(run(det, 0, 60, fg="blender.exe", fg_gpu=90), [])

    def test_light_fullscreen_game_counts(self):
        # juego liviano en menús: ~20-35 % de 3D, pantalla completa sin bordes
        det = Detector()
        changes = run(det, 0, 30, fg="lightgame.exe", fg_gpu=22, full=True)
        self.assertEqual([m for _, m in changes], [DEMANDING])

    def test_light_windowed_app_does_not_count(self):
        det = Detector()
        self.assertEqual(run(det, 0, 120, fg="someeditor.exe", fg_gpu=12, full=False), [])

    def test_fullscreen_video_player_excluded(self):
        det = Detector()
        self.assertEqual(run(det, 0, 120, fg="mpv.exe", fg_gpu=12, full=True), [])

    def test_cpu_signal_off_by_default(self):
        det = Detector()
        self.assertEqual(run(det, 0, 60, fg="code.exe", cpu=80, cpu_by_name={"cl.exe": 75}), [])

    def test_cpu_signal_with_hysteresis(self):
        det = Detector(Settings(cpu_enabled=True))
        # 10 s de compilación: no alcanza
        self.assertEqual(run(det, 0, 10, cpu=80, cpu_by_name={"cl.exe": 75}), [])
        run(det, 10, 30, cpu=3)
        # carga sostenida: entra
        changes = run(det, 40, 30, cpu=60, cpu_by_name={"ffmpeg.exe": 55})
        self.assertEqual([m for _, m in changes], [DEMANDING])
        # baja a 25 %: sigue (umbral de permanencia: máx(20 %, 30 % / 2) = 20 %)
        self.assertEqual(run(det, 70, 90, cpu=25, cpu_by_name={"ffmpeg.exe": 22}), [])
        # baja a 3 %: sale tras el enfriamiento
        changes = run(det, 160, 70, cpu=3)
        self.assertEqual([m for _, m in changes], [EVERYDAY])

    def test_cpu_signal_returns_with_background_noise(self):
        # Caso real (0.1.1): señal de CPU al 50 %, una compilación la activa y después el PC "en reposo" marca
        # 5-16 % (Claude, WMI, monitor del cooler). Antes no volvía nunca al silencioso; ahora a los ~60 s.
        det = Detector(Settings(cpu_enabled=True, cpu_enter_pct=50, cpu_stay_pct=10))
        changes = run(det, 0, 40, cpu=94, cpu_by_name={"zig.exe": 90})
        self.assertEqual([m for _, m in changes], [DEMANDING])
        noise = [7, 8, 5, 9, 16, 9, 12, 6]
        changes = []
        for i, t in enumerate(range(40, 200, 2)):
            d = det.update(S(t, cpu=noise[i % len(noise)], cpu_by_name={"claude.exe": 4, "wmiprvse.exe": 3}))
            if d.changed:
                changes.append((t - 40, d.mode))
        self.assertEqual([m for _, m in changes], [EVERYDAY])
        self.assertTrue(56 <= changes[0][0] <= 62, changes)

    def test_cpu_signal_ignores_maintenance(self):
        det = Detector(Settings(cpu_enabled=True))
        # Defender escaneando a 40 %: la carga "útil" es 45 - 40 = 5 %
        self.assertEqual(run(det, 0, 120, cpu=45, cpu_by_name={"msmpeng.exe": 40}), [])


if __name__ == "__main__":
    unittest.main()
