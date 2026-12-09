"""The social platforms Compago knows (Phase 55, creator focus).

Plain data, no network: a name, a colour for dots and charts, a link pattern for the profile
and text limits as guide values (the platforms change them now and then; Compago only warns,
it never cuts the text).
"""

from dataclasses import dataclass

from compago.i18n import tr


@dataclass(frozen=True)
class Platform:
    id: str
    name: str
    color: str
    profile_url: str = ""          # "{handle}" is replaced with the handle (without "@")
    title_limit: int = 0           # 0 = no separate title
    text_limit: int = 0            # caption / description / post text
    hashtag_limit: int = 0         # 0 = no fixed limit


PLATFORMS = [
    Platform("youtube", "YouTube", "#FF4E45", "https://www.youtube.com/@{handle}", 100, 5000),
    Platform("tiktok", "TikTok", "#25F4EE", "https://www.tiktok.com/@{handle}", 0, 2200),
    Platform("instagram", "Instagram", "#E1306C", "https://www.instagram.com/{handle}", 0, 2200, 30),
    Platform("x", "X", "#D9D9DE", "https://x.com/{handle}", 0, 280),
    Platform("threads", "Threads", "#B9B9C2", "https://www.threads.net/@{handle}", 0, 500),
    Platform("linkedin", "LinkedIn", "#3D8BD9", "https://www.linkedin.com/in/{handle}", 0, 3000),
    Platform("facebook", "Facebook", "#4A8AF4", "https://www.facebook.com/{handle}", 0, 5000),
    Platform("twitch", "Twitch", "#9B6BFF", "https://www.twitch.tv/{handle}", 140, 0),
    Platform("pinterest", "Pinterest", "#E8434F", "https://www.pinterest.com/{handle}", 100, 500),
    Platform("other", tr("Andere"), "#9A9CA2"),
]
BY_ID = {p.id: p for p in PLATFORMS}

# a post's way from the idea to the published piece (stored keys, shown translated)
STATUSES = [("idea", tr("Idee")), ("script", tr("Skript")), ("production", tr("Produktion")),
            ("editing", tr("Schnitt")), ("scheduled", tr("Geplant")), ("published", tr("Veröffentlicht"))]
STATUS_KEYS = [k for k, _ in STATUSES]
STATUS_NAME = dict(STATUSES)

FORMATS = [("video", tr("Video")), ("short", tr("Short / Reel")), ("story", tr("Story")), ("post", tr("Beitrag")),
           ("carousel", tr("Karussell")), ("live", tr("Livestream")), ("thread", tr("Thread"))]
FORMAT_KEYS = [k for k, _ in FORMATS]
FORMAT_NAME = dict(FORMATS)


def get(platform_id):
    """The platform, or "Andere" for an unknown id (old or hand-edited data never breaks a page)."""
    return BY_ID.get(platform_id, BY_ID["other"])


def profile_link(platform_id, handle):
    """The profile address for a handle ("@name", "name" or a full link); "" if unknown."""
    handle = (handle or "").strip()
    if not handle:
        return ""
    if handle.startswith(("http://", "https://")):
        return handle
    pattern = get(platform_id).profile_url
    return pattern.replace("{handle}", handle.lstrip("@")) if pattern else ""


def check_text(platform_id, title="", text="", hashtags=()):
    """Warnings for one platform: [(field, message)]; empty when everything fits."""
    p = get(platform_id)
    out = []
    if p.title_limit and len(title) > p.title_limit:
        out.append(("title", tr("Titel: {n} von {max} Zeichen", n=len(title), max=p.title_limit)))
    if p.text_limit and len(text) > p.text_limit:
        out.append(("text", tr("Text: {n} von {max} Zeichen", n=len(text), max=p.text_limit)))
    if p.hashtag_limit and len(hashtags) > p.hashtag_limit:
        out.append(("hashtags", tr("Hashtags: {n} von {max}", n=len(hashtags), max=p.hashtag_limit)))
    return out
