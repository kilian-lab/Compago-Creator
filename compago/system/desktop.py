"""What differs between Windows, Linux and macOS – in one place (v0.65, Linux release).

- `data_dir()`: where Compago keeps its data (database, backups, secrets).
- `open_path()`: open a file, folder or program like a double-click.
- `show_in_folder()`: the file manager at a file.
- `find_program()`: a program by its command name (PATH, Flatpak, /opt …), Linux and macOS.
- `spawn()`: start another program so that it outlives Compago and does not inherit the
  library paths of the packed Compago (an AppImage would otherwise break the started program).
No Qt here.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

WINDOWS = sys.platform == "win32"
MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
APP_FOLDER = "Compago"

# Flatpak puts a small start script per app here (system-wide and per user)
FLATPAK_BINS = ("/var/lib/flatpak/exports/bin", "~/.local/share/flatpak/exports/bin")


def data_dir():
    """%APPDATA%\\Compago (Windows), ~/Library/Application Support/Compago (macOS),
    $XDG_DATA_HOME/Compago or ~/.local/share/Compago (Linux)."""
    if WINDOWS:
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_FOLDER
        return Path.home() / "AppData" / "Roaming" / APP_FOLDER
    if MAC:
        return Path.home() / "Library" / "Application Support" / APP_FOLDER
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_FOLDER


def config_dir():
    """Where other programs keep their settings (OBS …): %APPDATA%, ~/Library/Application Support
    or $XDG_CONFIG_HOME (~/.config)."""
    if WINDOWS:
        return Path(os.environ.get("APPDATA", ""))
    if MAC:
        return Path.home() / "Library" / "Application Support"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")


def clean_env():
    """The environment for programs Compago starts. PyInstaller and AppImage point
    LD_LIBRARY_PATH (and a few more) at Compago's own libraries and keep the original value
    in NAME_ORIG; a started program must get the original back."""
    env = dict(os.environ)
    if WINDOWS:
        return env
    for name in ("LD_LIBRARY_PATH", "LD_PRELOAD", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH",
                 "QT_PLUGIN_PATH", "QT_QPA_PLATFORM_PLUGIN_PATH", "PYTHONHOME", "PYTHONPATH"):
        original = env.pop(name + "_ORIG", None)
        if original is not None:
            env[name] = original
        elif getattr(sys, "frozen", False):
            env.pop(name, None)
    return env


def spawn(command):
    """Start a program (list of arguments) on its own. Raises OSError when it cannot start."""
    if WINDOWS:
        flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        return subprocess.Popen(command, creationflags=flags, close_fds=True)     # noqa: S603
    return subprocess.Popen(command, env=clean_env(), close_fds=True, start_new_session=True,  # noqa: S603
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def is_program(path):
    """True for something that starts as a program on this system."""
    path = str(path or "")
    if WINDOWS:
        return os.path.isfile(path) and path.lower().endswith(".exe")
    if MAC and path.endswith(".app") and os.path.isdir(path):
        return True
    return os.path.isfile(path) and os.access(path, os.X_OK)


def open_path(path):
    """Open a file, folder or program like a double-click. Raises OSError on failure."""
    path = str(path)
    if WINDOWS:
        os.startfile(path)                     # noqa: S606 – the user's own file or program
        return
    if not os.path.exists(path):
        raise FileNotFoundError(2, os.strerror(2), path)
    if MAC:
        spawn(["open", path])
    elif is_program(path) and not os.path.isdir(path):
        spawn([path])
    else:
        opener = shutil.which("xdg-open") or shutil.which("gio")
        if opener is None:
            raise OSError(2, "xdg-open not found", path)
        spawn([opener, path] if opener.endswith("xdg-open") else [opener, "open", path])


def reveal_command(path):
    """The command that shows the file in the file manager: selected on Windows and macOS, its
    folder opened on Linux (no common way to select a file there)."""
    path = str(path)
    if WINDOWS:
        return ["explorer", f"/select,{path}"]
    if MAC:
        return ["open", "-R", path]
    folder = path if os.path.isdir(path) else (os.path.dirname(path) or ".")
    return [shutil.which("xdg-open") or "xdg-open", folder]


def show_in_folder(path):
    """The file manager at the file. Raises OSError when no file manager can be started."""
    spawn(reveal_command(path))


def program_dirs():
    """Folders searched for programs on Linux and macOS: PATH, then Flatpak's start scripts."""
    dirs = []
    for folder in os.environ.get("PATH", "").split(os.pathsep) + [os.path.expanduser(f) for f in FLATPAK_BINS]:
        if folder and folder not in dirs:
            dirs.append(folder)
    return dirs


def find_program(names, dirs=None):
    """The first of `names` that exists as a program: an absolute path ('/opt/resolve/bin/resolve',
    '/Applications/OBS.app') or a command name looked up in `dirs` (default: program_dirs())."""
    dirs = program_dirs() if dirs is None else dirs
    for name in names:
        if os.path.isabs(name):
            if is_program(name):
                return name
            continue
        for folder in dirs:
            candidate = os.path.join(folder, name)
            if is_program(candidate):
                return candidate
    return None


def program_command(path, *args):
    """The command line that starts a found program (an .app on macOS goes through `open`)."""
    if MAC and str(path).endswith(".app"):
        return ["open", "-a", str(path), *args]          # files given after -a are opened by the app
    return [str(path), *args]


def _personalize(name):
    """A value under HKCU\\...\\Themes\\Personalize on Windows (None elsewhere or when unset)."""
    if not WINDOWS:
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def transparency_enabled():
    """Windows → Personalisierung → Farben → "Transparenzeffekte" (v0.66.0, P4). Off: Compago's
    glass turns milky (solid) like the system's own. Other systems: on."""
    return _personalize("EnableTransparency") != 0


def prefers_light():
    """True when the system uses light mode for apps (for the "System" appearance, P6).
    Qt's style hints first (all systems), then the Windows registry."""
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        app = QGuiApplication.instance()
        if app is not None:
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Light:
                return True
            if scheme == Qt.ColorScheme.Dark:
                return False
    except (ImportError, AttributeError):
        pass
    return _personalize("AppsUseLightTheme") == 1
