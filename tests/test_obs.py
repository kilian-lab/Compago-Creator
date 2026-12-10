"""Phase 61: OBS remote control (Sam: "and connect OBS"). A small fake OBS speaks the real
obs-websocket 5 protocol over a real WebSocket on 127.0.0.1, with the password challenge."""

import base64
import hashlib
import json
import os
import socket
import struct
import tempfile
import threading
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.integrations import obs                               # noqa: E402
from compago.storage import notification_store, settings_store      # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class FakeObs:
    """Accepts connections, checks the password like OBS does and keeps a tiny state."""

    def __init__(self, password="geheim"):
        self.password, self.salt, self.challenge = password, "salzig", "frage"
        self.state = {"recording": False, "paused": False, "streaming": False, "scene": "Kamera",
                      "scenes": ["Kamera", "Bildschirm", "Pause"]}
        self.requests, self.connections = [], 0
        self.server = socket.socket()
        self.server.bind(("127.0.0.1", 0))
        self.server.listen()
        self.port = self.server.getsockname()[1]
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        while True:
            try:
                conn, _ = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self._talk, args=(conn,), daemon=True).start()

    @staticmethod
    def _send(conn, text, opcode=1):
        data = text.encode() if isinstance(text, str) else text
        head = bytes([0x80 | opcode])
        head += bytes([len(data)]) if len(data) < 126 else bytes([126]) + struct.pack("!H", len(data))
        conn.sendall(head + data)                       # a server does not mask

    @staticmethod
    def _exact(conn, n):
        out = b""
        while len(out) < n:
            part = conn.recv(n - len(out))
            if not part:
                raise OSError("closed")
            out += part
        return out

    def _receive(self, conn):
        first, second = self._exact(conn, 2)
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._exact(conn, 2))[0]
        assert second & 0x80, "a client must mask"
        mask = self._exact(conn, 4)
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(self._exact(conn, length)))
        if first & 0x0F == 0xA:                                     # the pong to our ping
            assert data == b"hi"
            self.pongs = getattr(self, "pongs", 0) + 1
            return {}
        return json.loads(data)

    def _talk(self, conn):
        self.connections += 1
        try:
            head = b""
            while b"\r\n\r\n" not in head:
                head += conn.recv(4096)
            key = [line.split(":", 1)[1].strip() for line in head.decode().split("\r\n")
                   if line.lower().startswith("sec-websocket-key")][0]
            accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                          f"Sec-WebSocket-Accept: {accept}\r\nSec-WebSocket-Protocol: obswebsocket.json\r\n\r\n").encode())
            hello = {"obsWebSocketVersion": "5.5.0", "rpcVersion": 1}
            if self.password:
                hello["authentication"] = {"salt": self.salt, "challenge": self.challenge}
            self._send(conn, json.dumps({"op": 0, "d": hello}))
            ident = self._receive(conn)
            if self.password and ident["d"].get("authentication") != obs.auth_string(self.password, self.salt,
                                                                                    self.challenge):
                self._send(conn, struct.pack("!H", 4009) + b"Authentication failed.", opcode=8)
                return
            self._send(conn, json.dumps({"op": 2, "d": {"negotiatedRpcVersion": 1}}))
            self._send(conn, b"hi", opcode=9)                       # a ping on the way: must be answered
            while True:
                msg = self._receive(conn)
                if "requestType" not in (msg.get("d") or {}):
                    continue                                        # the pong
                d = msg["d"]
                self.requests.append(d["requestType"])
                ok, data = self._answer(d["requestType"], d.get("requestData") or {})
                self._send(conn, json.dumps({"op": 5, "d": {"eventType": "Noise"}}))  # an event in between
                self._send(conn, json.dumps({"op": 7, "d": {
                    "requestType": d["requestType"], "requestId": d["requestId"],
                    "requestStatus": {"result": ok, "code": 100 if ok else 500,
                                      **({} if ok else {"comment": "Output already active"})},
                    "responseData": data}}))
        except (OSError, ValueError, IndexError):
            pass
        finally:
            conn.close()

    def _answer(self, kind, data):
        s = self.state
        if kind == "GetVersion":
            return True, {"obsVersion": "31.0.2"}
        if kind == "GetRecordStatus":
            return True, {"outputActive": s["recording"], "outputPaused": s["paused"],
                          "outputTimecode": "00:01:05.200" if s["recording"] else "00:00:00.000"}
        if kind == "GetStreamStatus":
            return True, {"outputActive": s["streaming"], "outputTimecode": "00:00:00.000"}
        if kind == "GetSceneList":
            n = len(s["scenes"])
            return True, {"currentProgramSceneName": s["scene"],
                          "scenes": [{"sceneName": name, "sceneIndex": n - 1 - i} for i, name in enumerate(s["scenes"])]}
        if kind == "StartRecord":
            if s["recording"]:
                return False, {}
            s["recording"] = True
            return True, {}
        if kind == "StopRecord":
            s["recording"] = False
            return True, {"outputPath": "C:/Videos/2026-12-08 16-20-00.mkv"}
        if kind == "ToggleRecordPause":
            s["paused"] = not s["paused"]
            return True, {}
        if kind in ("StartStream", "StopStream"):
            s["streaming"] = kind == "StartStream"
            return True, {}
        if kind == "SetCurrentProgramScene":
            s["scene"] = data["sceneName"]
            return True, {}
        return False, {}

    def close(self):
        try:
            self.server.shutdown(socket.SHUT_RDWR)      # Linux: wakes the thread waiting in accept()
        except OSError:
            pass
        self.server.close()


class ObsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "o.db"
        self.fake = FakeObs()

    def tearDown(self):
        obs.close_all()
        self.fake.close()
        self._tmp.cleanup()

    def connect(self, password="geheim"):
        obs.save_settings("127.0.0.1", self.fake.port, password, self.db)

    def test_password_is_checked_like_obs(self):
        self.assertEqual(obs.settings(self.db)["port"], 4455)
        self.connect("falsch")
        with self.assertRaises(obs.ObsError) as caught:
            obs.test(self.db)
        self.assertEqual(caught.exception.kind, "password")
        self.connect("")
        with self.assertRaises(obs.ObsError) as caught:
            obs.test(self.db)
        self.assertEqual(caught.exception.kind, "password")       # OBS asks for one
        self.connect("geheim")
        self.assertEqual(obs.test(self.db), ("31.0.2", "5.5.0"))
        self.assertNotIn("geheim", (Path(self._tmp.name) / "o.db").read_bytes().decode("latin-1"))

    def test_offline_and_wrong_ports_explain(self):
        obs.save_settings("127.0.0.1", 1, "x", self.db)
        with self.assertRaises(obs.ObsError) as caught:
            obs.snapshot(self.db)
        self.assertEqual(caught.exception.kind, "offline")
        with self.assertRaises(ValueError):
            obs.save_settings("127.0.0.1", 70000, None, self.db)

    def test_record_stream_and_scenes(self):
        self.connect()
        snap = obs.snapshot(self.db)
        self.assertEqual(snap["scenes"], ["Kamera", "Bildschirm", "Pause"])    # top scene first, as in OBS
        self.assertEqual((snap["recording"], snap["scene"]), (False, "Kamera"))
        obs.record(True, self.db)
        with self.assertRaises(obs.ObsError) as caught:                         # OBS says no: readable
            obs.record(True, self.db)
        self.assertIn("Output already active", str(caught.exception))
        obs.pause(self.db)
        snap = obs.snapshot(self.db)
        self.assertEqual((snap["recording"], snap["paused"], snap["record_time"]), (True, True, "00:01:05"))
        self.assertEqual(obs.record(False, self.db), "C:/Videos/2026-12-08 16-20-00.mkv")
        obs.stream(True, self.db)
        obs.scene("Bildschirm", self.db)
        snap = obs.snapshot(self.db)
        self.assertEqual((snap["streaming"], snap["scene"]), (True, "Bildschirm"))
        self.assertEqual(self.fake.connections, 1)                              # one kept connection

    def test_reconnects_after_obs_restart(self):
        self.connect()
        obs.snapshot(self.db)
        for client in obs._live.values():
            client.ws.sock.shutdown(socket.SHUT_RDWR)                           # OBS went away
        obs.snapshot(self.db)
        self.assertEqual(self.fake.connections, 2)

    def test_home_card(self):
        from compago.ui.home.obs_card import ObsCard
        card = ObsCard()
        card.load(self.db)
        self.assertIn("Integrationen", card.status.text())                      # not set up yet
        self.connect()
        card.load(self.db)
        card.wait()
        self.assertEqual(list(card.scene_buttons), ["Kamera", "Bildschirm", "Pause"])
        self.assertTrue(card.scene_buttons["Kamera"].isChecked())
        card.toggle_record()
        card.wait()
        self.assertTrue(card.state["recording"])
        self.assertIn("00:01:05", card.status.text())
        card.toggle_record()                                                     # stop: a notification
        card.wait()
        self.assertFalse(card.state["recording"])
        saved = notification_store.list_notifications(self.db, category="aufnahme")
        self.assertEqual(saved[0]["body"], "C:/Videos/2026-12-08 16-20-00.mkv")
        card.choose_scene("Pause")
        card.wait()
        self.assertTrue(card.scene_buttons["Pause"].isChecked())
        self.fake.close()
        obs.close_all()
        card.refresh()
        card.wait()
        self.assertIsNone(card.state)
        self.assertIn("OBS", card.status.text())
        card.close()

    def test_settings_card_and_home_gets_the_card_once(self):
        from compago.features.integrations.obs_card import ObsSettingsCard
        from compago.ui.home import dashboard_board
        card = ObsSettingsCard(self.db)
        card.port.setText(str(self.fake.port))
        card.password.setText("geheim")
        card.save_and_test()
        card.wait()
        self.assertIn("31.0.2", card.status.text())
        for _ in range(2):                                                       # once, not on every start
            dashboard_board.DashboardBoard({}, self.db)
            state = settings_store.get(dashboard_board.KEY, None, self.db)
            kinds = [w["type"] for w in state["boards"][state["active"]]["widgets"]]
            self.assertEqual(kinds.count("obs"), 1)


if __name__ == "__main__":
    unittest.main()
