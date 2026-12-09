"""A tiny in-process event bus: stores announce what happened, workflows listen.

Stores call `emit("task_created", {...})` after their change is committed. Nobody has to
listen (tests, scripts); the workflow runner subscribes while the app runs.
Events: task_created, task_completed, note_created, project_created,
project_status_changed, inbox_captured.
"""

_listeners = []


def subscribe(callback):
    """callback(name, payload). Returns a function that unsubscribes again."""
    _listeners.append(callback)
    return lambda: _listeners.remove(callback) if callback in _listeners else None


def emit(name, payload):
    for callback in list(_listeners):
        try:
            callback(name, dict(payload))
        except Exception:      # noqa: BLE001 – a broken listener must never break saving data
            pass
