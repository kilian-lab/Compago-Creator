"""Best time to post (Phase 60, 08.12.2026 – the developer picked it from the list: "best time to post").

Learns only from the creator's own numbers, nothing is guessed:
- YouTube: the channel's latest uploads with their publish time and views (read with the public
  API key, table public_videos; or the full connection, table yt_videos);
- every other platform: planner posts marked "published" with date, time and the views entered.

Fair comparison: an older video has had more time to collect views, and a channel grows. So each
post is measured against its neighbours (the 5 posts before and after it on the same platform):
score = views / median of the neighbours. 1.0 = a normal post, 1.5 = half again as many views.
Posts younger than MIN_AGE_DAYS are left out (their views are still climbing).

Times are local (YouTube sends UTC). Weekday × 5 time slots; a slot recommendation needs at least
MIN_IN_CELL posts in it. No Qt here.
"""

from datetime import date, datetime, timedelta
from statistics import median

from ..storage import post_store, settings_store, youtube_store

SLOTS = ((6, 10), (10, 14), (14, 18), (18, 22), (22, 6))
NEIGHBOURS = 5               # posts before and after that a post is compared with
MIN_AGE_DAYS = 3
MIN_SAMPLES = 5              # fewer scored posts: no recommendation yet
MIN_IN_CELL = 3            # posts in one weekday × slot before it is recommended


def slot_of(hour):
    for i, (start, end) in enumerate(SLOTS[:-1]):
        if start <= hour < end:
            return i
    return len(SLOTS) - 1


def _local(stamp):
    """'2026-12-01T17:00:05Z' (UTC) -> local naive datetime."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)


def collect(db_path=None, platform=None):
    """[{"platform", "when" (local datetime or None for the time), "day" (date), "views", "id"}]"""
    out, seen = [], set()
    if platform in (None, "youtube"):
        channel = settings_store.get("youtube_public_channel", None, db_path)
        videos = youtube_store.public_videos(db_path, channel) if channel else []
        try:
            for cid in [c["id"] for c in youtube_store.channels(db_path)]:
                videos += [v for v in youtube_store.videos(cid, db_path) if v.get("privacy") in (None, "public")]
        except Exception:                        # noqa: BLE001 – the full connection is optional
            pass
        for v in videos:
            if v["id"] in seen or v.get("views") is None or not v.get("published_at"):
                continue
            seen.add(v["id"])
            when = _local(v["published_at"])
            out.append({"platform": "youtube", "when": when, "day": when.date(), "views": v["views"], "id": v["id"]})
    for p in post_store.list_posts(db_path, platform):
        if p["status"] != "published" or p.get("views") is None or not p.get("publish_date"):
            continue
        if any(vid in (p.get("link") or "") for vid in seen):
            continue                             # the same YouTube video, already counted
        day = date.fromisoformat(p["publish_date"])
        when = None
        text = (p.get("publish_time") or "").strip()
        if text:
            try:
                hour, minute = (text.split(":") + ["0"])[:2]
                when = datetime(day.year, day.month, day.day, int(hour) % 24, int(minute or 0) % 60)
            except ValueError:
                when = None
        out.append({"platform": p["platform"], "when": when, "day": day, "views": p["views"], "id": f"post:{p['id']}"})
    return out


def score(samples, today=None):
    """Each sample gets "score" = views / median of its neighbours on the same platform."""
    today = today or date.today()
    ripe = [s for s in samples if (today - s["day"]).days >= MIN_AGE_DAYS]
    out = []
    for name in {s["platform"] for s in ripe}:
        row = sorted((s for s in ripe if s["platform"] == name), key=lambda s: (s["day"], s["when"] or datetime.min))
        for i, s in enumerate(row):
            near = [r["views"] for r in row[max(0, i - NEIGHBOURS):i] + row[i + 1:i + 1 + NEIGHBOURS] if r["views"] > 0]
            if len(near) < 2:
                continue
            base = median(near)
            if base > 0:
                out.append(dict(s, score=s["views"] / base))
    return out


def _mean(values):
    return sum(values) / len(values) if values else None


def analyse(samples, today=None):
    """The table behind the card and the recommendation.

    {"samples": n, "days": [(mean, count)] * 7, "slots": [(mean, count)] * 5,
     "cells": [[(mean, count)] * 5] * 7, "best": {...} or None}
    best = {"day": 0–6 (Monday = 0), "slot": 0–4, "hour": suggested hour, "lift": +0.38 = 38 % more views
            than the average post, "count": posts behind it, "combined": True when day and slot were
            judged apart (no single cell had enough posts)}"""
    scored = score(samples, today)
    timed = [s for s in scored if s["when"] is not None]
    days = [[s["score"] for s in scored if s["day"].weekday() == d] for d in range(7)]
    slots = [[s["score"] for s in timed if slot_of(s["when"].hour) == k] for k in range(len(SLOTS))]
    cells = [[[s["score"] for s in timed if s["when"].weekday() == d and slot_of(s["when"].hour) == k]
              for k in range(len(SLOTS))] for d in range(7)]
    result = {"samples": len(scored),
              "days": [(_mean(v), len(v)) for v in days],
              "slots": [(_mean(v), len(v)) for v in slots],
              "cells": [[(_mean(v), len(v)) for v in row] for row in cells],
              "best": None}
    if len(scored) < MIN_SAMPLES:
        return result
    overall = _mean([s["score"] for s in scored])
    good = [(m, c, d, k) for d, row in enumerate(result["cells"]) for k, (m, c) in enumerate(row) if c >= MIN_IN_CELL]
    combined = False
    if good:
        m, c, d, k = max(good)
    else:
        day_ok = [(m, c, d) for d, (m, c) in enumerate(result["days"]) if c >= MIN_IN_CELL]
        slot_ok = [(m, c, k) for k, (m, c) in enumerate(result["slots"]) if c >= MIN_IN_CELL]
        if not day_ok:
            return result
        m, c, d = max(day_ok)
        k = max(slot_ok)[2] if slot_ok else None
        combined = True
    hours = [s["when"].hour for s in timed if slot_of(s["when"].hour) == k] if k is not None else []
    if hours and not combined:
        hours = [s["when"].hour for s in timed if slot_of(s["when"].hour) == k and s["when"].weekday() == d] or hours
    hour = int(median(hours)) if hours else None
    result["best"] = {"day": d, "slot": k, "hour": hour, "lift": m / overall - 1 if overall else 0.0, "count": c,
                      "combined": combined}
    return result


def next_time(best, after=None):
    """The next date and time that fits the recommendation (at least an hour from now)."""
    after = after or datetime.now()
    hour = best.get("hour")
    if hour is None:
        hour = SLOTS[best["slot"]][0] + 1 if best.get("slot") is not None else 18
    day = after.date()
    for _ in range(15):
        if day.weekday() == best["day"]:
            when = datetime(day.year, day.month, day.day, hour)
            if when >= after + timedelta(hours=1):
                return when
        day += timedelta(days=1)
    return None


def for_platform(db_path=None, platform=None, today=None):
    return analyse(collect(db_path, platform), today)


__all__ = ["SLOTS", "MIN_SAMPLES", "MIN_IN_CELL", "slot_of", "collect", "score", "analyse", "next_time", "for_platform"]
