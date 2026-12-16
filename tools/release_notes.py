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


REPO = "https://github.com/kilian-lab/Compago-Creator"
SETUP = "Compago-Creator-Setup.exe"
APPIMAGE = "Compago-Creator-x86_64.AppImage"
PAGE = "https://kilian-lab.github.io/Compago-Creator/"      # site/, published by .github/workflows/pages.yml
# v0.67.9 (developer, 14.12.2026: a friend got a headache from all the files): one line per
# language that says which single file to take
HOW_TO = {
    "de": "Zum Installieren nur **{setup}** (Windows) oder **{appimage}** (Linux) laden. Python oder andere Programme brauchst du nicht. Die Dateien latest.json sind nur für automatische Updates.",
    "en": "To install, download only **{setup}** (Windows) or **{appimage}** (Linux). You don't need Python or anything else. The latest.json files are only for automatic updates.",
    "es": "Para instalar, descarga solo **{setup}** (Windows) o **{appimage}** (Linux). No necesitas Python ni nada más. Los archivos latest.json son solo para las actualizaciones automáticas.",
    "fr": "Pour installer, télécharge seulement **{setup}** (Windows) ou **{appimage}** (Linux). Pas besoin de Python ni d'autre chose. Les fichiers latest.json servent uniquement aux mises à jour automatiques.",
    "it": "Per installare scarica solo **{setup}** (Windows) o **{appimage}** (Linux). Non serve Python né altro. I file latest.json servono solo per gli aggiornamenti automatici.",
    "pt": "Para instalar, descarrega apenas **{setup}** (Windows) ou **{appimage}** (Linux). Não precisas de Python nem de mais nada. Os ficheiros latest.json servem só para as atualizações automáticas.",
    "tr": "Kurmak için yalnızca **{setup}** (Windows) veya **{appimage}** (Linux) dosyasını indir. Python ya da başka bir şey gerekmez. latest.json dosyaları yalnızca otomatik güncellemeler içindir.",
}


def download_block(version=__version__):
    base = f"{REPO}/releases/download/v{version}-beta"
    return (f"## ⬇ Download\n\n"
            f"**Windows 10/11:** [{SETUP}]({base}/{SETUP})  \n"
            f"**Linux:** [{APPIMAGE}]({base}/{APPIMAGE})  \n"
            f"**Download page:** {PAGE}")


def github_body(version=__version__):
    notes = notes_for(version)
    parts = [download_block(version)]
    for code, name in LANGUAGES.items():                 # German first, like the app's menu
        if notes.get(code):
            how = HOW_TO[code].format(setup=SETUP, appimage=APPIMAGE)
            parts.append(f"### {name}\n\n{notes[code]}\n\n{how}")
    return "\n\n".join(parts) + "\n"


if __name__ == "__main__":
    # v0.68.1: Windows writes a redirected stdout in its ANSI code page and fails on the emoji
    sys.stdout.reconfigure(encoding="utf-8")
    args = sys.argv[1:]
    if not args or args[0] != "body":
        print(__doc__)
        sys.exit(1)
    version = args[1].lstrip("v") if len(args) > 1 else __version__
    if not notes_for(version):
        sys.exit(f"No release notes for v{version}: write {path_for(version)} first.")
    sys.stdout.write(github_body(version))
