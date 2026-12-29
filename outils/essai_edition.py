"""Essaie une édition compilée comme un utilisateur : lancement, expéditeur, liste, campagne, puis relance.

Aucun email réel ne part : l'essai démarre son propre faux serveur SMTP sur cet ordinateur.
Exemple : python outils/essai_edition.py --donnees DOSSIER_ATTENDU -- programme [arguments]
"""
import argparse
import json
import os
import re
import signal
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "http://127.0.0.1:5000"
RECUS = []


class FauxSMTP(socketserver.StreamRequestHandler):
    def handle(self):
        dire = lambda s: self.wfile.write((s + "\r\n").encode())
        dire("220 essai")
        for brut in self.rfile:
            ordre = brut.decode(errors="replace").strip().upper()
            if ordre == "DATA":
                dire("354 ok")
                corps = b""
                while not corps.endswith(b"\r\n.\r\n"):
                    corps += self.rfile.readline()
                RECUS.append(corps)
            dire("221 fin" if ordre == "QUIT" else "250 ok")
            if ordre == "QUIT":
                return


def appel(methode, chemin, donnees=None, entetes=None):
    corps = json.dumps(donnees).encode() if isinstance(donnees, dict) else donnees
    r = urllib.request.Request(URL + chemin, corps, {"Content-Type": "application/json", **(entetes or {})}, method=methode)
    with urllib.request.urlopen(r, timeout=20) as rep:
        texte = rep.read().decode()
        return json.loads(texte) if "json" in rep.headers.get("Content-Type", "") else texte


def lancer(commande, env):
    p = subprocess.Popen(commande, env=env, start_new_session=os.name != "nt")
    for _ in range(60):
        time.sleep(1)
        try:
            return p, appel("GET", "/")
        except (urllib.error.URLError, OSError):
            if p.poll() is not None:
                sys.exit(f"ÉCHEC : le programme s'est arrêté (code {p.returncode})")
    arreter(p)
    sys.exit("ÉCHEC : pas de réponse après 60 s")


def fenetre():
    """Largeur de la vraie fenêtre de l'application, ou 0 (les boîtes d'erreur sont trop petites)."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        user32, tailles = ctypes.windll.user32, [0]

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def voir(h, _):
            titre, r = ctypes.create_unicode_buffer(99), wintypes.RECT()
            user32.GetWindowTextW(h, titre, 99)
            if titre.value == "Pli Volant" and user32.IsWindowVisible(h):
                user32.GetWindowRect(h, ctypes.byref(r))
                tailles.append(r.right - r.left)
            return True

        user32.EnumWindows(voir, 0)
        return max(tailles)
    arbre = subprocess.run(["xwininfo", "-root", "-tree"], capture_output=True, text=True).stdout
    return max([0, *(int(m) for m in re.findall(r'"Pli Volant": \(.*?\)\s+(\d+)x\d+', arbre))])


def attendre_fenetre():
    for _ in range(40):
        if fenetre() >= 900:
            return True
        time.sleep(1)
    return False


def arreter(p):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(p.pid, signal.SIGTERM)
    p.wait(20)
    time.sleep(2)


def verifier(condition, texte):
    print(("OK     " if condition else "ÉCHEC  ") + texte, flush=True)
    if not condition:
        raise SystemExit(1)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--donnees", required=True, help="dossier où l'édition doit ranger ses données ({maison} = dossier utilisateur temporaire)")
    a.add_argument("commande", nargs="+")
    a = a.parse_args()
    smtp = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FauxSMTP)
    smtp.daemon_threads = True
    threading.Thread(target=smtp.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as maison:
        env = {**os.environ, "HOME": maison, "APPDATA": maison}
        donnees = Path(a.donnees.replace("{maison}", maison))
        verifier(not donnees.exists(), f"aucune donnée fournie avec l'édition ({donnees.name})")
        p, page = lancer(a.commande, env)
        try:
            verifier("version 1.0.0" in page and "Jessy Piacentini" in page, "interface, version 1.0.0 et auteur")
            verifier(attendre_fenetre(), "fenêtre de l'application ouverte")
            verifier(appel("GET", "/api/senders") == [], "aucun expéditeur au premier lancement")
            appel("POST", "/api/senders", {"name": "Essai", "email": "essai@exemple.test", "smtp_host": "127.0.0.1",
                                           "smtp_port": smtp.server_address[1], "security": "NONE", "auth": False})
            sid = appel("GET", "/api/senders")[0]["id"]
            verifier(appel("POST", f"/api/senders/{sid}/test", {})["ok"], "connexion SMTP")
            limite = "XXessaiXX"
            csv = "email;prénom\nana@exemple.test;Ana\nbob@exemple.test;Bob\nana@exemple.test;Ana\n"
            envoi = (f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="liste.csv"\r\n'
                     f"Content-Type: text/csv\r\n\r\n{csv}\r\n--{limite}--\r\n").encode()
            r = appel("POST", "/api/csv/upload", envoi, {"Content-Type": f"multipart/form-data; boundary={limite}"})
            verifier(r["ok"] and r["count"] == 3, "import de la liste CSV")
            r = appel("POST", "/api/campaign/start", {"sender_id": sid, "subject": "Bonjour {prénom}", "delay": 0,
                                                      "body_text": "Bonjour {prénom}", "campaign_name": "Essai"})
            verifier(r["ok"], "lancement de la campagne")
            for _ in range(40):
                etat = appel("GET", "/api/campaign/status")
                if etat["status"] == "completed":
                    break
                time.sleep(0.5)
            verifier(etat["status"] == "completed" and len(RECUS) == 2, f"campagne terminée, {len(RECUS)} messages reçus, doublon écarté")
            verifier(all(b"List-Unsubscribe" in m for m in RECUS), "lien de désinscription présent")
            verifier(donnees.is_dir() and any(donnees.iterdir()), "données au bon endroit")
        finally:
            arreter(p)
        p, _ = lancer(a.commande, env)
        try:
            verifier(len(appel("GET", "/api/senders")) == 1 and len(appel("GET", "/api/campaigns")) == 1,
                     "données retrouvées après relance")
        finally:
            arreter(p)
    print("ÉDITION VALIDÉE")


if __name__ == "__main__":
    main()
