"""
Tests automatisés pour les corrections Pli Volant.
Couvre :
  - Priorité 1 : moteur de personnalisation / balises
  - Priorité 2 : gestion correcte des statuts d'envoi
  - Priorité 3 : tracking des ouvertures et clics

Lancer : python -m unittest discover tests
Ou    : python -m unittest tests.test_corrections
"""
import re
import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime

# ─────────────────────────────────────────
# Priorité 1 — Moteur de personnalisation
# ─────────────────────────────────────────

from backend.template_engine import render, extract_variables, check_variables, preview


class TestVariableReplacement(unittest.TestCase):
    """Test du remplacement de variables dans les templates."""

    def test_replace_prenom_brackets(self):
        """[prenom] doit être remplacé par la valeur CSV."""
        result = render("Bonjour [prenom],", {"prenom": "Camille"})
        self.assertEqual(result, "Bonjour Camille,")

    def test_replace_prenom_braces(self):
        """{prenom} doit aussi fonctionner."""
        result = render("Bonjour {prenom},", {"prenom": "Camille"})
        self.assertEqual(result, "Bonjour Camille,")

    def test_replace_nom(self):
        """[nom] remplacé correctement."""
        result = render("M. [nom]", {"nom": "Dupont"})
        self.assertEqual(result, "M. Dupont")

    def test_replace_email(self):
        """[email] remplacé par l'adresse email du contact."""
        result = render("Votre email : [email]", {"email": "camille@example.com"})
        self.assertEqual(result, "Votre email : camille@example.com")

    def test_replace_date_system(self):
        """[date] est une variable système — format JJ/MM/AAAA."""
        result = render("Date : [date]", {})
        today = datetime.now().strftime("%d/%m/%Y")
        self.assertEqual(result, f"Date : {today}")

    def test_replace_heure_system(self):
        """[heure] est une variable système — format HH:MM."""
        result = render("Heure : [heure]", {})
        # On vérifie juste que ce n'est plus le tag littéral
        self.assertNotIn("[heure]", result)
        self.assertRegex(result, r"Heure : \d{2}:\d{2}")

    def test_replace_in_subject(self):
        """Remplacement dans l'objet du message."""
        result = render("Test SMTP — [prenom]", {"prenom": "Camille"})
        self.assertEqual(result, "Test SMTP — Camille")

    def test_replace_in_body(self):
        """Remplacement dans le corps du message."""
        body = "Bonjour [prenom],\n\nDate : [date]\nHeure : [heure]\nAdresse : [email]"
        row = {"prenom": "Camille", "email": "camille@example.com"}
        result = render(body, row)
        self.assertIn("Bonjour Camille,", result)
        self.assertIn("Adresse : camille@example.com", result)
        self.assertNotIn("[prenom]", result)
        self.assertNotIn("[email]", result)
        self.assertNotIn("[date]", result)
        self.assertNotIn("[heure]", result)

    def test_replace_in_html(self):
        """Remplacement dans le HTML."""
        html = "<p>Bonjour <strong>[prenom]</strong>,</p>"
        result = render(html, {"prenom": "Camille"})
        self.assertEqual(result, "<p>Bonjour <strong>Camille</strong>,</p>")

    def test_unknown_variable_kept(self):
        """Une variable inconnue est laissée telle quelle."""
        result = render("Bonjour [xyz_inconnu]", {"prenom": "Camille"})
        self.assertIn("[xyz_inconnu]", result)

    def test_case_insensitive(self):
        """Remplacement insensible à la casse : [Prenom] et [PRENOM] fonctionnent."""
        result1 = render("[Prenom]", {"prenom": "Camille"})
        result2 = render("[PRENOM]", {"prenom": "Camille"})
        self.assertEqual(result1, "Camille")
        self.assertEqual(result2, "Camille")

    def test_accent_insensitive(self):
        """[prénom] matche même si la colonne CSV s'appelle 'prenom' (sans accent)."""
        result = render("Bonjour [prénom]", {"prenom": "Camille"})
        self.assertEqual(result, "Bonjour Camille")

    def test_csv_overrides_system(self):
        """Si le CSV contient une colonne 'date', elle a priorité sur la variable système."""
        result = render("[date]", {"date": "01/01/2030"})
        self.assertEqual(result, "01/01/2030")

    def test_multiple_variables(self):
        """Plusieurs variables dans le même template."""
        tpl = "[prenom] [nom] — [email]"
        row = {"prenom": "Camille", "nom": "Dupont", "email": "j@test.com"}
        result = render(tpl, row)
        self.assertEqual(result, "Camille Dupont — j@test.com")

    def test_csv_with_multiple_rows(self):
        """Chaque ligne du CSV produit un rendu différent."""
        tpl = "Bonjour [prenom]"
        rows = [
            {"prenom": "Camille", "email": "a@test.com"},
            {"prenom": "Marie", "email": "b@test.com"},
            {"prenom": "Pierre", "email": "c@test.com"},
        ]
        results = [render(tpl, row) for row in rows]
        self.assertEqual(results, ["Bonjour Camille", "Bonjour Marie", "Bonjour Pierre"])

    def test_empty_template(self):
        """Template vide retourne chaîne vide."""
        self.assertEqual(render("", {"prenom": "Camille"}), "")

    def test_no_variables(self):
        """Template sans variables retourné tel quel."""
        result = render("Hello World", {"prenom": "Camille"})
        self.assertEqual(result, "Hello World")


