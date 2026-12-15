"""Locate and validate XMage's image directory (folder mode only)."""
from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

PREFS_KEY = r"Software\JavaSoft\Prefs\mage\client"


def decode_java_pref(s: str) -> str:
    """Decode Java Preferences' Windows registry escaping: '//' -> '/', '/X' -> 'X' (upper-case marker)."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "/" and i + 1 < len(s):
            n = s[i + 1]
            if n == "/" or n.isupper():
                out.append(n)
                i += 2
                continue
        out.append(c)
        i += 1
    return "".join(out)


@dataclass
class XMagePrefs:
    images_path: Optional[str] = None
    use_default: Optional[bool] = None
    save_to_zip: Optional[bool] = None


def read_xmage_prefs() -> XMagePrefs:
    """Read XMage's client preferences from the Windows registry (read-only). Empty on other OS."""
    prefs = XMagePrefs()
    try:
        import winreg
    except ImportError:
        return prefs
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, PREFS_KEY) as k:
            def get(name):
                try:
                    return decode_java_pref(str(winreg.QueryValueEx(k, name)[0]))
                except OSError:
                    return None
            p = get("card/Images/Path")
            prefs.images_path = os.path.normpath(p) if p else None
            ud, z = get("card/Images/Use/Default"), get("card/Images/Save/To/Zip")
            prefs.use_default = None if ud is None else ud.lower() == "true"
            prefs.save_to_zip = None if z is None else z.lower() == "true"
    except OSError:
        pass
    return prefs


ZIP_VALUE = "card/Images/Save/To/Zip"  # Java prefs name of XMage's 'Save images to zip files' (cardImagesSaveToZip)


def xmage_running() -> Optional[bool]:
    """True if a Java process whose command line mentions 'mage' is running; None if that cannot be checked."""
    import subprocess
    cmd = ("(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^javaw?[.]exe$' -and "
           "$_.CommandLine -match 'mage' } | Measure-Object).Count")
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                           text=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return int(r.stdout.strip() or "0") > 0
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def set_zip_mode(on: bool, key_path: str = PREFS_KEY) -> tuple:
    """Set XMage's 'Store images in zip files' in the registry. Returns (ok, message).

    Only that one value is written; XMage must be closed (it keeps its settings in memory and rewrites them).
    """
    try:
        import winreg
    except ImportError:
        return False, "Only supported on Windows."
    want, word = ("true", "on") if on else ("false", "off")
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            try:
                old, typ = winreg.QueryValueEx(k, ZIP_VALUE)
            except OSError:
                old, typ = None, winreg.REG_SZ
            if str(old).lower() == want:
                return True, f"ZIP mode was already {word}."
            winreg.SetValueEx(k, ZIP_VALUE, 0, typ, want)
            now = str(winreg.QueryValueEx(k, ZIP_VALUE)[0]).lower()
    except OSError as e:
        return False, f"Could not change XMage's settings: {e}"
    if now != want:
        return False, "The setting did not change."
    return True, f"ZIP mode is now {word}. Start XMage again so it picks up the change."


def disable_zip_mode(key_path: str = PREFS_KEY) -> tuple:
    return set_zip_mode(False, key_path)


def enable_zip_mode(key_path: str = PREFS_KEY) -> tuple:
    return set_zip_mode(True, key_path)


@dataclass
class Candidate:
    path: Path
    source: str


def candidates(prefs: Optional[XMagePrefs] = None) -> list:
    prefs = prefs or read_xmage_prefs()
    out = []
    if prefs.images_path and prefs.use_default is False:
        out.append(Candidate(Path(prefs.images_path), "XMage preferences (custom image folder)"))
    appdata = os.environ.get("APPDATA")
    if appdata:
        out.append(Candidate(Path(appdata) / "Mage" / "images", "%APPDATA%\\Mage\\images"))
    return out


@dataclass
class DirStatus:
    ok: bool
    path: Path
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    empty: bool = False


def validate_images_dir(path) -> DirStatus:
    p = Path(path)
    st = DirStatus(False, p)
    if not p.exists():
        st.errors.append("The folder does not exist.")
        return st
    if not p.is_dir():
        st.errors.append("The path is not a folder.")
        return st
    if not os.access(p, os.R_OK):
        st.errors.append("The folder is not readable.")
        return st
    try:
        entries = list(os.scandir(p))
    except OSError as e:
        st.errors.append(f"Cannot list the folder: {e.strerror or e}")
        return st
    names = {e.name.lower() for e in entries}
    # Parent 'Mage'/'mage-client' selected by mistake?
    if p.name.lower() != "images" and ("images" in names or "plugins" in names) :
        st.errors.append("This looks like a parent folder. Select the folder that contains the set folders / "
                         "set ZIPs (usually named 'images').")
        return st
    probe = p / f".xmage-image-helper-write-test-{uuid.uuid4().hex}.tmp"
    try:
        fd = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        try:
            os.write(fd, b"x")
        finally:
            os.close(fd)
    except OSError as e:
        st.errors.append(f"The folder is not writable: {e.strerror or e}")
        return st
    finally:
        try:
            probe.unlink()
        except OSError:
            pass
    st.ok = True
    st.empty = not entries
    if st.empty:
        st.warnings.append("The folder is empty. That is fine, but double-check it is the folder XMage uses.")
    return st


def client_version(client_dir) -> Optional[str]:
    """XMage version from lib/mage-client-<version>.jar (the highest one if several are present)."""
    import re
    if not client_dir:
        return None
    best = None
    try:
        for f in (Path(client_dir) / "lib").glob("mage-client-*.jar"):
            m = re.fullmatch(r"mage-client-(\d+(?:\.\d+)*)\.jar", f.name)
            if m:
                key = tuple(int(x) for x in m.group(1).split("."))
                if best is None or key > best[0]:
                    best = (key, m.group(1))
    except OSError:
        return None
    return best[1] if best else None


def derive_client_dir(images_dir: Path) -> Optional[Path]:
    """<client>/plugins/images -> <client> when it has a db folder."""
    p = Path(images_dir)
    if p.name.lower() == "images" and p.parent.name.lower() == "plugins":
        c = p.parent.parent
        if (c / "db").is_dir():
            return c
    return None


def zip_mode_warning(images_dir: Path, prefs: Optional[XMagePrefs] = None) -> Optional[str]:
    """Warn when XMage is configured to read ZIPs for this folder (loose files would be ignored)."""
    prefs = prefs or read_xmage_prefs()
    if prefs.save_to_zip is not True:
        return None
    try:
        same = prefs.images_path and os.path.samefile(prefs.images_path, images_dir) and prefs.use_default is False
    except OSError:
        same = False
    default_here = prefs.use_default is True and derive_client_dir(images_dir) is not None
    if same or default_here:
        return ("XMage is set to 'Store images in zip files'. XMage ignores loose image files in that mode. "
                "Turn it off in Settings, or in XMage under Preferences, GUI Images.")
    return None
