"""v0.63: the AI chat can read Compago's data and add things – with Claude and with a local model."""

import io
import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace as NS

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.integrations import ai_agent, claude_ai
from compago.storage import event_store, task_store


def text(t):
    return NS(type="text", text=t)


def call(id_, name, args):
    return NS(type="tool_use", id=id_, name=name, input=args)


class FakeClaude:
    """Answers with the prepared responses in order and keeps every request."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests = []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        return self.responses.pop(0)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "t.db"
        claude_ai.set_provider("claude", self.db)

    def tearDown(self):
        self.tmp.cleanup()


class ToolsTest(Base):
    def test_schemas_are_valid_and_names_unique(self):
        names = [t["name"] for t in ai_agent.TOOLS]
        self.assertEqual(len(names), len(set(names)))
        for tool in ai_agent.TOOLS:
            schema = tool["input_schema"]
            self.assertEqual(schema["type"], "object")
            self.assertFalse(schema["additionalProperties"])
            self.assertTrue(set(schema["required"]) <= set(schema["properties"]), tool["name"])
        self.assertTrue(ai_agent.WRITES <= set(names))

    def test_no_tool_deletes(self):
        for tool in ai_agent.TOOLS:
            self.assertFalse(any(w in tool["name"] for w in ("delete", "remove", "update", "edit")), tool["name"])

    def test_add_then_read_back(self):
        _, action = ai_agent.run_tool("add_event", {"title": "Dreh", "date": "2026-12-12", "start_time": "14:00"}, self.db)
        self.assertIn("Dreh", action)
        found, _ = ai_agent.run_tool("list_calendar", {"start": "2026-12-01", "end": "2026-12-31"}, self.db)
        self.assertEqual([(e["date"], e["title"], e["time"]) for e in found], [("2026-12-12", "Dreh", "14:00")])
        ai_agent.run_tool("add_task", {"text": "Schnitt", "due_date": "2026-12-13"}, self.db)
        tasks, _ = ai_agent.run_tool("list_tasks", {}, self.db)
        ai_agent.run_tool("complete_task", {"task_id": tasks[0]["id"]}, self.db)
        self.assertEqual(ai_agent.run_tool("list_tasks", {}, self.db)[0], [])
        self.assertEqual(len(ai_agent.run_tool("list_tasks", {"include_done": True}, self.db)[0]), 1)

    def test_every_read_tool_answers_on_an_empty_database(self):
        args = {"list_calendar": {"start": "2026-01-01", "end": "2026-01-31"}, "get_numbers": {"platform": "youtube"},
                "read_note": None}
        for tool in ai_agent.TOOLS:
            name = tool["name"]
            if name in ai_agent.WRITES or args.get(name, {}) is None:
                continue
            data, action = ai_agent.run_tool(name, args.get(name, {}), self.db)
            json.dumps(data, default=str)
            self.assertIsNone(action)

    def test_bad_input_becomes_a_tool_error(self):
        for name, args in (("add_event", {"title": "x", "date": "morgen"}), ("add_event", {"title": "", "date": "2026-12-01"}),
                           ("complete_task", {"task_id": 7}), ("read_note", {"title": "gibt es nicht"}),
                           ("list_calendar", {"start": "2026-12-01", "end": "2025-01-01"}), ("nope", {})):
            with self.assertRaises(ai_agent.ToolError, msg=name):
                ai_agent.run_tool(name, args, self.db)


class ClaudeChatTest(Base):
    def test_a_turn_with_a_tool_call(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        fake = FakeClaude(
            NS(stop_reason="tool_use", content=[text("Ich trage das ein."),
                                                call("t1", "add_event", {"title": "Dreh", "date": tomorrow, "start_time": "15:00"})]),
            NS(stop_reason="end_turn", content=[text("Eingetragen: Dreh morgen um 15:00.")]))
        chat = ai_agent.Chat(self.db, client=fake)
        answer, actions = chat.send("Trag mir morgen um 15 Uhr einen Dreh ein")
        self.assertEqual(answer, "Eingetragen: Dreh morgen um 15:00.")
        self.assertEqual(len(actions), 1)
        self.assertEqual(event_store.list_events(self.db)[0]["start_date"], tomorrow)
        first, second = fake.requests
        self.assertEqual(first["model"], claude_ai.MODEL)
        self.assertEqual({t["name"] for t in first["tools"]}, {t["name"] for t in ai_agent.TOOLS})
        self.assertIn(date.today().isoformat(), first["system"])
        result = second["messages"][-1]["content"][0]
        self.assertEqual((result["type"], result["tool_use_id"]), ("tool_result", "t1"))
        self.assertNotIn("is_error", result)
        self.assertEqual(second["messages"][-2]["role"], "assistant")     # the whole response goes back

    def test_a_failing_tool_goes_back_as_error_and_the_chat_continues(self):
        fake = FakeClaude(NS(stop_reason="tool_use", content=[call("t1", "complete_task", {"task_id": 99})]),
                          NS(stop_reason="end_turn", content=[text("Die Aufgabe gibt es nicht.")]))
        answer, actions = ai_agent.Chat(self.db, client=fake).send("hak 99 ab")
        self.assertEqual(actions, [])
        result = fake.requests[1]["messages"][-1]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertIn("No task", result["content"])
        self.assertIn("gibt es nicht", answer)

    def test_history_is_kept_between_messages(self):
        fake = FakeClaude(NS(stop_reason="end_turn", content=[text("Hallo!")]),
                          NS(stop_reason="end_turn", content=[text("Gern.")]))
        chat = ai_agent.Chat(self.db, client=fake)
        chat.send("Hi")
        chat.send("Danke")
        roles = [m["role"] for m in fake.requests[1]["messages"]]
        self.assertEqual(roles, ["user", "assistant", "user"])

    def test_refusal_and_api_errors_leave_a_clean_history(self):
        fake = FakeClaude(NS(stop_reason="refusal", content=[]))
        chat = ai_agent.Chat(self.db, client=fake)
        with self.assertRaises(claude_ai.AIError):
            chat.send("x")
        self.assertEqual(chat.claude_messages, [])

    def test_stops_after_max_steps(self):
        loop = [NS(stop_reason="tool_use", content=[call(f"t{i}", "list_tasks", {})]) for i in range(ai_agent.MAX_STEPS)]
        answer, _ = ai_agent.Chat(self.db, client=FakeClaude(*loop)).send("x")
        self.assertIn("nicht fertig", answer)

    def test_empty_message_is_refused(self):
        with self.assertRaises(claude_ai.AIError):
            ai_agent.Chat(self.db, client=FakeClaude()).send("  ")


class LocalChatTest(Base):
    def test_ollama_tool_calls(self):
        claude_ai.set_provider("local", self.db)
        answers = [{"message": {"role": "assistant", "content": "",
                                "tool_calls": [{"function": {"name": "add_task", "arguments": {"text": "Thumbnail"}}}]}},
                   {"message": {"role": "assistant", "content": "<think>ok</think>Aufgabe angelegt."}}]
        bodies = []

        def opener(path, body=None, timeout=5):
            bodies.append(json.loads(json.dumps(body)))
            return io.BytesIO(json.dumps(answers.pop(0)).encode())

        answer, actions = ai_agent.Chat(self.db, opener=opener).send("Erinnere mich an das Thumbnail")
        self.assertEqual(answer, "Aufgabe angelegt.")
        self.assertEqual([t["text"] for t in task_store.list_tasks(self.db)], ["Thumbnail"])
        self.assertEqual(len(actions), 1)
        self.assertEqual(bodies[0]["messages"][0]["role"], "system")
        self.assertEqual(bodies[0]["tools"][0]["type"], "function")
        self.assertEqual(bodies[1]["messages"][-1]["role"], "tool")


class ChatPageTest(Base):
    def test_the_tools_page_opens_on_the_chat(self):
        from compago.features.writing.view import ToolsView
        from compago.ui.qt import application
        application()
        view = ToolsView(self.db)
        self.assertEqual(view.mode, "chat")
        view.chat = ai_agent.Chat(self.db, client=FakeClaude(NS(stop_reason="end_turn", content=[text("Hallo!")])))
        view.ai_ready = lambda: True
        view.send_chat("Hi")
        view._chat_job.result(timeout=120)          # the first "import anthropic" takes a moment
        view._check_chat()
        shown = [view.chat_rows.itemAt(i).widget().text() for i in range(view.chat_rows.count() - 1)]
        self.assertEqual(shown, ["Hi", "Hallo!"])
        view.new_chat()
        view.deleteLater()


if __name__ == "__main__":
    unittest.main()
