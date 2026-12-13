"""v0.67.7: update notes in all seven languages of the app.

Every version has docs/release-notes/vX.Y.Z.json with one short text per language
({"de": ..., "en": ..., "es": ..., "fr": ..., "it": ..., "pt": ..., "tr": ...}).

- The update feeds (latest.json, latest-linux.json) carry all of them as "notes_i18n";
  the app shows the one of the language it is set to ("notes" stays German for old versions).
- The GitHub release text has all seven, German first:

    python tools/release_notes.py body            -> Markdown for the current version
    python tools/release_notes.py body 0.67.7     -> for another version
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from compago import __version__  # noqa: E402
from compago.i18n import LANGUAGES  # noqa: E402

FOLDER = ROOT / "docs" / "release-notes"


def path_for(version=__version__):
    return FOLDER / f"v{version}.json"


def notes_for(version=__version__):
    """{language code: text} of one version; empty when the file is missing."""
    path = path_for(version)
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {code: str(data[code]).strip() for code in LANGUAGES if str(data.get(code, "")).strip()}


def feed_fields(version=__version__, fallback=""):
    """The two note fields of an update feed."""
    notes = notes_for(version)
    return {"notes": notes.get("de", fallback), "notes_i18n": notes}


def github_body(version=__version__):
    notes = notes_for(version)
    parts = []
    for code, name in LANGUAGES.items():                 # German first, like the app's menu
        if notes.get(code):
            parts.append(f"### {name}\n\n{notes[code]}")
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args or args[0] != "body":
        print(__doc__)
        sys.exit(1)
    version = args[1].lstrip("v") if len(args) > 1 else __version__
    if not notes_for(version):
        sys.exit(f"No release notes for v{version}: write {path_for(version)} first.")
    sys.stdout.write(github_body(version))
