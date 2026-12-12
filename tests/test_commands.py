"""Tests for the command-bar matching (pure functions, no Qt)."""

import unittest
from unittest import mock

from compago.core import launch
from compago.core.commands import build_commands, match_commands

WORKSPACES = [
    {"id": 1, "name": "Aufnahme", "items": [
        {"kind": "app", "name": "OBS Studio", "path": r"C:\obs64.exe"},
        {"kind": "folder", "name": "Aufnahmen", "path": r"D:\Aufnahmen"},
    ]},
    {"id": 2, "name": "Schnitt", "items": [
        {"kind": "app", "name": "DaVinci Resolve", "path": r"C:\Resolve.exe"},
        {"kind": "folder", "name": "Projektordner", "path": r"D:\Projekte"},
    ]},
    {"id": 3, "name": "Upload", "items": [
        {"kind": "url", "name": "YouTube Studio", "path": "https://studio.youtube.com"},
    ]},
]
LAUNCHERS = [{"name": "OBS Studio", "path": r"c:\OBS64.EXE"},      # duplicate of a ws item
             {"name": "Spotify", "path": r"C:\Spotify.exe"}]


class CommandMatchingTest(unittest.TestCase):
    def setUp(self):
        self.commands = build_commands(WORKSPACES, LAUNCHERS)

    def test_build_dedupes_same_path(self):
        names = [c.name for c in self.commands]
        self.assertEqual(names.count("OBS Studio"), 1)
        self.assertIn("Spotify", names)

    def test_verb_and_workspace_wins(self):
        top = match_commands("Starte Aufnahme", self.commands)[0]
        self.assertEqual((top.kind, top.target), ("workspace", 1))
        # "Aufnahme" also prefixes the folder "Aufnahmen" – the workspace still wins
        self.assertEqual(match_commands("aufnahme", self.commands)[0].kind, "workspace")

    def test_workspace_wins_tie_against_feature(self):
        # "Auf" starts both the workspace "Aufnahme" and the feature "Aufgaben"
        from compago.features import FEATURES
        commands = build_commands(WORKSPACES, LAUNCHERS, FEATURES)
        top = match_commands("Starte Auf", commands)[0]
        self.assertEqual((top.kind, top.name), ("workspace", "Aufnahme"))
        self.assertEqual(match_commands("aufgaben", commands)[0].target, "tasks")

    def test_item_by_word_prefix(self):
        top = match_commands("Öffne Projekt", self.commands)[0]
        self.assertEqual((top.name, top.kind), ("Projektordner", "folder"))
        top = match_commands("resolve", self.commands)[0]
        self.assertEqual(top.target, r"C:\Resolve.exe")

    def test_contains_and_no_match(self):
        self.assertEqual(match_commands("tube", self.commands)[0].name, "YouTube Studio")
        self.assertEqual(match_commands("xyz", self.commands), [])
        self.assertEqual(match_commands("", self.commands), [])
        self.assertEqual(match_commands("starte ", self.commands), [])


class LaunchTest(unittest.TestCase):
    def test_launch_uses_startfile_and_browser(self):
        with mock.patch("compago.system.desktop.open_path") as startfile, \
             mock.patch("webbrowser.open") as browser:
            errors = launch.launch_workspace(WORKSPACES[2] | {"items": WORKSPACES[0]["items"] + WORKSPACES[2]["items"]})
        self.assertEqual(errors, [])
        self.assertEqual([c.args[0] for c in startfile.call_args_list], [r"C:\obs64.exe", r"D:\Aufnahmen"])
        browser.assert_called_once_with("https://studio.youtube.com")

    def test_launch_reports_missing_path(self):
        with mock.patch("compago.system.desktop.open_path", side_effect=FileNotFoundError(2, "Nicht gefunden")):
            message = launch.launch_item("app", r"C:\gibtsnicht.exe")
        self.assertIn("gibtsnicht", message)

    def test_normalize_url(self):
        self.assertEqual(launch.normalize_url(" studio.youtube.com "), "https://studio.youtube.com")
        self.assertEqual(launch.normalize_url("http://x.de"), "http://x.de")


if __name__ == "__main__":
    unittest.main()
