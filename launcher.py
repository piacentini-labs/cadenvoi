#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Lanceur : démarre le serveur local, puis ouvre l'application dans sa propre fenêtre.

Sous Windows, la fenêtre de console vide qui accompagne le programme est masquée.
Le serveur n'écoute que sur cet ordinateur (127.0.0.1).
"""
import os
import socket
import sys
import threading
import time
from contextlib import closing

APP_TITLE = "Pli Volant"
WINDOW_W, WINDOW_H = 1400, 900
MIN_W, MIN_H = 1024, 680


# =============================================================================
#  ETAPE 1 - Cacher la console Windows le plus tot possible
# =============================================================================
def hide_console_window():
    """Cache la fenetre CMD parent sur Windows. Silencieux sur autres OS."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        # GetConsoleWindow retourne le HWND de la console attachee au process
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        user32   = ctypes.WinDLL("user32",   use_last_error=True)
        hwnd = kernel32.GetConsoleWindow()
        if hwnd:
            # SW_HIDE = 0 : cache la fenetre sans la detruire
            user32.ShowWindow(hwnd, 0)
    except Exception:
        # Si ca echoue, tant pis, la console reste visible. Pas grave.
        pass


# On cache TOUT DE SUITE, avant meme les autres imports
hide_console_window()


# =============================================================================
#  Utilitaires reseau
# =============================================================================
def find_free_port(preferred: int = 5000) -> int:
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as s:
        if os.name != "nt":
            # Relance immédiate sous Linux : le port libéré reste utilisable, comme pour le serveur lui-même
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", preferred))
            return preferred
        except OSError:
            pass
    with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_server_ready(host: str, port: int, timeout: float = 20.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as s:
            s.settimeout(0.5)
            try:
                s.connect((host, port))
                return True
            except (OSError, ConnectionRefusedError):
                time.sleep(0.15)
    return False


# =============================================================================
#  ETAPE 3 - Demarrer Flask en thread arriere-plan
# =============================================================================
def start_flask(port: int):
    import logging
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    # NE PAS definir WERKZEUG_RUN_MAIN : ca fait planter avec KeyError
    # 'WERKZEUG_SERVER_FD' quand on n'utilise pas le reloader.
    from app import app  # noqa: E402
    # PHASE 2 : enregistre les routes /business (recherche B2B).
    # L'import suffit -> les @app.route dans business_routes.py sont
    # attaches a l'app existante.
    try:
        import business_routes  # noqa: F401
    except Exception as e:
        logging.getLogger("app").warning(f"business_routes non charge: {e}")
    app.run(host="127.0.0.1", port=port, debug=False,
            use_reloader=False, threaded=True)


# =============================================================================
#  ETAPE 4 - Fenetre pywebview + fallback erreur graphique
# =============================================================================
def show_error_gui(title: str, message: str):
    """Affiche une erreur dans une boite de dialogue."""
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
        return
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk(); root.withdraw()
        messagebox.showerror(title, message)
    except Exception:
        print(f"[ERROR] {message}", file=sys.stderr)


class NativeApi:
    """Fonctions accessibles depuis la fenetre native uniquement (jamais par le reseau)."""

    def pick_csv(self):
        import webview
        from app import load_csv_file
        kind = webview.FileDialog.OPEN if hasattr(webview, "FileDialog") else webview.OPEN_DIALOG
        chosen = webview.windows[0].create_file_dialog(kind, file_types=("Fichiers CSV (*.csv)",))
        return load_csv_file(chosen[0]) if chosen else None


def main():
    import app
    if app.ALREADY_OPEN:
        show_error_gui(APP_TITLE, "Pli Volant est déjà ouvert avec ces donnees.")
        sys.exit(1)
    port = find_free_port(5000)
    url  = f"http://127.0.0.1:{port}"

    threading.Thread(target=start_flask, args=(port,),
                     daemon=True, name="FlaskServer").start()

    if not wait_server_ready("127.0.0.1", port, timeout=20):
        show_error_gui(APP_TITLE,
                       "Le serveur interne n'a pas pu démarrer.\n\n"
                       "Vérifiez qu'aucune autre instance ne tourne "
                       "et relancez l'application.")
        sys.exit(1)

    try:
        import webview
    except ImportError:
        # Fallback : si pywebview n'est pas la, on ouvre le navigateur
        show_error_gui(APP_TITLE,
                       "Module 'pywebview' introuvable.\n"
                       "L'interface s'ouvrira dans votre navigateur.")
        import webbrowser
        webbrowser.open(url)
        # On garde le process vivant pour que Flask continue de servir
        while True:
            time.sleep(1)

    webview.create_window(
        title=APP_TITLE,
        url=url,
        width=WINDOW_W, height=WINDOW_H,
        min_size=(MIN_W, MIN_H),
        confirm_close=False,
        text_select=True,
        js_api=NativeApi(),
    )
    webview.settings["ALLOW_DOWNLOADS"] = True
    if sys.platform == "win32":
        gui = "edgechromium"
    else:
        gui = "qt" if getattr(sys, "frozen", False) else None
        # Ubuntu 24.04 bloque le bac a sable de Qt pour les programmes non fournis par la distribution.
        # La fenetre n'affiche que l'application locale : on s'en passe seulement dans ce cas.
        import subprocess
        try:
            blocked = subprocess.run(["unshare", "-Ur", "true"], capture_output=True).returncode != 0
        except OSError:
            blocked = True
        if blocked or os.geteuid() == 0:
            os.environ["QTWEBENGINE_DISABLE_SANDBOX"] = "1"
    try:
        webview.start(gui=gui, debug=False)
    except Exception as e:
        # Si Edge WebView2 est absent (rare, mais possible sur vieilles Win10),
        # on tente en mode auto puis fallback navigateur
        try:
            webview.start(debug=False)
        except Exception:
            show_error_gui(APP_TITLE,
                           f"Impossible d'ouvrir la fenetre native :\n{e}\n\n"
                           f"L'interface va s'ouvrir dans votre navigateur.")
            import webbrowser
            webbrowser.open(url)
            while True:
                time.sleep(1)

    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)
    except Exception as e:
        show_error_gui(APP_TITLE,
                       f"Erreur au demarrage :\n\n{type(e).__name__}: {e}")
        sys.exit(1)
