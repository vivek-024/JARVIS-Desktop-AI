"""Finite desktop actions. No model-generated paths, key names or command strings."""

import os
import platform
import secrets
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Literal

from .memory import UserError

App = Literal["browser", "vscode", "spotify", "terminal"]
Media = Literal["play", "pause", "play_pause", "previous", "next", "volume_up", "volume_down"]
MAC_APPS = {
    "browser": "Safari",
    "vscode": "Visual Studio Code",
    "spotify": "Spotify",
    "terminal": "Terminal",
}
WINDOWS_APPS = {
    "browser": [
        ("msedge.exe", "Microsoft/Edge/Application/msedge.exe"),
        ("chrome.exe", "Google/Chrome/Application/chrome.exe"),
        ("firefox.exe", "Mozilla Firefox/firefox.exe"),
    ],
    "vscode": [
        ("Code.exe", "Programs/Microsoft VS Code/Code.exe"),
        ("Code.exe", "Microsoft VS Code/Code.exe"),
    ],
    "spotify": [("Spotify.exe", "Spotify/Spotify.exe")],
    "terminal": [("wt.exe", "Microsoft/WindowsApps/wt.exe"), ("cmd.exe", "System32/cmd.exe")],
}
LINUX_APPS = {
    "browser": [
        ("firefox", "firefox"),
        ("google-chrome", "Google-chrome"),
        ("chromium", "Chromium"),
    ],
    "vscode": [("code", "Code"), ("codium", "VSCodium")],
    "spotify": [("spotify", "Spotify")],
    "terminal": [("gnome-terminal", "Gnome-terminal"), ("konsole", "konsole"), ("xterm", "XTerm")],
}


def execute(argv: list[str]) -> None:
    try:
        subprocess.run(
            argv,
            check=True,
            timeout=6,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise UserError("Desktop action failed. Check the app, helper and OS permissions.") from exc


def launch(executable: str) -> None:
    try:
        if os.name == "nt" and Path(executable).name.casefold() == "cmd.exe":
            proc = subprocess.Popen([executable, "/d"], creationflags=subprocess.CREATE_NEW_CONSOLE)
        else:
            proc = subprocess.Popen(
                [executable],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=os.name == "posix",
            )
        threading.Thread(target=proc.wait, daemon=True).start()
    except OSError as exc:
        raise UserError("Cannot launch this application.") from exc


def windows_target(app: App) -> tuple[str, str]:
    roots = [
        os.environ.get(k)
        for k in ("LOCALAPPDATA", "APPDATA", "ProgramFiles", "ProgramFiles(x86)", "SystemRoot")
    ]
    for name, rel in WINDOWS_APPS[app]:
        path = next((str(Path(r) / rel) for r in roots if r and (Path(r) / rel).is_file()), None)
        path = path or shutil.which(name)
        if path:
            process = "WindowsTerminal" if name == "wt.exe" else name[:-4]
            return path, process
    # Per-user and system-wide App Paths registrations cover nonstandard installs.
    import winreg

    for name, _ in WINDOWS_APPS[app]:
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            try:
                with winreg.OpenKey(
                    hive, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{name}"
                ) as key:
                    raw = winreg.QueryValueEx(key, "")[0]
                    file = Path(os.path.expandvars(raw.strip('"')))
                    if (
                        file.is_absolute()
                        and file.name.casefold() == name.casefold()
                        and file.is_file()
                    ):
                        return str(file), "WindowsTerminal" if name == "wt.exe" else name[:-4]
            except (OSError, TypeError, AttributeError):
                continue
    raise UserError(f"Cannot find {app}. Check the desktop installation and restart JARVIS.")


def linux_target(app: App) -> tuple[str, str]:
    for binary, wmclass in LINUX_APPS[app]:
        if path := shutil.which(binary):
            return path, wmclass
    raise UserError("Install a supported application or make it available on PATH.")


def application(app: App, close: bool = False) -> dict:
    system = platform.system()
    if system == "Darwin":
        target = MAC_APPS[app]
        if close:
            execute(
                [
                    "osascript",
                    "-e",
                    f'if application "{target}" is running then tell application "{target}" to quit',
                ]
            )
        else:
            execute(["open", "-a", target])
    elif system == "Windows":
        try:
            path, target = windows_target(app)
        except UserError:
            if app != "spotify":
                raise
            target = "Spotify"
            if not close:
                try:
                    os.startfile("spotify:")
                except OSError as exc:
                    raise UserError("Install Spotify or register its Windows app link.") from exc
                return {"app": app, "target": target, "requested": "open"}
        if close:
            # CloseMainWindow sends WM_CLOSE. The application can still ask to save.
            script = (
                f"$p = @(Get-Process -Name '{target}' -ErrorAction SilentlyContinue | "
                "Where-Object {$_.MainWindowHandle -ne 0}); "
                "if (!$p.Count) {exit 1}; foreach ($w in $p) {"
                "if (!$w.CloseMainWindow()) {exit 1}}"
            )
            execute(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])
        else:
            launch(path)
    elif system == "Linux":
        path, target = linux_target(app)
        if close:
            execute(["wmctrl", "-x", "-c", target])
        else:
            launch(path)
    else:
        raise UserError("Unsupported desktop OS.")
    return {"app": app, "target": target, "requested": "close" if close else "open"}


