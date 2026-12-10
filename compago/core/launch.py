"""Open apps, folders and web links the way the system would on a double-click."""

import webbrowser

from ..system import desktop


def launch_item(kind, path):
    """Start one item. Returns None on success, or an error message (German) to show.

    Apps/shortcuts/folders open like a double-click (os.startfile on Windows, xdg-open or the
    program itself on Linux, `open` on macOS); URLs open in the default browser.
    """
    try:
        if kind == "url":
            webbrowser.open(path)
        else:
            desktop.open_path(path)
        return None
    except OSError as error:
        return f"{path}: {error.strerror or error}"


def launch_workspace(workspace):
    """Start every item of a workspace dict. Returns a list of error messages."""
    errors = []
    for item in workspace["items"]:
        message = launch_item(item["kind"], item["path"])
        if message:
            errors.append(message)
    return errors


def normalize_url(text):
    """'studio.youtube.com' -> 'https://studio.youtube.com'."""
    text = text.strip()
    if text and "://" not in text:
        text = "https://" + text
    return text
