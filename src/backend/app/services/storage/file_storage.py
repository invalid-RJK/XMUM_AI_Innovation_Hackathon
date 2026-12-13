"""Where uploaded syllabus originals live, so export can edit them in place later.

Keys look like "uploads/<id>.docx". Two backends:
- local: files under settings.data_dir (default for local runs)
- blob:  a PRIVATE Vercel Blob store (deployed; Vercel has no persistent disk).
         Credentials come from the environment (BLOB_READ_WRITE_TOKEN, or OIDC on Vercel).
"""

from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Protocol

from app.core.config import settings


class StorageError(Exception):
    pass


def _check_key(key: str) -> str:
    path = PurePosixPath(key)
    if path.is_absolute() or ".." in path.parts or not key or key.endswith("/"):
        raise StorageError(f"Invalid storage key: {key!r}")
    return key


class FileStorage(Protocol):
    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None: ...
    def get(self, key: str) -> bytes | None: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...


class LocalFileStorage:
    def __init__(self, root: Path):
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / _check_key(key)

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def get(self, key: str) -> bytes | None:
        path = self._path(key)
        return path.read_bytes() if path.is_file() else None

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class VercelBlobStorage:
    """Private Vercel Blob store via the official SDK (`vercel-blob`, sync API)."""

    def __init__(self):
        # Imported lazily: the SDK is only needed when deployed.
        from vercel.blob import errors
        from vercel.blob import sync as blob

        self.blob = blob
        self.not_found = errors.BlobNotFoundError

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self.blob.put_blob(_check_key(key), data, access="private", content_type=content_type,
                           add_random_suffix=False, allow_overwrite=True)

    def get(self, key: str) -> bytes | None:
        try:
            return self.blob.get_blob(_check_key(key), access="private").body
        except self.not_found:
            return None

    def exists(self, key: str) -> bool:
        try:
            self.blob.head_blob(_check_key(key))
            return True
        except self.not_found:
            return False

    def delete(self, key: str) -> None:
        self.blob.delete_blob(_check_key(key))


@lru_cache(maxsize=1)
def get_storage() -> FileStorage:
    if settings.storage_backend == "blob":
        return VercelBlobStorage()
    if settings.storage_backend == "local":
        return LocalFileStorage(settings.data_dir)
    raise StorageError(f"Unknown LA_STORAGE backend: {settings.storage_backend!r}")
