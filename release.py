#!/usr/bin/env python3
"""Fabrique les éditions du système en cours, dans versions/.

Windows : installeur (Inno Setup) et ZIP portable (Python officiel signé + sources).
  Linux : paquet .deb et AppImage portable.
Prérequis Linux : pip install -r requirements.txt "pywebview[pyside6]" pyinstaller, dpkg-deb et desktop-file-utils.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "versions"
WINDOWS = os.name == "nt"
NAME = "Pli-Volant"
VERSION = next(l.split('"')[1] for l in (ROOT / "backend/__init__.py").read_text(encoding="utf-8").splitlines()
               if l.startswith("VERSION"))
APPIMAGETOOL = "https://github.com/AppImage/appimagetool/releases/download/1.9.0/appimagetool-x86_64.AppImage"

DOCS = ("LISEZ-MOI.txt", "LICENSE", "NOTICE", "CREDITS.md", "THIRD-PARTY-NOTICES.md")
PORTABLE_NOTE = "Ce fichier rend l'application portable : ses donnees restent dans le dossier data/.\n"


def run(*cmd, **kw):
    print("»", " ".join(map(str, cmd))[:160], flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def copy_docs(app: Path):
    for f in DOCS:
        shutil.copy2(ROOT / f, app / f)
    shutil.copytree(ROOT / "licences", app / "licences")


def system_library(name: str) -> str:
    """Chemin d'une bibliothèque du système Linux, ou chaîne vide."""
    lines = subprocess.run(["/sbin/ldconfig", "-p"], capture_output=True, text=True, check=True).stdout.splitlines()
    return next((l.split("=> ")[1] for l in lines if l.split() and l.split()[0] == name and "x86-64" in l), "")


def copy_system_licenses(app: Path):
    """Joint la licence de chaque paquet Ubuntu dont une bibliothèque est embarquée, avec sa version exacte."""
    out, packages = app / "licences/ubuntu", {}
    out.mkdir()
    for f in sorted((app / "_internal").rglob("*.so*")):
        path = system_library(f.name)
        for candidate in {path, str(Path(path).resolve())} if path else ():
            r = subprocess.run(["dpkg", "-S", candidate], capture_output=True, text=True)
            if r.returncode == 0:
                packages.setdefault(r.stdout.split(": ")[0].split(",")[0], []).append(f.name)
                break
    if not packages:
        sys.exit("Licences des bibliothèques du système introuvables")
    lines = []
    for package, files in sorted(packages.items()):
        name = package.split(":")[0]
        shutil.copy(f"/usr/share/doc/{name}/copyright", out / f"{name}.txt")
        info = subprocess.run(["dpkg-query", "-W", "-f", "${Version}\t${source:Package}", package],
                              capture_output=True, text=True, check=True).stdout
        lines.append(f"{name}\t{info}\t{' '.join(sorted(set(files)))}\n")
    (out / "PAQUETS.tsv").write_text("paquet\tversion\tsource\tfichiers\n" + "".join(lines), encoding="utf-8")


def compile_app(work: Path) -> Path:
    """Compile le programme (dossier) hors du projet : aucune donnée existante n'est touchée."""
    args = ["--noconfirm", "--log-level", "WARN", "--onedir", "--console", "--name", NAME,
            "--distpath", work / "dist", "--workpath", work / "build", "--specpath", work,
            "--collect-submodules", "backend", "--hidden-import", "app", "--hidden-import", "business_routes",
            "--icon", ROOT / "frontend/static/icons/icon.ico"]
    for d in ("frontend", "relais"):
        args += ["--add-data", f"{ROOT / d}{os.pathsep}{d}"]
    if WINDOWS:
        args += ["--hidden-import", "webview.platforms.edgechromium", "--version-file", ROOT / "version_info.txt"]
    else:
        args += ["--hidden-import", "webview.platforms.qt", "--hidden-import", "PySide6.QtWebEngineWidgets",
                 "--hidden-import", "PySide6.QtWebChannel",
                 # Qt WebEngine en a besoin, mais PyInstaller l'écarte : sans elle, la fenêtre ne s'ouvre pas
                 "--add-binary", f"{system_library('libwayland-server.so.0')}{os.pathsep}."]
    run(sys.executable, "-m", "PyInstaller", *args, ROOT / "launcher.py", cwd=ROOT)
    app = work / "dist" / NAME
    copy_docs(app)
    if not WINDOWS:
        # Une version embarquée plus ancienne que celle du système empêche ses pilotes graphiques de se charger
        for name in ("libstdc++.so.6", "libgcc_s.so.1"):
            (app / "_internal" / name).unlink()
        copy_system_licenses(app)
    return app


