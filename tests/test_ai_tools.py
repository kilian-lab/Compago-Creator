"""Phase 56 (07.12.2026, "yes lets connect AI in the tools tab to help the user"): the KI-Assistent."""

import io
import json
import os
import tempfile
import urllib.error
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                            # noqa: E402

from compago.features.writing.view import ToolsView                         # noqa: E402
from compago.integrations import claude_ai as ai                            # noqa: E402
from compago.integrations import local_ai                                   # noqa: E402
from compago.storage import content_store, post_store, stats_store          # noqa: E402
from compago.ui.qt import application                                       # noqa: E402

app = application()
KEY = "sk-ant-api03-" + "x" * 40
TITLES = "\n".join(f"{i}. Titel Nummer {i}" for i in range(1, 11))


class FakeClient:
    """Stands in for anthropic.Anthropic: records the request, answers with `text`."""

    def __init__(self, text=TITLES, stop="end_turn"):
        self.calls = []
        answer = SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="thinking", thinking=""),
                                                            SimpleNamespace(type="text", text=text)])
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: self.calls.append(kw) or answer))


class RulesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "a.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_key_is_checked_and_kept_secret(self):
        with self.assertRaises(ValueError):
            ai.set_api_key("AIza-nope", self.db)
        ai.set_api_key("  " + KEY + " ", self.db)
        self.assertEqual(ai.api_key(self.db), KEY)
        ai.remove_api_key(self.db)
        self.assertIsNone(ai.api_key(self.db))

    def test_prompts_say_what_each_tool_needs(self):
        self.assertIn("10 different YouTube titles", ai.prompt("titles", {"topic": "Licht"}))
        self.assertIn("Do not write chapters", ai.prompt("description", {"topic": "Licht"}))
        captions = ai.prompt("captions", {"topic": "Licht", "notes": "Mein neues Setup"})
        self.assertIn("Mein neues Setup", captions)
        self.assertIn("Instagram (max 2200 characters, max 30 hashtags)", captions)
        self.assertNotIn("YouTube (", captions)
        self.assertIn("HOOK", ai.prompt("shorts", {"topic": "Licht"}))

    def test_ideas_know_the_channel(self):
        stats_store.save_profile("youtube", "@YourChannel", None, self.db)
        stats_store.record("youtube", "2026-12-01", "", self.db, followers=10)
        stats_store.record("youtube", "2026-12-06", "", self.db, followers=1234, views=56789)
        post_store.add_post("Mein Schreibtisch-Setup", db_path=self.db)
        content_store.add_idea(self.db, title="Kabelmanagement")
        text = ai.prompt("ideas", {}, self.db)
        for part in ("@YourChannel", "1234 subscribers", "Mein Schreibtisch-Setup", "Kabelmanagement"):
            self.assertIn(part, text)

    def test_description_gets_the_creators_own_chapters_never_invented_ones(self):
        # what llama3.1:8b really wrote on 07.12.2026 without timestamps in the notes
        answer = "Erster Satz.\n\nText.\n\nChapters\n0:00 - Introduction\n1:45 - Types of Light\n\n#Licht #Setup"
        self.assertEqual(ai.add_chapters(answer, ""), "Erster Satz.\n\nText.\n\n#Licht #Setup")
        notes = "0:00 Intro\n1:10 Fensterlicht\nsonst nichts\n3:30 LED-Panels"
        self.assertEqual(ai.add_chapters(answer, notes), "Erster Satz.\n\nText.\n\nKapitel\n0:00 Intro\n"
                                                          "1:10 Fensterlicht\n3:30 LED-Panels\n\n#Licht #Setup")
        self.assertTrue(ai.add_chapters("Nur Text", notes).endswith("3:30 LED-Panels"))
        fake = FakeClient(text=answer)
        self.assertIn("1:10 Fensterlicht", ai.generate("description", {"topic": "x", "notes": notes}, self.db,
                                                       client=fake))

    def test_lines_drop_numbers_and_bullets(self):
        self.assertEqual(ai.lines("1. Eins\n\n2) Zwei\n- Drei\n• „Vier“"), ["Eins", "Zwei", "Drei", "Vier"])

    def test_generate_uses_the_current_model_with_fallback(self):
        fake = FakeClient()
        text = ai.generate("titles", {"topic": "Licht"}, self.db, client=fake)
        self.assertEqual(len(ai.lines(text)), 10)
        call = fake.calls[0]
        self.assertEqual(call["model"], "claude-opus-5-5")
        self.assertEqual(call["fallbacks"], "default")
        self.assertNotIn("thinking", call)                           # adaptive by default on this model
        self.assertIn("Write in", call["system"])

    def test_problems_become_words(self):
        with self.assertRaises(ai.AIError):
            ai.generate("titles", {"topic": "Licht"}, self.db)        # no key
        with self.assertRaises(ai.AIError):
            ai.generate("titles", {"topic": " "}, self.db, client=FakeClient())
        with self.assertRaises(ai.AIError):
            ai.generate("titles", {"topic": "x"}, self.db, client=FakeClient(stop="refusal"))
        with self.assertRaises(ai.AIError):
            ai.generate("titles", {"topic": "x"}, self.db, client=FakeClient(text="  "))


