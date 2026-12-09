"""Tests for the network status: netsh parsing (German + English), LAN fallback, speeds,
and the network row on Home. No real netsh is needed."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication                          # noqa: E402

from compago.storage import profile_store                           # noqa: E402
from compago.system import network                                  # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402

from compago.ui.qt import application              # noqa: E402

app = application()      # creates the QApplication with a clean shutdown

GERMAN = """
Es ist 1 Schnittstelle auf dem System vorhanden:

    Name                   : WLAN
    Beschreibung           : Intel(R) Wi-Fi 6 AX201 160MHz
    GUID                   : 0f5c6a4e-1111-2222-3333-444455556666
    Physische Adresse      : aa:bb:cc:dd:ee:ff
    Schnittstellentyp      : Primär
    Status                 : Verbunden
    BSSID                  : 11:22:33:44:55:66
    SSID                   : Heimnetz 5G
    Band                   : 5 GHz
    Kanal                  : 36
    Netzwerktyp            : Infrastruktur
    Funktyp                : 802.11ax
    Authentifizierung      : WPA2-Personal
    Empfangsrate (MBit/s)  : 866,7
    Übertragungsrate (MBit/s) : 780
    Signal                 : 85%
    Profil                 : Heimnetz 5G

    Status des gehosteten Netzwerks  : Nicht verfügbar
"""

ENGLISH = """
There is 1 interface on the system:

    Name                   : Wi-Fi
    Description            : Realtek RTL8822CE 802.11ac PCIe Adapter
    State                  : connected
    SSID                   : Office
    AP BSSID               : 66:55:44:33:22:11
    Radio type             : 802.11ac
    Receive rate (Mbps)    : 433.3
    Transmit rate (Mbps)   : 400
    Signal                 : 42%
    Profile                : Office
"""

GERMAN_DISCONNECTED = """
    Name                   : WLAN
    Beschreibung           : Intel(R) Wi-Fi 6 AX201 160MHz
    Status                 : Getrennt
    Funkstatus             : Hardware Ein