class TestExtractVariables(unittest.TestCase):
    """Test de l'extraction des noms de variables."""

    def test_extract_brackets(self):
        found = extract_variables("Bonjour [prenom] [nom]")
        self.assertIn("prenom", found)
        self.assertIn("nom", found)

    def test_extract_braces(self):
        found = extract_variables("Bonjour {prenom} {nom}")
        self.assertIn("prenom", found)
        self.assertIn("nom", found)

    def test_extract_mixed(self):
        found = extract_variables("Objet [prenom] Corps {nom}")
        self.assertIn("prenom", found)
        self.assertIn("nom", found)

    def test_no_duplicates(self):
        found = extract_variables("[prenom] [prenom] [prenom]")
        self.assertEqual(found.count("prenom"), 1)


class TestCheckVariables(unittest.TestCase):
    """Test de la vérification des variables avant envoi."""

    def test_all_valid(self):
        result = check_variables(
            "Bonjour [prenom], votre email : [email]",
            available_columns=["prenom", "nom", "email"]
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["missing"], [])

    def test_missing_variable(self):
        result = check_variables(
            "Bonjour [prenom] [societe]",
            available_columns=["prenom", "nom", "email"]
        )
        self.assertFalse(result["ok"])
        self.assertIn("societe", result["missing"])

    def test_system_vars_detected(self):
        result = check_variables(
            "Date : [date] Heure : [heure]",
            available_columns=["prenom"]
        )
        self.assertTrue(result["ok"])
        self.assertIn("date", result["system_vars"])
        self.assertIn("heure", result["system_vars"])


class TestPreview(unittest.TestCase):
    """Test de la prévisualisation."""

    def test_preview_renders(self):
        result = preview(
            "Test — [prenom]",
            "Bonjour [prenom], Date : [date]",
            {"prenom": "Camille", "email": "j@test.com"}
        )
        self.assertIn("Camille", result["subject"])
        self.assertIn("Camille", result["body"])
        self.assertNotIn("[prenom]", result["subject"])
        self.assertNotIn("[prenom]", result["body"])


# ─────────────────────────────────────────
# Priorité 2 — Statuts d'envoi
# ─────────────────────────────────────────

from backend.smtp_manager import send_email, validate_email


class TestSendEmailStatus(unittest.TestCase):
    """Test de la gestion des statuts après envoi."""

    def test_invalid_email_status(self):
        """Adresse invalide → status 'invalid_email'."""
        sender = {"smtp_host": "smtp.test.com", "smtp_port": 587, "email": "me@test.com"}
        result = send_email(sender, "pas-un-email", "Sujet", "Corps")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "invalid_email")

    @patch("backend.smtp_manager._build_connection")
    def test_accepted_status(self, mock_conn):
        """SMTP accepte → status 'accepted' (pas 'success')."""
        conn = MagicMock()
        conn.sendmail.return_value = {}  # pas de rejet
        mock_conn.return_value = conn

        sender = {
            "smtp_host": "smtp.test.com", "smtp_port": 587,
            "email": "me@test.com", "name": "Test",
            "security": "STARTTLS", "auth": False,
        }
        result = send_email(sender, "dest@test.com", "Sujet", "Corps")
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "accepted")
        self.assertNotEqual(result["status"], "success")
        self.assertIn("Accepté", result["message"])

    @patch("backend.smtp_manager._build_connection")
    def test_rejected_status(self, mock_conn):
        """SMTP rejette le destinataire → status 'rejected'."""
        conn = MagicMock()
        conn.sendmail.return_value = {"bad@test.com": (550, b"User unknown")}
        mock_conn.return_value = conn

        sender = {
            "smtp_host": "smtp.test.com", "smtp_port": 587,
            "email": "me@test.com", "name": "Test",
            "security": "STARTTLS", "auth": False,
        }
        result = send_email(sender, "bad@test.com", "Sujet", "Corps")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "rejected")

    @patch("backend.smtp_manager._build_connection")
    def test_auth_error_status(self, mock_conn):
        """Erreur d'authentification → status 'auth_error'."""
        import smtplib
        mock_conn.side_effect = smtplib.SMTPAuthenticationError(535, b"Auth failed")

        sender = {
            "smtp_host": "smtp.test.com", "smtp_port": 587,
            "email": "me@test.com", "name": "Test",
            "security": "STARTTLS", "auth": True,
            "username": "me@test.com", "password": "wrong",
        }
        result = send_email(sender, "dest@test.com", "Sujet", "Corps")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "auth_error")


