"""Google sign-in for desktop apps (OAuth 2.0, PKCE, loopback) and plain HTTPS calls.

Only the standard library is used (docs/decisions/0002-youtube.md). Nothing here touches Qt,
so it can run in a worker thread. ENDPOINTS can be pointed at a local fake server (tests).
"""

import base64
import hashlib
import http.server
import json
import secrets as random_secrets
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from ..i18n import tr

ENDPOINTS = {
    "auth": "https://accounts.google.com/o/oauth2/v2/auth",
    "token": "https://oauth2.googleapis.com/token",
    "revoke": "https://oauth2.googleapis.com/revoke",
    "data": "https://www.googleapis.com/youtube/v3",
    "analytics": "https://youtubeanalytics.googleapis.com/v2",
}
SCOPES = ["https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
TIMEOUT = 20


class GoogleError(Exception):
    """kind: 'offline', 'expired' (sign in again), 'client' (app key wrong), 'quota', 'denied', 'other'."""

    def __init__(self, kind, text):
        super().__init__(text)
        self.kind = kind


EXPLAIN = {"offline": "Keine Verbindung zum Internet.", "expired": "Die Anmeldung ist abgelaufen. Bitte neu verbinden.",
           "client": "Google kennt diesen App-Schlüssel nicht: Client-ID und Client-Secret passen nicht zusammen oder "
                     "wurden gelöscht. Bitte beide in der Google Cloud Console (Anmeldedaten) neu kopieren und hier "
                     "speichern.",
           "quota": "Google hat das Tageslimit für Abfragen erreicht. Morgen geht es weiter.",
           "denied": "Google hat den Zugriff verweigert.", "other": "Google hat einen Fehler gemeldet."}


def _request(url, data=None, headers=None):
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    request = urllib.request.Request(url, body, headers or {})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
            raw = answer.read()
    except urllib.error.HTTPError as error:
        try:
            payload = json.loads(error.read() or b"{}")
        except ValueError:
            payload = {}
        reason = json.dumps(payload)
        code = payload.get("error") if isinstance(payload.get("error"), str) else ""
        if code in ("invalid_client", "unauthorized_client", "deleted_client"):
            # v0.63.1: a wrong client secret also answers 401 – it is not an expired sign-in
            raise GoogleError("client", tr(EXPLAIN["client"]) + _detail(payload)) from None
        if error.code == 401 or "invalid_grant" in reason:
            raise GoogleError("expired", tr(EXPLAIN["expired"]) + _detail(payload)) from None
        if error.code == 403 and "quota" in reason.lower():
            raise GoogleError("quota", tr(EXPLAIN["quota"])) from None
        if error.code == 403:
            raise GoogleError("denied", tr(EXPLAIN["denied"]) + _detail(payload)) from None
        raise GoogleError("other", f"{tr(EXPLAIN['other'])} ({error.code}){_detail(payload)}") from None
    except (urllib.error.URLError, socket.timeout, ConnectionError) as error:
        raise GoogleError("offline", tr(EXPLAIN["offline"])) from error
    return json.loads(raw) if raw else {}


def _detail(payload):
    message = (payload.get("error") or {}).get("message") if isinstance(payload.get("error"), dict) \
        else payload.get("error_description")
    return f": {message}" if message else ""


# --- sign-in --------------------------------------------------------------------------------
class SignIn:
    """One browser sign-in. `url` to open; `wait()` returns the tokens (or raises GoogleError)."""

    def __init__(self, client_id, client_secret, scopes=SCOPES):
        self.client_id, self.client_secret = client_id, client_secret
        self.verifier = random_secrets.token_urlsafe(64)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(self.verifier.encode()).digest()).rstrip(b"=").decode()
        self.state = random_secrets.token_urlsafe(16)
        self.result = {}
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):                          # noqa: N802 – name required by http.server
                query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
                if query.get("state") != outer.state:
                    self.send_response(400)
                    self.end_headers()
                    return
                outer.result = query
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                ok = "code" in query
                self.wfile.write(("<html><body style='font-family:sans-serif;background:#111;color:#eee;padding:40px'>"
                                  + ("<h2>Verbunden.</h2><p>Du kannst dieses Fenster schließen und zu Compago "
                                     "zurückgehen.</p>" if ok else "<h2>Nicht verbunden.</h2><p>Der Zugriff wurde "
                                                                   "nicht erlaubt.</p>")
                                  + "</body></html>").encode("utf-8"))

            def log_message(self, *args):
                pass

        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        self.redirect = f"http://127.0.0.1:{self.server.server_port}"
        self.url = ENDPOINTS["auth"] + "?" + urllib.parse.urlencode({
            "client_id": client_id, "redirect_uri": self.redirect, "response_type": "code",
            "scope": " ".join(scopes), "access_type": "offline", "prompt": "consent select_account",
            "code_challenge": challenge, "code_challenge_method": "S256", "state": self.state})
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        self.server.timeout = 0.5
        end = time.monotonic() + 600                   # ten minutes for the browser
        while not self.result and time.monotonic() < end and not getattr(self, "cancelled", False):
            self.server.handle_request()
        self.server.server_close()

    def cancel(self):
        self.cancelled = True

    def done(self):
        return not self.thread.is_alive()

    def wait(self, seconds=600):
        self.thread.join(seconds)
        if not self.result:
            raise GoogleError("denied", tr("Die Anmeldung wurde nicht abgeschlossen."))
        if "code" not in self.result:
            raise GoogleError("denied", tr("Der Zugriff wurde in Google nicht erlaubt."))
        tokens = _request(ENDPOINTS["token"], {
            "code": self.result["code"], "client_id": self.client_id, "client_secret": self.client_secret,
            "redirect_uri": self.redirect, "grant_type": "authorization_code", "code_verifier": self.verifier})
        if "refresh_token" not in tokens:
            raise GoogleError("other", tr("Google hat keinen dauerhaften Zugang geliefert. Bitte noch einmal verbinden."))
        tokens["expires_at"] = time.time() + int(tokens.get("expires_in", 3600))
        return tokens


class Session:
    """Calls the API with an access token and renews it with the refresh token when needed."""

    def __init__(self, client_id, client_secret, refresh_token, access_token=None, expires_at=0):
        self.client_id, self.client_secret = client_id, client_secret
        self.refresh_token, self.access_token, self.expires_at = refresh_token, access_token, expires_at
        self.calls = 0

    def _renew(self):
        tokens = _request(ENDPOINTS["token"], {"client_id": self.client_id, "client_secret": self.client_secret,
                                               "refresh_token": self.refresh_token, "grant_type": "refresh_token"})
        self.access_token = tokens["access_token"]
        self.expires_at = time.time() + int(tokens.get("expires_in", 3600))

    def get(self, api, path, **params):
        if not self.access_token or time.time() > self.expires_at - 60:
            self._renew()
        url = f"{ENDPOINTS[api]}/{path}?" + urllib.parse.urlencode(params)
        self.calls += 1
        try:
            return _request(url, headers={"Authorization": f"Bearer {self.access_token}"})
        except GoogleError as error:
            if error.kind != "expired":
                raise
            self._renew()                             # the access token ran out early: once more
            return _request(url, headers={"Authorization": f"Bearer {self.access_token}"})


def revoke(token):
    try:
        _request(ENDPOINTS["revoke"], {"token": token})
        return True
    except GoogleError:
        return False                                  # already revoked or offline: deleted locally anyway


def download(url, target):
    """Thumbnails and avatars (public images)."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as answer:
            target.write_bytes(answer.read())
        return True
    except (urllib.error.URLError, OSError, socket.timeout):
        return False
