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

    def test_no_tool_deletes_by_itself(self):
        """v0.69.0: delete_item only asks; the creator's click deletes (ai_agent.confirm)."""
        tid = task_store.add_task("Weg damit", self.db)
        data, request = ai_agent.run_tool("delete_item", {"kind": "task", "id": tid}, self.db)
        self.assertTrue(data["waiting_for_confirmation"])
        self.assertEqual(request.kind, "confirm")
        self.assertIsNotNone(task_store.get_task(tid, self.db))          # still there
        self.assertIn("Weg damit", ai_agent.confirm(request, self.db))
        self.assertIsNone(task_store.get_task(tid, self.db))
        self.assertIsNone(ai_agent.confirm(request, self.db))             # twice: already gone
        for tool in ai_agent.TOOLS:
            self.assertFalse(any(w in tool["name"] for w in ("remove", "wipe", "clear")), tool["name"])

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
    def setUp(self):
        super().setUp()
        ai_agent.set_may_act(True, self.db)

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
        self.assertNotRegex(first["system"], r"\d\d:\d\d")      # the time rides with the message (cache)
        self.assertRegex(first["messages"][0]["content"], r"^\[\d\d:\d\d\] Trag")
        self.assertEqual(first["cache_control"], {"type": "ephemeral"})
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
    def test_ollama_only_looks_even_with_the_permission(self):
        """v0.69.0: acting is for Claude only; a local model gets the reading tools and a refusal."""
        claude_ai.set_provider("local", self.db)
        ai_agent.set_may_act(True, self.db)
        answers = [{"message": {"role": "assistant", "content": "",
                                "tool_calls": [{"function": {"name": "add_task", "arguments": {"text": "Thumbnail"}}},
                                               {"function": {"name": "list_tasks", "arguments": "{}"}}]}},
                   {"message": {"role": "assistant", "content": "<think>ok</think>Das geht nur mit Claude."}}]
        bodies = []

        def opener(path, body=None, timeout=5):
            bodies.append(json.loads(json.dumps(body)))
            return io.BytesIO(json.dumps(answers.pop(0)).encode())

        answer, actions = ai_agent.Chat(self.db, opener=opener).send("Erinnere mich an das Thumbnail")
        self.assertEqual(answer, "Das geht nur mit Claude.")
        self.assertEqual(task_store.list_tasks(self.db), [])
        self.assertEqual(actions, [])
        self.assertEqual(bodies[0]["messages"][0]["role"], "system")
        self.assertIn("only look", bodies[0]["messages"][0]["content"])
        self.assertEqual(bodies[0]["tools"][0]["type"], "function")
        self.assertEqual({t["function"]["name"] for t in bodies[0]["tools"]}, ai_agent.READS)
        refused, listed = bodies[1]["messages"][-2:]
        self.assertEqual((refused["role"], listed["role"]), ("tool", "tool"))
        self.assertIn("Not allowed", refused["content"])
        self.assertNotIn("error", listed["content"])


class PermissionTest(Base):
    """v0.69.0: the assistant acts only when the creator switched it on (off by default)."""

    def test_off_by_default_and_then_only_reading_tools(self):
        self.assertFalse(ai_agent.may_act(self.db))
        names = {t["name"] for t in ai_agent.tools_for(self.db)}
        self.assertEqual(names, ai_agent.READS)
        self.assertFalse(names & ai_agent.WRITES)
        ai_agent.set_may_act(True, self.db)
        self.assertEqual(len(ai_agent.tools_for(self.db)), len(ai_agent.TOOLS))
        self.assertEqual({t["name"] for t in ai_agent.tools_for(self.db, "local")}, ai_agent.READS)

    def test_a_write_without_permission_is_refused_and_the_model_hears_why(self):
        fake = FakeClaude(NS(stop_reason="tool_use", content=[call("t1", "add_project", {"name": "Kanal-Relaunch"})]),
                          NS(stop_reason="end_turn", content=[text("Dafür brauche ich „Darf handeln“.")]))
        chat = ai_agent.Chat(self.db, client=fake)
        answer, actions = chat.send("Leg ein Projekt Kanal-Relaunch an")
        from compago.storage import project_store
        self.assertEqual(project_store.list_projects(self.db), [])
        self.assertEqual(actions, [])
        first, second = fake.requests
        self.assertNotIn("add_project", {t["name"] for t in first["tools"]})
        self.assertIn("only look", first["system"])
        result = second["messages"][-1]["content"][0]
        self.assertTrue(result["is_error"])
        self.assertIn("Not allowed", result["content"])

    def test_with_permission_the_system_prompt_says_so(self):
        ai_agent.set_may_act(True, self.db)
        self.assertIn("allowed you to act", ai_agent.Chat(self.db).system())
        self.assertIn("only look", ai_agent.Chat(self.db).system("local"))