class TestValidateEmail(unittest.TestCase):
    """Test de la validation d'adresses email."""

    def test_valid(self):
        self.assertTrue(validate_email("user@example.com"))
        self.assertTrue(validate_email("first.last@domain.co"))

    def test_invalid(self):
        self.assertFalse(validate_email("pas-un-email"))
        self.assertFalse(validate_email("@domain.com"))
        self.assertFalse(validate_email("user@"))
        self.assertFalse(validate_email(""))


# ─────────────────────────────────────────
# Priorité 3 — Tracking
# ─────────────────────────────────────────

from backend.campaign_runner import _inject_tracking


class TestTrackingPixel(unittest.TestCase):
    """Test de la génération et injection du pixel de tracking."""

    def test_pixel_injected_before_body(self):
        """Le pixel doit être injecté avant </body>."""
        html = "<html><body><p>Hello</p></body></html>"
        result = _inject_tracking(html, "msg123", "https://mon-serveur.com")
        self.assertIn('<img src="https://mon-serveur.com/api/track/open/msg123"', result)
        self.assertIn('width="1"', result)
        self.assertIn('height="1"', result)

    def test_pixel_appended_if_no_body_tag(self):
        """Si pas de </body>, le pixel est ajouté à la fin."""
        html = "<p>Hello</p>"
        result = _inject_tracking(html, "msg123", "https://srv.com")
        self.assertIn('<img src="https://srv.com/api/track/open/msg123"', result)

    def test_links_rewritten(self):
        """Les liens <a href> doivent être réécrits pour le suivi."""
        html = '<a href="https://example.com">Cliquez ici</a>'
        result = _inject_tracking(html, "msg123", "https://srv.com")
        self.assertIn("/api/track/click/msg123", result)
        self.assertIn("url=https", result)

    def test_mailto_links_not_rewritten(self):
        """Les liens mailto: ne doivent PAS être réécrits."""
        html = '<a href="mailto:contact@example.com">Contact</a>'
        result = _inject_tracking(html, "msg123", "https://srv.com")
        self.assertIn('href="mailto:contact@example.com"', result)

    def test_no_injection_without_base_url(self):
        """Pas de tracking si base_url est vide."""
        html = "<html><body><p>Hello</p></body></html>"
        result = _inject_tracking(html, "msg123", "")
        self.assertEqual(result, html)

    def test_no_injection_without_html(self):
        """Pas de tracking si html est vide."""
        result = _inject_tracking("", "msg123", "https://srv.com")
        self.assertEqual(result, "")

    def test_unique_msg_id_in_pixel(self):
        """Chaque message doit avoir son propre ID dans le pixel."""
        html = "<body></body>"
        r1 = _inject_tracking(html, "aaa", "https://srv.com")
        r2 = _inject_tracking(html, "bbb", "https://srv.com")
        self.assertIn("aaa", r1)
        self.assertIn("bbb", r2)
        self.assertNotIn("bbb", r1)


class TestTrackingBaseUrl(unittest.TestCase):
    """Vérifie que le tracking utilise une URL accessible et non localhost."""

    def test_localhost_url_warning(self):
        """localhost dans base_url rend le tracking inaccessible en production."""
        html = "<body>Hello</body>"
        result = _inject_tracking(html, "msg1", "http://localhost:5000")
        # Le pixel est injecté mais avec localhost — on vérifie que l'URL est bien là
        self.assertIn("http://localhost:5000/api/track/open/msg1", result)
        # Ce test documente le PROBLÈME : localhost n'est pas joignable
        # depuis les clients mail. Le fix est de passer une URL publique.

    def test_public_url_works(self):
        """Avec une URL publique, le pixel sera accessible."""
        html = "<body>Hello</body>"
        result = _inject_tracking(html, "msg1", "https://mail.mon-domaine.com")
        self.assertIn("https://mail.mon-domaine.com/api/track/open/msg1", result)


# ─────────────────────────────────────────
# Exécution directe
# ─────────────────────────────────────────
if __name__ == "__main__":
    unittest.main(verbosity=2)
