"""Business logic: CRUD, filtered listing, search and all-or-nothing import."""

from __future__ import annotations

from datetime import date

from .errors import NotFoundError, ValidationError
from .models import Asset, resolve_today
from .stats import compute_stats
from .storage import Store


class Service:
    def __init__(self, store: Store, today: date | None = None) -> None:
        self.store = store
        self.today = today or resolve_today()
        # Keep storage validation aligned with the same pinned "today".
        self.store.today = self.today

    # -- helpers --------------------------------------------------------
    @staticmethod
    def _check_serial_unique(assets: list[Asset], serial: str, exclude_id=None) -> None:
        if not serial:
            return
        key = serial.upper()
        for asset in assets:
            if asset.id != exclude_id and asset.serial and asset.serial.upper() == key:
                raise ValidationError(
                    f"serial {serial!r} is already used by asset {asset.id} ({asset.name})")

    def _next_id(self, assets: list[Asset]) -> int:
        return max((a.id or 0 for a in assets), default=0) + 1

    # -- CRUD -----------------------------------------------------------
    def add(self, **fields) -> Asset:
        assets = self.store.load()
        fields.pop("id", None)
        asset = Asset(_today=self.today, **fields)
        self._check_serial_unique(assets, asset.serial)
        asset.id = self._next_id(assets)
        assets.append(asset)
        self.store.save(assets)
        return asset

    def get(self, asset_id: int) -> Asset:
        for asset in self.store.load():
            if asset.id == asset_id:
                return asset
        raise NotFoundError(f"no asset with id {asset_id}")

    def list_assets(self, category: str | None = None, room: str | None = None,
                    search: str | None = None, tag: str | None = None) -> list[Asset]:
        out = []
        for asset in self.store.load():
            if category and asset.category != category.strip().lower():
                continue
            if room and asset.room.lower() != room.strip().lower():
                continue
            if tag and tag.strip() not in asset.tags:
                continue
            if search and search.strip().lower() not in self._haystack(asset):
                continue
            out.append(asset)
        out.sort(key=lambda a: (a.name.lower(), a.id or 0))
        return out

    @staticmethod
    def _haystack(asset: Asset) -> str:
        return " ".join([
            asset.name, asset.category, asset.room, asset.brand, asset.model,
            asset.serial, asset.notes, " ".join(asset.tags),
        ]).lower()

    def search(self, query: str) -> list[Asset]:
        q = (query or "").strip()
        if not q:
            raise ValidationError("search query must not be empty")
        return self.list_assets(search=q)

    def update(self, asset_id: int, **fields) -> Asset:
        """Update fields; the merged asset is validated before anything is
        saved, so a failed update leaves the stored asset untouched."""
        assets = self.store.load()
        for idx, asset in enumerate(assets):
            if asset.id == asset_id:
                data = asset.to_dict()
                data.update({k: v for k, v in fields.items() if v is not None})
                data["id"] = asset.id
                updated = Asset.from_dict(data, today=self.today)
                self._check_serial_unique(assets, updated.serial, exclude_id=asset.id)
                assets[idx] = updated
                self.store.save(assets)
                return updated
        raise NotFoundError(f"no asset with id {asset_id}")

    def remove(self, asset_id: int) -> Asset:
        assets = self.store.load()
        for idx, asset in enumerate(assets):
            if asset.id == asset_id:
                removed = assets.pop(idx)
                self.store.save(assets)
                return removed
        raise NotFoundError(f"no asset with id {asset_id}")

    # -- stats & import ---------------------------------------------------
    def stats(self, assets: list[Asset] | None = None) -> dict:
        if assets is None:
            assets = self.store.load()
        return compute_stats(assets, self.today)

    def import_assets(self, rows) -> int:
        """All-or-nothing import of a JSON list of asset objects.

        Every row is validated first; duplicate ids or serial numbers —
        inside the file or against the existing store — abort the whole
        import and nothing is saved.
        """
        if not isinstance(rows, list):
            raise ValidationError("import payload must be a JSON list of assets")
        existing = self.store.load()
        existing_ids = {a.id for a in existing}
        existing_serials = {a.serial.upper() for a in existing if a.serial}
        batch_ids: set[int] = set()
        batch_serials: set[str] = set()
        new_assets: list[Asset] = []
        for row in rows:
            asset = Asset.from_dict(row, today=self.today)
            if asset.id is not None:
                if asset.id in existing_ids or asset.id in batch_ids:
                    raise ValidationError(f"import aborted: duplicate id {asset.id}")
                batch_ids.add(asset.id)
            if asset.serial:
                key = asset.serial.upper()
                if key in existing_serials or key in batch_serials:
                    raise ValidationError(
                        f"import aborted: duplicate serial {asset.serial!r}")
                batch_serials.add(key)
            new_assets.append(asset)
        next_id = self._next_id(existing)
        used_ids = existing_ids | batch_ids
        for asset in new_assets:
            if asset.id is None:
                while next_id in used_ids:
                    next_id += 1
                asset.id = next_id
                used_ids.add(next_id)
                next_id += 1
        self.store.save(existing + new_assets)
        return len(new_assets)