def media(action: Media) -> dict:
    system = platform.system()
    if system == "Windows":
        import ctypes
        from ctypes import wintypes

        user = ctypes.WinDLL("user32", use_last_error=True)
        keys = {
            "play_pause": 0xB3,
            "previous": 0xB1,
            "next": 0xB0,
            "volume_down": 0xAE,
            "volume_up": 0xAF,
        }
        if action in keys:
            key = user.keybd_event
            key.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
            key.restype = None
            key(keys[action], 0, 1, 0)
            key(keys[action], 0, 3, 0)
            return {"requested": action}
        user.GetForegroundWindow.restype = wintypes.HWND
        window = user.GetForegroundWindow()
        commands = {
            "play": 46,
            "pause": 47,
            "play_pause": 14,
            "next": 11,
            "previous": 12,
            "volume_up": 10,
            "volume_down": 9,
        }
        post = user.PostMessageW
        post.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        if not window or not post(window, 0x0319, window, commands[action] << 16):
            raise UserError("Windows could not dispatch the media command.")
    elif system == "Darwin":
        if action.startswith("volume"):
            delta = "+ 5" if action == "volume_up" else "- 5"
            code = f"set volume output volume ((output volume of (get volume settings)) {delta})"
        else:
            command = {
                "next": "next track",
                "previous": "previous track",
                "play_pause": "playpause",
                "play": "play",
                "pause": "pause",
            }[action]
            code = (
                f'if application "Spotify" is running then\n tell application "Spotify" to {command}'
                f'\nelse\n tell application "Music" to {command}\nend if'
            )
        execute(["osascript", "-e", code])
    elif system == "Linux":
        if action.startswith("volume"):
            sign = "+" if action == "volume_up" else "-"
            if shutil.which("wpctl"):
                execute(["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%" + sign])
            else:
                execute(["pactl", "set-sink-volume", "@DEFAULT_SINK@", sign + "5%"])
        else:
            execute(["playerctl", "play-pause" if action == "play_pause" else action])
    else:
        raise UserError("Unsupported desktop OS.")
    return {"requested": action}


class Approvals:
    """Only an authenticated interactive client can redeem a close request."""

    def __init__(self):
        self.pending: dict[str, tuple[App, float]] = {}

    def request(self, app: App) -> dict:
        now = time.monotonic()
        self.pending = {k: v for k, v in self.pending.items() if v[1] > now}
        if len(self.pending) >= 8:
            raise UserError("Too many pending confirmations.")
        request_id = secrets.token_urlsafe(18)
        self.pending[request_id] = (app, now + 45)
        return {
            "approval_id": request_id,
            "app": app,
            "expires_in": 45,
            "status": "confirmation_required",
        }

    def take(self, request_id: str) -> App:
        entry = self.pending.pop(request_id, None)
        if entry is None or entry[1] <= time.monotonic():
            raise UserError("Confirmation is unknown, expired or already used.")
        return entry[0]
