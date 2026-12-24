"""Where things live on each system."""
from __future__ import annotations

import os
import sys
from pathlib import Path


def config_home() -> Path:
    """Settings, the same place Ouroboros keeps its own."""
    if os.environ.get("XDG_CONFIG_HOME"):
        return Path(os.environ["XDG_CONFIG_HOME"])
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    return Path.home() / ".config"


def _documents() -> Path:
    if sys.platform == "win32":          # it can be moved, for example into OneDrive
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows"
                                r"\CurrentVersion\Explorer\User Shell Folders") as key:
                return Path(os.path.expandvars(winreg.QueryValueEx(key, "Personal")[0]))
        except OSError:
            pass
    return Path.home() / "Documents"


def bitwig_scripts() -> Path:
    """Bitwig Studio's folder for controller scripts."""
    base = Path.home() if sys.platform.startswith("linux") else _documents()
    return base / "Bitwig Studio" / "Controller Scripts"