"""

NO_SERVICE = "Der Dienst für die automatische WLAN-Konfiguration (wlansvc) wird nicht ausgeführt."


def nic(isup, speed):
    return SimpleNamespace(isup=isup, speed=speed)


class WlanParserTest(unittest.TestCase):
    def test_german_output(self):
        w = network.parse_wlan(GERMAN)
        self.assertEqual(w["state"], "connected")
        self.assertEqual(w["ssid"], "Heimnetz 5G")
        self.assertEqual(w["signal"], 85)
        self.assertEqual(w["rx_mbps"], 866.7)
        self.assertEqual(w["tx_mbps"], 780)
        self.assertEqual(w["radio"], "802.11ax")

    def test_english_output(self):
        w = network.parse_wlan(ENGLISH)
        self.assertEqual((w["state"], w["ssid"], w["signal"]), ("connected", "Office", 42))
        self.assertEqual((w["rx_mbps"], w["tx_mbps"]), (433.3, 400))
        self.assertEqual(w["radio"], "802.11ac")

    def test_bssid_is_not_taken_as_ssid(self):
        # BSSID comes BEFORE SSID in the German sample, "AP BSSID" in the English one
        self.assertNotIn(":", network.parse_wlan(GERMAN)["ssid"])
        self.assertNotIn(":", network.parse_wlan(ENGLISH)["ssid"])
        only_bssid = "    Status : Verbunden\n    BSSID : 11:22:33:44:55:66\n    Signal : 50%\n"
        self.assertIsNone(network.parse_wlan(only_bssid)["ssid"])

    def test_disconnected_and_no_service(self):
        self.assertEqual(network.parse_wlan(GERMAN_DISCONNECTED)["state"], "disconnected")
        self.assertEqual(network.parse_wlan("    State : disconnected\n")["state"], "disconnected")
        self.assertEqual(network.parse_wlan(NO_SERVICE)["state"], "unavailable")   # this PC
        self.assertEqual(network.parse_wlan("There is no wireless interface on the system.")["state"],
                         "unavailable")

    def test_empty_or_garbled_is_unknown(self):
        for text in ("", None, "@@@ ### ;;;", "foo : bar\nbaz"):
            w = network.parse_wlan(text)
            self.assertEqual(w["state"], "unknown", text)
            self.assertIsNone(w["ssid"])

    def test_decode_cp850_umlauts(self):
        raw = "    Übertragungsrate (MBit/s) : 780\n    Status : Verbunden\n".encode("cp850")
        self.assertIn("Übertragungsrate", network.decode_output(raw))


class FallbackAndSpeedTest(unittest.TestCase):
    def test_ethernet_fallback_ignores_virtual_and_loopback(self):
        stats = {
            "Loopback Pseudo-Interface 1": nic(True, 1073),
            "vEthernet (WSL)": nic(True, 10000),
            "VirtualBox Host-Only Network": nic(True, 1000),
            "VMware Network Adapter VMnet8": nic(True, 100),
            "WLAN": nic(True, 866),                 # Wi-Fi is handled by netsh, not here
            "Ethernet 2": nic(False, 1000),         # cable unplugged
            "Ethernet": nic(True, 1000),
        }
        self.assertEqual(network.pick_ethernet(stats), ("Ethernet", 1000))
        self.assertIsNone(network.pick_ethernet({"Loopback Pseudo-Interface 1": nic(True, 1073),
                                                 "Ethernet": nic(True, 0)}))

    def test_combine_prefers_wifi_then_lan_then_offline(self):
        wifi = network.parse_wlan(GERMAN)
        self.assertEqual(network.combine(wifi, ("Ethernet", 1000))["kind"], "wifi")
        lan = network.combine(network.parse_wlan(NO_SERVICE), ("Ethernet", 1000))
        self.assertEqual((lan["kind"], lan["name"], lan["link_mbps"]), ("lan", "LAN", 1000))
        self.assertEqual(network.combine(network.parse_wlan(GERMAN_DISCONNECTED), None)["kind"],
                         "offline")

    def test_rate_formatting_and_delta(self):
        self.assertEqual(network.format_rate(0), "0 KB/s")
        self.assertEqual(network.format_rate(950 * 1024), "950 KB/s")
        self.assertEqual(network.format_rate(12.4 * 1024 * 1024), "12,4 MB/s")
        self.assertEqual(network.format_link(1000), "1 Gbit/s")
        self.assertEqual(network.format_link(866.7), "866,7 Mbit/s")
        down, up = network.throughput((1_000, 500, 10.0), (3_048_000, 1_024_500, 12.0))
        self.assertEqual((down, up), (1_523_500.0, 512_000.0))
        self.assertEqual(network.throughput(None, (1, 1, 1.0)), (0.0, 0.0))
        self.assertEqual(network.throughput((5_000, 5_000, 1.0), (10, 10, 2.0)), (0.0, 0.0))  # reset


class NetworkRowUiTest(unittest.TestCase):
    def test_row_shows_status_and_greys_out_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "net.db"
            profile_store.save_profile("Sam", "Kreativ", "Videos", db)
            window = MainWindow(db_path=db)
            window.show()
            try:
                card = window.home.system
                card.show_network({"kind": "wifi", "name": "Heimnetz", "signal": 85,
                                   "link_mbps": 866.7, "down": 950 * 1024, "up": 0})
                self.assertEqual(card.net_name.full_text(), "Heimnetz")
                self.assertEqual(card.net_detail.text(), "85 % · 866,7 Mbit/s")
                self.assertEqual(card.net_speed.text(), "▾ 950 KB/s   ▴ 0 KB/s")
                self.assertEqual(card.net_icon.filled_bars(), 4)
                self.assertFalse(card.net_name.property("offline"))

                card.show_network({"kind": "offline", "name": "Offline", "signal": None,
                                   "link_mbps": None, "down": 0, "up": 0})
                self.assertEqual(card.net_name.full_text(), "Offline")
                self.assertTrue(card.net_name.property("offline"))       # greyed out
                self.assertEqual(card.net_icon.filled_bars(), 0)
                self.assertEqual(card.net_speed.text(), "")
            finally:
                window.close()


if __name__ == "__main__":
    unittest.main()
