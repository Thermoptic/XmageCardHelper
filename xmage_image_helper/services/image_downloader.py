"""Safe single-image installation: download -> temp file -> validate -> move."""
from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Callable, Optional

from ..domain.models import ImagePlan, PlannedFile
from .image_validator import validate_jpeg_bytes, validate_jpeg_file
from .scryfall_client import ScryfallClient, ScryfallError

TEMP_FOLDER = "downloading"  # XMage's own temp folder name inside the images dir
QUALITIES = ("large", "normal")


def pick_image_url(uris: dict, quality: str) -> Optional[str]:
    order = ["large", "normal"] if quality == "large" else ["normal", "large"]
    for k in order:
        if uris.get(k):
            return uris[k]
    return None


def refresh_status(plan: ImagePlan, printing, quality: str) -> None:
    """Fill url / existing-file status for every planned file."""
    for f in plan.files:
        face = printing.faces[f.face_index]
        f.url = pick_image_url(face.image_uris, quality)
        if f.url is None:
            f.status, f.detail = "invalid", "Scryfall provides no large/normal image for this face"
        if f.path.exists():
            if f.path.is_dir():
                f.status, f.detail = "invalid", "a folder is in the way"
                continue
            err = validate_jpeg_file(f.path)
            f.status, f.detail = ("valid", "") if err is None else ("invalid", err)
        else:
            f.status, f.detail = ("missing", "") if f.url else (f.status, f.detail)


class DownloadResult:
    def __init__(self):
        self.saved: list = []
        self.existing: list = []
        self.skipped_invalid: list = []   # existing broken files the user did not allow replacing
        self.failed: list = []            # (path, message)


def install_plan(plan: ImagePlan, images_dir: Path, client: ScryfallClient,
                 replace_invalid: bool = False,
                 progress: Callable[[int, int, str], None] = lambda i, n, m: None) -> DownloadResult:
    """Download every missing file of the plan. Never replaces a valid file;
    replaces an invalid one only when `replace_invalid` is True."""
    res = DownloadResult()
    images_dir = Path(images_dir)
    tmp_dir = images_dir / TEMP_FOLDER
    todo = plan.files
    for i, f in enumerate(todo):
        progress(i, len(todo), f"Downloading {f.path.name}…")
        if f.status == "valid":
            res.existing.append(f.path)
            continue
        if f.status == "invalid" and f.path.exists() and not replace_invalid:
            res.skipped_invalid.append(f.path)
            continue
        if not f.url:
            res.failed.append((f.path, f.detail or "no image URL"))
            continue
        tmp = None
        try:
            data = client.download_image(f.url)
            err = validate_jpeg_bytes(data)
            if err:
                raise ValueError(f"downloaded file rejected: {err}")
            f.path.parent.mkdir(parents=True, exist_ok=True)
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp = tmp_dir / f"xih-{uuid.uuid4().hex}.part"
            with open(tmp, "wb") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            if f.path.exists():
                if f.status != "invalid" or not replace_invalid:
                    # appeared meanwhile (e.g. XMage): keep it, never overwrite silently
                    res.existing.append(f.path)
                    continue
                os.replace(tmp, f.path)
            else:
                os.rename(tmp, f.path)  # fails if the target appears meanwhile -> no overwrite
            tmp = None
            f.status, f.detail = "valid", ""
            res.saved.append(f.path)
        except ScryfallError as e:
            res.failed.append((f.path, str(e)))
        except OSError as e:
            res.failed.append((f.path, _os_message(e)))
        except ValueError as e:
            res.failed.append((f.path, str(e)))
        finally:
            if tmp is not None:
                try:
                    Path(tmp).unlink()
                except OSError:
                    pass
    progress(len(todo), len(todo), "Done")
    return res


def _os_message(e: OSError) -> str:
    import errno
    if e.errno == errno.ENOSPC:
        return "disk is full"
    if e.errno in (errno.EACCES, errno.EPERM):
        return "permission denied (is the file locked or the folder read-only?)"
    if isinstance(e, FileExistsError):
        return "file appeared while downloading; not overwritten"
    return e.strerror or str(e)
