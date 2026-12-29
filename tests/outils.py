"""Faux serveur SMTP, horloge simulée et application de test."""
import email
import io
import socketserver
import threading
from email import policy

MESSAGES = []       # (destinataire, message)
RULES = {}          # partie d'adresse -> réponse au RCPT
LIMIT = {"after": None, "reply": '451 4.7.1 Ratelimit "hostinger_out_ratelimit" exceeded'}


class _Handler(socketserver.StreamRequestHandler):
    def say(self, line):
        self.wfile.write((line + "\r\n").encode())

    def handle(self):
        self.say("220 test")
        to = ""
        while True:
            line = self.rfile.readline().decode(errors="replace").strip()
            cmd = line.upper()
            if not line:
                return
            if cmd.startswith("RCPT"):
                to = line.split("<")[1].split(">")[0]
                self.say(next((v for k, v in RULES.items() if k in to), "250 ok"))
            elif cmd == "DATA":
                if LIMIT["after"] is not None and len(MESSAGES) >= LIMIT["after"]:
                    self.say(LIMIT["reply"])
                    continue
                self.say("354 go")
                data = b""
                while not data.endswith(b"\r\n.\r\n"):
                    chunk = self.rfile.readline()
                    if not chunk:
                        return
                    data += chunk
                MESSAGES.append((to, email.message_from_bytes(data[:-5], policy=policy.default)))
                self.say("250 ok")
            elif cmd == "QUIT":
                self.say("221 bye")
                return
            else:
                self.say("250 ok")


_server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Handler)
_server.daemon_threads = True
threading.Thread(target=_server.serve_forever, daemon=True).start()
PORT = _server.server_address[1]

from backend import clock  # noqa: E402
import app as application  # noqa: E402
from backend import campaign_runner as runner, campaign_store as store, config_store, scheduler, sender_store  # noqa: E402

scheduler.stop_scheduler()          # les tests font avancer le moteur eux-mêmes


class Clock:
    """Horloge simulée : attendre fait avancer le temps sans attendre."""

    def __init__(self, start=1_800_000_000.0):
        self.t = start
        clock.now, clock.sleep = (lambda: self.t), self.advance

    def advance(self, seconds):
        self.t += seconds


def reset():
    """État vierge pour chaque test."""
    MESSAGES.clear()
    RULES.clear()
    LIMIT["after"] = None
    runner._quit.clear()
    runner._stop_ids.clear()
    runner._state.update(running=False, campaign_id=None, log=[])
    with store.conn() as c:
        for t in ("campaigns", "queue", "quota", "sender_hold", "send_log"):
            c.execute(f"DELETE FROM {t}")
    for f in ("blacklist.json", "config.json", "signatures.json", "senders.json"):
        (application.DATA_DIR / f).unlink(missing_ok=True)
    application._csv_session.update(columns=[], rows=[], email_col="", filename="", path="")
    return Clock(), application.app.test_client()


def sender(address="moi@test.fr", **kw):
    return sender_store.add_sender(dict(name="Moi", email=address, smtp_host="127.0.0.1", smtp_port=PORT,
                                        security="NONE", auth=False, **kw))["id"]


def upload(client, text, name="liste.csv"):
    raw = text if isinstance(text, bytes) else text.encode()
    return client.post("/api/csv/upload", data={"file": (io.BytesIO(raw), name)}, content_type="multipart/form-data").json


def form(sid, **kw):
    return {"sender_id": sid, "subject": "Bonjour {nom}", "body_text": "Bonjour {nom}", "body_html": "<p>Bonjour {nom}</p>",
            "delay": 0, **kw}


def run_all(max_steps=50):
    """Fait tourner le moteur jusqu'à ce qu'il n'ait plus rien à faire maintenant."""
    for _ in range(max_steps):
        if not runner.step():
            return
    raise AssertionError("Le moteur ne s'arrête pas")
