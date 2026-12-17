"""Build the portable .exe: python build.py  (keeps every user file next to the old exe: settings, history, maybeboard, cache ...)."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
out = root / "dist" / "XMage Image Helper"
BUILD_OUTPUT = {"XMage Image Helper.exe", "_internal"}   # everything else in the folder is user data and is kept
keep = [p.name for p in out.iterdir() if p.name not in BUILD_OUTPUT] if out.is_dir() else []
stash = Path(tempfile.mkdtemp(prefix="xih-keep-"))
for n in keep:
    p = out / n
    if p.is_file():
        shutil.copy2(p, stash / n)
    elif p.is_dir():
        shutil.copytree(p, stash / n)
subprocess.check_call([sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--windowed", "--icon",
                       "assets/app.ico", "--name", "XMage Image Helper", "--add-data", "assets;assets", "main.py"],
                      cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for n in keep:
    s = stash / n
    if s.is_file():
        shutil.copy2(s, out / n)
    elif s.is_dir():
        shutil.copytree(s, out / n, dirs_exist_ok=True)
shutil.rmtree(stash, ignore_errors=True)
print("built", out)
