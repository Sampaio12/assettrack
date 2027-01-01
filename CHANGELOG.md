# Changelog

All notable changes to AssetTrack are documented here.
Format follows Keep a Changelog; versions follow Semantic Versioning.

## [1.0.0] - 2026-12-31

### Added
- Asset inventory with name, category, room, brand, model, serial number,
  purchase date/price (Decimal-exact), currency, warranty months,
  replacement value, notes and tags.
- Warranty computation (`purchase_date + warranty_months`, month-end safe)
  with active/expired status everywhere.
- Deterministic straight-line depreciation by category (whole calendar
  months, 90% loss cap) and replacement-value totals for insurance records.
- Statistics: totals, breakdowns by category and room, warranty counts,
  top assets by current value.
- Atomic JSON storage with `.bak` backup and corruption guard;
  `ASSETTRACK_FILE` and `ASSETTRACK_TODAY` environment variables.
- Case-insensitive serial-number uniqueness on add, update, import and load.
- Exporters: JSON, CSV (formula-injection neutralized), Markdown and HTML
  (fully escaped).
- All-or-nothing JSON import with duplicate id/serial rejection.
- CLI commands: add, list, show, update, remove, search, stats, export,
  import, demo (temporary store, never touches user data) and version.
- 95-test unittest suite and a generated TESTES.md matrix.
