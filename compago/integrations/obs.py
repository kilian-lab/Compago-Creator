"""OBS Studio remote control (Phase 61, 08.12.2026 – the developer: "and connect OBS").

OBS 28 and newer has a remote control built in: the obs-websocket server (OBS → Werkzeuge →
WebSocket-Server-Einstellungen). Compago talks to it on this PC (127.0.0.1:4455 by default):
status of recording and stream, start/stop/pause, switch scenes. Nothing else is read; OBS stays
in charge of its own settings. The password is kept like the other keys (encrypted, secrets.py).

Protocol obs-websocket 5.x (JSON over WebSocket, sub-protocol "obswebsocket.json"):
  server Hello (op 0, maybe with an authentication challenge) → client Identify (op 1)
  → server Identified (op 2); requests are op 6, answers op 7; events (op 5) are not asked for.
A small WebSocket client is written here with the standard library (no extra package in the
Setup). No Qt here: everything runs in a worker thread.
"""

import base64
import hashlib
import json
import os
import socket
import struct
import threading
import uuid

from ..i18n import tr
from ..storage import settings_store
from . import secrets

HOST_KEY, PORT_KEY, PASSWORD_KEY = "obs_host", "obs_port", "obs_password"
DEFAULT_HOST, DEFAULT_PORT = "127.0.0.1", 4455
TIMEOUT = 3.0
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"          # fixed by the WebSocket standard (RFC 6455)
AUTH_FAILED = 4009                                       # obs-websocket close code


class ObsError(Exception):
    """A readable reason (shown on the card). kind: offline, password, other."""

    def __init__(self, kind, text):
        super().__init__(text)
        self.kind = kind


# --- settings ----------------------------------------------------------------------------
def settings(db_path=None):
    return {"host": settings_store.get(HOST_KEY, DEFAULT_HOST, db_path) or DEFAULT_HOST,
            "port": int(settings_store.get(PORT_KEY, DEFAULT_PORT, db_path) or DEFAULT_PORT),
            "password": secrets.get(PASSWORD_KEY, None, db_path) or ""}


def save_settings(host, port, password=None, db_path=None):
    """password None keeps the stored one, "" removes it."""
    host = (host or "").strip() or DEFAULT_HOST
    port = int(port or DEFAULT_PORT)
    if not 1 <= port <= 65535:
        raise ValueError(tr("Der Port muss zwischen 1 und 65535 liegen (OBS: 4455)."))
    settings_store.set(HOST_KEY, host, db_path)
    settings_store.set(PORT_KEY, port, db_path)
    if password is not None:
        secrets.put(PASSWORD_KEY, password or None, db_path)
    settings_store.set("obs_configured", True, db_path)
    close_all()


def configured(db_path=None):
    return bool(settings_store.get("obs_configured", False, db_path))


# --- a minimal WebSocket client -------------------------------------------------------------
class _Socket:
    def __init__(self, host, port, timeout=TIMEOUT):
        try:
            self.sock = socket.create_connection((host, port), timeout=timeout)
        except OSError:
            raise ObsError("offline", tr("OBS antwortet nicht. Läuft OBS, und ist unter Werkzeuge → "
                                         "WebSocket-Server-Einstellungen der Server eingeschaltet?")) from None
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
                           "Sec-WebSocket-Protocol: obswebsocket.json\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            part = self._read_some()
            head += part
            if len(head) > 16384:
                break
        head, _, self.buffer = head.partition(b"\r\n\r\n")
        lines = head.decode("latin-1").split("\r\n")
        expect = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        fields = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:])}
        if " 101 " not in lines[0] + " " or fields.get("sec-websocket-accept") != expect:
            self.close()
            raise ObsError("other", tr("An dieser Adresse läuft kein OBS-WebSocket-Server."))

    def _read_some(self):
        try:
            part = self.sock.recv(65536)
        except OSError:
            raise ObsError("offline", tr("Die Verbindung zu OBS ist abgebrochen.")) from None
        if not part:
            raise ObsError("offline", tr("Die Verbindung zu OBS ist abgebrochen."))
        return part

    def _exact(self, n):
        while len(self.buffer) < n:
            self.buffer += self._read_some()
        out, self.buffer = self.buffer[:n], self.buffer[n:]
        return out

    def send(self, text, opcode=0x1):
        data = text.encode("utf-8") if isinstance(text, str) else text
        head = bytes([0x80 | opcode])
        if len(data) < 126:
            head += bytes([0x80 | len(data)])
        elif len(data) < 65536:
            head += bytes([0x80 | 126]) + struct.pack("!H", len(data))
        else:
            head += bytes([0x80 | 127]) + struct.pack("!Q", len(data))
        mask = os.urandom(4)                              # a client always masks (RFC 6455)
        try:
            self.sock.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
        except OSError:
            raise ObsError("offline", tr("Die Verbindung zu OBS ist abgebrochen.")) from None

    def receive(self):
        """The next text message (pings are answered, fragments joined)."""
        parts = []
        while True:
            first, second = self._exact(2)
            opcode, length = first & 0x0F, second & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._exact(8))[0]
            mask = self._exact(4) if second & 0x80 else None
            data = self._exact(length)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x8:                             # close
                code = struct.unpack("!H", data[:2])[0] if len(data) >= 2 else 1000
                self.close()
                if code == AUTH_FAILED:
                    raise ObsError("password", tr("Das OBS-Passwort stimmt nicht."))
                raise ObsError("offline", tr("OBS hat die Verbindung beendet ({code}).", code=code))
            if opcode == 0x9:                             # ping
                self.send(data, 0xA)
                continue
            if opcode == 0xA:
                continue
            parts.append(data)
            if first & 0x80:
                return b"".join(parts).decode("utf-8")

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def auth_string(password, salt, challenge):
    secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()


