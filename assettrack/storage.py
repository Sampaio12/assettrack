"""Atomic JSON storage with backup and corruption guard."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import date
from pathlib import Path

from .errors import StorageError, ValidationError
from .models import Asset

SCHEMA_VERSION = 1


def default_path() -> Path:
    env = os.environ.get("ASSETTRACK_FILE")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".assettrack" / "assets.json"


class Store:
    def __init__(self, path: Path | None = None, today: date | None = None) -> None:
        self.path = Path(path) if path else default_path()
        self.today = today

    def load(self) -> list[Asset]:
        if not self.path.exists():
            return []
        try:
            raw = self.path.read_text(encoding="utf-8")
        except OSError as exc:
            raise StorageError(f"could not read data file {self.path}: {exc}") from exc
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            # Never overwrite a corrupted file: surface a clear error, keep it intact.
            raise StorageError(
                f"data file {self.path} is corrupted (invalid JSON: {exc}). "
                "The file was left untouched; fix it manually or restore the .bak backup."
            ) from exc
        if not isinstance(payload, dict) or payload.get("version") != SCHEMA_VERSION:
            raise StorageError(f"data file {self.path} has an unsupported schema version")
        rows = payload.get("assets")
        if not isinstance(rows, list):
            raise StorageError(f"data file {self.path} is corrupted ('assets' must be a list)")
        assets: list[Asset] = []
        seen_ids: set[int] = set()
        seen_serials: set[str] = set()
        for row in rows:
            try:
                asset = Asset.from_dict(row, today=self.today)
            except ValidationError as exc:
                raise StorageError(
                    f"data file {self.path} contains an invalid asset: {exc}") from exc
            if asset.id is None:
                raise StorageError(f"data file {self.path} contains an asset without an id")
            if asset.id in seen_ids:
                raise StorageError(f"data file {self.path} contains duplicate id {asset.id}")
            seen_ids.add(asset.id)
            if asset.serial:
                key = asset.serial.upper()
                if key in seen_serials:
                    raise StorageError(
                        f"data file {self.path} contains duplicate serial {asset.serial!r}")
                seen_serials.add(key)
            assets.append(asset)
        return assets

    def save(self, assets: list[Asset]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": SCHEMA_VERSION, "assets": [a.to_dict() for a in assets]}
        text = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
        if self.path.exists():
            backup = self.path.with_suffix(self.path.suffix + ".bak")
            try:
                shutil.copy2(self.path, backup)
            except OSError as exc:
                raise StorageError(f"could not write backup {backup}: {exc}") from exc
        fd, tmp_name = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(text)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.path)
        except OSError as exc:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise StorageError(f"could not write data file {self.path}: {exc}") from exc
