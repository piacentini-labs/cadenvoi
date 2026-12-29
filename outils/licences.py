"""Écrit THIRD-PARTY-NOTICES.md à partir des bibliothèques installées (versions de versions-testees.txt)."""
import importlib.metadata as metadata
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIT = (ROOT / "outils/mit-signature.txt").read_text(encoding="utf-8").strip()
# Licences absentes ou imprécises dans les métadonnées de la bibliothèque
KNOWN = {"blinker": "MIT", "clr_loader": "MIT", "itsdangerous": "BSD-3-Clause", "Jinja2": "BSD-3-Clause",
         "pywebview": "BSD-3-Clause", "beautifulsoup4": "MIT", "proxy_tools": "MIT (code dérivé de Werkzeug, BSD-3-Clause)"}
HEAD = """# Composants de tiers

Pli Volant est distribué sous licence GPL-3.0-only. Il contient ou utilise les composants ci-dessous, qui gardent
leur propre licence et leurs propres auteurs. Toutes ces licences sont compatibles avec cette distribution.

*Third-party components keep their own licenses. All of them are compatible with this GPL-3.0-only distribution.*

| Composant | Version | Licence | Éditions |
|---|---|---|---|
"""
STATIC = """| [Python](https://www.python.org/) | 3.13 | PSF-2.0 | toutes |
| [Microsoft WebView2 SDK](https://developer.microsoft.com/microsoft-edge/webview2/) | fourni par pywebview | BSD-3-Clause ([texte](licences/Microsoft-WebView2.txt)) | Windows |
| [Qt](https://www.qt.io/) et [PySide6](https://pyside.org/) | celles du paquet PySide6 | LGPL-3.0 ([texte](licences/LGPL-3.0.txt)), certains modules GPL-3.0 ; Qt WebEngine contient Chromium (BSD-3-Clause et autres) | Linux |
| [PyInstaller](https://pyinstaller.org/) (chargeur) | 6 | GPL-2.0-or-later avec exception | Windows installée, Linux |
| [Inno Setup](https://jrsoftware.org/isinfo.php) (installeur) | 6 | Inno Setup License | Windows installée |
| [AppImage runtime](https://github.com/AppImage/type2-runtime) | - | MIT | Linux portable |
| [responsive-html-email-signature](https://github.com/danmindru/responsive-html-email-signature) (mise en page adaptée) | - | MIT | toutes |

## Qt et PySide6 (éditions Linux)

Ces bibliothèques sont fournies sans modification, en fichiers séparés que vous pouvez remplacer par votre propre version.
Sources : <https://download.qt.io/official_releases/QtForPython/> et <https://code.qt.io/>.
Mentions de Qt WebEngine et de Chromium : <https://doc.qt.io/qt-6/qtwebengine-licensing.html>.

## Bibliothèques du système Ubuntu (éditions Linux)

Les éditions Linux contiennent aussi des bibliothèques d'Ubuntu 22.04, sans modification, sous leurs licences libres d'origine.
Le dossier `licences/ubuntu` de ces éditions contient la licence de chaque paquet, et `PAQUETS.tsv` sa version exacte.
Sources : <https://packages.ubuntu.com/jammy/> et <https://launchpad.net/ubuntu/+source/>.

## Services en ligne

Ces services ne sont pas inclus dans le logiciel. Ils ne sont contactés que si vous lancez une recherche B2B.

- Données © les contributeurs d'[OpenStreetMap](https://www.openstreetmap.org/copyright), licence ODbL 1.0
  (services Nominatim et Overpass).

## Textes des licences

"""


def main():
    rows, texts = [], []
    for line in (ROOT / "versions-testees.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        name, version = line.split("==")
        dist = metadata.distribution(name)
        if dist.version != version:
            raise SystemExit(f"{name} : version {dist.version} installée, {version} attendue")
        declared = dist.metadata.get("License-Expression") or dist.metadata.get("License") or ""
        windows = name in ("pythonnet", "clr_loader", "cffi", "pycparser")
        rows.append(f"| {name} | {version} | {KNOWN.get(name) or declared} | "
                    f"{'surtout Windows' if windows else 'toutes'} |\n")
        files = [f for f in dist.files or []
                 if ".dist-info" in str(f) and re.search(r"licen|copying|notice|authors", f.name, re.I)]
        for f in files:
            body = Path(dist.locate_file(f)).read_text(encoding="utf-8", errors="replace").replace("\r", "").strip()
            texts.append(f"### {name} {version} : {f.name}\n\n````text\n{body}\n````\n\n")
        if not files:
            texts.append(f"### {name} {version}\n\nLicence déclarée : {KNOWN.get(name) or declared}. "
                         f"Auteur : {dist.metadata.get('Author')}. Code extrait de Werkzeug (texte ci-dessous).\n\n")
    texts.append(f"### responsive-html-email-signature\n\n````text\n{MIT}\n````\n\n")
    texts.append("### Python\n\nLe texte complet est fourni avec Python : <https://docs.python.org/3.13/license.html>\n")
    (ROOT / "THIRD-PARTY-NOTICES.md").write_text(HEAD + "".join(rows) + STATIC + "".join(texts), encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
