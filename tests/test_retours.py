"""Nettoyage du CSV, messages d'erreur reçus et relais PHP."""
import io
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import requests

from tests import outils as o
from tests.outils import MESSAGES, run_all, store, upload
from tests.test_campagnes import Base, contacts
from backend import blacklist, config_store, csv_cleaner, relay, returns, tracker

BOUNCE = """From: MAILER-DAEMON@mx.test\r\nTo: moi@test.fr\r\nSubject: Undelivered Mail\r\nMIME-Version: 1.0\r
Content-Type: multipart/report; report-type=delivery-status; boundary="B"\r\n\r\n--B\r\nContent-Type: text/plain\r\n\r\nEchec\r
--B\r\nContent-Type: message/delivery-status\r\n\r\nReporting-MTA: dns; mx.test\r\n\r\nFinal-Recipient: rfc822; %(to)s\r
Action: %(action)s\r\nStatus: %(status)s\r\nDiagnostic-Code: smtp; %(text)s\r\n\r\n--B\r\nContent-Type: message/rfc822\r\n\r
Message-ID: %(id)s\r\nSubject: x\r\n\r\ncorps\r\n--B--\r\n"""


class FakeImap:
    """Boîte de réception simulée ; refuse toute écriture."""
    mails = {}

    def __init__(self, *a, **k): pass
    def login(self, *a): pass
    def logout(self): pass

    def select(self, box, readonly=False):
        assert readonly, "la boîte doit être ouverte en lecture seule"

    def search(self, _, query):
        word = query.split('"')[1].lower()
        return "OK", [b" ".join(k for k, v in self.mails.items() if word.encode() in v.split(b"\r\n\r\n")[0].lower())]

    def fetch(self, i, what):
        assert "PEEK" in what
        return "OK", [(b"", self.mails[i])]


class Csv(unittest.TestCase):
    def file(self, raw):
        d = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, d, True)
        p = d / "Clients été.csv"; p.write_bytes(raw)
        return p

    def test_conserve_tout_le_reste(self):
        text = 'Nom;Téléphone;Email;Note\r\n"Éric; dit ""Rico""";0601;ok@x.fr;"deux\r\nlignes"\r\nBad;0602;MORT@x.fr;x\r\n;;;\r\nZoé;0033;zoe@x.fr;fin'
        for enc in ("utf-8", "utf-8-sig", "cp1252", "utf-16"):
            with self.subTest(enc):
                raw = text.encode(enc)
                p = self.file(raw)
                r = csv_cleaner.remove(str(p), "Email", {"mort@x.fr"})
                self.assertEqual(r["removed"], ["mort@x.fr"])
                self.assertEqual(p.read_bytes(), text.replace("Bad;0602;MORT@x.fr;x\r\n", "").encode(enc))
                self.assertEqual(Path(r["backup"]).read_bytes(), raw)

    def test_rien_a_retirer_ne_touche_pas_au_fichier(self):
        p = self.file(b"email\na@x.fr\n")
        self.assertEqual(csv_cleaner.remove(str(p), "email", {"z@x.fr"}), {"removed": [], "backup": None})

    def test_adresses_clairement_invalides(self):
        for v in ("abc", "a@b", "a@@x.fr", "jean@", "a..b@x.fr"):
            self.assertTrue(csv_cleaner.clearly_invalid(v), v)
        for v in ("", "o'neil@x.fr", "Jean <jean@x.fr>", "a@x.fr, b@x.fr", " a@x.fr "):
            self.assertFalse(csv_cleaner.clearly_invalid(v), v)


class Nettoyage(Base):
    def path(self):
        return Path(o.application._csv_session["path"])

    def test_retire_seulement_les_adresses_mortes(self):
        o.RULES.update({"mort@": "550 5.1.1 User unknown", "spam@": "550 5.7.1 blocked by policy", "plein@": "552 5.2.2 mailbox full"})
        upload(self.c, "email;nom\nok@x.fr;A\nmort@x.fr;B\nspam@x.fr;C\nplein@x.fr;D\npasbon;E\n;F\n")
        cid = self.start(); run_all()
        self.assertEqual(self.path().read_text(), "email;nom\nok@x.fr;A\nspam@x.fr;C\nplein@x.fr;D\n;F\n")
        r = self.report(cid)
        self.assertEqual({x["email"] for x in r["removed"]}, {"mort@x.fr", "pasbon"})
        self.assertTrue(all(x["reason"] for x in r["removed"]))
        self.assertEqual(len(o.application._csv_session["rows"]), 4)

    def test_fichier_verrouille_puis_nouvel_essai(self):
        upload(self.c, "email\nok@x.fr\npasbon\n")
        with patch("backend.csv_cleaner.os.replace", side_effect=PermissionError):
            cid = self.start(); run_all()
        self.assertIn("ouvert dans un autre programme", self.report(cid)["csv_note"])
        self.assertIn("pasbon", self.path().read_text())
        self.assertEqual(returns.clean_csv(cid)["removed"], 1)

    def test_bounces_et_desinscription_imap(self):
        upload(self.c, contacts(4))
        cid = self.start(); run_all()
        ids = {to: m["Message-ID"] for to, m in MESSAGES}
        unsub = re.search(r"DESINSCRIPTION%20([a-f0-9-]+)", str(MESSAGES[3][1]["List-Unsubscribe"])).group(1)
        b = lambda to, status, text, action="failed", mid=None: (BOUNCE % dict(
            to=to, status=status, text=text, action=action, id=mid or ids[to])).encode()
        FakeImap.mails = {
            b"1": b("u0@x.fr", "5.1.1", "550 5.1.1 user unknown"),
            b"2": b("u1@x.fr", "5.7.1", "550 5.7.1 spam"),
            b"3": b("u2@x.fr", "4.4.1", "timeout", "delayed"),
            b"4": b("u2@x.fr", "5.1.1", "550 5.1.1 user unknown", mid="<inconnu@ailleurs>"),
            b"5": f"From: u3@x.fr\r\nSubject: DESINSCRIPTION {unsub}\r\n\r\n".encode(),
        }
        with patch("backend.returns.imaplib.IMAP4_SSL", FakeImap):
            got = returns.read_mailbox({"email": "moi@test.fr", "smtp_host": "smtp.test.fr"}, datetime.now())
        self.assertEqual(got, {"bounces": 2, "unsubscribes": 1})
        returns.clean_csv(cid)
        r = self.report(cid)
        self.assertEqual((r["accepted"], r["bounced"], r["delivered"], r["unsubscribed"]), (4, 2, 2, 1))
        self.assertEqual([x["email"] for x in r["removed"]], ["u0@x.fr"])
        self.assertTrue(blacklist.is_blocked("u3@x.fr"))


