"""Command-line interface for AssetTrack.

Exit codes: 0 = success, 1 = domain/storage error, 2 = argparse usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

from . import __version__
from .errors import AssetTrackError
from .exporters import to_csv, to_html, to_json, to_markdown
from .models import Asset, resolve_today
from .service import Service
from .storage import Store, default_path

DEMO_ASSETS = [
    {"name": "Notebook Dell XPS 13", "category": "electronics", "room": "Office",
     "brand": "Dell", "model": "XPS 13 9310", "serial": "NB-2024-001",
     "purchase_date": "2024-06-15", "purchase_price": "7500.00",
     "warranty_months": 24, "tags": ["work", "essential"],
     "notes": "Main work laptop"},
    {"name": "Sofa 3-seater", "category": "furniture", "room": "Living Room",
     "brand": "CasaDesign", "model": "Comfort 3S",
     "purchase_date": "2023-03-10", "purchase_price": "3200.00",
     "warranty_months": 12, "tags": ["home"]},
    {"name": "Refrigerator Frost Free", "category": "appliances", "room": "Kitchen",
     "brand": "Brastemp", "model": "Frost Free 375L", "serial": "FR-8891",
     "purchase_date": "2022-11-20", "purchase_price": "4200.00",
     "warranty_months": 12, "replacement_value": "5100.00", "tags": ["home", "essential"]},
    {"name": "Cordless drill", "category": "tools", "room": "Garage",
     "brand": "Bosch", "model": "GSR 120-LI", "serial": "DR-5520",
     "purchase_date": "2025-01-05", "purchase_price": "650.00",
     "warranty_months": 12, "tags": ["diy"]},
    {"name": "Smartphone iPhone 13", "category": "electronics", "room": "Office",
     "brand": "Apple", "model": "iPhone 13", "serial": "PH-2025-777",
     "purchase_date": "2026-03-01", "purchase_price": "3800.00",
     "warranty_months": 12, "tags": ["work"]},
]


def _fmt(asset: Asset, today) -> str:
    status = "active" if asset.warranty_active(today) else "expired"
    return (f"{asset.id:>3}  {asset.name:<26} {asset.category:<12} {asset.room:<12} "
            f"{asset.purchase_date}  {asset.currency} {asset.purchase_price:>9}  "
            f"warranty {asset.warranty_until.isoformat()} ({status})  "
            f"now {asset.currency} {asset.current_value(today):>9}")


def _print_stats(stats: dict) -> None:
    print(f"assets: {stats['total_count']}")
    print(f"total purchase value:    {stats['total_purchase_value']}")
    print(f"total current value:     {stats['total_current_value']}")
    print(f"total replacement value: {stats['total_replacement_value']}")
    print(f"warranty active: {stats['warranty_active']}  "
          f"expired: {stats['warranty_expired']}")
    print("by category:")
    for name, bucket in stats["by_category"].items():
        print(f"  {name:<14} {bucket['count']:>3} asset(s)  "
              f"purchase {bucket['purchase_value']:>10}  current {bucket['current_value']:>10}")
    print("by room:")
    for name, bucket in stats["by_room"].items():
        print(f"  {name:<14} {bucket['count']:>3} asset(s)  "
              f"purchase {bucket['purchase_value']:>10}  current {bucket['current_value']:>10}")
    print("top assets by current value:")
    for entry in stats["top_assets"]:
        print(f"  {entry['id']:>3}  {entry['name']:<26} current {entry['current_value']:>10}")


def _json_default(obj):
    if isinstance(obj, Decimal):
        return str(obj)
    raise TypeError(f"not serializable: {type(obj)!r}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="assettrack",
        description="Local-first asset inventory tracker for insurance and "
                    "warranty records (home and small business).")
    p.add_argument("--version", action="version", version=f"assettrack {__version__}")
    p.add_argument("--file", help="data file path (default: ASSETTRACK_FILE or ~/.assettrack/assets.json)")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("add", help="add an asset")
    a.add_argument("name")
    a.add_argument("--category", required=True, help="e.g. electronics, furniture, appliances, tools, other")
    a.add_argument("--purchase-date", required=True, help="purchase date YYYY-MM-DD")
    a.add_argument("--price", required=True, help="purchase price, plain decimal e.g. 1299.90")
    a.add_argument("--room", default="")
    a.add_argument("--brand", default="")
    a.add_argument("--model", default="")
    a.add_argument("--serial", default="")
    a.add_argument("--currency", default="BRL")
    a.add_argument("--warranty-months", type=int, default=12)
    a.add_argument("--replacement-value", help="replacement value (defaults to purchase price)")
    a.add_argument("--notes", default="")
    a.add_argument("--tags", default="", help="comma-separated tags")

    l = sub.add_parser("list", help="list assets")
    l.add_argument("--category")
    l.add_argument("--room")
    l.add_argument("--tag")
    l.add_argument("--search")

    s = sub.add_parser("show", help="show one asset as JSON")
    s.add_argument("id", type=int)

    u = sub.add_parser("update", help="update an asset (validated before saving)")
    u.add_argument("id", type=int)
    u.add_argument("--name")
    u.add_argument("--category")
    u.add_argument("--room")
    u.add_argument("--brand")
    u.add_argument("--model")
    u.add_argument("--serial", help="new serial (empty string clears it)")
    u.add_argument("--purchase-date")
    u.add_argument("--price")
    u.add_argument("--currency")
    u.add_argument("--warranty-months", type=int)
    u.add_argument("--replacement-value")
    u.add_argument("--notes")
    u.add_argument("--tags", help="comma-separated tags (replaces existing)")

    r = sub.add_parser("remove", help="remove an asset")
    r.add_argument("id", type=int)

    f = sub.add_parser("search", help="search name, brand, model, serial, room, notes and tags")
    f.add_argument("query")

    sub.add_parser("stats", help="print inventory statistics")
    sub.add_parser("demo", help="run a self-contained demo on a temporary store "
                                "(your real data file is never touched)")
    sub.add_parser("version", help="print the version")

    e = sub.add_parser("export", help="export assets")
    e.add_argument("--format", choices=["json", "csv", "md", "html"], default="json")
    e.add_argument("--out", help="write to this file instead of stdout")

    im = sub.add_parser("import", help="import assets from a JSON list file (all-or-nothing)")
    im.add_argument("path")
    return p


def _run_demo(today) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        store = Store(Path(tmp) / "demo-assets.json", today=today)
        svc = Service(store, today=today)
        count = svc.import_assets(DEMO_ASSETS)
        print(f"demo store (temporary, your data file was not touched): "
              f"{count} sample asset(s), today = {today.isoformat()}")
        print()
        for asset in svc.list_assets():
            print(_fmt(asset, today))
        print()
        _print_stats(svc.stats())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        today = resolve_today()
        if args.command == "version":
            print(f"assettrack {__version__}")
            return 0
        if args.command == "demo":
            return _run_demo(today)
        store = Store(Path(args.file) if args.file else default_path(), today=today)
        svc = Service(store, today=today)

        if args.command == "add":
            asset = svc.add(
                name=args.name, category=args.category, room=args.room,
                brand=args.brand, model=args.model, serial=args.serial,
                purchase_date=args.purchase_date, purchase_price=args.price,
                currency=args.currency, warranty_months=args.warranty_months,
                notes=args.notes, tags=args.tags,
                replacement_value=args.replacement_value)
            print(f"added {_fmt(asset, today)}")
        elif args.command == "list":
            assets = svc.list_assets(category=args.category, room=args.room,
                                     tag=args.tag, search=args.search)
            if not assets:
                print("no assets")
            for asset in assets:
                print(_fmt(asset, today))
        elif args.command == "show":
            asset = svc.get(args.id)
            data = asset.to_dict()
            data["warranty_until"] = asset.warranty_until.isoformat()
            data["warranty_active"] = asset.warranty_active(today)
            data["current_value"] = str(asset.current_value(today))
            data["effective_replacement_value"] = str(asset.effective_replacement_value)
            print(json.dumps(data, indent=2, ensure_ascii=False))
        elif args.command == "update":
            fields = {"name": args.name, "category": args.category, "room": args.room,
                      "brand": args.brand, "model": args.model, "serial": args.serial,
                      "purchase_date": args.purchase_date, "purchase_price": args.price,
                      "currency": args.currency, "warranty_months": args.warranty_months,
                      "replacement_value": args.replacement_value, "notes": args.notes,
                      "tags": args.tags}
            asset = svc.update(args.id, **fields)
            print(f"updated {_fmt(asset, today)}")
        elif args.command == "remove":
            asset = svc.remove(args.id)
            print(f"removed {asset.id}  {asset.name}")
        elif args.command == "search":
            assets = svc.search(args.query)
            if not assets:
                print("no matches")
            for asset in assets:
                print(_fmt(asset, today))
        elif args.command == "stats":
            _print_stats(svc.stats())
        elif args.command == "export":
            assets = svc.list_assets()
            render = {"json": to_json, "csv": to_csv, "md": to_markdown,
                      "html": to_html}[args.format]
            text = render(assets, today)
            if args.out:
                Path(args.out).write_text(text, encoding="utf-8")
                print(f"exported {len(assets)} asset(s) to {args.out}")
            else:
                sys.stdout.write(text)
        elif args.command == "import":
            raw = Path(args.path).read_text(encoding="utf-8")
            try:
                rows = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise AssetTrackError(f"import file is not valid JSON: {exc}") from exc
            count = svc.import_assets(rows)
            print(f"imported {count} asset(s)")
        return 0
    except AssetTrackError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
