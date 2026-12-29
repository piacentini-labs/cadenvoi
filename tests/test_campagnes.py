import io
import re
import unittest
from datetime import datetime, timezone

from tests import outils as o
from tests.outils import MESSAGES, form, reset, run_all, runner, sender, store, upload


def contacts(n, prefix="u"):
    return "email;nom\n" + "".join(f"{prefix}{i}@x.fr;N{i}\n" for i in range(n))


class Base(unittest.TestCase):
    def setUp(self):
        self.clock, self.c = reset()
        self.sid = sender()

    def start(self, **kw):
        r = self.c.post("/api/campaign/start", json=form(self.sid, **kw)).json
        self.assertTrue(r["ok"], r)
        return r["campaign_id"]

    def report(self, cid):
        return self.c.get(f"/api/campaigns/{cid}/report").json


class Quota(Base):
    def test_250_contacts_en_100_100_50(self):
        upload(self.c, contacts(250))
        cid = self.start()
        run_all()
        self.assertEqual(len(MESSAGES), 100)
        c = store.get(cid)
        self.assertEqual(c["status"], "paused")
        self.assertAlmostEqual(c["resume_at"], self.clock.t + 86400, delta=5)
        self.clock.advance(86400 - 60)
        run_all()
        self.assertEqual(len(MESSAGES), 100, "aucun envoi avant 24 h")
        store.recover()                     # l'application a été fermée puis relancée
        self.clock.advance(120)
        run_all()
        self.assertEqual(len(MESSAGES), 200)
        self.clock.advance(86400 + 1)
        run_all()
        self.assertEqual(len(MESSAGES), 250)
        self.assertEqual(len({m[0] for m in MESSAGES}), 250, "ni doublon ni oubli")
        self.assertEqual(store.get(cid)["status"], "completed")

    def test_limite_glissante_commune_a_toutes_les_campagnes_et_aux_tests(self):
        upload(self.c, contacts(60))
        self.start(); run_all()
        self.assertTrue(self.c.post("/api/campaign/test", json=form(self.sid, test_address="t@x.fr")).json["ok"])
        self.clock.advance(3600)
        upload(self.c, contacts(60, "v"))
        self.start(); run_all()
        self.assertEqual(len(MESSAGES), 100)
        r = self.c.post("/api/campaign/test", json=form(self.sid, test_address="t@x.fr")).json
        self.assertIn("24 h", r["message"])

    def test_refus_hostinger_remet_en_attente(self):
        upload(self.c, contacts(10))
        cid = self.start()
        o.LIMIT["after"] = 4
        run_all()
        r = self.report(cid)
        self.assertEqual((r["status"], r["accepted"], r["pending"], r["failed"]), ("paused", 4, 6, 0))
        o.LIMIT["after"] = None
        self.clock.advance(3601)
        run_all()
        self.assertEqual(self.report(cid)["accepted"], 10)
        self.assertEqual(len({m[0] for m in MESSAGES}), 10)

    def test_rotation_utilise_les_deux_quotas(self):
        b = sender("b@test.fr")
        upload(self.c, contacts(150))
        self.start(sender_ids=[self.sid, b]); run_all()
        self.assertEqual(len(MESSAGES), 150)

    def test_refus_temporaire_puis_abandon(self):
        o.RULES["u1@"] = "450 4.2.0 greylisted"
        upload(self.c, contacts(3))
        cid = self.start(); run_all()
        self.assertEqual(self.report(cid)["accepted"], 2)
        for _ in range(8):
            self.clock.advance(86400); run_all()
        r = self.report(cid)
        self.assertEqual((r["status"], r["rejected"]), ("completed", 1))
        self.assertEqual(r["removed"], [], "un refus temporaire ne retire jamais l'adresse")


