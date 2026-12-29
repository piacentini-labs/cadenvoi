"""L'application ne répond qu'à elle-même : ni au réseau, ni aux autres sites ouverts dans un navigateur."""
import unittest
from pathlib import Path

from tests import outils

ROOT = Path(__file__).resolve().parent.parent


class AccesLocal(unittest.TestCase):
    def setUp(self):
        _, self.web = outils.reset()

    def test_fenetre_de_l_application_acceptee(self):
        for host in ("127.0.0.1:5000", "localhost:5000"):
            r = self.web.get("/api/settings", headers={"Host": host, "Origin": f"http://{host}", "Sec-Fetch-Site": "same-origin"})
            self.assertEqual(r.status_code, 200)

    def test_autre_site_refuse(self):
        for headers in ({"Origin": "https://site-malveillant.example"}, {"Origin": "null"},
                        {"Sec-Fetch-Site": "cross-site"}, {"Origin": "http://localhost:8080"}):
            r = self.web.put("/api/settings", json={"daily_limit": 9999}, headers=headers)
            self.assertEqual(r.status_code, 403, headers)
        self.assertEqual(outils.config_store.get("daily_limit"), 100)

    def test_nom_de_domaine_detourne_refuse(self):
        for host in ("site-malveillant.example", "192.168.1.20:5000", "127.0.0.1.example.com"):
            self.assertEqual(self.web.get("/", headers={"Host": host}).status_code, 403)

    def test_serveur_limite_a_cet_ordinateur(self):
        for f in ("app.py", "launcher.py"):
            self.assertNotIn("0.0.0.0", (ROOT / f).read_text(encoding="utf-8"))

    def test_resultats_web_sans_lien_piege(self):
        page = (ROOT / "frontend/templates/business.html").read_text(encoding="utf-8")
        self.assertIn('href="${esc(web(r.website))}"', page)
        self.assertNotIn("removeFromBlacklist('${", (ROOT / "frontend/static/js/app.js").read_text(encoding="utf-8"))


class Presentation(unittest.TestCase):
    def test_a_propos(self):
        _, web = outils.reset()
        page = web.get("/").get_data(as_text=True)
        self.assertIn("Créateur et développeur : <strong>Jessy Piacentini</strong>", page)
        self.assertIn("version 1.0.0", page)


class Interface(unittest.TestCase):
    def test_aucune_fonction_absente(self):
        """Un nom de fonction oublié dans le JavaScript bloquait l'onglet Extraction."""
        import re
        from pathlib import Path
        racine = Path(__file__).resolve().parent.parent / "frontend"
        js = "".join(p.read_text(encoding="utf-8") for p in sorted((racine / "static/js").glob("*.js")))
        html = (racine / "templates/index.html").read_text(encoding="utf-8")
        definies = set(re.findall(r"function\s+(\w+)", js + html))
        appelees = set(re.findall(r'on\w+="(\w+)\(', js + html)) | set(re.findall(r"(?<![\w.])(\w*[tT]oast)\(", js))
        self.assertEqual(appelees - definies - {"if"}, set())
