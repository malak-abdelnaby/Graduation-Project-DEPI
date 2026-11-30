"""Where uploaded files live on disk (the `uploads` Docker volume).

Paths are always built by the server from IDs: cv/<user_id>/<random uuid>.<ext>.
The user's original file name is stored only as display text, never used in a path,
which makes "path traversal" attacks (a file named ../../etc/passwd) impossible.
"""

import os
import shutil
import uuid
from pathlib import Path

from app.core.config import get_settings


def _base_dir() -> Path:
    return Path(get_settings().upload_dir).resolve()


def _resolve(storage_key: str) -> Path:
    path = (_base_dir() / storage_key).resolve()
    if not path.is_relative_to(_base_dir()):  # defence in depth; keys are server-made
        raise ValueError("storage key escapes the upload directory")
    return path


def save_cv_file(user_id: uuid.UUID, data: bytes, file_type: str) -> str:
    storage_key = f"cv/{user_id}/{uuid.uuid4()}.{file_type}"
    path = _resolve(storage_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    # 0o600: readable only by the app's own user inside the container.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    return storage_key


def delete_file(storage_key: str) -> None:
    _resolve(storage_key).unlink(missing_ok=True)


def delete_user_files(user_id: uuid.UUID) -> None:
    """Remove every file belonging to a user (used when an account is deleted)."""
    shutil.rmtree(_resolve(f"cv/{user_id}"), ignore_errors=True)
