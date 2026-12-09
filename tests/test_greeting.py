"""Tests for the startup greeting: data file, time filter, no-repeat picking, persistence."""

import random
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from compago.core import greeting
from compago.storage import settings_store

MORNING = datetime(2026, 11, 28, 8, 0)
AFTERNOON = datetime(2026, 11, 28, 14, 0)
EVENING = datetime(2026, 11, 28, 20, 0)
NIGHT = datetime(2026, 11, 29, 3, 0)
# positions in greetings.json (0-based): #1 evening, #2 morning, #7 day
EVENING_IDX, MORNING_IDX, DAY_IDX = 0, 1, 6


class QuotesDatabaseTest(unittest.TestCase):
    """Phase 43: quotes come from compago_quotes_multilingual.json in the app's language."""

    def test_every_language_has_all_150(self):
        german = greeting.load_quotes("de")
        for code in ("de", "en", "es", "fr", "it", "pt", "tr"):
            quotes = greeting.load_quotes(code)
            self.assertEqual(len(quotes), 150, code)
            self.assertTrue(all(q.strip() for q in quotes), code)
            if code != "de":
                self.assertNotEqual(quotes, german, code)

    def test_unknown_language_falls_back_to_german(self):
        self.assertEqual(greeting.load_quotes("xx"), greeting.load_quotes("de"))

    def test_marks_per_language_and_nested(self):
        self.assertEqual(greeting.format_quote("Ruhe.", "de"), "„Ruhe.“")
        self.assertEqual(greeting.format_quote("Calm.", "en"), "“Calm.”")
        self.assertEqual(greeting.format_quote("Calme.", "fr"), "« Calme. »")
        self.assertEqual(greeting.format_quote("Calma.", "es"), "«Calma.»")
        self.assertEqual(greeting.format_quote("Sag öfter „noch nicht“.", "de"), "„Sag öfter ‚noch nicht‘.“")
        self.assertEqual(greeting.format_quote('Say "not yet".', "en"), "“Say ‘not yet’.”")
        self.assertEqual(greeting.format_quote("Dis « pas encore ».", "fr"), "« Dis “pas encore”. »")


class DataFileTest(unittest.TestCase):
    def test_counts_and_non_empty(self):
        data = greeting.load_collection()
        self.assertEqual(len(data["greetings"]), 15)
        self.assertEqual(len(data["quotes"]), 150)       # Phase 43: the multilingual database
        self.assertTrue(all(g["text"].strip() for g in data["greetings"]))
        self.assertTrue(all(q.strip() for q in data["quotes"]))
        self.assertTrue(all(g["time"] in ("any", "morning", "day", "evening")
                            for g in data["greetings"]))
        self.assertEqual(len(set(data["quotes"])), 150)          # no duplicates

    def test_time_markers(self):
        g = greeting.load_collection()["greetings"]
        self.assertEqual(g[EVENING_IDX]["time"], "evening")
        self.assertEqual(g[MORNING_IDX]["time"], "morning")
        self.assertEqual(g[DAY_IDX]["time"], "day")
        self.assertEqual(sum(x["time"] == "any" for x in g), 12)


class TimeFilterTest(unittest.TestCase):
    def test_slots(self):
        self.assertEqual(greeting.time_slot(MORNING), "morning")
        self.assertEqual(greeting.time_slot(AFTERNOON), "day")
        self.assertEqual(greeting.time_slot(EVENING), "evening")
        self.assertEqual(greeting.time_slot(NIGHT), "evening")
        self.assertEqual(greeting.time_slot(datetime(2026, 1, 1, 10, 59)), "morning")
        self.assertEqual(greeting.time_slot(datetime(2026, 1, 1, 11, 0)), "day")
        self.assertEqual(greeting.time_slot(datetime(2026, 1, 1, 17, 59)), "day")
        self.assertEqual(greeting.time_slot(datetime(2026, 1, 1, 18, 0)), "evening")

    def test_morning_excludes_evening_and_day(self):
        pool = greeting.eligible_greetings(MORNING)
        self.assertIn(MORNING_IDX, pool)
        self.assertNotIn(EVENING_IDX, pool)
        self.assertNotIn(DAY_IDX, pool)
        self.assertEqual(len(pool), 13)

    def test_evening_includes_1_not_2(self):
        pool = greeting.eligible_greetings(EVENING)
        self.assertIn(EVENING_IDX, pool)
        self.assertNotIn(MORNING_IDX, pool)
        self.assertNotIn(DAY_IDX, pool)


class PickTest(unittest.TestCase):
    def test_no_repeat_over_200_picks(self):
        rng = random.Random(42)
        collection = greeting.load_collection()
        last = None
        seen_g, seen_q = set(), set()
        for n in range(200):
            now = [MORNING, AFTERNOON, EVENING, NIGHT][n % 4]
            g, q = greeting.pick(now, last, rng, collection)
            self.assertIn(g, greeting.eligible_greetings(now, collection))
            if last:
                self.assertNotEqual(g, last[0], f"greeting repeated at pick {n}")
                self.assertNotEqual(q, last[1], f"quote repeated at pick {n}")
            seen_g.add(g)
            seen_q.add(q)
            last = (g, q)
        self.assertGreater(len(seen_q), 35)                # variety, not stuck on a few

    def test_single_option_falls_back(self):
        tiny = {"greetings": [{"text": "A", "time": "any"}], "quotes": ["Q"]}
        self.assertEqual(greeting.pick(EVENING, (0, 0), random.Random(1), tiny), (0, 0))

    def test_fill_name_and_quote(self):
        self.assertEqual(greeting.fill_name("WILLKOMMEN ZURÜCK, {name}.", "Sam"),
                         "WILLKOMMEN ZURÜCK, SAM.")
        self.assertEqual(greeting.fill_name("{name}, WAS STEHT HEUTE AUF DEINEM PLAN?", "sam"),
                         "SAM, WAS STEHT HEUTE AUF DEINEM PLAN?")
        self.assertEqual(greeting.fill_name("WILLKOMMEN ZURÜCK, {name}.", ""), "WILLKOMMEN ZURÜCK.")
        self.assertEqual(greeting.fill_name("{name}, DEIN NÄCHSTES KAPITEL BEGINNT JETZT.", None),
                         "DEIN NÄCHSTES KAPITEL BEGINNT JETZT.")
        for g in greeting.load_collection()["greetings"]:
            self.assertNotIn("{name}", greeting.fill_name(g["text"], "Sam"))
        self.assertEqual(greeting.format_quote("Mut."), "„Mut.“")


class PersistenceTest(unittest.TestCase):
    def test_last_pick_survives(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "s.db"
            self.assertIsNone(settings_store.last_greeting(db))
            settings_store.remember_greeting(3, 17, db)
            self.assertEqual(settings_store.last_greeting(db), (3, 17))   # new connection = "restart"
            settings_store.remember_greeting(5, 2, db)
            self.assertEqual(settings_store.last_greeting(db), (5, 2))


if __name__ == "__main__":
    unittest.main()