class Envoi(Base):
    def test_doublons_et_liste_noire(self):
        self.c.post("/api/blacklist", json={"email": "noir@x.fr"})
        upload(self.c, "email;nom\na@x.fr;A\nA@X.fr;A\na@x.fr;A\nnoir@x.fr;N\n;vide\nb@x.fr;B\n")
        cid = self.start(); run_all()
        self.assertEqual([m[0] for m in MESSAGES], ["a@x.fr", "b@x.fr"])
        r = self.report(cid)
        self.assertEqual((r["planned"], r["duplicate"], r["blocked"], r["empty"]), (6, 2, 1, 1))

    def test_arret_reprise_et_compteurs(self):
        upload(self.c, contacts(10))
        cid = self.start(delay=10)
        real = runner._send_one
        def send_then_stop(*a):
            out = real(*a)
            if len(MESSAGES) == 3:
                runner.stop_campaign(cid)
            return out
        runner._send_one = send_then_stop
        try:
            run_all()
        finally:
            runner._send_one = real
        self.assertEqual((store.get(cid)["status"], len(MESSAGES)), ("stopped", 3))
        self.assertTrue(self.c.post(f"/api/campaigns/{cid}/resume").json["ok"])
        run_all()
        c = store.get(cid)
        self.assertEqual((c["sent"], c["total"], len({m[0] for m in MESSAGES})), (10, 10, 10))

    def test_coupure_pendant_un_envoi_ne_double_pas(self):
        upload(self.c, contacts(2))
        cid = self.start()
        store.update_item(store.next_pending(cid)["id"], status="sending")
        store.recover(); run_all()
        self.assertEqual([m[0] for m in MESSAGES], ["u1@x.fr"])
        self.assertEqual(self.report(cid)["uncertain"], 1)

    def test_mauvais_mot_de_passe_arrete_la_campagne(self):
        from unittest.mock import patch
        import smtplib
        upload(self.c, contacts(5)); cid = self.start()
        with patch("backend.smtp_manager._build_connection", side_effect=smtplib.SMTPAuthenticationError(535, b"no")):
            run_all()
        r = self.report(cid)
        self.assertEqual((r["status"], r["pending"]), ("error", 5))

    def test_trois_pieces_jointes_meme_en_programme(self):
        files = {"été.pdf": b"%PDF-1", "photo.png": b"\x89PNG\r\n\x1a\n\x00", "doc.zip": bytes(range(256))}
        names = [self.c.post("/api/attachments/upload", data={"file": (io.BytesIO(b), n)}, content_type="multipart/form-data").json["name"]
                 for n, b in files.items()]
        upload(self.c, contacts(1))
        r = self.c.post("/api/scheduled", json=form(self.sid, attachments=names, run_at=o.clock.iso(self.clock.t + 600))).json
        self.assertTrue(r["ok"], r)
        for n in names:
            self.c.delete(f"/api/attachments/{n}")       # la campagne garde sa copie
        self.clock.advance(601); run_all()
        got = [p.get_payload(decode=True) for p in MESSAGES[0][1].iter_attachments()]
        self.assertEqual(got, list(files.values()))

    def test_campagne_conservee_et_dupliquee(self):
        upload(self.c, contacts(3))
        cid = self.start(campaign_name="Noël"); run_all()
        o.application._csv_session.update(columns=[], rows=[], path="")
        d = self.c.post(f"/api/campaigns/{cid}/duplicate").json
        self.assertEqual((d["name"], d["subject"], d["csv"]["count"]), ("Noël (copie)", "Bonjour {nom}", 3))
        self.assertEqual(self.report(cid)["message"]["body_html"], "<p>Bonjour {nom}</p>")


class Programmation(Base):
    def plan(self, at, name="P"):
        r = self.c.post("/api/scheduled", json=form(self.sid, run_at=at, campaign_name=name))
        self.assertEqual(r.status_code, 201, r.json)
        return r.json["campaign_id"]

    def test_heure_utc_du_navigateur_ete_et_hiver(self):
        for day in (datetime(2027, 1, 15, 13, tzinfo=timezone.utc), datetime(2027, 7, 15, 12, tzinfo=timezone.utc)):
            MESSAGES.clear()
            self.clock.t = day.timestamp() - 1800
            upload(self.c, contacts(1))
            self.plan(day.strftime("%Y-%m-%dT%H:%M:%S.000Z"))
            run_all(); self.assertEqual(len(MESSAGES), 0, "pas d'envoi en avance")
            self.clock.t = day.timestamp() - 1
            run_all(); self.assertEqual(len(MESSAGES), 0)
            self.clock.t = day.timestamp()
            run_all(); self.assertEqual(len(MESSAGES), 1)

    def test_deux_campagnes_a_la_meme_heure(self):
        at = o.clock.iso(self.clock.t + 60)
        upload(self.c, contacts(2)); self.plan(at, "A")
        upload(self.c, contacts(2, "z")); self.plan(at, "B")
        self.clock.advance(61); run_all()
        self.assertEqual(len(MESSAGES), 4)

    def test_modifier_annuler_date_passee_et_rattrapage(self):
        upload(self.c, contacts(1))
        a, b = self.plan(o.clock.iso(self.clock.t + 60)), self.plan(o.clock.iso(self.clock.t + 60))
        self.assertTrue(self.c.put(f"/api/scheduled/{a}", json={"run_at": o.clock.iso(self.clock.t + 7200)}).json["ok"])
        self.assertTrue(self.c.delete(f"/api/scheduled/{b}").json["ok"])
        self.clock.advance(3600); run_all()
        self.assertEqual(len(MESSAGES), 0)
        self.clock.advance(5 * 3600); store.recover(); run_all()     # PC éteint à l'heure prévue
        self.assertEqual(len(MESSAGES), 1)
        self.assertEqual(self.c.post("/api/scheduled", json=form(self.sid, run_at="2020-01-01T10:00")).status_code, 400)


