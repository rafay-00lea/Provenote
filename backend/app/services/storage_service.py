from pathlib import Path
from typing import Protocol

from app.core.config import settings


class StorageBackend(Protocol):
    def save(self, storage_key: str, data: bytes) -> None: ...
    def read(self, storage_key: str) -> bytes: ...
    def delete(self, storage_key: str) -> None: ...


class LocalDiskStorage:
    """Local-disk attachment storage rooted at settings.STORAGE_DIR."""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        self.base_dir = Path(base_dir or settings.STORAGE_DIR).resolve()

    def _resolve_path(self, storage_key: str) -> Path:
        candidate = (self.base_dir / storage_key).resolve()
        if candidate != self.base_dir and self.base_dir not in candidate.parents:
            raise ValueError("Invalid storage key path")
        return candidate

    def save(self, storage_key: str, data: bytes) -> None:
        path = self._resolve_path(storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, storage_key: str) -> bytes:
        path = self._resolve_path(storage_key)
        return path.read_bytes()

    def delete(self, storage_key: str) -> None:
        path = self._resolve_path(storage_key)
        if path.exists():
            path.unlink()


def get_storage() -> LocalDiskStorage:
    return LocalDiskStorage(settings.STORAGE_DIR)
