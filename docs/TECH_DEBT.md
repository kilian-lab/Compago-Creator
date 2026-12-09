# Technical debt

Known shortcuts. Each entry says why it matters and what would fix it.

| # | Debt | Why it matters | Fix | Status |
|---|---|---|---|---|
| 1 | `connect()` ran the full schema script on every call; no schema version | Table changes could not be migrated safely, and every call does extra work | Schema version table + numbered migrations; one small query per connect when up to date | **fixed** (Phase 1) |
| 2 | Every store function opens its own connection | Fine for small data; slower for bulk work (graph, search) | Batch functions that use one connection where it counts (search, graph) | open |
| 3 | Schnellstart launchers and workspace items both store "something to open" | Two places for the same kind of thing | Later: show launchers as a built-in workspace, or merge the tables | open |
| 4 | A few inline colours and repeated margins (e.g. `#55555B`, 56/36 px) | Part 26 wants every visual value in the token system | Move them into `theme.py` when the Appearance engine starts | open |
| 5 | Font sizes live inside the stylesheet, not as tokens | Typography customization (26.9) needs tokens | Size tokens in `theme.py` | open |
| 6 | Dialogs and menus cannot be real glass | They are separate windows, so there is nothing to blur | Accepted: smoky fallback (documented) | accepted |
| 7 | Notes titles must be unique (ignoring case) | Needed so `[[Titel]]` is unambiguous; a duplicate title gets " 2" | Accepted (same as Obsidian per folder) | accepted |
