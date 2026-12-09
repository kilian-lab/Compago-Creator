"""Generate docs/CHECKLIST_STATUS.md from docs/MASTER_CHECKLIST.md.

Every "- [ ]" line of the master checklist gets a status and one line of evidence.
The statuses live in STATUS below (one entry per checklist section); edit them when a
phase is finished, then run:

    .venv\\Scripts\\python.exe tools\\checklist_status.py

Status codes: C = COMPLETE, P = IN PROGRESS, N = NOT STARTED, O = OUT OF SCOPE.
A section entry is (default_code, default_evidence, {item_prefix: (code, evidence)}).
Items not listed take the section default. Sub-headings (###) fall back to their
parent section.
"""

import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "MASTER_CHECKLIST.md"
TARGET = ROOT / "docs" / "CHECKLIST_STATUS.md"

NAMES = {"C": "COMPLETE", "P": "IN PROGRESS", "N": "NOT STARTED", "O": "OUT OF SCOPE"}

AUDIT = "Audit in this file (section “Audit findings”)"
NOTYET = ""

STATUS = {
    # ---------------------------------------------------------------- PART 00
    "0.1": ("C", AUDIT, {}),
    "0.2": ("C", "This file maps every checklist item", {
        "Identify features requiring improvements.": ("C", "Section “Needs improvement” below + docs/TECH_DEBT.md"),
        "Identify dependencies between features.": ("C", "Section “Dependencies between features” below"),
        "Identify features that already exist under different names.": ("C", "Section “Same feature, other name” below"),
    }),
    "0.3": ("C", "", {
        "Maintain one central development checklist.": ("C", "docs/MASTER_CHECKLIST.md + this file (tools/checklist_status.py)"),
        "Track implementation progress.": ("C", "this file, regenerated after each phase"),
        "Track bugs.": ("C", "docs/BUGS.md"),
        "Track technical debt.": ("C", "docs/TECH_DEBT.md"),
        "Track dependencies.": ("C", "requirements.txt + docs/decisions/ (one doc per dependency)"),
        "Document architectural decisions.": ("C", "docs/decisions/"),
        "Maintain a development changelog.": ("C", "docs/CHANGELOG.md"),
        "Establish implementation priorities.": ("C", "Section “Priorities for this run” below"),
        "Test features before marking them complete.": ("C", "every COMPLETE item names a test or was checked in the running app"),
        "Avoid unnecessary rewrites.": ("C", "existing stores/views extended, not replaced"),
        "Preserve working functionality.": ("C", "full unittest suite green after each commit"),
    }),
    # ---------------------------------------------------------------- PART 01
    "1.1": ("N", NOTYET, {
        "Customizable dashboard.": ("C", "Home → Anpassen (tests/test_dashboard.py)"),
        "Modular widget system.": ("C", "core/dashboard.py, 21 types (tests/test_dashboard.py)"),
        "Drag-and-drop widgets.": ("C", "⠿ handle; drop event tested, real mouse drag not automated (tests/test_dashboard.py)"),
        "Resize widgets.": ("C", "width ¼–full, two heights (tests/test_dashboard.py)"),
        "Add widgets.": ("C", "+ Widget (tests/test_dashboard.py)"),
        "Remove widgets.": ("C", "× (data stays) (tests/test_dashboard.py)"),
        "Reorder widgets.": ("C", "drag or ◂ ▸ (tests/test_dashboard.py)"),
        "Multiple dashboard layouts.": ("C", "Ansichten, up to 8 (tests/test_dashboard.py)"),
        "Save dashboard configurations.": ("C", "saved at once, restart tested (tests/test_dashboard.py)"),
        "Restore default layout.": ("C", "Mehr … → Auf Standard zurücksetzen (tests/test_dashboard.py)"),
        "Widget configuration menus.": ("C", "… on the widget (title, rows, text) (tests/test_dashboard.py)"),
        "Widget visibility settings.": ("C", "add/remove per Ansicht (tests/test_dashboard.py)"),
        "Dashboard sections.": ("C", "widget “Abschnitt” (tests/test_dashboard.py)"),
        "Custom dashboard names.": ("C", "Mehr … → umbenennen (tests/test_dashboard.py)"),
        "Dashboard presets.": ("C", "6 templates (tests/test_dashboard.py)"),
        "Responsive dashboard layout.": ("C", "widgets, workspaces and header re-flow below ~1060 px (tests/test_dashboard.py)"),
    }),
    "1.2": ("N", NOTYET, {
        "Welcome section.": ("C", "“Guten Abend, Alex” + startup greeting card (tests/test_greeting_ui.py)"),
        "Date and time.": ("C", "weekday, date and clock on Home"),
        "Active projects.": ("C", "Home “Projekte” card (Home cards (tests/test_search_home.py))"),
        "Recent projects.": ("C", "widget “Zuletzt bearbeitet” (tests/test_dashboard.py)"),
        "Upcoming deadlines.": ("C", "widget “Fristen”: tasks, projects, milestones (tests/test_dashboard.py)"),
        "Today's tasks.": ("C", "Home “Heute” card"),
        "Overdue tasks.": ("C", "Home “Heute” card, overdue first in warning colour"),
        "Recent notes.": ("C", "Home “Notizen” card (newest first)"),
        "Pinned notes.": ("C", "pinned notes first on the Notizen card"),
        "Recent activity.": ("C", "widget “Aktivität” (tests/test_dashboard.py)"),
        "Important lists.": ("C", "widget “Listen”"),
        "Workflow status.": ("C", "widget “Workflows” (tests/test_dashboard.py)"),
        "System status.": ("C", "System card: CPU/GPU/RAM rings, disk, network (tests/test_home_ui.py)"),
        "Quick actions.": ("C", "Workspace cards + command bar (Ctrl+K) on Home"),
        "Creator statistics.": ("N", "“Kanal heute” is an honest placeholder (no API yet)"),
        "Notifications.": ("C", "“n neu” next to the clock + toast (tests/test_notifications.py)"),
    }),
    "1.3": ("N", NOTYET, {
        "Notes widget.": ("C", "Home “Notizen” card"),
        "Projects widget.": ("C", "Home “Projekte” card"),
        "Tasks widget.": ("C", "Home “Heute” card"),
        "Calendar widget.": ("C", "widget “Kalender” (tests/test_dashboard.py)"),
        "Lists widget.": ("C", "widget “Listen”"),
        "Activity graph.": ("C", "widget “Aktivität (14 Tage)”"),
        "Universal Inbox widget.": ("C", "Home “Inbox” card"),
        "Workflow automation widget.": ("C", "widget “Workflows”"),
        "Recent files widget.": ("C", "widget “Dateien”"),
        "Custom text widget.": ("C", "widget “Text” (tests/test_dashboard.py)"),
        "Ping widget.": ("N", "would need internet requests; waits for the developer's OK"),
        "System performance widget.": ("C", "System card (ui/home/system_card.py)"),
        "CPU widget.": ("C", "CPU ring, psutil (tests/test_system_monitor.py)"),
        "GPU widget.": ("C", "GPU ring + temperature via nvidia-smi"),
        "RAM widget.": ("C", "RAM ring"),
        "Network widget.": ("C", "network row Wi-Fi/LAN/offline + ▾▴ (tests/test_network.py)"),
        "YouTube channel widget.": ("P", "placeholder card “Kanal noch nicht verbunden”"),
        "Daily Briefing widget.": ("C", "widget “Briefing”"),
        "Focus Mode widget.": ("C", "widget “Fokus” + timer chip"),
        "Goal progress widget.": ("C", "widget “Ziele” (tests/test_dashboard.py)"),
        "Quick links widget.": ("C", "widget “Schnellstart”"),
    }),
    "1.4": ("N", NOTYET, {
        "Click system metrics to open System Monitor.": ("C", "Home System card opens the System page"),
        "Navigate to all major applications.": ("C", "rail + command bar “… öffnen” (tests/test_features_ui.py)"),
        "Click projects to open project workspaces.": ("C", "Home cards (tests/test_search_home.py)"),
        "Click notes to open the Notes application.": ("C", "Home cards (tests/test_search_home.py)"),
        "Click tasks to open task details.": ("C", "opens Aufgaben with the task highlighted (Home cards (tests/test_search_home.py))"),
        "Click notifications to open relevant content.": ("C", "toast and Mitteilungen rows open the item"),
        "Create notes directly from Dashboard.": ("C", "+ on the Notizen card / command bar"),
        "Create tasks directly from Dashboard.": ("C", "+ on the Heute card / command bar"),
        "Quick-create projects.": ("C", "+ on the Projekte card / command bar"),
    }),
    # ---------------------------------------------------------------- PART 02
    "2.1": ("C", "Notizen page (tests/test_notes_ui.py)", {
        "Rich text editing.": ("P", "Markdown editor + live preview, no WYSIWYG"),
        "Images.": ("P", "Markdown images with local paths render in the preview; no upload"),
        "File attachments.": ("C", "Verknüpfungen → Datei anhängen (tests/test_knowledge.py)"),
        "Note history.": ("C", "Versionen: at most one per 10 minutes, 60 per note (tests/test_knowledge.py)"),
        "Unsaved-change recovery.": ("P", "autosave 0.6 s + save on leaving the page; no crash journal"),
        "Keyboard shortcuts.": ("C", "Ctrl+N, Ctrl+S, Ctrl+E, Ctrl+F"),
    }),
    "2.2": ("C", "Graph page (tests/test_graph.py)", {
        "Different node colors by category.": ("C", "one colour per item type (legend = the checkboxes)"),
        "Display backlinks.": ("C", "hover lights up all connections; “Verlinkt von” in Notizen"),
        "Handle large graphs efficiently.": ("C", "grid force layout; max 1200 best-connected nodes shown, fewer layout steps for big graphs (tests/test_load.py)"),
    }),
    "2.3": ("N", NOTYET, {
        "Create ideas.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Edit ideas.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Delete ideas.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Idea status tracking.": ("C", "open / archived, pipeline stage for videos, linked result"),
        "Idea overview.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Categorize ideas.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Tag ideas.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Set idea priorities.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Convert ideas into projects.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Convert ideas into tasks.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Link ideas to notes.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Link ideas to existing projects.": ("C", "Ideen page (tests/test_knowledge.py)"),
        "Display ideas on Dashboard.": ("C", "Home widget “Ideen”"),
    }),
    "2.4": ("N", NOTYET, {
        "Link notes to projects.": ("C", "project field + “Verknüpft” (tests/test_notes_ui.py)"),
        "Link notes to files.": ("C", "Dateien → In Notiz verlinken (tests/test_files.py)"),
        "Link notes to tasks.": ("C", "“Verknüpft” + → task link (link_store)"),
        "Display related information.": ("C", "side panel: backlinks, links, related items"),
        "Create project-specific knowledge spaces.": ("P", "project workspace lists its notes; + Notiz"),
        "Display backlinks across applications.": ("C", "Verknüpfungen … shows both directions (tests/test_knowledge.py)"),
        "Link notes to ideas.": ("C", "+ under Verknüpft (tests/test_knowledge.py)"),
        "Link notes to calendar events.": ("C", "+ under Verknüpft (tests/test_knowledge.py)"),
    }),
    # ---------------------------------------------------------------- PART 03
    "3.1": ("N", NOTYET, {
        "Create tasks.": ("C", "Aufgaben: Enter adds (tests/test_features_ui.py)"),
        "Edit tasks.": ("C", "TaskDialog: double-click or right-click → Bearbeiten (Aufgaben page (tests/test_projects_tasks_lists_ui.py))"),
        "Delete tasks.": ("C", "right-click → Löschen with confirmation (tests/test_stores.py)"),
        "Duplicate tasks.": ("C", "right-click → Duplizieren (Aufgaben page (tests/test_projects_tasks_lists_ui.py))"),
        "Mark tasks completed.": ("C", "checkbox (tests/test_features_ui.py)"),
        "Reopen completed tasks.": ("C", "untick / menu “Wieder öffnen”; completed_at cleared"),
        "Add task descriptions.": ("C", "TaskDialog BESCHREIBUNG"),
        "Add subtasks.": ("C", "one level, right-click → Teilaufgabe (tests/test_tasks_plus.py)"),
        "Create recurring tasks.": ("C", "daily–yearly, follow-up when ticked (tests/test_tasks_plus.py)"),
        "Task progress indicators.": ("C", "n/m Teilaufgaben on the row and board"),
        "Set priorities.": ("C", "0–3, shown as ! !! !!!"),
        "Set deadlines.": ("C", "due date, overdue in warning colour"),
        "Set start dates.": ("C", "start date (counts for “Heute”)"),
        "Add tags.": ("C", "TaskDialog tags → tag_store (Aufgaben page (tests/test_projects_tasks_lists_ui.py))"),
        "Link projects.": ("C", "project field; project workspace lists its tasks"),
        "Task history.": ("C", "Verlauf … (tests/test_knowledge.py)"),
        "Task filtering.": ("C", "views + project filter"),
        "Task sorting.": ("C", "Offen zuerst / Fälligkeit / Priorität / Name / Neueste"),
        "Search tasks.": ("C", "search field (text, description, project)"),
        "Add categories.": ("C", "TaskDialog KATEGORIE (tests/test_knowledge.py)"),
        "Attach files.": ("C", "Verknüpfungen und Dateien … (tests/test_knowledge.py)"),
        "Link notes.": ("C", "Verknüpfungen und Dateien … (tests/test_knowledge.py)"),
        "Task reminders.": ("C", "Erinnern am … (tests/test_knowledge.py)"),
    }),
    "3.2": ("C", "Listen page (tests/test_projects_tasks_lists_ui.py, tests/test_data_architecture.py)", {
        "Share lists in future versions.": ("N", "P5 (collaboration); kept on the roadmap"),
    }),
    "3.3": ("N", NOTYET, {
        "Standard list view.": ("C", "Aufgaben page"),
        "Kanban board.": ("C", "Aufgaben → Board; drag or right-click (tests/test_tasks_plus.py; real mouse drag not automated)"),
        "Calendar view.": ("C", "Kalender shows task deadlines; drag to move (tests/test_calendar.py)"),
        "Completed tasks view.": ("C", "view “Erledigt”"),
        "Overdue tasks view.": ("C", "view “Überfällig”"),
        "Today's tasks view.": ("C", "view “Heute”"),
        "Priority-based view.": ("C", "view “Nach Priorität”"),
        "Project-specific task view.": ("C", "view “Pro Projekt” + project workspace"),
        "Timeline view.": ("C", "Aufgaben → Zeitplan (tests/test_knowledge.py)"),
    }),
    # ---------------------------------------------------------------- PART 04
    "4.1": ("C", "Projekte page (tests/test_projects_tasks_lists_ui.py)", {
        "Set categories.": ("C", "project dialog KATEGORIE (tests/test_projects_plus.py)"),
        "Assign colors.": ("C", "project dialog, stripe on the card"),
        "Add icons.": ("C", "emoji or letters before the name (tests/test_projects_plus.py)"),
        "Add cover images.": ("C", "shown in the workspace; the file stays where it is (tests/test_projects_plus.py)"),
        "Create milestones.": ("C", "workspace “Meilensteine” (tests/test_projects_plus.py)"),
    }),
    "4.2": ("N", NOTYET, {
        "Project overview.": ("C", "workspace header: status, deadline, description"),
        "Project tasks.": ("C", "workspace “Aufgaben” with quick add"),
        "Project notes.": ("C", "workspace “Notizen” (+ Notiz)"),
        "Project activity.": ("C", "workspace “Aktivität” (activity log)"),
        "Project progress.": ("C", "progress bar from tasks (Projekte page (tests/test_projects_tasks_lists_ui.py))"),
        "Linked resources.": ("C", "workspace “Verknüpft” (links)"),
        "Project files.": ("C", "workspace “Dateien”"),
        "Project timeline.": ("C", "workspace “Zeitplan” (tests/test_projects_plus.py)"),
        "Project milestones.": ("C", "workspace “Meilensteine” (tests/test_projects_plus.py)"),
        "Related projects.": ("C", "“+ Projekt” under Verknüpft (tests/test_projects_plus.py)"),
        "Project search.": ("C", "search field in the workspace (tests/test_projects_plus.py)"),
        "Project-specific dashboard.": ("P", "workspace page; not customizable"),
        "Project history.": ("C", "Verlauf with what changed (tests/test_knowledge.py)"),
    }),
    "4.3": ("N", NOTYET, {
        "Kanban boards.": ("C", "workspace “Board” (tests/test_projects_plus.py; real mouse drag not automated)"),
        "Timeline view.": ("C", "workspace “Zeitplan”"),
        "Gantt-style view.": ("C", "bars, milestones, today line, dependency lines"),
        "Project dependencies.": ("C", "“+ Wartet auf”, circles refused (tests/test_projects_plus.py)"),
        "Task dependencies.": ("C", "right-click → Wartet auf …, circles refused (tests/test_projects_plus.py)"),
        "Milestone tracking.": ("C", "done / overdue, in the plan and statistics"),
        "Progress graphs.": ("C", "finished tasks per week (workspace “Statistik”)"),
        "Calendar view.": ("P", "project deadlines + project appointments in the Kalender"),
        "Project completion statistics.": ("C", "workspace “Statistik” (tests/test_projects_plus.py)"),
    }),
    # ---------------------------------------------------------------- PART 05
    "5.1": ("C", "System page (tests/test_system_page.py)", {
        "CPU temperature where supported.": ("O", "Windows has no reliable CPU temperature source (documented)"),
        "CPU power consumption where supported.": ("N", "not available without vendor tools"),
        "Clock speed where supported.": ("C", "psutil cpu_freq (Windows often reports the base clock)"),
    }),
    "5.2": ("C", "System page (tests/test_system_page.py)", {
        "Shared GPU memory.": ("N", "nvidia-smi reports dedicated VRAM only"),
        "GPU clock speed where supported.": ("C", "nvidia-smi (tests/test_finish.py)"),
        "GPU power consumption where supported.": ("C", "nvidia-smi (tests/test_finish.py)"),
        "Process-level GPU usage where supported.": ("N", NOTYET),
    }),
    "5.3": ("C", "System page (tests/test_system_page.py)", {}),
    "5.4": ("C", "System page (tests/test_system_page.py)", {
        "Ping measurement.": ("N", "would send packets to the internet; Compago makes no internet requests without your OK"),
        "Network usage history.": ("P", "2-minute download graph; nothing stored"),
        "Packet loss where supported.": ("N", "needs ping"),
        "Latency history.": ("N", "needs ping"),
    }),
    "5.5": ("C", "System page (tests/test_system_page.py)", {
        "Disk activity.": ("P", "read/write speed; no busy-time percentage"),
    }),
    "5.6": ("C", "System page (tests/test_system_page.py)", {
        "Performance alerts.": ("C", "disk, RAM ≥ 95 %, CPU ≥ 95 % for 5 minutes (tests/test_finish.py)"),
        "Historical performance graphs.": ("P", "last 2 minutes, not stored"),
    }),
    "5.7": ("C", "Home System card (tests/test_system_page.py)", {
        "Ping indicator.": ("N", "needs ping (see 5.4)"),
    }),
    # ---------------------------------------------------------------- PART 06
    "6.1": ("N", "needs a YouTube OAuth flow (P3); “Kanal heute” is a placeholder", {}),
    "6.2": ("N", "needs YouTube Analytics API (P3); never fabricated", {}),
    "6.3": ("N", "needs analytics data first", {}),
    "6.4": ("N", NOTYET, {
        "Create content ideas.": ("C", "YouTube-Pipeline “Idee” (tests/test_youtube_pipeline.py)"),
        "Track production status.": ("C", "pipeline stages Idee → Skript → Aufnahme → Schnitt → Veröffentlicht"),
    }),
    "6.5": ("N", "P3/P5", {}),
    # ---------------------------------------------------------------- PART 07–08
    "7.1": ("C", "Workflows page + runner (tests/test_workflows.py)", {
        "Connect workflow steps.": ("P", "steps run in order; no free wiring between steps"),
        "Add branching logic.": ("P", "condition: skip the next N steps or stop; no nested branches"),
        "Create visual workflow editor.": ("P", "a step list editor, not a node canvas"),
    }),
    "7.2": ("C", "Workflows page + runner (tests/test_workflows.py)", {
        "External webhook.": ("O", "would need a server reachable from the internet – not built on purpose"),
        "Connected application event.": ("N", "needs integrations (P5)"),
    }),
    "7.3": ("C", "Workflows page + runner (tests/test_workflows.py)", {
        "Current execution status.": ("C", "running/waiting/ok/failed per run"),
    }),
    "7.4": ("C", "9 built-in templates (core/workflows.templates, tests/test_workflows.py)", {
        "Organize imported files.": ("P", "collects new files + inbox entry; never moves files"),
        "Generate weekly creator reports.": ("P", "pipeline counts; channel stats need YouTube"),
    }),
    "8.1": ("N", "P4 – AI stays optional", {
        "Disable AI completely.": ("O", "there is no AI in Compago yet; everything works without it"),
    }),
    "8.2": ("N", "P4", {}),
    "8.3": ("N", "P4", {}),
    # ---------------------------------------------------------------- PART 09–11
    "09": ("C", "Dateien page (tests/test_files.py)", {
        "Folder management.": ("P", "create folders; Compago never deletes or moves files on purpose"),
        "File previews.": ("P", "images and text; no PDF/video preview"),
        "Drag-and-drop uploads.": ("C", "drop files from Explorer → collection (no copy)"),
        "Import files.": ("C", "“+ Dateien” adds to the collection"),
        "Export files.": ("C", "“Kopie” copies to another folder"),
        "Version history where supported.": ("N", "would need copies of every version"),
        "File recovery where supported.": ("N", "Compago does not delete files, so nothing to recover"),
        "File links inside projects.": ("C", "project field; files on the project page"),
        "File attachment support.": ("P", "link a file into a note; no attachments on tasks yet"),
    }),
    "10": ("C", "Kalender page (tests/test_calendar.py)", {
        "Project milestones.": ("P", "project deadlines are shown; milestones don't exist yet"),
        "Reminders.": ("C", "per appointment; pops up as a toast/Windows message (tests/test_notifications.py)"),
        "Link events to tasks.": ("C", "Aufgabe → Verknüpfungen … → Termin (tests/test_knowledge.py)"),
        "Calendar dashboard widget.": ("P", "today's appointments appear in Home “Heute”"),
        "External calendar integrations.": ("N", "needs Google/Outlook sign-in (decision doc first)"),
        "Calendar notifications.": ("C", "appointment reminders (Phase 8)"),
    }),
    "11": ("C", "Mitteilungen page + notifier (tests/test_notifications.py)", {
        "Project updates.": ("P", "deadline warnings only; no status-change messages yet"),
        "Workflow notifications.": ("C", "approval needed / notify action (category Workflows)"),
        "Failed automation notifications.": ("C", "“Workflow fehlgeschlagen” (tests/test_workflows.py)"),
        "System alerts.": ("P", "low disk space; no CPU/RAM/temperature alerts yet"),
        "Creator performance alerts.": ("N", "needs YouTube analytics (Part 06)"),
        "Optional desktop notifications.": ("C", "Windows pop-up via Qt QSystemTrayIcon, off by default"),
    }),
    # ---------------------------------------------------------------- PART 12
    "12.1": ("N", NOTYET, {
        "Dark mode.": ("C", "the Liquid Glass theme is dark (ui/theme.py)"),
        "Custom accent colors.": ("C", "Darstellung page (tests/test_appearance.py)"),
        "Custom themes.": ("C", "8 styles + own styles"),
        "Custom typography options.": ("C", "Darstellung → Schrift; ui/motion.py"),
        "Keep general user experience settings separate from detailed design-engine controls.": ("C", "Darstellung page vs. rail/profile menu"),
        "Consistent icon system.": ("C", "drawn rail icons (features/__init__.py, ui/rail.py)"),
        "Consistent design language.": ("C", "one stylesheet + GlassFrame everywhere"),
        "Smooth transitions.": ("C", "Darstellung → Schrift; ui/motion.py"),
        "Consistent spacing.": ("C", "FeaturePage/Home share margins (ui/widgets/common.py)"),
        "Responsive layouts.": ("P", "layouts stretch; fixed minimum sizes"),
        "Ensure all applications use the shared design system from PART 26.": ("C", "window-level STYLESHEET + GlassFrame"),
        "Avoid separate, conflicting appearance settings across applications.": ("C", "no per-app appearance settings exist"),
    }),
    "12.2": ("N", NOTYET, {
        "Quick navigation.": ("C", "Ctrl+K from anywhere (ui/shell.py)"),
        "Customizable sidebar.": ("C", "Profil-Menü → „Leiste anpassen“ (tests/test_navigation.py)"),
        "Reorder navigation items.": ("C", "drag in „Leiste anpassen“"),
        "Hide unused applications.": ("C", "uncheck in „Leiste anpassen“; still reachable via Ctrl+K"),
        "Favorite applications.": ("C", "★ pins features right below Home"),
        "Recent pages.": ("C", "Alt+←/→ through visited pages, recent commands (tests/test_finish.py)"),
        "Keyboard shortcuts.": ("C", "F1 lists all (tests/test_finish.py)"),
        "Command palette.": ("C", "command bar (core/commands.py, tests/test_commands.py)"),
    }),
    "12.3": ("N", NOTYET, {
        "Empty states.": ("C", "tasks, pipeline, quick start, empty workspaces"),
        "Error states.": ("C", "error log + plain message, F1, README (tests/test_finish.py)"),
        "Helpful tooltips.": ("P", "rail, cards, buttons"),
        "Clear confirmation dialogs.": ("C", "delete pipeline item / workspace asks first"),
        "Accessibility support.": ("P", "text contrast ≥ 4.5:1 tested (tests/test_glass.py)"),
        "Consistent interactions.": ("P", "right-click menus on items; not everywhere"),
        "Onboarding experience.": ("C", "ui/onboarding.py (tests/test_onboarding_ui.py)"),
        "Help and documentation.": ("C", "error log + plain message, F1, README (tests/test_finish.py)"),
        "Undo support where appropriate.": ("C", "Ctrl+Z brings deleted tasks and notes back (tests/test_finish.py)"),
    }),
    # ---------------------------------------------------------------- PART 13
    "13": ("N", NOTYET, {
        "Global search.": ("C", "command bar: projects, tasks, notes (also text), lists, workspaces, features (tests/test_search_home.py)"),
        "Search notes.": ("C", "title + body"),
        "Search projects.": ("C", "name + description"),
        "Search tasks.": ("C", "text + description"),
        "Search connected resources.": ("C", "command bar (tests/test_finish.py)"),
        "Group search results by category.": ("C", "grouped, best group first (core/commands.search_commands)"),
        "Recent searches.": ("P", "recently run commands are shown; typed queries are not kept"),
        "Quick-create actions.": ("C", "Neue Aufgabe/Notiz/Projekt: „…“ in the dropdown"),
        "Display recent commands.": ("C", "empty bar shows the last 6 (tests/test_search_home.py)"),
        "Keyboard-accessible search.": ("C", "Ctrl+K, ↑/↓, Enter, Esc"),
        "Quick navigation.": ("C", "“… öffnen” commands for every feature"),
        "Command palette.": ("C", "command bar"),
        "Custom commands.": ("P", "each workspace becomes a “Starte …” command"),
        "Application launcher.": ("C", "Schnellstart + command bar (tests/test_commands.py)"),
        "Launch permitted system applications.": ("C", "os.startfile for user-added apps (core/launch.py)"),
        "Execute permitted workspace actions.": ("C", "start workspace from the command bar"),
        "Optional AI-assisted commands.": ("N", "P4"),
        "Search files.": ("C", "command bar (tests/test_finish.py)"),
        "Search workflows.": ("C", "command bar (tests/test_finish.py)"),
        "Search filters.": ("C", "“notiz: solar” (tests/test_finish.py)"),
    }),
    # ---------------------------------------------------------------- PART 14
    "14": ("N", NOTYET, {
        "Secure authentication.": ("O", "local single-user desktop app, no accounts"),
        "Never expose secrets in frontend code.": ("C", "no secrets exist in the code"),
        "Validate user input.": ("P", "empty titles ignored, URLs normalized (core/launch.py)"),
        "Validate API responses.": ("P", "nvidia-smi / netsh output parsed defensively (tested)"),
        "Protect against unauthorized access.": ("P", "optional app password + lock screen (Strg+L), salted scrypt hash, growing wait after 3 tries; the db file itself is NOT encrypted (tests/test_password.py)"),
        "Data backup.": ("C", "Sicherung page: by hand, daily, before migrations (tests/test_backup.py)"),
        "Data deletion.": ("P", "documented: delete the db file (README)"),
        "Error handling.": ("C", "error log + plain message (tests/test_finish.py)"),
        "Document data storage locations.": ("C", "README “Where your data is saved”"),
        "Avoid collecting unnecessary data.": ("C", "all data local, no internet requests"),
        "Data restoration.": ("C", "Sicherung → Wiederherstellen (tests/test_backup.py)"),
        "Data export.": ("C", "database copy, CSV, Markdown, templates, looks"),
    }),
    # ---------------------------------------------------------------- PART 15
    "15": ("N", NOTYET, {
        "Optimize application loading.": ("C", "pages built on first use: main window ~1.5 s → ~0.2 s (LazyPages)"),
        "Optimize graph rendering.": ("C", "no scene index, layout in 12 ms slices, stops when hidden, node limit 1200 (docs/PERFORMANCE.md)"),
        "Test concurrent workflows.": ("C", "20 on one event, 10 parallel waits, 4 writer threads (tests/test_tasks_plus.py)"),
        "Test long-running operations.": ("C", "60-day delay across a restart, interrupted run, step limit (tests/test_tasks_plus.py)"),
        "Test large graphs.": ("C", "4000-node limit + 1200-node layout tests (tests/test_load.py), full map in tools/load_report.py"),
        "Test large note collections.": ("C", "500 notes with 4 links each (tools/load_report.py, docs/PERFORMANCE.md)"),
        "Test large project collections.": ("C", "150 projects, 2000 tasks; tasks/inbox pages show 150/200 rows + “Weitere anzeigen” (tests/test_load.py)"),
        "Optimize dashboard rendering.": ("C", "one cached blur per frame, 5 fps, Home only (README)"),
        "Avoid unnecessary re-renders.": ("P", "backdrop still on feature pages"),
        "Optimize database queries.": ("P", "small tables; schema script runs on every connect (TECH_DEBT)"),
        "Implement efficient caching.": ("C", "blur + glass surface cache (ui/glass.py, tests/test_motion.py), thumbnails"),
        "Avoid unnecessary background processes.": ("C", "monitors pause off Home / minimized (tests/test_home_ui.py)"),
        "Monitor CPU consumption.": ("C", "System page shows Compago's own CPU"),
        "Monitor memory consumption.": ("C", "System page shows Compago's own RAM"),
        "Handle network interruptions.": ("C", "offline state shown (tests/test_network.py)"),
        "Handle API failures.": ("P", "nvidia-smi missing → honest “nicht verfügbar”"),
        "Handle missing data.": ("C", "“–” instead of invented numbers"),
        "Handle application restarts.": ("C", "everything in SQLite; profile persistence tested"),
        "Prevent data loss.": ("C", "written immediately; daily backup, restore that can be undone"),
    }),
    # ---------------------------------------------------------------- PART 16
    "16": ("N", NOTYET, {
        "Test every major feature.": ("P", "315 unittest tests"),
        "Test database integrity.": ("P", "migration, rollback and cascade tests (tests/test_data_architecture.py)"),
        "Test project relationships.": ("C", "tests/test_data_architecture.py + tests/test_projects_tasks_lists_ui.py"),
        "Test backup and restoration.": ("C", "restore, undo, damaged/newer backup (tests/test_backup.py)"),
        "Test note creation and editing.": ("C", "tests/test_notes_ui.py"),
        "Test graph relationships.": ("C", "tests/test_graph.py"),
        "Test note persistence.": ("C", "autosave + leave-page save tests"),
        "Test task completion.": ("C", "tests/test_features_ui.py, tests/test_stores.py"),
        "Test automation execution.": ("C", "tests/test_workflows.py"),
        "Test system monitoring.": ("C", "tests/test_system_monitor.py"),
        "Test application restart.": ("C", "two restarts with data in every module (tests/test_backup.py)"),
        "Test error handling.": ("P", "launch errors, parsers"),
        "Test offline behavior where supported.": ("C", "tests/test_network.py offline cases"),
        "Fix critical bugs before expanding.": ("C", "docs/BUGS.md has no open critical bug"),
        "Test dashboard customization.": ("C", "tests/test_dashboard.py"),
        "Test file management.": ("C", "tests/test_files.py, tests/test_projects_plus.py"),
        "Test notifications.": ("C", "tests/test_notifications.py"),
    }),
    # ---------------------------------------------------------------- PART 17
    "17.1": ("N", "P5", {}),
    "17.2": ("N", "P5 – note: Compago “Workspaces” are launch sets, not separate environments", {}),
    "17.3": ("N", "P5", {}),
    "17.4": ("N", "P5", {}),
    # ---------------------------------------------------------------- PART 18–21
    "18.1": ("C", "Inbox page (tests/test_inbox.py)", {
        "Save web resources.": ("P", "the URL is saved; page content is not downloaded"),
        "Save images.": ("P", "as a file path; no preview"),
        "Save screenshots.": ("P", "as a file path; no screen capture"),
        "Quick capture shortcut.": ("C", "Strg+I inside Compago (no system-wide hotkey)"),
    }),
    "18.2": ("C", "Inbox page (tests/test_inbox.py)", {}),
    "18.3": ("C", "inbox_store.convert (tests/test_inbox.py)", {
        "Link items to existing notes.": ("C", "Verknüpfungen … (tests/test_knowledge.py)"),
    }),
    "18.4": ("C", "Home “Inbox” card (tests/test_inbox.py)", {
        "Quick processing actions.": ("P", "the card opens the Inbox; actions live there"),
        "Configurable widget visibility.": ("C", "Home → Anpassen (tests/test_dashboard.py)"),
    }),
    "19.1": ("C", "Fokus page (tests/test_focus.py)", {
        "Customizable Focus Mode layouts.": ("N", "one fixed layout"),
    }),
    "19.2": ("C", "Fokus page (tests/test_focus.py)", {
        "Focus progress widget.": ("P", "“Fokus 12:34” chip on Home; no progress card"),
    }),
    "20.1": ("C", "Graph page as Wissenskarte (tests/test_graph.py)", {
        "Files.": ("C", "Dateien as nodes (Knowledge Map)"),
        "Resources.": ("C", "sources, files and inbox links as nodes (tests/test_knowledge.py)"),
        "Goals.": ("C", "Ziele as nodes (Knowledge Map)"),
    }),
    "20.2": ("C", "Graph page as Wissenskarte (tests/test_graph.py)", {
        "Connect ideas to notes.": ("C", "tests/test_knowledge.py"),
        "Connect files to projects.": ("C", "file project field → edge"),
        "Display relationships between projects.": ("C", "links and “wartet auf” between projects"),
        "Display task dependencies.": ("C", "tests/test_knowledge.py"),
        "Display related resources.": ("C", "tests/test_knowledge.py"),
    }),
    "20.3": ("C", "Graph page as Wissenskarte (tests/test_graph.py)", {}),
    "21.1": ("C", "Briefing page (tests/test_briefing.py)", {
        "Display upcoming appointments.": ("C", "Termine heute + Deadlines 7 Tage"),
        "Display workflow execution status.": ("C", "Briefing section “Workflows” (tests/test_knowledge.py)"),
        "Display creator statistics when connected.": ("P", "YouTube-Pipeline counts; channel stats need the YouTube connection"),
    }),
    "21.2": ("C", "Briefing page (tests/test_briefing.py)", {
        "Choose displayed statistics.": ("P", "the System section can be switched off; no per-value choice"),
        "Optional AI-generated summaries.": ("N", "P4; the summary line is computed, not AI"),
        "Optional scheduled briefing.": ("C", "“Beim ersten Start des Tages zeigen”"),
        "Dashboard integration.": ("C", "Home widget “Briefing”"),
    }),
    # ---------------------------------------------------------------- PART 22
    "22.1": ("N", NOTYET, {
        "Tasks can be linked to projects.": ("C", "project field + workspace"),
        "Notes can be linked to projects.": ("C", "note project field"),
        "Files can be attached to projects.": ("C", "Dateien project field (tests/test_files.py)"),
        "Universal Inbox items can become notes.": ("C", "tests/test_inbox.py"),
        "Workflows can interact with permitted workspace data.": ("C", "actions only touch Compago data"),
        "Calendar events can reference projects.": ("C", "appointment project field (tests/test_calendar.py)"),
        "Universal Inbox items can become tasks.": ("C", "tests/test_inbox.py"),
        "Focus Mode loads relevant project information.": ("C", "tasks, notes, deadlines, links (tests/test_focus.py)"),
        "Knowledge Map reflects workspace relationships.": ("C", "links, project membership, conversions (tests/test_graph.py)"),
        "Dashboard widgets display information from all major modules.": ("C", "22 widget types (tests/test_dashboard.py)"),
        "Changes are reflected consistently throughout the application.": ("P", "pages reload when shown"),
        "Tasks can reference notes.": ("C", "tests/test_knowledge.py"),
        "Daily Briefing retrieves information from connected modules.": ("C", "tasks, events, projects, inbox, notifications, activity, system, pipeline"),
        "Command Center can navigate all applications.": ("C", "command bar “… öffnen” for every feature"),
    }),
    "22.2": ("N", NOTYET, {
        "Use consistent data structures.": ("C", "every entity: integer id, created_at/updated_at, dict rows (storage/*_store.py)"),
        "Define relationships between modules.": ("C", "project_id columns + generic links/item_tags (storage/migrations.py v2)"),
        "Handle deleted or archived references.": ("C", "entities.forget() + ON DELETE SET NULL (tests/test_data_architecture.py)"),
        "Handle relationship updates.": ("C", "note rename rewrites [[links]] everywhere (tests/test_data_architecture.py)"),
        "Maintain data integrity.": ("C", "foreign keys, transactions, Datenbank prüfen"),
        "Avoid unnecessary duplicate data.": ("P", "Schnellstart launchers overlap workspace items (TECH_DEBT)"),
        "Create reusable data services.": ("C", "project/task/list/note/tag/link/activity stores"),
        "Create consistent application interfaces.": ("C", "add_/get_/list_/update_/delete_ + db_path everywhere"),
        "Ensure data persistence.": ("C", "SQLite in %APPDATA%\\Compago\\compago.db"),
        "Document shared data models.": ("C", "docs/ARCHITECTURE.md “Data model”"),
    }),
    # ---------------------------------------------------------------- PART 23
    "23.1": ("C", "Kontakte page (tests/test_contacts.py)", {}),
    "23.2": ("C", "Zeit page (tests/test_time.py)", {
        "Dashboard integration.": ("P", "“Zeit 0:12:03” chip on Home while the timer runs"),
    }),
    "23.3": ("C", "Ziele page (tests/test_goals.py)", {}),
    "23.4": ("C", "Entscheidungen page (tests/test_records.py)", {}),
    "23.5": ("C", "Recherche page (tests/test_records.py)", {}),
    "23.6": ("C", "Daten page (tests/test_data_center.py)", {
        "Create statistical dashboards.": ("P", "one chart + statistics per dataset; no multi-chart dashboard"),
        "Compare data.": ("C", "second Y column in the same chart"),
    }),
    "23.7": ("N", "expansion candidate", {
        "Track implementation progress.": ("C", "this file, regenerated after each phase"),
        "Track bugs.": ("C", "docs/BUGS.md"),
        "Track technical debt.": ("C", "docs/TECH_DEBT.md"),
        "Track dependencies.": ("C", "requirements.txt + docs/decisions/ (one doc per dependency)"),
        "Track production status.": ("C", "pipeline stages Idee → Skript → Aufnahme → Schnitt → Veröffentlicht"),
        "Track project changes.": ("C", "activity log names old → new (tests/test_knowledge.py)"),
        "Track note changes.": ("C", "tests/test_knowledge.py"),
        "Display historical activity.": ("C", "Verlauf page (tests/test_knowledge.py)"),
        "Display important milestones.": ("C", "Verlauf page"),
        "Compare previous versions where supported.": ("C", "notes (tests/test_knowledge.py)"),
        "Restore previous versions where supported.": ("C", "notes (tests/test_knowledge.py)"),
        "Visualize project development over time.": ("P", "activity per day, finished tasks per week; no combined project curve"),
    }),
    "23.8": ("N", "expansion candidate", {
        "Creator workspace template.": ("C", "Projekte → Vorlagen … (tests/test_finish.py)"),
        "Business workspace template.": ("C", "Projekte → Vorlagen … (tests/test_finish.py)"),
        "Student workspace template.": ("C", "Projekte → Vorlagen … (tests/test_finish.py)"),
        "Development workspace template.": ("C", "Projekte → Vorlagen … (tests/test_finish.py)"),
        "Personal productivity template.": ("C", "Projekte → Vorlagen … (tests/test_finish.py)"),
        "Custom templates.": ("C", "Projekte → Vorlagen … (tests/test_finish.py)"),
        "Save existing workspace as template.": ("C", "Projekte → Vorlagen … (tests/test_finish.py)"),
        "Import templates.": ("C", "Projekte → Vorlagen … (tests/test_finish.py)"),
    }),
    # ---------------------------------------------------------------- PART 24
    "24 Functionality": ("N", NOTYET, {
        "All major navigation items work.": ("C", "tests/test_features_ui.py, tests/test_home_ui.py"),
        "No major feature relies on placeholder data.": ("P", "only the channel card is a labelled placeholder"),
        "Dashboard widgets display real information.": ("C", "psutil / nvidia-smi / netsh"),
        "Graph relationships are stored correctly.": ("C", "links table, wikilink sync (tests/test_data_architecture.py, tests/test_graph.py)"),
        "Notes persist after restarting the application.": ("C", "SQLite (tests/test_notes_ui.py)"),
        "Projects persist after restarting the application.": ("C", "SQLite (tests/test_data_architecture.py)"),
        "Tasks persist after restarting the application.": ("C", "SQLite (tests/test_stores.py)"),
        "System monitoring uses real measurements.": ("C", "psutil / nvidia-smi"),
        "AI can be disabled without breaking the application.": ("O", "no AI yet"),
        "Workflow executions work reliably.": ("C", "tests/test_workflows.py, tests/test_tasks_plus.py"),
        "Workspace relationships work across modules.": ("C", "tests/test_knowledge.py"),
    }),
    "24 Stability": ("N", NOTYET, {
        "Database integrity is verified.": ("C", "Sicherung → Datenbank prüfen (tests/test_backup.py)"),
        "No critical errors remain.": ("P", "no known critical bug (docs/BUGS.md)"),
        "Application performance is acceptable.": ("C", "measured, DEVELOPMENT_STATUS"),
        "Authentication is secure.": ("O", "no accounts"),
        "API credentials are protected.": ("O", "no API credentials yet"),
        "Error handling is implemented.": ("C", "errors.py: log + message (tests/test_finish.py)"),
        "Application restart is tested.": ("C", "tests/test_backup.py RestartTest"),
        "Backup and recovery are tested.": ("C", "tests/test_backup.py"),
    }),
    "24 User Experience": ("N", NOTYET, {
        "Interface is consistent.": ("C", "one design system"),
        "Navigation is understandable.": ("C", "rail + command bar"),
        "No unnecessary complexity.": ("C", "small registry, no frameworks"),
        "Empty states are implemented.": ("C", "all lists"),
        "Error messages are understandable.": ("C", "plain German"),
        "Core workflows are easy to access.": ("C", "one click from Home"),
        "Dashboard is customizable.": ("C", "tests/test_dashboard.py"),
    }),
    "24 Documentation": ("N", NOTYET, {
        "Architecture documentation.": ("C", "docs/ARCHITECTURE.md"),
        "Feature documentation.": ("C", "README + DEVELOPMENT_STATUS"),
        "API documentation.": ("O", "Compago has no public API"),
        "Integration documentation.": ("P", "docs/decisions/0001-psutil.md"),
        "Setup instructions.": ("C", "README “Setup”"),
        "User documentation.": ("C", "README “How to use it”"),
        "Known limitations.": ("P", "DEVELOPMENT_STATUS"),
        "Development changelog.": ("C", "docs/CHANGELOG.md"),
    }),
    # ---------------------------------------------------------------- PART 25
    "25 P0 — Foundation & Stability": ("N", NOTYET, {
        "Existing architecture audit.": ("C", AUDIT),
        "Data architecture.": ("C", "schema_version + numbered migrations + shared entity stores (Phase 1)"),
        "Core navigation.": ("C", "rail + command bar"),
        "Shared components.": ("C", "ui/widgets/common.py, ui/glass.py"),
        "Authentication and security.": ("O", "local single-user app"),
        "Database reliability.": ("C", "migrations in transactions, rollback + automatic backup tested"),
        "Application stability.": ("C", "full test suite, load and lag reports"),
    }),
    "25 P1 — Core Workspace": ("N", NOTYET, {
        "Dashboard.": ("C", "customizable Home (tests/test_dashboard.py)"),
        "Tasks.": ("C", "Aufgaben: views, edit, search, sort"),
        "Lists.": ("C", "Listen feature"),
        "Notes.": ("C", "Notizen feature"),
        "Notes Graph.": ("C", "Graph feature"),
        "Projects.": ("C", "Projekte feature + workspace"),
        "Global Search.": ("C", "command bar = global search"),
        "Workspace Integration.": ("C", "any item links to any other (tests/test_knowledge.py)"),
    }),
    "25 P2 — Productivity Environment": ("N", NOTYET, {
        "Universal Inbox.": ("C", "Inbox feature (Phase 6)"),
        "Calendar.": ("C", "Kalender feature (Phase 7)"),
        "Notifications.": ("C", "Mitteilungen feature (Phase 8)"),
        "Command Center.": ("C", "command bar with search, quick-create, recents"),
        "Daily Briefing.": ("C", "Briefing feature (Phase 9)"),
        "Focus Mode.": ("C", "Fokus feature (Phase 10)"),
        "Knowledge Map.": ("C", "Graph page with all item types (Phase 11)"),
    }),
    "25 P3 — Advanced Modules": ("N", NOTYET, {
        "System Monitor.": ("C", "System feature (Phase 12)"),
        "File Manager.": ("C", "Dateien feature (Phase 13)"),
        "Workflow Automation.": ("C", "Workflows feature (Phase 14)"),
        "Data Center.": ("C", "Daten feature (Phase 16)"),
        "Creator Studio.": ("P", "YouTube-Pipeline"),
    }),
    "25 P4 — Intelligence & Expansion": ("N", NOTYET, {
        "Goal Center.": ("C", "Ziele feature (Phase 17)"),
        "Time Tracker.": ("C", "Zeit feature (Phase 18)"),
        "Research Center.": ("C", "Recherche feature (Phase 19)"),
        "Personal CRM.": ("C", "Kontakte feature (Phase 20)"),
        "Decision Log.": ("C", "Entscheidungen feature (Phase 19)"),
    }),
    "25 P5 — Ecosystem": ("N", NOTYET, {}),
    # ---------------------------------------------------------------- PART 26
    "26.1": ("C", AUDIT + " / “Design system audit”", {}),
    "26.2": ("C", "Darstellung page (tests/test_appearance.py)", {
        "Reset individual settings.": ("C", "✎ / ↺ (tests/test_appearance_options.py)"),
        "Rename custom presets.": ("C", "✎ / ↺ (tests/test_appearance_options.py)"),
        "Allow individual applications to override selected settings.": ("N", NOTYET),
        "Allow workspace-specific appearance settings.": ("N", NOTYET),
        "Preview changes before applying.": ("P", "changes apply live (that is the preview); no separate preview"),
        "Apply or cancel pending changes where appropriate.": ("P", "live apply; undo via Zurücksetzen/Import"),
    }),
    "26.3": ("N", NOTYET, {
        "Central design token architecture.": ("P", "all values in ui/theme.py, no runtime switching"),
        "Central color tokens.": ("C", "ui/theme.py *_HEX"),
        "Central typography tokens.": ("P", "FONT_FAMILY/MONO_FAMILY; sizes live in the QSS"),
        "Central spacing tokens.": ("P", "margins repeated in views"),
        "Central border-radius tokens.": ("P", "GLASS_RADIUS; QSS radii inline"),
        "Central shadow tokens.": ("C", "GLASS_SHADOW, GLASS_SHADOW_PX"),
        "Central opacity tokens.": ("C", "GLASS_TINT_*"),
        "Central blur tokens.": ("C", "BLUR_FACTOR"),
        "Central animation tokens.": ("C", "ui/motion.py constants + Tempo/Stärke (tests/test_motion.py)"),
        "Central component styling.": ("C", "theme.STYLESHEET"),
        "Central interaction-state styling.": ("P", "hover/focus/checked in QSS"),
        "Central visual-effect configuration.": ("C", "glass constants in theme.py"),
        "Reusable theme variables.": ("C", "theme.py"),
        "Reusable component styles.": ("C", "objectName-based QSS"),
        "Avoid hardcoded visual values across components.": ("P", "a few inline colours remain (TECH_DEBT)"),
        "Ensure all applications use the shared design system.": ("C", "stylesheet set on MainWindow"),
        "Ensure design changes propagate globally.": ("C", "theme.opt / DENSITY, live (tests/test_appearance_options.py)"),
        "Support future themes and components without redesigning the architecture.": ("C", "one option table: ui/appearance_options.py"),
        "Central layout variables.": ("C", "theme.opt / DENSITY, live (tests/test_appearance_options.py)"),
    }),
    "26.4": ("N", NOTYET, {
        "Custom primary color.": ("P", "the accent is Compago' one primary colour"),
        "Custom accent color.": ("C", "Darstellung page (tests/test_appearance.py)"),
        "Custom background color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom graph node colors.": ("P", "notes, projects, tasks; other types keep their colour"),
        "Color picker.": ("C", "Qt colour dialog (“Eigene …”)"),
        "HEX color input.": ("C", "#RRGGBB field"),
        "RGB color input.": ("C", "inside the colour dialog"),
        "HSL color input.": ("P", "the colour dialog offers HSV"),
        "Preset color palettes.": ("C", "9 swatches"),
        "Color preview.": ("C", "changes apply live"),
        "Reset individual colors.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Reset all colors.": ("C", "Zurücksetzen"),
        "Automatic contrast checks.": ("C", "appearance.warnings() (WCAG ratios)"),
        "Readability warnings.": ("C", "shown under LESBARKEIT"),
        "Ensure important status colors remain distinguishable.": ("P", "warning colour is checked; status texts are always words"),
        "Gradient presets.": ("P", "each preset has its own backdrop gradient"),
        "Gradient backgrounds.": ("C", "the backdrop is a soft gradient scene per preset"),
        "Custom secondary color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom sidebar color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom card color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom panel color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom widget color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom border color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom text color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom secondary text color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom icon color.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom button colors.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom selection colors.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom hover colors.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom focus-state colors.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom graph connection colors.": ("C", "Darstellung → Farben (tests/test_appearance_options.py)"),
        "Custom status colors.": ("P", "the warning colour"),
        "Custom gradients.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Gradient direction.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Gradient intensity.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Gradient opacity.": ("P", "the same slider as the intensity"),
    }),
    "26.5": ("C", "Darstellung page (tests/test_appearance.py)", {
        "Light theme.": ("N", "every page is built for dark glass; a light theme needs a second token set (planned)"),
        "System theme.": ("N", "follows from a light theme"),
        "Duplicate existing themes.": ("C", "own styles: ✎ and ⧉ (tests/test_appearance_options.py)"),
        "Rename themes.": ("C", "own styles: ✎ and ⧉ (tests/test_appearance_options.py)"),
        "Ensure theme changes affect all connected applications.": ("P", "stylesheet, glass, backdrop and rail update live; ring/chart colours after a restart"),
    }),
    "26.6": ("N", NOTYET, {
        "Glass-style panels.": ("C", "GlassFrame (ui/glass.py)"),
        "Glass-style cards.": ("C", "Card"),
        "Glass-style navigation.": ("C", "rail capsule"),
        "Glass-style floating windows.": ("C", "greeting card, command dropdown"),
        "Glass-style modal dialogs.": ("P", "separate windows: smoky gradient fallback"),
        "Glass-style dropdown menus.": ("P", "command dropdown glass; QMenu smoky"),
        "Glass-style dashboard widgets.": ("C", "Home cards"),
        "Glass-style command palette.": ("C", "command bar + dropdown"),
        "Glass-style sidebar.": ("C", "rail"),
        "Glass-style notifications.": ("C", "greeting card + notification toast"),
        "Glass-style context menus.": ("P", "smoky QMenu"),
        "Glass-style graph surfaces.": ("C", "graph sits on a GlassFrame"),
        "Glass-style application containers.": ("C", "feature pages over the backdrop"),
        "Enable or disable Liquid Glass globally.": ("C", "“Liquid Glass an” off = flat panels (tests/test_appearance_options.py)"),
        "Support different glass intensities.": ("C", "Glas-Stärke 30–250 % (Darstellung page (tests/test_appearance.py))"),
        "Support glass presets.": ("C", "Liquid / Frosted / Minimal / Pure Black"),
        "Ensure consistent glass styling across components.": ("C", "one paint_glass()"),
        "Avoid implementing separate glass effects for every component.": ("C", "one paint_glass()"),
        "Provide fallback styling for unsupported or low-performance devices.": ("C", "“Liquid Glass an” off = flat panels (tests/test_appearance_options.py)"),
        "Glass-style settings panels.": ("C", "Darstellung page"),
    }),
    "26.7": ("N", NOTYET, {
        "Transparency level.": ("C", "Glas-Stärke (Darstellung page (tests/test_appearance.py))"),
        "Blur intensity.": ("C", "Unschärfe 4–20"),
        "Background opacity.": ("P", "via presets"),
        "Glass tint.": ("C", "Darstellung → Glas / Farben (tests/test_appearance_options.py)"),
        "Border opacity.": ("C", "Darstellung → Glas / Farben (tests/test_appearance_options.py)"),
        "Surface brightness.": ("P", "follows Glas-Stärke"),
        "Glass effect presets.": ("C", "built-in styles"),
        "Live preview of glass settings.": ("C", "applies live"),
        "Reset glass settings.": ("C", "Zurücksetzen"),
        "Performance-friendly glass mode.": ("C", "background animation off / Minimal Dark"),
        "Border thickness.": ("C", "Darstellung → Glas / Farben (tests/test_appearance_options.py)"),
        "Highlight intensity.": ("C", "Darstellung → Glas / Farben (tests/test_appearance_options.py)"),
        "Shadow intensity.": ("C", "Darstellung → Glas / Farben (tests/test_appearance_options.py)"),
        "Glass tint color.": ("C", "Darstellung → Glas / Farben (tests/test_appearance_options.py)"),
    }),
    "26.8": ("N", NOTYET, {
        "Custom background color.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Gradient backgrounds.": ("C", "preset backdrops"),
        "Animated backgrounds where appropriate.": ("C", "on/off switch (Darstellung page (tests/test_appearance.py))"),
        "Background blur.": ("C", "Unschärfe slider"),
        "Background presets.": ("C", "8 styles"),
        "Reset background settings.": ("C", "Zurücksetzen"),
        "Ensure text remains readable over custom backgrounds.": ("C", "readability check"),
        "Optional background effects.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Custom background image.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Custom wallpaper.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Background dimming.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Background image positioning.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Background image scaling.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Background image alignment.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Background image opacity.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
        "Background image overlay.": ("C", "Darstellung → Hintergrund (tests/test_appearance_options.py)"),
    }),
    "26.9": ("N", NOTYET, {
        "Font size customization.": ("C", "Textgröße 85–135 % (Darstellung page (tests/test_appearance.py))"),
        "Heading size customization.": ("C", "Darstellung → Schrift (tests/test_appearance_options.py)"),
        "Live typography preview.": ("C", "applies live"),
        "Reset typography settings.": ("C", "Zurücksetzen"),
        "Consistent typography across applications.": ("C", "one font family in the stylesheet"),
        "Ensure text scaling does not break layouts.": ("P", "checked at 100–120 %; not every page at 135 %"),
        "Custom font selection.": ("C", "Darstellung → Schrift (tests/test_appearance_options.py)"),
        "Font weight customization.": ("C", "Darstellung → Schrift (tests/test_appearance_options.py)"),
        "Letter spacing customization.": ("C", "Darstellung → Schrift (tests/test_appearance_options.py)"),
        "Monospace font selection.": ("C", "Darstellung → Schrift (tests/test_appearance_options.py)"),
        "Interface font selection.": ("C", "Darstellung → Schrift (tests/test_appearance_options.py)"),
        "Heading font selection.": ("C", "Darstellung → Schrift (tests/test_appearance_options.py)"),
        "Code font selection.": ("C", "Darstellung → Schrift (tests/test_appearance_options.py)"),
        "Text spacing.": ("P", "letter spacing only"),
        "Line height customization.": ("N", "Qt stylesheets have no line height"),
    }),
    "26.10": ("N", NOTYET, {
        "Central icon style system.": ("P", "drawn icons in features/__init__.py"),
        "Consistent icon sizing.": ("C", "rail icons 18 px"),
        "Consistent icon alignment.": ("C", "rail"),
        "Icon size customization.": ("P", "icons of the rail"),
        "Custom project icons.": ("C", "project dialog (tests/test_projects_plus.py)"),
    }),
    "26.11": ("N", NOTYET, {
        "Reorder navigation items.": ("C", "Profil-Menü → „Leiste anpassen“ (tests/test_navigation.py)"),
        "Hide navigation items.": ("C", "Profil-Menü → „Leiste anpassen“ (tests/test_navigation.py)"),
        "Pin frequently used applications.": ("C", "Profil-Menü → „Leiste anpassen“ (tests/test_navigation.py)"),
        "Sidebar active-state styling.": ("C", "lit glass pill (theme.py)"),
        "Sidebar hover-state styling.": ("C", "theme.py railButton:hover"),
        "Sidebar width customization.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Navigation spacing.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Sidebar background customization.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Sidebar transparency.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Sidebar icon size.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Sidebar item spacing.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Card corner radius.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Button corner radius.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Widget spacing.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Content width.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Compact mode.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Comfortable mode.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Custom dashboard spacing.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Persist layout preferences.": ("C", "Darstellung → Layout / Glas (tests/test_appearance_options.py)"),
        "Custom density settings.": ("P", "three densities; no free values"),
        "Layout presets.": ("P", "three densities; no free values"),
        "Custom panel padding.": ("P", "three densities; no free values"),
        "Panel spacing.": ("P", "three densities; no free values"),
    }),
    "26.12": ("N", NOTYET, {
        "Buttons.": ("C", "primary/ghost/icon buttons in QSS"),
        "Inputs.": ("C", "glass inputs"),
        "Dropdowns.": ("P", "command dropdown"),
        "Cards.": ("C", "Card"),
        "Panels.": ("C", "GlassFrame"),
        "Modals.": ("P", "smoky dialogs"),
        "Tooltips.": ("C", "styled and adjustable (tests/test_appearance_options.py)"),
        "Graph nodes.": ("P", "theme colours; not user-configurable"),
        "Graph connections.": ("C", "styled and adjustable (tests/test_appearance_options.py)"),
        "Badges.": ("P", "kbd hint, stage counts"),
        "Progress bars.": ("P", "ring gauges"),
        "Dashboard widgets.": ("C", "Home cards"),
        "Navigation elements.": ("C", "rail"),
        "Context menus.": ("C", "styled QMenu"),
        "Floating windows.": ("C", "greeting card"),
        "Colors.": ("C", "theme.py"),
        "Typography.": ("C", "stylesheet"),
        "Border radius.": ("C", "stylesheet"),
        "Shadows.": ("C", "styled and adjustable (tests/test_appearance_options.py)"),
        "Spacing.": ("C", "styled and adjustable (tests/test_appearance_options.py)"),
        "Transparency.": ("C", "glass tints"),
        "Hover states.": ("C", "QSS :hover"),
        "Active states.": ("C", "QSS :checked/:pressed"),
        "Focus states.": ("C", "styled and adjustable (tests/test_appearance_options.py)"),
        "Disabled states.": ("P", "buttons only"),
    }),
    "26.13": ("N", NOTYET, {
        "Smooth widget transitions.": ("C", "ui/motion.py (tests/test_motion.py)"),
        "Graph animations.": ("C", "graph layout settles visibly"),
        "Button interactions.": ("C", "ui/motion.py (tests/test_motion.py)"),
        "Notification animations.": ("C", "ui/motion.py (tests/test_motion.py)"),
        "Avoid unnecessary animations.": ("C", "backdrop 5 fps, Home only"),
        "Disable animations option.": ("C", "Weniger Bewegung (Darstellung page (tests/test_appearance.py))"),
        "Reduced motion support.": ("C", "no slide/fade, still backdrop"),
        "Avoid animations that interfere with productivity.": ("C", "no blocking animations"),
        "Smooth page transitions.": ("C", "ui/motion.py, own frame clock at the monitor's refresh rate; unchanged pages not rebuilt (tests/test_performance.py)"),
        "Hover animations.": ("C", "ui/motion.py (tests/test_motion.py)"),
        "Consistent animation timing.": ("C", "ui/motion.py (tests/test_motion.py)"),
        "Custom animation intensity.": ("C", "Darstellung → Bewegung (tests/test_appearance_options.py)"),
        "Custom animation speed.": ("C", "Darstellung → Bewegung (tests/test_appearance_options.py)"),
        "Window opening animations.": ("P", "form dialogs fade in; message boxes do not"),
    }),
    "26.14": ("C", "Darstellung page (tests/test_appearance.py)", {
        "Typography.": ("C", "part of every own style (tests/test_appearance_options.py)"),
        "Border radius.": ("C", "part of every own style (tests/test_appearance_options.py)"),
        "Shadows.": ("C", "part of every own style (tests/test_appearance_options.py)"),
        "Animation intensity.": ("C", "part of every own style (tests/test_appearance_options.py)"),
        "Layout density.": ("C", "part of every own style (tests/test_appearance_options.py)"),
        "Icon style.": ("N", NOTYET),
        "Rename presets.": ("C", "✎ and ⧉ (tests/test_appearance_options.py)"),
        "Duplicate presets.": ("C", "✎ and ⧉ (tests/test_appearance_options.py)"),
        "Apply presets to selected workspaces where supported.": ("N", NOTYET),
    }),
    "26.15": ("C", "Darstellung page (tests/test_appearance.py)", {
        "Background customization.": ("C", "tabs on the Darstellung page (tests/test_appearance_options.py)"),
        "Typography customization.": ("C", "tabs on the Darstellung page (tests/test_appearance_options.py)"),
        "Icon customization.": ("P", "rail icon size; corners, borders, buttons"),
        "Layout customization.": ("C", "tabs on the Darstellung page (tests/test_appearance_options.py)"),
        "Component customization.": ("P", "rail icon size; corners, borders, buttons"),
        "Application-specific overrides.": ("N", NOTYET),
        "Workspace-specific appearance.": ("N", NOTYET),
        "Reset individual settings.": ("C", "tabs on the Darstellung page (tests/test_appearance_options.py)"),
    }),
    "26.16": ("N", NOTYET, {
        "Optimize blur effects.": ("C", "downscale blur once per frame (tests/test_glass.py)"),
        "Avoid excessive GPU usage.": ("C", "software painting, 5 fps"),
        "Avoid excessive CPU usage.": ("C", "~2.3 % on Home, ~0 % elsewhere"),
        "Maintain smooth scrolling.": ("C", "Home scrolling ~92–96 fps on a 100 Hz monitor (tools/frame_report.py)"),
        "Maintain responsive interactions.": ("C", "process scan in a background thread"),
        "Support low-performance devices.": ("C", "animation off, lower blur, Minimal Dark"),
        "Provide a performance-friendly mode.": ("C", "background animation off"),
        "Provide a reduced-effects mode.": ("C", "flat mode, Weniger Bewegung, focus borders (tests/test_appearance_options.py)"),
        "Provide a reduced-transparency mode.": ("C", "flat mode, Weniger Bewegung, focus borders (tests/test_appearance_options.py)"),
        "Provide contrast warnings.": ("C", "Darstellung → Lesbarkeit"),
        "Support reduced motion preferences.": ("C", "Weniger Bewegung"),
        "Support text scaling.": ("C", "Textgröße"),
        "Provide high contrast options.": ("C", "Hoher Kontrast preset"),
        "Avoid unnecessary background rendering.": ("C", "backdrop stops off Home / minimized"),
        "Avoid excessive animated elements.": ("C", "one animated layer"),
        "Ensure visual effects do not slow down core workflows.": ("C", "measured"),
        "Maintain readable text contrast.": ("C", "contrast test ≥ 4.5:1 (tests/test_glass.py)"),
        "Ensure glass effects do not obscure important information.": ("C", "tints ≤ 0.12 alpha"),
        "Ensure important controls remain visible.": ("C", "frosted-white primary buttons"),
        "Ensure focus states remain visible.": ("C", "flat mode, Weniger Bewegung, focus borders (tests/test_appearance_options.py)"),
        "Ensure color is not the only way to communicate status.": ("C", "status lines are text (“1 Pfad fehlt”)"),
        "Test complex themes and backgrounds.": ("C", "flat mode, Weniger Bewegung, focus borders (tests/test_appearance_options.py)"),
    }),
    "26.17": ("C", "ui/appearance.py → ui/theme.py tokens (tests/test_appearance.py)", {
        "Avoid hardcoded colors across components.": ("P", "a few colours are still captured at start (rings, charts)"),
        "Avoid duplicated styling logic.": ("P", "one stylesheet; some inline styles"),
        "Allow application-specific overrides.": ("N", NOTYET),
        "Allow workspace-specific overrides where supported.": ("N", NOTYET),
    }),
    "26.18": ("N", NOTYET, {
        "Dashboard.": ("C", "Home"),
        "Tasks.": ("C", "Aufgaben page"),
        "Projects.": ("C", "Projekte page"),
        "Knowledge Map.": ("C", "Graph page uses the shared theme + glass surface"),
        "Universal Inbox.": ("C", "Inbox page"),
        "Calendar.": ("C", "Kalender page"),
        "Notifications.": ("C", "Mitteilungen page + glass toast"),
        "Notes.": ("C", "Notizen page"),
        "System Monitor.": ("C", "System page"),
        "File & Resource Manager.": ("C", "Dateien page"),
        "Workflow Automation Center.": ("C", "Workflows page"),
        "Creator Studio.": ("C", "YouTube-Pipeline page"),
        "Command Center.": ("C", "command bar"),
        "Daily Briefing.": ("C", "Briefing page uses the shared cards"),
        "Focus Mode.": ("C", "Fokus page uses the shared cards"),
        "Future applications.": ("C", "FeaturePage + stylesheet"),
        "Settings.": ("C", "Darstellung page"),
    }),
    "26.19": ("N", NOTYET, {
        "Test all built-in themes.": ("C", "tests/test_appearance_options.py"),
        "Test custom themes.": ("C", "Darstellung page (tests/test_appearance.py)"),
        "Test theme persistence.": ("C", "Darstellung page (tests/test_appearance.py)"),
        "Test appearance import and export.": ("C", "Darstellung page (tests/test_appearance.py)"),
        "Test color customization.": ("C", "Darstellung page (tests/test_appearance.py)"),
        "Test Liquid Glass controls.": ("C", "tests/test_appearance_options.py"),
        "Test typography scaling.": ("C", "font-size scaled in the stylesheet"),
        "Test appearance after restarting Compago.": ("C", "new window loads the saved look"),
        "Test low-performance mode.": ("P", "backdrop stops with reduced motion"),
        "Test accessibility settings.": ("P", "high contrast + readability warnings"),
        "Test all major applications for visual consistency.": ("P", "screenshots in docs/checklist-run/"),
        "Test background customization.": ("C", "tests/test_appearance_options.py"),
        "Test layout customization.": ("C", "tests/test_appearance_options.py"),
        "Test reduced-effects mode.": ("C", "tests/test_appearance_options.py"),
        "Test that customization does not break functionality.": ("C", "tests/test_appearance_options.py"),
    }),
}


