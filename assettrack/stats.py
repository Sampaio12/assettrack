"""Aggregate statistics over a set of assets (Decimal-exact)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from .models import Asset, CENT

ZERO = Decimal("0.00")


def _money(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def _bucket() -> dict:
    return {"count": 0, "purchase_value": ZERO,
            "current_value": ZERO, "replacement_value": ZERO}


def _accumulate(bucket: dict, asset: Asset, today: date) -> None:
    bucket["count"] += 1
    bucket["purchase_value"] += asset.purchase_price
    bucket["current_value"] += asset.current_value(today)
    bucket["replacement_value"] += asset.effective_replacement_value


def compute_stats(assets: list[Asset], today: date) -> dict:
    """Return totals, per-category/room breakdowns and warranty counts."""
    by_category: dict[str, dict] = {}
    by_room: dict[str, dict] = {}
    total_purchase = ZERO
    total_current = ZERO
    total_replacement = ZERO
    warranty_active = 0
    warranty_expired = 0
    for asset in assets:
        total_purchase += asset.purchase_price
        total_current += asset.current_value(today)
        total_replacement += asset.effective_replacement_value
        _accumulate(by_category.setdefault(asset.category, _bucket()), asset, today)
        room_key = asset.room or "(no room)"
        _accumulate(by_room.setdefault(room_key, _bucket()), asset, today)
        if asset.warranty_active(today):
            warranty_active += 1
        else:
            warranty_expired += 1

    def finish(buckets: dict[str, dict]) -> dict:
        return {
            key: {"count": b["count"],
                  "purchase_value": _money(b["purchase_value"]),
                  "current_value": _money(b["current_value"]),
                  "replacement_value": _money(b["replacement_value"])}
            for key, b in sorted(buckets.items())
        }

    ranked = sorted(assets, key=lambda a: (-a.current_value(today), a.name.lower(), a.id or 0))
    top_assets = [
        {"id": a.id, "name": a.name, "category": a.category,
         "purchase_price": _money(a.purchase_price),
         "current_value": _money(a.current_value(today)),
         "replacement_value": _money(a.effective_replacement_value)}
        for a in ranked[:5]
    ]
    return {
        "total_count": len(assets),
        "total_purchase_value": _money(total_purchase),
        "total_current_value": _money(total_current),
        "total_replacement_value": _money(total_replacement),
        "by_category": finish(by_category),
        "by_room": finish(by_room),
        "warranty_active": warranty_active,
        "warranty_expired": warranty_expired,
        "top_assets": top_assets,
        "today": today.isoformat(),
    }