class Client:
    """One identified connection to OBS."""

    def __init__(self, host=DEFAULT_HOST, port=DEFAULT_PORT, password=""):
        self.ws = _Socket(host, port)
        hello = self._message()
        if hello.get("op") != 0:
            self.ws.close()
            raise ObsError("other", tr("An dieser Adresse läuft kein OBS-WebSocket-Server."))
        info = hello.get("d") or {}
        self.version = info.get("obsWebSocketVersion", "")
        identify = {"rpcVersion": 1, "eventSubscriptions": 0}
        challenge = info.get("authentication")
        if challenge:
            if not password:
                self.ws.close()
                raise ObsError("password", tr("OBS verlangt ein Passwort. Es steht in OBS unter Werkzeuge → "
                                              "WebSocket-Server-Einstellungen → Verbindungsinfo anzeigen."))
            identify["authentication"] = auth_string(password, challenge["salt"], challenge["challenge"])
        self.ws.send(json.dumps({"op": 1, "d": identify}))
        if self._message().get("op") != 2:
            self.ws.close()
            raise ObsError("other", tr("OBS hat die Anmeldung nicht bestätigt."))

    def _message(self):
        try:
            return json.loads(self.ws.receive())
        except ValueError:
            raise ObsError("other", tr("OBS hat etwas Unlesbares geschickt.")) from None

    def request(self, kind, **data):
        rid = uuid.uuid4().hex
        self.ws.send(json.dumps({"op": 6, "d": {"requestType": kind, "requestId": rid, "requestData": data}}))
        while True:
            answer = self._message()
            d = answer.get("d") or {}
            if answer.get("op") == 7 and d.get("requestId") == rid:
                status = d.get("requestStatus") or {}
                if not status.get("result"):
                    raise ObsError("other", tr("OBS: {why}", why=status.get("comment") or status.get("code")))
                return d.get("responseData") or {}

    def close(self):
        self.ws.close()


# --- one shared connection (used from the worker thread) -------------------------------------
_lock = threading.Lock()
_live = {}


def _client(db_path=None):
    s = settings(db_path)
    key = (s["host"], s["port"], s["password"])
    client = _live.get(key)
    if client is None:
        close_all()
        client = Client(*key)
        _live[key] = client
    return key, client


def call(kind, db_path=None, **data):
    """One request; reconnects once when the kept connection broke (OBS restarted)."""
    with _lock:
        for attempt in (1, 2):
            key, client = _client(db_path)
            try:
                return client.request(kind, **data)
            except ObsError as error:
                if error.kind == "other":            # OBS said no (e.g. already recording): the line is fine
                    raise
                _live.pop(key, None)
                client.close()
                if error.kind != "offline" or attempt == 2:
                    raise


def close_all():
    for client in list(_live.values()):
        client.close()
    _live.clear()


# --- what the card needs ------------------------------------------------------------------------
def snapshot(db_path=None):
    """{"recording", "paused", "record_time", "streaming", "stream_time", "scene", "scenes"}"""
    record = call("GetRecordStatus", db_path)
    stream = call("GetStreamStatus", db_path)
    scenes = call("GetSceneList", db_path)
    names = [s["sceneName"] for s in sorted(scenes.get("scenes") or [], key=lambda s: -s.get("sceneIndex", 0))]
    return {"recording": bool(record.get("outputActive")), "paused": bool(record.get("outputPaused")),
            "record_time": (record.get("outputTimecode") or "")[:8],
            "streaming": bool(stream.get("outputActive")), "stream_time": (stream.get("outputTimecode") or "")[:8],
            "scene": scenes.get("currentProgramSceneName"), "scenes": names}


def test(db_path=None):
    """Connect fresh and return OBS's version text (for the settings card)."""
    s = settings(db_path)
    client = Client(s["host"], s["port"], s["password"])
    try:
        version = client.request("GetVersion")
    finally:
        client.close()
    return version.get("obsVersion", ""), client.version


def record(start, db_path=None):
    """Start or stop; stopping returns the saved file's path."""
    if start:
        call("StartRecord", db_path)
        return None
    return call("StopRecord", db_path).get("outputPath")


def pause(db_path=None):
    call("ToggleRecordPause", db_path)


def stream(start, db_path=None):
    call("StartStream" if start else "StopStream", db_path)


def scene(name, db_path=None):
    call("SetCurrentProgramScene", db_path, sceneName=name)


__all__ = ["ObsError", "Client", "settings", "save_settings", "configured", "auth_string", "call", "close_all",
           "snapshot", "test", "record", "pause", "stream", "scene", "DEFAULT_HOST", "DEFAULT_PORT"]