# --------------------------------------------------------------------------- parser
def parse(text):
    """Yield (part_title, section_key, section_title, item) for each '- [ ]' line."""
    part = part_no = None
    section_key = section_title = None
    parent_key = None
    for line in text.splitlines():
        m = re.match(r"^# PART (\d+) — (.+)$", line)
        if m:
            part_no, part = m.group(1), f"PART {m.group(1)} — {m.group(2)}"
            section_key = parent_key = part_no
            section_title = part
            continue
        if line.startswith("# ") and not line.startswith("# PART"):
            part = None            # e.g. "# FINAL INSTRUCTIONS" – no items there
            continue
        m = re.match(r"^## (.+)$", line)
        if m and part:
            title = m.group(1)
            num = re.match(r"^(\d+\.\d+)", title)
            section_key = num.group(1) if num else f"{int(part_no)} {title}"
            parent_key = section_key
            section_title = title
            continue
        m = re.match(r"^### (.+)$", line)
        if m and part:
            title = m.group(1)
            section_key = f"{int(part_no)} {title}" if part_no == "25" else f"{parent_key} / {title}"
            section_title = title
            continue
        m = re.match(r"^- \[ \] (.+)$", line)
        if m and part:
            yield part, section_key, parent_key, section_title, m.group(1).strip()


