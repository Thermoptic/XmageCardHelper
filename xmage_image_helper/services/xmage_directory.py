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
        return ("XMage is set to 'Save images to zip files'. XMage ignores loose image files in that mode. "
                "Disable it in XMage: Preferences \u2192 Images \u2192 untick 'Save to zip files'.")
    return None
