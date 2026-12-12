"""YouTube: connect, sync and disconnect. No Qt here (runs in a worker thread).

Every number comes from the YouTube Data API v3 or the YouTube Analytics API v2 and is stored
by storage/youtube_store.py. See docs/decisions/0002-youtube.md.
"""

import re
import time
from datetime import date, timedelta
from pathlib import Path

from ..storage import settings_store
from ..storage import youtube_store as store
from ..storage.database import default_db_path
from . import secrets
from .google import GoogleError, Session, SignIn, download, revoke
from ..i18n import tr

KEY_APP = "youtube_app"                       # {"client_id", "client_secret"}
KEY_TOKENS = "youtube_tokens"                 # {channel_id: {"refresh_token", …}}
ACTIVE = "youtube_active_channel"
AUTO_SYNC_HOURS = 3
RETRY_MINUTES = 30                            # a failed sync is not repeated on its own sooner (v0.65.3)
HISTORY_DAYS = 730
DAY_METRICS = "views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost,likes,comments,shares"
VIDEO_METRICS = "views,estimatedMinutesWatched,averageViewDuration,likes,comments,shares"


def app_key(db_path=None):
    return secrets.get(KEY_APP, None, db_path)


def set_app_key(client_id, client_secret, db_path=None):
    client_id, client_secret = (client_id or "").strip(), (client_secret or "").strip()
    if not client_id.endswith(".apps.googleusercontent.com") or not client_secret:
        raise ValueError(tr("Die Client-ID endet auf „.apps.googleusercontent.com“, und das Secret darf nicht leer sein."))
    secrets.put(KEY_APP, {"client_id": client_id, "client_secret": client_secret}, db_path)


def connected(db_path=None):
    """Channel ids with a stored sign-in."""
    return list((secrets.get(KEY_TOKENS, {}, db_path) or {}).keys())


def active_channel(db_path=None):
    ids = connected(db_path)
    chosen = settings_store.get(ACTIVE, None, db_path)
    return chosen if chosen in ids else (ids[0] if ids else None)


def set_active(channel_id, db_path=None):
    settings_store.set(ACTIVE, channel_id, db_path)


def state(db_path=None):
    """The one answer to "is YouTube connected?" for every page (v0.65.3, developer: Integrationen said
    connected, YouTube-Studio "Nicht verbunden"). {"channel_id", "channel" (row or None until the first
    sync stored it), "error" (text of the last failed sync, else None), "last_sync" (unix time or None)}."""
    channel_id = active_channel(db_path)
    if not channel_id:
        return {"channel_id": None, "channel": None, "error": None, "last_sync": None}
    return {"channel_id": channel_id, "channel": store.channel(channel_id, db_path),
            "error": last_error(channel_id, db_path), "last_sync": last_sync(channel_id, db_path)}


def last_error(channel_id, db_path=None):
    return settings_store.get(f"youtube_error:{channel_id}", None, db_path) or None


def start_sign_in(db_path=None):
    key = app_key(db_path)
    if not key:
        raise ValueError(tr("Zuerst den App-Schlüssel (Client-ID und Secret) eintragen."))
    return SignIn(key["client_id"], key["client_secret"])


def finish_sign_in(sign_in, db_path=None):
    """After the browser: store the sign-in under its channel and sync once. Returns the channel id."""
    tokens = sign_in.wait()
    key = app_key(db_path)
    session = Session(key["client_id"], key["client_secret"], tokens["refresh_token"],
                      tokens.get("access_token"), tokens.get("expires_at", 0))
    mine = session.get("data", "channels", part=CHANNEL_PARTS, mine="true").get("items") or []
    if not mine:
        revoke(tokens["refresh_token"])
        raise GoogleError("denied", tr("Zu diesem Google-Konto gehört kein YouTube-Kanal."))
    channel_id = mine[0]["id"]
    _save_channel(mine[0], db_path)               # v0.65.3: the page knows the channel at once, even if the sync fails
    all_tokens = secrets.get(KEY_TOKENS, {}, db_path) or {}
    all_tokens[channel_id] = {"refresh_token": tokens["refresh_token"]}
    secrets.put(KEY_TOKENS, all_tokens, db_path)
    set_active(channel_id, db_path)
    sync(channel_id, db_path, session=session)
    return channel_id


def _session(channel_id, db_path):
    key = app_key(db_path)
    token = (secrets.get(KEY_TOKENS, {}, db_path) or {}).get(channel_id)
    if not key or not token:
        raise GoogleError("expired", tr("Dieser Kanal ist nicht mehr verbunden."))
    return Session(key["client_id"], key["client_secret"], token["refresh_token"])