def lookup(key, parent, item):
    entry = STATUS.get(key) or STATUS.get(parent)
    if entry is None:
        raise KeyError(f"No status for section {key!r} (item {item!r})")
    code, evidence, items = entry
    for prefix, value in items.items():
        if item.startswith(prefix) or item == prefix:
            return value
    return code, evidence


def build():
    text = SOURCE.read_text(encoding="utf-8")
    rows = OrderedDict()                       # part -> list of (section, item, code, ev)
    totals = Counter()
    per_part = OrderedDict()
    for part, key, parent, section, item in parse(text):
        code, evidence = lookup(key, parent, item)
        rows.setdefault(part, []).append((section, item, code, evidence))
        per_part.setdefault(part, Counter())[code] += 1
        totals[code] += 1
    return rows, per_part, totals


def render(rows, per_part, totals, header):
    out = [header.rstrip(), "", "## Status counts", "",
           "| Part | Complete | In progress | Not started | Out of scope | Items |",
           "|---|---:|---:|---:|---:|---:|"]
    for part, c in per_part.items():
        out.append(f"| {part} | {c['C']} | {c['P']} | {c['N']} | {c['O']} | {sum(c.values())} |")
    out.append(f"| **All** | **{totals['C']}** | **{totals['P']}** | **{totals['N']}** | "
               f"**{totals['O']}** | **{sum(totals.values())}** |")
    out.append("")
    for part, items in rows.items():
        out += ["", f"## {part}", ""]
        current = None
        for section, item, code, evidence in items:
            if section != current:
                current = section
                out += ["", f"### {section}", "", "| Item | Status | Evidence |", "|---|---|---|"]
            out.append(f"| {item} | {NAMES[code]} | {evidence} |")
    return "\n".join(out) + "\n"


def main():
    rows, per_part, totals = build()
    marker = "<!-- generated below -->"
    old = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
    header = old.split(marker)[0] if marker in old else "# Checklist status\n\n"
    TARGET.write_text(render(rows, per_part, totals, header + marker + "\n"), encoding="utf-8")
    print(dict(totals), "items:", sum(totals.values()))


if __name__ == "__main__":
    sys.exit(main())