class FakeOllama:
    """Stands in for the local Ollama server (local_ai._open)."""

    def __init__(self, models=("llama3.1:8b",), answer="1. Eins\n2. Zwei", running=True, missing=False):
        self.models, self.answer, self.running, self.missing, self.calls = list(models), answer, running, missing, []

    def __call__(self, path, body=None, timeout=5):
        self.calls.append((path, body))
        if not self.running:
            raise ConnectionRefusedError
        if path == "/api/tags":
            return io.BytesIO(json.dumps({"models": [{"name": m} for m in self.models]}).encode())
        if path == "/api/chat":
            if self.missing:
                raise urllib.error.HTTPError(path, 404, "not found", {}, None)
            return io.BytesIO(json.dumps({"message": {"content": self.answer}}).encode())
        steps = [{"status": "pulling", "total": 100, "completed": 50}, {"status": "success"}]
        return io.BytesIO("\n".join(json.dumps(x) for x in steps).encode())


class LocalTest(unittest.TestCase):
    """Phase 57 ("can u use local models?" – "yes"): the same tasks on Ollama."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "l.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_models_and_pull(self):
        self.assertEqual(local_ai.models(FakeOllama()), ["llama3.1:8b"])
        self.assertIsNone(local_ai.models(FakeOllama(running=False)))
        seen = []
        local_ai.pull("llama3.1:8b", seen.append, FakeOllama())
        self.assertEqual(seen, [0.5])
        with self.assertRaises(local_ai.LocalError):
            local_ai.pull("x", None, FakeOllama(running=False))

    def test_chat_strips_thinking_and_says_what_is_wrong(self):
        self.assertEqual(local_ai.chat("s", "p", "m", FakeOllama(answer="<think>hm</think> Hallo")), "Hallo")
        for fake, word in ((FakeOllama(running=False), "Ollama"), (FakeOllama(missing=True), "llama3.1:8b")):
            with self.assertRaises(local_ai.LocalError) as caught:
                local_ai.chat("s", "p", "llama3.1:8b", fake)
            self.assertIn(word, str(caught.exception))

    def test_generate_runs_locally_without_a_key(self):
        ai.set_provider("local", self.db)
        self.assertEqual(ai.local_model(self.db), "llama3.1:8b")
        fake = FakeOllama()
        text = ai.generate("titles", {"topic": "Licht"}, self.db, opener=fake)
        self.assertEqual(ai.lines(text), ["Eins", "Zwei"])
        path, body = fake.calls[0]
        self.assertEqual((path, body["model"], body["stream"]), ("/api/chat", "llama3.1:8b", False))
        self.assertIn("10 different YouTube titles", body["messages"][1]["content"])
        with self.assertRaises(ai.AIError):
            ai.generate("titles", {"topic": "Licht"}, self.db, opener=FakeOllama(running=False))


class PageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "p.db"
        self.page = ToolsView(self.db)
        self.page.resize(1300, 800)
        self.page.show()

    def tearDown(self):
        self.page.close()
        self._tmp.cleanup()

    def wait(self):
        for _ in range(100):
            QTest.qWait(20)
            if self.page._job is None:
                return

    def test_opens_on_the_chat_and_asks_for_a_key_first(self):
        self.assertEqual(self.page.mode, "chat")                # v0.63: the KI-Chat comes first
        self.page.show_mode("assistant")
        self.assertEqual(self.page.ai_button.text(), "KI einrichten …")
        self.assertFalse(self.page.ai_key_button.isVisible())
        with mock.patch("compago.features.writing.view.AiKeyDialog.exec", return_value=0) as dialog:
            self.page.ai_button.click()
        dialog.assert_called_once()
        self.assertIsNone(self.page._job)
        ai.set_api_key(KEY, self.db)
        self.page.update_ai_key()
        self.assertEqual(self.page.ai_button.text(), "Erstellen")
        self.assertIn("Anthropic", self.page.ai_privacy.text())

    def test_titles_show_as_rows_and_text_tasks_in_the_editor(self):
        ai.set_api_key(KEY, self.db)
        self.page.update_ai_key()
        self.page.ai_topic.setText("Licht für YouTube")
        with mock.patch("compago.integrations.claude_ai.generate", return_value=TITLES) as gen:
            self.page.ai_button.click()
            self.wait()
        self.assertEqual(gen.call_args[0][:2], ("titles", {"topic": "Licht für YouTube", "notes": ""}))
        self.assertEqual(self.page.ai_rows.count() - 1, 10)
        self.page.show_task("shorts")
        with mock.patch("compago.integrations.claude_ai.generate", return_value="HOOK\nHallo"):
            self.page.run_ai()
            self.wait()
        self.assertEqual(self.page.ai_text.toPlainText(), "HOOK\nHallo")
        self.page.show_task("titles")                               # the earlier answer is still there
        self.assertEqual(self.page.ai_rows.count() - 1, 10)

    def test_an_idea_can_be_saved(self):
        ai.set_api_key(KEY, self.db)
        self.page.show_task("ideas")
        with mock.patch("compago.integrations.claude_ai.generate", return_value="Kabel-Chaos lösen – passt zu Setups"):
            self.page.run_ai()                                      # ideas work without a topic
            self.wait()
        row = self.page.ai_rows.itemAt(0).widget()
        save = [b for b in row.findChildren(type(self.page.ai_button)) if b.text() == "Als Idee speichern"][0]
        save.click()
        idea = content_store.list_ideas(self.db)[0]
        self.assertEqual((idea["title"], idea["description"]), ("Kabel-Chaos lösen", "passt zu Setups"))
        self.assertFalse(save.isEnabled())

    def test_errors_are_shown_in_words(self):
        ai.set_api_key(KEY, self.db)
        self.page.run_ai()                                          # no topic
        self.assertIn("Thema", self.page.ai_status.text())
        self.page.ai_topic.setText("Licht")
        with mock.patch("compago.integrations.claude_ai.generate", side_effect=ai.AIError("Keine Verbindung")):
            self.page.run_ai()
            self.wait()
        self.assertIn("Keine Verbindung", self.page.ai_status.text())
        self.assertTrue(self.page.ai_button.isEnabled())

    def test_switch_to_local_ai(self):
        with mock.patch("compago.integrations.local_ai.models", return_value=None):
            self.page.ai_engine.setCurrentIndex(1)
            self.assertEqual(ai.provider(self.db), "local")
            self.assertEqual(self.page.ai_button.text(), "Lokale KI einrichten …")
            self.assertIn("Ollama", self.page.ai_privacy.text())
            with mock.patch("compago.features.writing.view.LocalAiDialog.exec", return_value=0) as dialog:
                self.page.ai_button.click()
            dialog.assert_called_once()
        with mock.patch("compago.integrations.local_ai.models", return_value=["llama3.1:8b"]):
            self.page.update_ai_key()
            self.assertEqual(self.page.ai_button.text(), "Erstellen")
            self.assertIn("llama3.1:8b", self.page.ai_privacy.text())
        self.page.ai_engine.setCurrentIndex(0)
        self.assertEqual(ai.provider(self.db), "claude")

    def test_local_dialog_lists_models_and_offers_the_download(self):
        from compago.features.writing.view import LocalAiDialog
        with mock.patch("compago.integrations.local_ai.models", return_value=[]):
            dialog = LocalAiDialog(self.db)
            self.assertTrue(dialog.pull_button.isVisibleTo(dialog))
            dialog.accept()                                         # nothing to choose yet
            self.assertIn("Modell", dialog.error.text())
        with mock.patch("compago.integrations.local_ai.models", return_value=["llama3.1:8b", "gemma3:4b"]):
            dialog.check()
            self.assertFalse(dialog.pull_button.isVisibleTo(dialog))
            dialog.model.setCurrentText("gemma3:4b")
            dialog.accept()
        self.assertEqual((ai.provider(self.db), ai.local_model(self.db)), ("local", "gemma3:4b"))


if __name__ == "__main__":
    unittest.main()
