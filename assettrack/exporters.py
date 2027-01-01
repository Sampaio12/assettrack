"""Exporters: JSON, CSV (formula-injection safe), Markdown and HTML (escaped)."""

from __future__ import annotations

import csv
import html
import io
import json
from datetime import date

from .models import Asset

FIELDS = ["id", "name", "category", "room", "brand", "model", "serial",
          "purchase_date", "purchase_price", "currency", "warranty_months",
          "warranty_until", "warranty_status", "current_value",
          "replacement_value", "tags", "notes"]


def _row(asset: Asset, today: date) -> dict:
    return {
        "id": asset.id,
        "name": asset.name,
        "category": asset.category,
        "room": asset.room,
        "brand": asset.brand,
        "model": asset.model,
        "serial": asset.serial,
        "purchase_date": asset.purchase_date,
        "purchase_price": str(asset.purchase_price),
        "currency": asset.currency,
        "warranty_months": asset.warranty_months,
        "warranty_until": asset.warranty_until.isoformat(),
        "warranty_status": "active" if asset.warranty_active(today) else "expired",
        "current_value": str(asset.current_value(today)),
        "replacement_value": str(asset.effective_replacement_value),
        "tags": "; ".join(asset.tags),
        "notes": asset.notes,
    }


def _neutralize_formula(value: str) -> str:
    """Prefix spreadsheet formula starters so exports cannot inject formulas."""
    if value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def to_json(assets: list[Asset], today: date) -> str:
    return json.dumps([_row(a, today) for a in assets], indent=2, ensure_ascii=False) + "\n"


def to_csv(assets: list[Asset], today: date) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=FIELDS)
    writer.writeheader()
    for asset in assets:
        row = _row(asset, today)
        writer.writerow({k: _neutralize_formula(str(v)) for k, v in row.items()})
    return buf.getvalue()


def to_markdown(assets: list[Asset], today: date) -> str:
    lines = [
        "# AssetTrack export",
        "",
        f"Generated for {today.isoformat()} — {len(assets)} asset(s).",
        "",
        "| Name | Category | Room | Purchased | Price | Warranty until | Status | Current value |",
        "|---|---|---|---|---:|---|---|---:|",
    ]
    for asset in assets:
        row = _row(asset, today)

        def esc(text: str) -> str:
            return text.replace("|", "\\|")

        lines.append(
            f"| {esc(str(row['name']))} | {esc(str(row['category']))} "
            f"| {esc(str(row['room']))} | {row['purchase_date']} | {row['purchase_price']} "
            f"| {row['warranty_until']} | {row['warranty_status']} | {row['current_value']} |"
        )
    return "\n".join(lines) + "\n"


def to_html(assets: list[Asset], today: date) -> str:
    rows = []
    for asset in assets:
        row = _row(asset, today)
        cells = "".join(f"<td>{html.escape(str(row[k]))}</td>" for k in
                        ["name", "category", "room", "purchase_date", "purchase_price",
                         "warranty_until", "warranty_status", "current_value"])
        rows.append(f"    <tr>{cells}</tr>")
    body = "\n".join(rows)
    return (
        "<!DOCTYPE html>\n<html lang=\"en\">\n<head><meta charset=\"utf-8\">"
        "<title>AssetTrack export</title></head>\n<body>\n"
        f"<h1>AssetTrack export — {html.escape(today.isoformat())}</h1>\n"
        f"<p>{len(assets)} asset(s)</p>\n<table>\n  <thead><tr><th>Name</th><th>Category</th>"
        "<th>Room</th><th>Purchased</th><th>Price</th><th>Warranty until</th><th>Status</th>"
        "<th>Current value</th></tr></thead>\n"
        f"  <tbody>\n{body}\n  </tbody>\n</table>\n</body>\n</html>\n"
    )
