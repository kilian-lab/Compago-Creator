"""Which features the rail shows, in which order (pure; stored as settings "rail_prefs").

prefs = {"order": [feature ids], "hidden": [ids], "pinned": [ids]}
- Home is always first and cannot be hidden.
- Pinned features come right after Home (above a thin line), then the rest in `order`.
- Features missing from `order` (new ones) are appended in registry order.
- Hidden features stay reachable through the command bar (Ctrl+K).
"""

DEFAULT = {"order": [], "hidden": [], "pinned": []}
# Phase 55: the rail was regrouped (Erstellen / Verwalten / Wachsen). An order saved before
# that would scatter the groups, so it is dropped once; hidden icons stay hidden.
LAYOUT = 55


def clean(prefs, feature_ids):
    prefs = prefs if isinstance(prefs, dict) else {}
    if prefs.get("layout") != LAYOUT:
        prefs = {"hidden": prefs.get("hidden", [])}
    known = list(feature_ids)
    order = [f for f in prefs.get("order", []) if f in known]
    order += [f for f in known if f not in order]
    hidden = [f for f in prefs.get("hidden", []) if f in known]
    pinned = [f for f in order if f in set(prefs.get("pinned", [])) and f not in hidden]
    return {"order": order, "hidden": hidden, "pinned": pinned, "layout": LAYOUT}


def arrange(feature_ids, prefs):
    """(pinned, rest) visible feature ids in display order."""
    p = clean(prefs, feature_ids)
    hidden = set(p["hidden"])
    pinned = [f for f in p["order"] if f in p["pinned"]]
    rest = [f for f in p["order"] if f not in hidden and f not in p["pinned"]]
    return pinned, rest