def _php():
    if shutil.which("php"):
        return ["php"], str
    if sys.platform == "win32" and shutil.which("wsl"):
        if subprocess.run(["wsl", "-e", "which", "php"], capture_output=True).returncode == 0:
            return ["wsl", "-e", "php"], lambda p: "/mnt/" + str(p)[0].lower() + str(p)[2:].replace("\\", "/")
    return None, None


PHP, TO_PHP = _php()


@unittest.skipUnless(PHP, "PHP absent")
class Relais(Base):
    def setUp(self):
        super().setUp()
        self.dir = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.dir, True)
        zipfile.ZipFile(io.BytesIO(self.c.get("/api/relay/zip").data)).extractall(self.dir)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        p = subprocess.Popen(PHP + ["-S", f"127.0.0.1:{port}", "-t", TO_PHP(self.dir / "suivi")],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(p.wait); self.addCleanup(p.kill)
        self.base = f"http://127.0.0.1:{port}/index.php"
        for _ in range(60):
            try:
                requests.get(self.base, timeout=1); break
            except requests.RequestException:
                time.sleep(0.2)
        with tracker._conn() as c:
            c.execute("DELETE FROM relay_cursor")

    def test_parcours_complet(self):
        self.assertTrue(self.c.put("/api/settings", json={"relay_url": self.base}).json["ok"])
        self.assertTrue(self.c.post("/api/relay/test").json["ok"])
        upload(self.c, contacts(2))
        body = '<html><body><p>Salut</p><a href="https://e.fr/p?a=1&amp;b=é#anc">x</a> <a href="mailto:a@b.fr">m</a></body></html>'
        cid = self.start(body_html=body, tracking_enabled=True); run_all()
        html = MESSAGES[0][1].get_body(("html",)).get_content().replace("&amp;", "&")
        self.assertTrue(html.rstrip().endswith("</body></html>")); self.assertIn("mailto:a@b.fr", html)
        self.assertNotIn("u0@x.fr", html, "aucune adresse dans les liens")
        link = lambda a: re.search(r'["(](%s\?a=%s&[^"]+)"' % (re.escape(self.base), a), html).group(1)
        r = requests.get(link("c"), allow_redirects=False)
        self.assertEqual((r.status_code, r.headers["Location"].encode("latin-1").decode()), (302, "https://e.fr/p?a=1&b=é#anc"))
        requests.get(link("c"), allow_redirects=False)
        self.assertEqual(requests.get(link("o")).headers["Content-Type"], "image/gif")
        # Affichage seul : pas de désinscription ; POST en un clic : oui
        self.assertIn("Confirmer", requests.get(link("u")).text)
        returns.sync(True); self.assertFalse(blacklist.is_blocked("u0@x.fr"))
        self.assertEqual(MESSAGES[0][1]["List-Unsubscribe-Post"], "List-Unsubscribe=One-Click")
        requests.post(link("u"), data={"List-Unsubscribe": "One-Click"})
        with patch("backend.returns.sender_store.load_senders", return_value=[]):
            returns.sync(True); returns.sync(True)
        self.assertTrue(blacklist.is_blocked("u0@x.fr")); self.assertFalse(blacklist.is_blocked("u1@x.fr"))
        t = self.report(cid)["tracking"]
        self.assertEqual((t["unique_opens"], t["unique_clicks"], t["total_clicks"]), (1, 1, 2), "chaque événement compté une fois")
        self.assertEqual(t["top_urls"][0]["url"], "https://e.fr/p?a=1&b=é#anc")
        self.assertIn("Clics uniques", self.c.get(f"/api/campaigns/{cid}/report.csv").data.decode("utf-8-sig"))
        # Falsifications
        self.assertEqual(requests.get(link("c").replace("&u=", "&u=aHR0cHM6Ly9ldmls"), allow_redirects=False).status_code, 403)
        self.assertEqual(requests.post(link("u")[:-3] + "000").status_code, 403)
        self.assertEqual(requests.get(self.base + "?a=e").status_code, 403)
        self.assertEqual(requests.get(self.base.replace("index", "evenements")).text, "")
        self.assertEqual(requests.get(self.base.replace("index", "config")).text, "")
        self.assertNotIn(b"@", (self.dir / "suivi" / "evenements.php").read_bytes())

    def test_relais_injoignable(self):
        config_store.set_value("relay_url", "http://127.0.0.1:9/index.php")
        self.assertIn("injoignable", self.c.post("/api/relay/test").json["message"])
        self.assertEqual(self.c.put("/api/settings", json={"relay_url": "http://e.fr/x"}).status_code, 400)


if __name__ == "__main__":
    unittest.main()
