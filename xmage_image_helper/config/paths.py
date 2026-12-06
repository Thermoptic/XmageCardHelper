import os
from pathlib import Path


def app_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    p = Path(base) / "XMageImageHelper"
    p.mkdir(parents=True, exist_ok=True)
    return p