def disconnect(channel_id, db_path=None):
    """Revoke at Google (if online), delete the sign-in and every stored number of the channel."""
    all_tokens = secrets.get(KEY_TOKENS, {}, db_path) or {}
    token = all_tokens.pop(channel_id, None)
    secrets.put(KEY_TOKENS, all_tokens, db_path)
    revoked = revoke(token["refresh_token"]) if token else False
    channel = store.channel(channel_id, db_path)
    for path in ([channel["avatar_path"]] if channel and channel["avatar_path"] else []) + \
            [v["thumb_path"] for v in store.videos(channel_id, db_path) if v["thumb_path"]]:
        Path(path).unlink(missing_ok=True)
    store.forget_channel(channel_id, db_path)
    settings_store.set(f"youtube_error:{channel_id}", "", db_path)
    return revoked


# --- sync ----------------------------------------------------------------------------------
def _duration(text):
    """'PT1H2M3S' -> 3723."""
    parts = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", text or "")
    if not parts:
        return None
    d, h, m, s = (int(x or 0) for x in parts.groups())
    return d * 86400 + h * 3600 + m * 60 + s


def _number(value):
    return int(value) if value not in (None, "") else None


def media_folder(db_path=None):
    folder = Path(default_db_path() if db_path is None else db_path).parent / "youtube"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _picture(url, name, db_path):
    if not url:
        return None
    target = media_folder(db_path) / name
    return str(target) if target.exists() or download(url, target) else None


CHANNEL_PARTS = "id,snippet,statistics,contentDetails"


