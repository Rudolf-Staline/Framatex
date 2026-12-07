"""Autorisation locale Gmail API (OAuth 2.0) pour ``gmail.send``.

Créer dans Google Cloud un client OAuth « Desktop app », puis lancer :
``python scripts/gmail_oauth_authorize.py``. Le script ouvre le navigateur,
écoute uniquement localhost et imprime le refresh token à placer dans le .env
local. Il n'écrit aucun secret et ne contourne aucune vérification Google.
"""
from __future__ import annotations

import argparse
import http.server
import os
import secrets
import threading
import sys
from pathlib import Path
import base64
import hashlib
import time
import urllib.parse
import webbrowser

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from app.gmail_api import SCOPE, TOKEN_URL


def local_oauth_settings():
    """Read only OAuth client settings; environment takes precedence."""
    keys = {"FRAMATEX_GMAIL_CLIENT_ID", "FRAMATEX_GMAIL_CLIENT_SECRET"}
    values = {}
    env_file = ROOT / ".env"
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            key = key.strip()
            if sep and key in keys:
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
                    value = value[1:-1]
                values[key] = value
    return {key: os.getenv(key) or values.get(key, "") for key in keys}


def main():
    config = local_oauth_settings()
    parser = argparse.ArgumentParser()
    parser.add_argument("--client-id", default=config["FRAMATEX_GMAIL_CLIENT_ID"])
    parser.add_argument("--client-secret", default=config["FRAMATEX_GMAIL_CLIENT_SECRET"])
    args = parser.parse_args()
    if not args.client_id or not args.client_secret:
        raise SystemExit("Client OAuth Desktop requis (--client-id/--client-secret ou variables locales).")
    state = secrets.token_urlsafe(24); received = {}
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).decode("ascii").rstrip("=")

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            values = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if urllib.parse.urlsplit(self.path).path != "/" or values.get("state", [""])[0] != state:
                self.send_error(400, "Invalid OAuth callback")
                return
            received.update({key: values.get(key, [""])[0] for key in ("code", "state", "error")})
            self.send_response(200); self.end_headers(); self.wfile.write(b"Autorisation recue. Vous pouvez fermer cette fenetre.")
        def log_message(self, *_): pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 1
    def wait_for_callback():
        deadline = time.monotonic() + 300
        while not received and time.monotonic() < deadline:
            server.handle_request()
    thread = threading.Thread(target=wait_for_callback, daemon=True); thread.start()
    redirect = f"http://127.0.0.1:{server.server_port}/"
    query = urllib.parse.urlencode({"client_id": args.client_id, "redirect_uri": redirect,
        "response_type": "code", "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + query
    print("Ouverture de Google pour le compte autorisé…")
    webbrowser.open(url); thread.join(timeout=300); server.server_close()
    if received.get("state") != state or not received.get("code"):
        raise SystemExit("Autorisation refusée ou état OAuth invalide.")
    response = requests.post(TOKEN_URL, data={"client_id": args.client_id, "client_secret": args.client_secret,
        "code": received["code"], "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier}, timeout=20)
    response.raise_for_status(); token = response.json().get("refresh_token")
    if not token: raise SystemExit("Google n'a pas fourni de refresh token ; relancez avec consentement.")
    print("FRAMATEX_GMAIL_REFRESH_TOKEN=" + token)
    print("Ne copiez jamais cette valeur dans GitHub, un ticket ou un rapport.")


if __name__ == "__main__":
    main()