class ActTest(Base):
    """v0.69.0: Kilian's list – project, notes, focus timer, numbers, Mediathek, tasks."""

    def test_project_and_a_note_in_it(self):
        from compago.storage import note_store, project_store
        data, line = ai_agent.run_tool("add_project", {"name": "Kanal-Relaunch", "deadline": "2027-01-31",
                                                       "status": "aktiv"}, self.db)
        pid = data["added_project_id"]
        self.assertIn("Kanal-Relaunch", line)
        self.assertEqual(project_store.get_project(pid, self.db)["deadline"], "2027-01-31")
        ai_agent.run_tool("add_note", {"title": "Ideen Relaunch", "body": "Neues Intro", "project_id": pid}, self.db)
        self.assertEqual(note_store.find_by_title("Ideen Relaunch", self.db)["project_id"], pid)
        ai_agent.run_tool("update_project", {"project_id": pid, "status": "pausiert"}, self.db)
        self.assertEqual(project_store.get_project(pid, self.db)["status"], "pausiert")
        for name, args in (("add_project", {"name": "  "}), ("add_note", {"title": "x", "project_id": 999}),
                           ("update_project", {"project_id": pid}), ("add_project", {"name": "x", "deadline": "bald"})):
            with self.assertRaises(ai_agent.ToolError, msg=name):
                ai_agent.run_tool(name, args, self.db)

    def test_change_task_event_and_post(self):
        from compago.storage import post_store
        tid = task_store.add_task("Schnitt", self.db)
        ai_agent.run_tool("update_task", {"task_id": tid, "due_date": "2026-12-20", "priority": 3}, self.db)
        task = task_store.get_task(tid, self.db)
        self.assertEqual((task["due_date"], task["priority"]), ("2026-12-20", 3))
        eid = event_store.add_event("Dreh", "2026-12-12", self.db, start_time="10:00")
        _, line = ai_agent.run_tool("move_event", {"event_id": eid, "date": "2026-12-14", "start_time": "15:00"}, self.db)
        self.assertIn("2026-12-14 15:00", line)
        self.assertEqual(event_store.get_event(eid, self.db)["start_time"], "15:00")
        pid = post_store.add_post("Vlog", db_path=self.db)
        ai_agent.run_tool("update_post", {"post_id": pid, "status": "scheduled", "publish_date": "2026-12-22"}, self.db)
        self.assertEqual(post_store.get_post(pid, self.db)["status"], "scheduled")
        for name, args in (("update_task", {"task_id": 999, "text": "x"}), ("update_task", {"task_id": tid}),
                           ("move_event", {"event_id": 999, "date": "2026-12-01"}),
                           ("update_post", {"post_id": pid, "status": "viral"})):
            with self.assertRaises(ai_agent.ToolError, msg=name):
                ai_agent.run_tool(name, args, self.db)

    def test_focus_timer_is_a_request_for_the_window(self):
        from compago.storage import focus_store
        _, request = ai_agent.run_tool("start_focus", {"minutes": 25}, self.db)
        self.assertEqual((request.kind, request.data["minutes"]), ("focus", 25))
        self.assertIsNone(focus_store.active(self.db))      # the window starts it, not the worker thread
        with self.assertRaises(ai_agent.ToolError):
            ai_agent.run_tool("start_focus", {"minutes": 0}, self.db)
        with self.assertRaises(ai_agent.ToolError):
            ai_agent.run_tool("stop_focus", {}, self.db)    # nothing runs
        focus_store.start(None, 25, self.db)
        status, _ = ai_agent.run_tool("focus_status", {}, self.db)
        self.assertEqual(status["running"]["planned_minutes"], 25)
        self.assertEqual(ai_agent.run_tool("stop_focus", {}, self.db)[1].kind, "stop_focus")

    def test_mediathek_search_and_open(self):
        from compago.storage import file_store
        clip = Path(self.tmp.name) / "Intro Relaunch.mp4"
        clip.write_bytes(b"x")
        fid = file_store.add_file(str(clip), self.db)
        found, _ = ai_agent.run_tool("search_media", {"query": "relaunch"}, self.db)
        self.assertEqual([(f["id"], f["category"], f["exists"]) for f in found], [(fid, "Videos", True)])
        self.assertEqual(ai_agent.run_tool("search_media", {"category": "Audio"}, self.db)[0], [])
        _, request = ai_agent.run_tool("open_media", {"file_id": fid, "play": True}, self.db)
        self.assertEqual((request.kind, request.data["path"], request.data["play"]), ("file", str(clip), True))
        clip.unlink()
        with self.assertRaises(ai_agent.ToolError):
            ai_agent.run_tool("open_media", {"file_id": fid, "play": True}, self.db)    # gone from the PC
        with self.assertRaises(ai_agent.ToolError):
            ai_agent.run_tool("search_media", {"category": "Musik"}, self.db)

    def test_pages_exist(self):
        from compago.features import FEATURES
        ids = {f.id for f in FEATURES} | {"home"}
        self.assertTrue(set(ai_agent.PAGES) <= ids)
        _, request = ai_agent.run_tool("open_page", {"page": "analytics"}, self.db)
        self.assertEqual(request.data["key"], "analytics")

    def test_requests_reach_the_chat_and_confirms_are_not_listed_as_done(self):
        ai_agent.set_may_act(True, self.db)
        tid = task_store.add_task("Alt", self.db)
        fake = FakeClaude(NS(stop_reason="tool_use", content=[call("a", "start_focus", {"minutes": 25}),
                                                               call("b", "delete_item", {"kind": "task", "id": tid})]),
                          NS(stop_reason="end_turn", content=[text("Fokus läuft, Löschen wartet auf dich.")]))
        chat = ai_agent.Chat(self.db, client=fake)
        _, actions = chat.send("25 Minuten Fokus und lösch die alte Aufgabe")
        self.assertEqual([r.kind for r in chat.requests], ["focus", "confirm"])
        self.assertEqual(len(actions), 1)                    # only the focus line; the delete waits
        self.assertIsNotNone(task_store.get_task(tid, self.db))
        results = fake.requests[1]["messages"][-1]["content"]
        self.assertEqual(len(results), 2)                    # both answers in one message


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

    def test_switch_confirm_and_requests_on_the_page(self):
        from compago.features.writing.view import ToolsView
        from compago.ui.qt import application
        application()
        view = ToolsView(self.db)
        self.assertFalse(view.act_box.isChecked())
        self.assertIn("schaut nur", view.chat_rights.text())
        view.act_box.setChecked(True)
        self.assertTrue(ai_agent.may_act(self.db))
        self.assertIn("darf handeln", view.chat_rights.text())
        tid = task_store.add_task("Alt", self.db)
        view.chat = ai_agent.Chat(self.db, client=FakeClaude(
            NS(stop_reason="tool_use", content=[call("a", "open_page", {"page": "tasks"}),
                                                call("b", "delete_item", {"kind": "task", "id": tid})]),
            NS(stop_reason="end_turn", content=[text("Bitte bestätigen.")])))
        view.ai_ready = lambda: True
        emitted = []
        view.assistant_request.connect(emitted.append)
        view.send_chat("x")
        view._chat_job.result(timeout=120)
        view._check_chat()
        self.assertEqual([r.kind for r in emitted], ["page"])
        row = view.chat_rows.itemAt(view.chat_rows.count() - 2).widget()
        delete = [b for b in row.findChildren(type(view.chat_send)) if b.text() == "Löschen"][0]
        delete.click()
        self.assertIsNone(task_store.get_task(tid, self.db))
        claude_ai.set_provider("local", self.db)
        view.update_rights()
        self.assertFalse(view.act_box.isEnabled())
        view.deleteLater()


