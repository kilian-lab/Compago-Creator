"""Phase 24: project milestones, board, plan, dependencies; picture gallery; centred rail."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt                                # noqa: E402
from PySide6.QtGui import QColor, QImage                             # noqa: E402
from PySide6.QtTest import QTest                                     # noqa: E402

from compago.core import project_plan                                # noqa: E402
from compago.features.files.view import FilesView                    # noqa: E402
from compago.features.projects.dialog import ProjectDialog           # noqa: E402
from compago.storage import (dependency_store as deps, file_store, milestone_store as ms,  # noqa: E402
                             profile_store, project_store as ps, task_store as ts)
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from compago.ui.widgets.thumbs import load_image                     # noqa: E402

app = application()


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


class _Db(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "p.db"
        profile_store.save_profile("Sam", "Kreativ", "Test", self.db)

    def tearDown(self):
        self._tmp.cleanup()


class StoreTest(_Db):
    def test_dependencies(self):
        a, b, c = (ts.add_task(x, self.db) for x in "ABC")
        self.assertTrue(deps.add("task", b, a, self.db))
        self.assertFalse(deps.add("task", b, a, self.db))
        deps.add("task", c, b, self.db)
        for item, needs in ((a, c), (a, a), (a, 999)):               # circle, itself, missing
            with self.assertRaises(ValueError):
                deps.add("task", item, needs, self.db)
        self.assertEqual(ts.get_task(b, self.db)["waiting_for"], "A")
        ts.set_done(a, True, self.db)
        self.assertIsNone(ts.get_task(b, self.db)["waiting_for"])
        ts.delete_task(b, self.db)
        self.assertEqual(deps.edges("task", self.db), [])
        p, q = ps.add_project("P", self.db), ps.add_project("Q", self.db)
        deps.add("project", p, q, self.db)
        ps.update_project(q, self.db, status="fertig")
        self.assertTrue(deps.waits_for("project", p, self.db)[0]["done"])
        self.assertEqual(deps.needed_by("project", q, self.db)[0]["title"], "P")
        ps.delete_project(q, self.db)
        self.assertEqual(deps.edges("project", self.db), [])

    def test_milestones_and_cascade(self):
        p = ps.add_project("P", self.db)
        late = ms.add(p, "Spaet", self.db, day(5))
        ms.add(p, "Ohne", self.db)
        ms.add(p, "Frueh", self.db, day(1))
        self.assertEqual([m["title"] for m in ms.list_for(p, self.db)], ["Frueh", "Spaet", "Ohne"])
        ms.set_done(late, True, self.db)
        ms.update(late, self.db, title="Neu", due_date=None)
        m = next(m for m in ms.list_for(p, self.db) if m["id"] == late)
        self.assertEqual((m["title"], m["due_date"], m["done"]), ("Neu", None, True))
        ps.delete_project(p, self.db)
        self.assertEqual(ms.list_for(p, self.db), [])

    def test_plan_and_stats(self):
        tasks = [{"id": 1, "text": "A", "done": False, "start_date": "2027-01-04", "due_date": "2027-01-08"},
                 {"id": 2, "text": "B", "done": True, "start_date": None, "due_date": "2027-01-06",
                  "completed_at": "2027-01-06T10:00:00+00:00"},
                 {"id": 3, "text": "C", "done": False, "start_date": None, "due_date": None}]
        plan = project_plan.timeline(tasks, [{"id": 1, "title": "M", "due_date": "2027-01-07", "done": False}],
                                     "2027-01-20", today="2027-01-10")
        self.assertEqual([r["title"] for r in plan["rows"]], ["A", "B", "M", "Deadline"])
        self.assertEqual(plan["undated"], 1)
        self.assertEqual([r["late"] for r in plan["rows"]], [True, False, True, False])
        s = project_plan.stats(tasks, today="2027-01-10")
        self.assertEqual((s["done"], s["open"], s["overdue"], s["percent"]), (1, 2, 1, 33))
        self.assertEqual(s["per_week"][-1], ("2027-01-04", 1))
        self.assertIsNone(project_plan.stats([])["percent"])


class WorkspaceTest(_Db):
    def test_tabs_board_milestones_search_look(self):
        cover = self.dir / "cover.png"
        image = QImage(800, 300, QImage.Format_RGB32)
        image.fill(QColor("#335577"))
        image.save(str(cover))
        p = ps.add_project("Solar", self.db, category="Technik", icon="S", color="#88CC88", cover=str(cover))
        q = ps.add_project("Motor", self.db)
        a = ts.add_task("Panel", self.db, project_id=p, start_date=day(0), due_date=day(3))
        b = ts.add_task("Kabel", self.db, project_id=p, due_date=day(5))
        deps.add("task", b, a, self.db)
        window = MainWindow(db_path=self.db)
        window.show()
        window.shell.show_view("projects")
        page = window.pages["projects"]
        page.open_item(p)
        w = page.workspace
        self.assertEqual(w.name.text(), "S  Solar")
        self.assertIn("Technik", w.meta.text())
        self.assertFalse(w.cover.isHidden())
        m = w.new_milestone("Prototyp", day(-1))
        self.assertIn("berf", w.milestone_checks[m].text())
        w.milestone_checks[m].click()
        self.assertTrue(ms.list_for(p, self.db)[0]["done"])
        for key in ("board", "plan", "stats"):
            w.show_tab(key)
            app.processEvents()
            w.grab()
        w._move(a, "arbeit")
        self.assertEqual(w.board.ids("arbeit"), [a])
        opened = []
        w.timeline.open_task.disconnect()
        w.timeline.open_task.connect(opened.append)
        w.show_tab("plan")
        app.processEvents()
        index = next(i for i, r in enumerate(w.timeline.plan["rows"]) if r["kind"] == "task" and r["id"] == a)
        QTest.mouseDClick(w.timeline, Qt.LeftButton, pos=w.timeline.bar_rect(index).center().toPoint())
        self.assertEqual(opened, [a])
        w.show_tab("overview")
        w.search.setText("kab")
        self.assertEqual(list(w.task_rows), [b])
        w.search.clear()
        w.relate(q)
        self.assertTrue(w.wait_for(q))
        self.assertIn("Motor", w.waits.text())
        w.search.setText("xyz")
        w.load(q)                                                     # another project: search is reset
        self.assertEqual(w.search.text(), "")
        window.close()

    def test_dialog_keeps_look(self):
        p = ps.add_project("P", self.db, color="#112233", cover="C:/x.png")
        d = ProjectDialog(p, self.db)
        d.category.setText("Schule")
        d.icon.setText("AB")
        d.save()
        row = ps.get_project(p, self.db)
        self.assertEqual((row["category"], row["icon"], row["color"], row["cover"]),
                         ("Schule", "AB", "#112233", "C:/x.png"))


class RailTest(_Db):
    def test_logo_home_and_icons_share_one_centre(self):
        window = MainWindow(db_path=self.db)
        window.show()
        app.processEvents()
        rail = window.shell.rail
        centre = lambda w: w.mapTo(rail, QPoint(0, 0)).x() + w.width() / 2     # noqa: E731
        logo = rail.logo                                              # the Compago mark (Phase 35)
        values = {round(centre(x)) for x in (logo, rail.buttons["home"], rail.buttons["tasks"], rail.avatar)}
        self.assertEqual(values, {40})                               # the middle of the glass capsule
        window.close()


class GalleryTest(_Db):
    def setUp(self):
        super().setUp()
        self.pics = self.dir / "pics"
        self.pics.mkdir()
        for i in range(4):
            image = QImage(1200, 600, QImage.Format_RGB32)
            image.fill(QColor.fromHsv(i * 80, 200, 200))
            image.save(str(self.pics / f"p{i}.png"))
        (self.pics / "broken.jpg").write_bytes(b"no picture")
        self.view = FilesView(self.db, self.pics)
        self.view.resize(1300, 800)
        self.view.show()

    def tearDown(self):
        self.view.gallery.loader.close()
        self.view.close()
        self.view.deleteLater()
        app.processEvents()
        super().tearDown()

    def test_pictures_are_shown(self):
        v = self.view
        self.assertIs(v.center.currentWidget(), v.gallery)            # mostly pictures: automatic
        for _ in range(60):
            QTest.qWait(50)
            if len(v.gallery.loader.cache) == 5:
                break
        self.assertEqual(len(v.gallery.loader.cache), 5)
        row = next(i for i, e in enumerate(v.entries) if e["name"] == "p1.png")
        shot = v.gallery.item(row).icon().pixmap(150, 150).toImage()
        self.assertAlmostEqual(shot.pixelColor(75, 75).hsvHue(), 80, delta=2)        # really this picture
        v.gallery.setCurrentRow(row)
        self.assertEqual(v.selected["name"], "p1.png")
        self.assertFalse(v.preview.pixmap().isNull())
        v.gallery.setCurrentRow(next(i for i, e in enumerate(v.entries) if e["name"] == "broken.jpg"))
        self.assertIn("Keine Vorschau", v.preview.text())
        v.set_layout("list")
        self.assertIs(v.center.currentWidget(), v.table)
        self.assertEqual(v.table.rowCount(), 5)

    def test_empty_collection_explains_itself_and_collected_pictures_show(self):
        v = self.view
        v.show_collection("Bilder")
        self.assertIs(v.center.currentWidget(), v.empty_page)
        self.assertIn("gesammelt", v.empty_text.text())
        file_store.add_file(self.pics / "p0.png", self.db)
        v.show_collection("Bilder")
        self.assertIs(v.center.currentWidget(), v.gallery)
        self.assertEqual(v.gallery.count(), 1)

    def test_scaling(self):
        image = load_image(self.pics / "p0.png", 150, 150)
        self.assertEqual((image.width(), image.height()), (150, 75))
        self.assertIsNone(load_image(self.pics / "broken.jpg", 150, 150))


if __name__ == "__main__":
    unittest.main()
