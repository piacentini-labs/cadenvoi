"""Tests : pièces jointes, images inline, échappement HTML des variables."""
import base64
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import smtp_manager, template_engine

PNG = base64.b64encode(bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082"
)).decode()
SENDER = {"smtp_host": "x", "smtp_port": 25, "security": "NONE", "name": "Moi", "email": "moi@test.fr"}


def _sent_message(**kwargs):
    import email
    from email import policy
    conn = MagicMock()
    conn.sendmail.return_value = {}
    with patch.object(smtp_manager, "_build_connection", return_value=conn):
        res = smtp_manager.send_email(SENDER, "a@b.fr", "Sujet", "texte", **kwargs)
    raw = conn.sendmail.call_args[0][2] if conn.sendmail.called else None
    return res, (email.message_from_string(raw, policy=policy.default) if raw else None)


class TestAttachments(unittest.TestCase):
    def test_any_file_type_with_accents(self):
        d = tempfile.mkdtemp()
        pdf = Path(d) / "Présentation été.pdf"; pdf.write_bytes(b"%PDF")
        mp4 = Path(d) / "clip.mp4"; mp4.write_bytes(b"\x00" * 100)
        res, msg = _sent_message(body_html="<p>x</p>", attachments=[str(pdf), str(mp4)])
        self.assertTrue(res["ok"])
        names = {p.get_filename(): p.get_content_type() for p in msg.walk() if p.get_filename()}
        self.assertEqual(names["Présentation été.pdf"], "application/pdf")
        self.assertEqual(names["clip.mp4"], "video/mp4")

    def test_missing_attachment_is_an_error(self):
        res, _ = _sent_message(attachments=["/nope/inexistant.pdf"])
        self.assertFalse(res["ok"])
        self.assertIn("introuvable", res["message"])

    def test_inline_image_becomes_cid(self):
        html = f'<p>Salut</p><img src="data:image/png;base64,{PNG}">'
        res, msg = _sent_message(body_html=html)
        self.assertTrue(res["ok"])
        self.assertEqual(msg.get_content_type(), "multipart/related")
        body = msg.get_body(preferencelist=("html",)).get_content()
        self.assertIn("cid:", body)
        self.assertNotIn("data:image", body)
        self.assertTrue(any(p.get("Content-ID") for p in msg.walk()))

    def test_plain_message_has_date_and_message_id(self):
        res, msg = _sent_message()
        self.assertTrue(msg["Date"] and msg["Message-ID"])


class TestHtmlEscaping(unittest.TestCase):
    def test_values_escaped_in_html_only(self):
        row = {"nom": "<b>Dupont</b> & fils"}
        self.assertEqual(template_engine.render("{nom}", row), "<b>Dupont</b> & fils")
        self.assertEqual(template_engine.render("<p>{nom}</p>", row, html=True),
                         "<p>&lt;b&gt;Dupont&lt;/b&gt; &amp; fils</p>")


if __name__ == "__main__":
    unittest.main()