class Signature(Base):
    LOGO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

    def test_signature_logo_partout_sans_doublon(self):
        s = self.c.post("/api/signatures", json={"name": "Pro", "full_name": "Ana <b>", "company": "ACME", "logo": self.LOGO}).json["signature"]
        upload(self.c, contacts(1))
        f = form(self.sid, signature_id=s["id"], test_address="t@x.fr")
        p = self.c.post("/api/preview", json=f).json
        self.assertEqual(p["body_html"].count("Ana &lt;b&gt;"), 1)
        self.c.post("/api/campaign/test", json=f)
        self.start(signature_id=s["id"])
        self.c.post("/api/scheduled", json=dict(f, run_at=o.clock.iso(self.clock.t + 60)))
        self.c.delete(f"/api/signatures/{s['id']}")
        run_all(); self.clock.advance(61); run_all()
        self.assertEqual(len(MESSAGES), 3)
        for _, m in MESSAGES:
            html = m.get_body(("html",)).get_content()
            self.assertEqual(html.count("Ana &lt;b&gt;"), 1)
            self.assertIn("cid:", html)
            self.assertNotIn("data:image", html)
            self.assertIn("-- \nAna <b>", m.get_body(("plain",)).get_content().replace("\r", ""))

    def test_tous_les_modeles_et_refus(self):
        for t in self.c.get("/api/signatures").json["templates"]:
            r = self.c.post("/api/signatures/preview", json={"name": "x", "full_name": "Ana", "logo": self.LOGO, "template": t}).json
            self.assertIn("Ana", r["html"]); self.assertIn("<img", r["html"])
        self.assertEqual(self.c.post("/api/signatures", json={"name": "x", "logo": "javascript:1"}).status_code, 400)
        self.assertEqual(self.c.post("/api/signatures", json={"name": "vide"}).status_code, 400)


class Divers(Base):
    def test_desinscription_par_email_sans_relais(self):
        upload(self.c, contacts(1)); self.start(); run_all()
        m = MESSAGES[0][1]
        self.assertIn("mailto:moi@test.fr?subject=DESINSCRIPTION", m["List-Unsubscribe"])
        self.assertIsNone(m["List-Unsubscribe-Post"])
        self.assertIn("Se désinscrire", m.get_body(("html",)).get_content())

    def test_suivi_refuse_sans_relais(self):
        upload(self.c, contacts(1))
        r = self.c.post("/api/campaign/start", json=form(self.sid, tracking_enabled=True))
        self.assertEqual(r.status_code, 400); self.assertIn("relais", r.json["message"])

    def test_ancien_suivi_liens_intacts(self):
        h = runner._inject_tracking('<a href="https://e.fr/p?a=1&amp;b=2#anc">x</a>', "m", "http://localhost")
        link = re.search(r'href="([^"]+)"', h).group(1)
        r = self.c.get(link.replace("&amp;", "&").replace("http://localhost", ""))
        self.assertEqual(r.headers["Location"], "https://e.fr/p?a=1&b=2#anc")

    def test_business_protege_et_secret_cache(self):
        self.c.put("/api/settings", json={"new_password": "essai"})
        self.assertEqual(self.c.get("/api/business/state").status_code, 401)
        self.assertEqual(self.c.get("/business").status_code, 302)
        self.c.post("/api/auth/login", json={"password": "essai"})
        self.assertEqual(self.c.get("/business").status_code, 200)
        self.c.get("/api/relay/zip")
        self.assertNotIn("relay_secret", self.c.get("/api/settings").json)


if __name__ == "__main__":
    unittest.main()