class ShellCarriesOutTest(Base):
    """The window does what the assistant asked for: focus timer, pages, Mediathek."""

    def test_focus_page_and_file(self):
        from compago.storage import file_store, focus_store, profile_store
        from compago.ui.main_window import MainWindow
        from compago.ui.qt import application
        application()
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        window = MainWindow(db_path=self.db)
        window.show()
        shell = window.shell
        try:
            shell.pages["tools"]                                  # build the chat page: its signal is wired
            shell.carry_out(ai_agent.Request("focus", {"minutes": 25, "project_id": None}))
            session = focus_store.active(self.db)
            self.assertEqual(session["planned_minutes"], 25)
            self.assertTrue(shell.pages["focus"].is_running())
            shell.carry_out(ai_agent.Request("stop_focus"))
            self.assertIsNone(focus_store.active(self.db))
            shell.carry_out(ai_agent.Request("page", {"key": "analytics"}))
            self.assertEqual(shell.current_key(), "analytics")
            shell.carry_out(ai_agent.Request("page", {"key": "home"}))
            self.assertEqual(shell.current_key(), "home")
            clip = Path(self.tmp.name) / "clip.mp4"
            clip.write_bytes(b"x")
            fid = file_store.add_file(str(clip), self.db)
            shell.carry_out(ai_agent.Request("file", {"file_id": fid, "path": str(clip), "play": False}))
            self.assertEqual(shell.current_key(), "files")
        finally:
            window.close()


if __name__ == "__main__":
    unittest.main()
