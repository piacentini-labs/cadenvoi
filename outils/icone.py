"""Dessine l'icône (SVG) et ses déclinaisons. Demande Playwright et Pillow."""
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
# Une enveloppe qui avance, précédée de trois traits réguliers : l'envoi en cadence.
SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512" role="img" aria-label="Cadenvoi">
<defs><linearGradient id="f" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5b8def"/><stop offset="1" stop-color="#a855f7"/></linearGradient></defs>
<rect width="512" height="512" rx="112" fill="url(#f)"/>
<g fill="none" stroke="#fff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round">
<rect x="186" y="156" width="254" height="200" rx="26"/>
<path d="M196 178 L313 276 L430 178"/>
<path d="M112 196 H136 M72 256 H136 M112 316 H136"/>
</g></svg>
"""


def main():
    icons = ROOT / "frontend/static/icons"
    (icons / "cadenvoi.svg").write_text(SVG, encoding="utf-8", newline="\n")
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")
        page = b.new_page(viewport={"width": 512, "height": 512})
        page.set_content(f'<body style="margin:0">{SVG.replace("<svg ", "<svg width=512 height=512 ", 1)}')
        page.screenshot(path=icons / "icon-512.png", omit_background=True)
        b.close()
    im = Image.open(icons / "icon-512.png")
    im.resize((192, 192), Image.LANCZOS).save(icons / "icon-192.png")
    im.save(icons / "icon.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


if __name__ == "__main__":
    main()