def _save_channel(data, db_path=None):
    """Store one channel answer of Google. Returns the uploads playlist id (None for a channel without one)."""
    channel_id = data["id"]
    snippet, stats = data.get("snippet", {}), data.get("statistics", {})
    thumbs = snippet.get("thumbnails", {})
    avatar = (thumbs.get("medium") or thumbs.get("default") or {}).get("url")
    uploads = ((data.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")
    store.save_channel(channel_id, {
        "title": snippet.get("title"), "description": snippet.get("description"),
        "custom_url": snippet.get("customUrl"), "country": snippet.get("country"),
        "published_at": snippet.get("publishedAt"), "avatar_url": avatar,
        "avatar_path": _picture(avatar, f"avatar-{channel_id}.jpg", db_path),
        "subscribers": None if stats.get("hiddenSubscriberCount") else _number(stats.get("subscriberCount")),
        "hidden_subscribers": 1 if stats.get("hiddenSubscriberCount") else 0,
        "views": _number(stats.get("viewCount")), "videos": _number(stats.get("videoCount")),
        "uploads_playlist": uploads}, db_path)
    return uploads


def sync(channel_id, db_path=None, session=None, today=None):
    """Fetch channel, videos and analytics. Returns {"videos": n, "days": n, "calls": n}.
    v0.65.3: every attempt is noted; a failure keeps its text (last_error) until a sync works."""
    settings_store.set(f"youtube_tried:{channel_id}", time.time(), db_path)
    try:
        result = _sync(channel_id, db_path, session, today)
    except Exception as error:
        settings_store.set(f"youtube_error:{channel_id}", str(error) or type(error).__name__, db_path)
        raise
    settings_store.set(f"youtube_error:{channel_id}", "", db_path)
    return result


def _sync(channel_id, db_path=None, session=None, today=None):
    session = session or _session(channel_id, db_path)
    items = session.get("data", "channels", part=CHANNEL_PARTS, id=channel_id).get("items") or []
    if not items:
        raise GoogleError("denied", tr("Google kennt diesen Kanal nicht (mehr)."))
    data = items[0]
    stats = data.get("statistics", {})
    uploads = _save_channel(data, db_path)

    ids, page = [], None
    while uploads:                                # every upload, 50 per page
        params = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50}
        if page:
            params["pageToken"] = page
        answer = session.get("data", "playlistItems", **params)
        ids += [i["contentDetails"]["videoId"] for i in answer.get("items", [])]
        page = answer.get("nextPageToken")
        if not page or len(ids) >= 5000:
            break
    videos = []
    for start in range(0, len(ids), 50):
        answer = session.get("data", "videos", part="snippet,statistics,contentDetails,status",
                             id=",".join(ids[start:start + 50]))
        for v in answer.get("items", []):
            sn, st, status = v["snippet"], v.get("statistics", {}), v.get("status", {})
            thumb = (sn.get("thumbnails", {}).get("medium") or sn.get("thumbnails", {}).get("default") or {}).get("url")
            videos.append({"id": v["id"], "title": sn.get("title"), "description": sn.get("description"),
                           "published_at": sn.get("publishedAt"),
                           "duration_s": _duration(v.get("contentDetails", {}).get("duration")),
                           "privacy": status.get("privacyStatus"), "upload_status": status.get("uploadStatus"),
                           "publish_at": status.get("publishAt"), "views": _number(st.get("viewCount")),
                           "likes": _number(st.get("likeCount")), "comments": _number(st.get("commentCount")),
                           "thumb_url": thumb, "thumb_path": _picture(thumb, f"thumb-{v['id']}.jpg", db_path)})
    store.save_videos(channel_id, videos, db_path)

    end = (today or date.today()) - timedelta(days=1)
    start = end - timedelta(days=HISTORY_DAYS - 1)
    rows = _report(session, start, end, "day", DAY_METRICS)
    store.save_days(channel_id, [_day(r) for r in rows], db_path)
    for days_back in (7, 28, 90, 365):
        sync_ranking(channel_id, *store.period(days_back, end), db_path, session)
    settings_store.set(f"youtube_synced:{channel_id}", time.time(), db_path)
    if channel_id == active_channel(db_path):     # Phase 55: Analytics gets today's numbers of the active channel
        _to_analytics(stats, videos, db_path, today)
    return {"videos": len(videos), "days": len(rows), "calls": session.calls}


def _to_analytics(stats, videos, db_path=None, today=None):
    """Followers and views from YouTube itself; likes/comments summed over the videos (None if unknown)."""
    from ..storage import stats_store

    def total(key):
        known = [v[key] for v in videos if v.get(key) is not None]
        return sum(known) if known else None

    stats_store.record("youtube", today or date.today(), "YouTube-Sync", db_path,
                       followers=None if stats.get("hiddenSubscriberCount") else _number(stats.get("subscriberCount")),
                       views=_number(stats.get("viewCount")), likes=total("likes"), comments=total("comments"))


def _report(session, start, end, dimension, metrics, filters=None, sort=None, limit=None):
    params = {"ids": "channel==MINE", "startDate": str(start), "endDate": str(end), "metrics": metrics,
              "dimensions": dimension}
    if filters:
        params["filters"] = filters
    if sort:
        params["sort"] = sort
    if limit:
        params["maxResults"] = limit
    answer = session.get("analytics", "reports", **params)
    names = [h["name"] for h in answer.get("columnHeaders", [])]
    return [dict(zip(names, row)) for row in answer.get("rows", []) or []]


def _day(r):
    return {"day": r["day"], "views": r.get("views"), "minutes": r.get("estimatedMinutesWatched"),
            "avg_duration_s": r.get("averageViewDuration"), "subs_gained": r.get("subscribersGained"),
            "subs_lost": r.get("subscribersLost"), "likes": r.get("likes"), "comments": r.get("comments"),
            "shares": r.get("shares")}


def sync_ranking(channel_id, start, end, db_path=None, session=None):
    session = session or _session(channel_id, db_path)
    rows = _report(session, start, end, "video", VIDEO_METRICS, sort="-views", limit=200)
    store.save_ranking(channel_id, str(start), str(end), [
        {"video_id": r["video"], "views": r.get("views"), "minutes": r.get("estimatedMinutesWatched"),
         "avg_duration_s": r.get("averageViewDuration"), "likes": r.get("likes"),
         "comments": r.get("comments"), "shares": r.get("shares")} for r in rows], db_path)
    return len(rows)


def sync_video(channel_id, video_id, db_path=None, session=None, today=None):
    """Daily numbers and audience retention of one video (on request: costs quota)."""
    session = session or _session(channel_id, db_path)
    v = store.video(video_id, db_path)
    end = (today or date.today()) - timedelta(days=1)
    start = max(date.fromisoformat(v["published_at"][:10]) if v and v["published_at"] else end, end - timedelta(days=HISTORY_DAYS))
    rows = _report(session, start, end, "day", DAY_METRICS.replace(",subscribersGained,subscribersLost", ""),
                   filters=f"video=={video_id}")
    store.save_days(channel_id, [_day(r) for r in rows], db_path, video_id)
    retention = _report(session, start, end, "elapsedVideoTimeRatio", "audienceWatchRatio", filters=f"video=={video_id}")
    store.save_retention(video_id, [(r["elapsedVideoTimeRatio"], r["audienceWatchRatio"]) for r in retention], db_path)
    return len(rows)


def last_sync(channel_id, db_path=None):
    return settings_store.get(f"youtube_synced:{channel_id}", None, db_path)


def due(channel_id, db_path=None, now=None):
    """Time for a sync on its own: none yet or older than AUTO_SYNC_HOURS – but never again within
    RETRY_MINUTES of a failed one (v0.65.3: a failing first sync started the next one at once, endlessly)."""
    now = now or time.time()
    tried = settings_store.get(f"youtube_tried:{channel_id}", None, db_path)
    if last_error(channel_id, db_path) and tried and now - tried < RETRY_MINUTES * 60:
        return False
    last = last_sync(channel_id, db_path)
    return last is None or now - last > AUTO_SYNC_HOURS * 3600
