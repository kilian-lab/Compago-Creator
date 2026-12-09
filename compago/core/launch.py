"""Open apps, folders and web links the way Windows would on a double-click."""

import os
import webbrowser


def launch_item(kind, path):
    """Start one item. Returns None on success, or an error message (German) to show.

    Apps/shortcuts/folders use os.startfile (Windows' own "open");
    URLs open in the default browser.
    """
    try:
        if kind == "url":
            webbrowser.open(path)
        else:
            os.startfile(path)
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
