"""YouTube's public numbers with a plain API key (Phase 55, 06.12.2026).

The developer entered his channel name and expected numbers ("im trying it doesnt work"). The full
connection (youtube.py) needs an OAuth client and a consent screen. This is the short way:
one free API key from Google, and Compago reads what anybody can see on the channel –
subscribers, views and the number of videos – via the YouTube Data API v3. Nothing is
estimated; a hidden subscriber count stays empty. No Qt here (runs in a worker thread).
"""

import re
import time
import urllib.parse
from datetime import date

from ..storage import settings_store, stats_store, youtube_store
from . import secrets
from .google import GoogleError, _request
from ..i18n import tr

KEY = "youtube_api_key"
LAST = "youtube_public_last"            # unix time of the last fetch
TRIED = "youtube_public_tried"          # unix time of the last attempt (also failed ones)
DAILY = 20 * 3600                       # fetch again on its own after this many seconds
RETRY = 3600                            # a failed attempt is not repeated on its own sooner
API = "https://www.googleapis.com/youtube/v3/channels"
BASE = "https://www.googleapis.com/youtube/v3/"
CHANNEL = "youtube_public_channel"      # the channel id of the last fetch (best time uses only its videos)
KEY_PATTERN = re.compile(r"^AIza[0-9A-Za-z_-]{35}$")


def api_key(db_path=None):
    return secrets.get(KEY, None, db_path)


def set_api_key(key, db_path=None):
    key = (key or "").strip()
    if not KEY_PATTERN.match(key):
        raise ValueError(tr("Ein API-Schlüssel von Google beginnt mit „AIza“ und ist 39 Zeichen lang."))
    secrets.put(KEY, key, db_path)


def remove_api_key(db_path=None):
    secrets.put(KEY, None, db_path)


def query(handle):
    """The request parameters for what was typed: "@name", "name", a channel link or a UC… id.
    None if nothing usable is in it."""
    text = (handle or "").strip()
    if not text:
        return None
    if text.startswith(("http://", "https://")):
        path = urllib.parse.urlparse(text).path.strip("/")
        part = path.split("/")
        if len(part) >= 2 and part[0] == "channel":
            return {"id": part[1]}
        text = next((p for p in part if p.startswith("@")), part[-1] if part and part[-1] else "")
    if re.fullmatch(r"UC[0-9A-Za-z_-]{22}", text):
        return {"id": text}
    text = text.lstrip("@")
    return {"forHandle": "@" + text} if text else None


def fetch(handle, key, request=_request):
    """{"title", "followers", "views", "videos"} for the channel; raises GoogleError / LookupError."""
    params = query(handle)
    if params is None:
        raise LookupError(tr("Kein Kanalname eingetragen."))
    url = API + "?" + urllib.parse.urlencode({"part": "snippet,statistics,contentDetails", "key": key, **params})
    items = (request(url) or {}).get("items") or []
    if not items:
        raise LookupError(tr("YouTube kennt diesen Kanal nicht. Stimmt der Name (z. B. @YourChannel)?"))
    stats, snippet = items[0].get("statistics", {}), items[0].get("snippet", {})

    def number(name):
        value = stats.get(name)
        return int(value) if value not in (None, "") else None

    return {"title": snippet.get("title") or params.get("forHandle") or params.get("id"),
            "followers": None if stats.get("hiddenSubscriberCount") else number("subscriberCount"),
            "views": number("viewCount"), "videos": number("videoCount"), "id": items[0].get("id"),
            "uploads": ((items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads")}


def fetch_uploads(uploads, key, request=_request, limit=50):
    """v0.60: the latest uploads with publish time and public numbers – 2 requests (2 quota units).
    [{"id", "title", "published_at", "views", "likes", "comments"}]"""
    url = BASE + "playlistItems?" + urllib.parse.urlencode(
        {"part": "contentDetails", "playlistId": uploads, "maxResults": limit, "key": key})
    ids = [i["contentDetails"]["videoId"] for i in (request(url) or {}).get("items") or []
           if (i.get("contentDetails") or {}).get("videoId")]
    if not ids:
        return []
    url = BASE + "videos?" + urllib.parse.urlencode({"part": "snippet,statistics", "id": ",".join(ids), "key": key})
    out = []
    for item in (request(url) or {}).get("items") or []:
        stats, snippet = item.get("statistics") or {}, item.get("snippet") or {}

        def number(name):
            value = stats.get(name)
            return int(value) if value not in (None, "") else None

        out.append({"id": item.get("id"), "title": snippet.get("title"), "published_at": snippet.get("publishedAt"),
                    "views": number("viewCount"), "likes": number("likeCount"), "comments": number("commentCount")})
    return [v for v in out if v["id"] and v["published_at"]]


def sync(handle, db_path=None, request=_request, today=None, now=None):
    """Fetch and write today's followers and views into Analytics. Likes and comments that were
    entered by hand today stay. Returns what fetch() returned."""
    key = api_key(db_path)
    if not key:
        raise LookupError(tr("Noch kein API-Schlüssel eingetragen."))
    settings_store.set(TRIED, now if now is not None else time.time(), db_path)
    found = fetch(handle, key, request)
    day = (today or date.today()).isoformat()
    kept = next((r for r in stats_store.history("youtube", db_path) if r["day"] == day), {})
    stats_store.record("youtube", day, "YouTube (öffentlich)", db_path,
                       followers=found["followers"], views=found["views"],
                       likes=kept.get("likes"), comments=kept.get("comments"))
    settings_store.set(LAST, now if now is not None else time.time(), db_path)
    if found.get("uploads") and found.get("id"):
        try:                                     # extra, for "best time to post": never spoils the numbers above
            youtube_store.save_public_videos(found["id"], fetch_uploads(found["uploads"], key, request), db_path)
            settings_store.set(CHANNEL, found["id"], db_path)
        except (GoogleError, LookupError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return found


def due(db_path=None, now=None):
    """True when a key and a channel name are there and the last fetch is older than DAILY."""
    if not api_key(db_path) or not stats_store.profiles(db_path).get("youtube", {}).get("handle"):
        return False
    now = now if now is not None else time.time()
    last = settings_store.get(LAST, 0, db_path) or 0
    tried = settings_store.get(TRIED, 0, db_path) or 0
    fresh_need = not settings_store.get(CHANNEL, None, db_path)     # v0.60: uploads never read yet
    return (now - last >= DAILY or fresh_need) and now - tried >= RETRY


__all__ = ["GoogleError", "api_key", "set_api_key", "remove_api_key", "query", "fetch", "fetch_uploads", "sync",
           "due", "CHANNEL"]
