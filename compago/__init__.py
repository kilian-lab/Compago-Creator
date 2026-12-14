"""Compago - a desktop dashboard for content creators and their PC."""

# Phase 45 (developer, 05.12.2026: "hinter jede richtige große Änderung ein v"): one version for
# everything – the Über card, the package name and the git tag. Every larger change (a phase)
# raises the middle number (0.45 -> 0.46), small fixes the last (0.45.0 -> 0.45.1).
# The middle number matches the phase: v0.45 = Phase 45. Until a first stable version: "Beta".
__version__ = "0.67.13"
# Phase 55 (developer, 06.12.2026: "nenne es bitte compago creator"): the name people see.
# Folders, the database, the Windows autostart value and Compago.exe keep the short name "Compago".
APP_NAME = "Compago Creator"
STAGE = "beta"
# Phase 59: where the in-app updater looks for latest.json (written by tools/make_setup.py).
# COMPAGO_UPDATE_FEED overrides it (tests, staging).
# v0.62.2: GitHub Releases. "latest" skips pre-releases, so releases are published as normal
# ones (the app itself still says "Beta"). The Setup sits next to latest.json in the same release.
UPDATE_FEED = "https://github.com/kilian-lab/Compago-Creator/releases/latest/download/latest.json"
# v0.65: the Linux AppImage has its own feed in the same release (written by the GitHub workflow
# .github/workflows/linux.yml), so the Windows feed and the Windows build stay as they are.
UPDATE_FEED_LINUX = "https://github.com/kilian-lab/Compago-Creator/releases/latest/download/latest-linux.json"


def version_label():
    """'v0.45.0 Beta' – as people see it."""
    return f"v{__version__}" + (f" {STAGE.capitalize()}" if STAGE else "")


def version_tag():
    """'v0.45.0-beta' – for file names and git tags."""
    return f"v{__version__}" + (f"-{STAGE}" if STAGE else "")
