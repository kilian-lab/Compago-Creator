"""Bug or idea? (v0.67.14, developer 14.12.2026: "Bug or Idea? in About").

Builds the link to a new GitHub issue with the right form already chosen and the facts a report
needs filled in: Compago version, operating system and app language. Nothing personal goes in.
"""

import platform
import sys
from urllib.parse import urlencode

from compago import __version__

ISSUES = "https://github.com/kilian-lab/Compago-Creator/issues/new"
TEMPLATES = {"bug": "bug.yml", "idea": "idea.yml"}


def system_name():
    """'Windows 11 (10.0.26100)', 'Linux 6.8 (x86_64)' – no user or machine names."""
    if sys.platform == "win32":
        build = sys.getwindowsversion().build
        return f"Windows {'11' if build >= 22000 else '10'} ({platform.version()})"
    if sys.platform == "darwin":
        return f"macOS {platform.mac_ver()[0]}"
    return f"{platform.system()} {platform.release().split('-')[0]} ({platform.machine()})"


def issue_url(kind, language="de"):
    if kind not in TEMPLATES:
        raise ValueError(f"Unknown kind: {kind}")
    fields = {"template": TEMPLATES[kind], "version": __version__, "language": language}
    if kind == "bug":
        fields["system"] = system_name()
    return f"{ISSUES}?{urlencode(fields)}"