def windows_python(work: Path):
    """ZIP portable sans programme compilé : Python officiel signé + sources de l'application."""
    v = "{}.{}.{}".format(*sys.version_info)
    app = work / f"{NAME}-portable"
    archive = work / "python.zip"
    urllib.request.urlretrieve(f"https://www.python.org/ftp/python/{v}/python-{v}-embed-amd64.zip", archive)
    zipfile.ZipFile(archive).extractall(app / "python")
    signer = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "$s = Get-AuthenticodeSignature $env:PLI_VOLANT_EXE; \"$($s.Status) $($s.SignerCertificate.Subject)\""],
        # PSModulePath hérité de PowerShell 7 empêcherait Windows PowerShell de lire les signatures
        env={**{k: v for k, v in os.environ.items() if k.upper() != "PSMODULEPATH"}, "PLI_VOLANT_EXE": str(app / "python/pythonw.exe")}, capture_output=True, text=True).stdout
    if not signer.startswith("Valid ") or "Python Software Foundation" not in signer:
        sys.exit(f"Signature de Python inattendue : {signer}")
    run(sys.executable, "-m", "pip", "install", "-q", "--only-binary", ":all:", "--no-binary", "proxy_tools", "--no-compile",
        "--target", app / "python/site-packages", "-r", ROOT / "requirements.txt", "-c", ROOT / "versions-testees.txt")
    shutil.rmtree(app / "python/site-packages/bin", ignore_errors=True)
    pth = next((app / "python").glob("python*._pth"))
    pth.write_text(f"{pth.stem}.zip\n.\nsite-packages\n..\n", encoding="ascii")
    for d in ("backend", "frontend", "relais"):
        shutil.copytree(ROOT / d, app / d, ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("app.py", "business_routes.py", "launcher.py"):
        shutil.copy2(ROOT / f, app / f)
    copy_docs(app)
    (app / "portable.txt").write_text(PORTABLE_NOTE, encoding="ascii")
    (app / "Pli-Volant.bat").write_text(
        '@echo off\nstart "" "%~dp0python\\pythonw.exe" "%~dp0launcher.py"\n', encoding="ascii", newline="\r\n")
    shutil.make_archive(str(OUT / f"{NAME}-{VERSION}-Windows-portable"), "zip", work, app.name)


def windows(app: Path, work: Path):
    iscc = next((p for p in (shutil.which("iscc"),
                             Path(os.environ["LOCALAPPDATA"]) / "Programs/Inno Setup 6/ISCC.exe",
                             Path(os.environ["ProgramFiles(x86)"]) / "Inno Setup 6/ISCC.exe") if p and Path(p).exists()), None)
    if not iscc:
        sys.exit("Inno Setup 6 est requis : https://jrsoftware.org/isdl.php")
    run(iscc, "/Qp", f"/DVersion={VERSION}", f"/DSource={app}", f"/DOut={OUT}", ROOT / "packaging/windows.iss")
    windows_python(work)


def linux(app: Path, work: Path):
    desktop = (ROOT / "packaging/linux/pli-volant.desktop").read_text(encoding="utf-8").replace("\r", "")
    icon = ROOT / "frontend/static/icons/icon-192.png"

    deb = work / "deb"
    shutil.copytree(app, deb / "opt/pli-volant", symlinks=True)
    for d in ("usr/bin", "usr/share/applications", "usr/share/icons/hicolor/192x192/apps", "usr/share/doc/pli-volant", "DEBIAN"):
        (deb / d).mkdir(parents=True)
    (deb / "usr/bin/pli-volant").symlink_to(f"/opt/pli-volant/{NAME}")
    (deb / "usr/share/applications/pli-volant.desktop").write_text(desktop)
    shutil.copy(icon, deb / "usr/share/icons/hicolor/192x192/apps/pli-volant.png")
    (deb / "usr/share/doc/pli-volant/copyright").write_text(
        (ROOT / "NOTICE").read_text(encoding="utf-8").replace("\r", "")
        + "\nTexte complet : /usr/share/common-licenses/GPL-3\n", encoding="utf-8")
    size = sum(f.stat().st_size for f in deb.rglob("*") if f.is_file() and not f.is_symlink()) // 1024
    (deb / "DEBIAN/control").write_text(
        f"Package: pli-volant\nVersion: {VERSION}\nArchitecture: amd64\nSection: mail\nPriority: optional\n"
        f"Installed-Size: {size}\nMaintainer: Jessy Piacentini <jessypiacentini1984@gmail.com>\n"
        "Homepage: https://github.com/piacentini-labs/pli-volant\n"
        "Depends: libc6, libstdc++6, libgcc-s1, libnss3, libegl1, libgl1, libdrm2, libwayland-client0, libwayland-cursor0, libwayland-server0, "
        "libxcb1, libxcb-dri3-0, libxcb-cursor0, libxkbcommon-x11-0, libasound2t64 | libasound2\n"
        "Description: Campagnes email personnalisees\n Creation, envoi, programmation et bilan de campagnes email.\n Createur et developpeur : Jessy Piacentini (Piacentini Labs).\n")
    run("dpkg-deb", "--root-owner-group", "--build", deb, OUT / f"{NAME}-{VERSION}-Linux-amd64.deb")

    appdir = work / "AppDir"
    shutil.copytree(app, appdir / "usr/lib/pli-volant", symlinks=True)
    (appdir / "pli-volant.desktop").write_text(desktop)
    shutil.copy(icon, appdir / "pli-volant.png")
    start = appdir / "AppRun"
    start.write_text(f'#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/usr/lib/pli-volant/{NAME}" "$@"\n')
    start.chmod(0o755)
    tool = work / "appimagetool"
    urllib.request.urlretrieve(APPIMAGETOOL, tool)
    tool.chmod(0o755)
    run(tool, appdir, OUT / f"{NAME}-{VERSION}-Linux-portable-x86_64.AppImage",
        env={**os.environ, "ARCH": "x86_64", "APPIMAGE_EXTRACT_AND_RUN": "1"})


def main():
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pli-volant-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        (windows if WINDOWS else linux)(compile_app(work), work)
    files = sorted(f for f in OUT.iterdir() if f.is_file() and f.name != "SHA256SUMS.txt")
    (OUT / "SHA256SUMS.txt").write_text("".join(
        f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in files), encoding="ascii", newline="\n")
    for f in files:
        print(f"{f.name} : {f.stat().st_size / 1e6:.0f} Mo")


if __name__ == "__main__":
    main()
