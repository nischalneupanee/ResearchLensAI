import hashlib
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import BinaryIO
from fastapi import status
from app.core.config import get_settings
from app.core.errors import AppError


class StorageBackend(ABC):
    """Abstract storage interface separating app logic from storage mechanism."""

    @abstractmethod
    def save_stream(
        self,
        storage_key: str,
        stream: BinaryIO,
        max_bytes: int,
    ) -> tuple[int, str]:
        """Stream bytes to storage, enforcing max_bytes. Returns (size_bytes, sha256_hex)."""

    @abstractmethod
    def get_local_path(self, storage_key: str) -> Path:
        """Return a safe local filesystem path for reading."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Check if a stored object exists."""

    @abstractmethod
    def delete(self, storage_key: str) -> None:
        """Delete a stored object if it exists."""


class LocalFileStorage(StorageBackend):
    """Local persistent filesystem storage with path-traversal protection."""

    def __init__(self, base_dir: str | None = None) -> None:
        cfg = get_settings()
        self.base_dir = Path(base_dir or cfg.pdf_storage_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_safe(self, storage_key: str) -> Path:
        clean_key = storage_key.lstrip("/")
        target = (self.base_dir / clean_key).resolve()
        if not target.is_relative_to(self.base_dir):
            raise AppError(
                code="INVALID_STORAGE_KEY",
                message="Invalid storage key.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return target

    def save_stream(
        self,
        storage_key: str,
        stream: BinaryIO,
        max_bytes: int,
    ) -> tuple[int, str]:
        target = self._resolve_safe(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = target.with_suffix(".tmp")

        hasher = hashlib.sha256()
        total_bytes = 0
        chunk_size = 64 * 1024  # 64 KiB bounded buffer

        try:
            with open(tmp_path, "wb") as out:
                while True:
                    chunk = stream.read(chunk_size)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise AppError(
                            code="FILE_TOO_LARGE",
                            message=f"Uploaded PDF exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
                            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        )
                    hasher.update(chunk)
                    out.write(chunk)
            os.replace(tmp_path, target)
            return total_bytes, hasher.hexdigest()
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise

    def get_local_path(self, storage_key: str) -> Path:
        return self._resolve_safe(storage_key)

    def exists(self, storage_key: str) -> bool:
        return self._resolve_safe(storage_key).is_file()

    def delete(self, storage_key: str) -> None:
        target = self._resolve_safe(storage_key)
        if target.exists():
            target.unlink(missing_ok=True)


def get_storage_backend() -> StorageBackend:
    """Return the configured storage backend."""
    return LocalFileStorage()
