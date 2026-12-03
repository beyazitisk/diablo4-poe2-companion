from __future__ import annotations

"""Optional quiet Windows startup registration via HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run.

Strictly user-level (no admin rights required) and opt-in only.
"""

import sys
from pathlib import Path

RUN_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_VALUE_NAME = "SanctumForge"
LEGACY_VALUE_NAME = "DiabloIVBuildCompanion"


def build_autostart_command() -> str:
    """Return the Windows command string used to launch the tray companion silently."""
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):
        return f'"{exe}"'
    # Prefer pythonw.exe so no console window flashes on login
    pythonw = exe.with_name("pythonw.exe")
    launcher = pythonw if pythonw.exists() else exe
    return f'"{launcher}" -m d4companion.overlay'


def is_autostart_enabled() -> bool:
    """Return True if DiabloIVBuildCompanion is registered in HKCU Run."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_SUBKEY, 0, winreg.KEY_READ) as key:
            val, _ = winreg.QueryValueEx(key, APP_VALUE_NAME)
            return bool(str(val).strip())
    except FileNotFoundError:
        return False
    except Exception:
        return False


def set_autostart_enabled(enabled: bool) -> tuple[bool, str | None]:
    """Enable or disable quiet Windows startup registration. Returns (ok, error_message)."""
    if sys.platform != "win32":
        return False, "Windows only"
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            RUN_SUBKEY,
            0,
            winreg.KEY_SET_VALUE | winreg.KEY_READ,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, APP_VALUE_NAME, 0, winreg.REG_SZ, build_autostart_command())
            else:
                try:
                    winreg.DeleteValue(key, APP_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True, None
    except Exception as exc:
        return False, str(exc)
