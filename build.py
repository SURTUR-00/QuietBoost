"""Compila QuietBoost con Nuitka y arma la carpeta portable + un .zip.

    .venv\\Scripts\\python.exe build.py            → dist\\QuietBoost\\QuietBoost.exe y dist\\QuietBoost-<versión>-portable.zip
    .venv\\Scripts\\python.exe build.py --console  → igual, con consola (para depurar)

La primera vez Nuitka descarga su compilador de C (Zig) y tarda varios minutos; después usa caché.
"""
import argparse
import hashlib
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"
sys.path.insert(0, str(ROOT))
from quietboost.version import APP_ID, APP_NAME, VERSION  # noqa: E402

ICON = ROOT / "assets" / "quietboost.ico"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--console", action="store_true")
    args = ap.parse_args()
    if not ICON.exists():
        ICON.parent.mkdir(exist_ok=True)
        from quietboost.icon import save_ico
        save_ico(ICON)

    cmd = [sys.executable, "-m", "nuitka", "--standalone", "--assume-yes-for-downloads",
           f"--windows-icon-from-ico={ICON}", f"--company-name={APP_NAME}", f"--product-name={APP_NAME}",
           f"--file-version={VERSION}.0", f"--product-version={VERSION}.0",
           f"--file-description={APP_NAME} - plan de energía automático", f"--copyright={APP_NAME}",
           f"--windows-console-mode={'force' if args.console else 'disable'}",
           "--include-package=quietboost", "--include-module=pystray._win32",
           # Ventana de Ajustes (solo se carga con --ajustes): Tk + CustomTkinter con sus temas y fuentes
           "--enable-plugin=tk-inter", "--include-package=customtkinter",
           "--nofollow-import-to=tests", "--nofollow-import-to=tools",
           # Solo se dibuja con ImageDraw y pystray guarda el ícono como ICO/PNG: fuera el resto de Pillow y SSL
           *(f"--nofollow-import-to={m}" for m in (
               "PIL.ImageQt", "PIL.AvifImagePlugin", "PIL._avif", "PIL.WebPImagePlugin",
               "PIL._webp", "PIL.ImageCms", "PIL._imagingcms", "PIL._imagingft", "ssl", "_ssl",
               "urllib.request", "http", "email", "xml", "lzma", "_lzma", "bz2", "compression.zstd", "_zstd",
               "decimal", "_decimal", "unittest", "pydoc")),
           f"--output-dir={BUILD}", f"--output-filename={APP_ID}.exe", str(ROOT / "run_quietboost.py")]
    print(">", " ".join(cmd[3:]))
    subprocess.run(cmd, cwd=ROOT, check=True)

    target = DIST / APP_ID
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(BUILD / "run_quietboost.dist", target)
    for doc in ("README.md", "LEEME.md", "CHANGELOG.md", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(ROOT / doc, target / doc)
    shutil.copy2(ROOT / "LICENSE", target / "LICENSE.txt")
    exe = target / f"{APP_ID}.exe"
    if not exe.exists():
        sys.exit(f"falta {exe}")

    zip_path = DIST / f"{APP_ID}-{VERSION}-portable.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(target.rglob("*")):
            if f.is_file():
                z.write(f, Path(APP_ID) / f.relative_to(target))
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest().upper()
    zip_path.with_suffix(".zip.sha256").write_text(f"{digest}  {zip_path.name}\n", encoding="ascii")
    size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file())
    print(f"\nListo: {exe} ({size / 1e6:.1f} MB en la carpeta)\n       {zip_path}\n       SHA-256 {digest}")


if __name__ == "__main__":
    main()
