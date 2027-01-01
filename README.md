# AssetTrack

![AssetTrack demo](assets/demo.svg)

**Know what you own, what it is worth today, and what it would cost to replace.**
AssetTrack is a local-first command-line inventory for homes and small businesses:
every asset with its purchase date and price, serial number, warranty end date,
depreciated current value and replacement value — exactly the record an insurance
claim or a warranty call asks for. One JSON file on your own machine. No account,
no cloud, no telemetry, zero dependencies.

Version **1.0.0** · Python 3.11+ · MIT License · Author: Marcelo Sampaio Rego

## Why

When a notebook dies, the insurer asks: *when did you buy it, what did you pay,
what is the serial number, is it still under warranty, what would a replacement
cost?* Most people answer from memory and lose money. Spreadsheets rot, photos of
receipts scatter. AssetTrack keeps one honest, searchable inventory and computes
the numbers for you: warranty status per asset, straight-line depreciated value,
and the total replacement value of everything you own — the figure an insurance
policy should actually cover.

## Features

- **Complete asset record** — name, category, room, brand, model, serial number,
  purchase date, purchase price (exact `Decimal` money), currency, warranty
  months, replacement value, notes and tags.
- **Warranty tracking** — `warranty_until = purchase_date + warranty_months`
  (calendar months, month-end safe), with active/expired status on every listing.
- **Deterministic depreciation** — straight-line by category (electronics 20%/yr,
  appliances 15%/yr, tools 12%/yr, furniture and others 10%/yr), age in whole
  calendar months, loss capped at 90%. Same data + same "today" = same value,
  always — pin "today" with `ASSETTRACK_TODAY` for reproducible reports.
- **Statistics** — totals for purchase, current and replacement value, breakdowns
  by category and by room, warranty active/expired counts, top assets by value.
- **Serial protection** — serial numbers are unique (case-insensitive) across the
  inventory; duplicates are rejected on add, update, import and load.
- **Safe storage** — atomic writes (temp file + rename + fsync), a `.bak` backup
  of the previous state on every save, and a corruption guard that refuses to
  load a broken file **without overwriting it**.
- **Safe exports** — JSON, CSV (spreadsheet formula injection neutralized),
  Markdown (pipe-escaped) and HTML (fully escaped).
- **All-or-nothing import** — one invalid row, duplicate id or duplicate serial
  aborts the whole import; nothing is half-imported.
- **Strict validation** — real calendar dates only (2025-02-29 is rejected,
  2024-02-29 is accepted), no future purchase dates, no negative/NaN/infinite or
  scientific-notation money, warranty 0–600 months, 3-letter currency codes.

## Install

```bash
pip install .
# or, for development:
pip install -e .
```

No third-party dependencies — Python standard library only (Python 3.11+).

## Quick start

```bash
assettrack add "Notebook Dell XPS 13" --category electronics \
  --purchase-date 2024-06-15 --price 7500.00 --room Office \
  --brand Dell --model "XPS 13 9310" --serial NB-2024-001 --warranty-months 24
assettrack add "Refrigerator Frost Free" --category appliances \
  --purchase-date 2022-11-20 --price 4200.00 --room Kitchen \
  --serial FR-8891 --replacement-value 5100.00
assettrack list
assettrack stats
assettrack demo   # self-contained demo on a temporary store; your data is untouched
```

Real output (demo data from `examples/sample-assets.json`, with
`ASSETTRACK_TODAY=2026-12-31`; full capture in `docs/demo-output.txt`):

```text
$ assettrack list
  4  Cordless drill             tools        Garage       2025-01-05  BRL    650.00  warranty 2026-01-05 (expired)  now BRL    500.50
  1  Notebook Dell XPS 13       electronics  Office       2024-06-15  BRL   7500.00  warranty 2026-06-15 (expired)  now BRL   3750.00
  3  Refrigerator Frost Free    appliances   Kitchen      2022-11-20  BRL   4200.00  warranty 2023-11-20 (expired)  now BRL   1627.50
  5  Smartphone iPhone 13       electronics  Office       2026-03-01  BRL   3800.00  warranty 2027-03-01 (active)   now BRL   3230.00
  2  Sofa 3-seater              furniture    Living Room  2023-03-10  BRL   3200.00  warranty 2024-03-10 (expired)  now BRL   2000.00

$ assettrack stats
assets: 5
total purchase value:    19350.00
total current value:     11108.00
total replacement value: 20250.00
warranty active: 1  expired: 4
```

## Commands

| Command | What it does |
|---|---|
| `add NAME --category C --purchase-date DATE --price X [--room R] [--brand B] [--model M] [--serial S] [--currency BRL] [--warranty-months N] [--replacement-value X] [--notes N] [--tags a,b]` | Add an asset (id assigned automatically) |
| `list [--category C] [--room R] [--tag T] [--search TEXT]` | List assets with optional filters |
| `show ID` | Full JSON detail of one asset, with computed `warranty_until`, `warranty_active`, `current_value` |
| `update ID [--name ...] [--price ...] ...` | Update fields (merged asset validated before saving; failures change nothing) |
| `remove ID` | Delete an asset |
| `search QUERY` | Search name, category, room, brand, model, serial, notes and tags (case-insensitive) |
| `stats` | Totals, breakdowns by category/room, warranty counts, top assets |
| `export [--format json\|csv\|md\|html] [--out FILE]` | Export the inventory |
| `import FILE` | Import a JSON list of assets, all-or-nothing |
| `demo` | Seed sample data in a temporary store and print list + stats (never touches your file) |
| `version` / `--version` | Print the version |

Global option: `--file PATH` chooses the data file. Exit codes: **0** success,
**1** domain/storage error, **2** usage error (argparse).

## Configuration

| Variable | Meaning |
|---|---|
| `ASSETTRACK_FILE` | Data file path (default `~/.assettrack/assets.json`) |
| `ASSETTRACK_TODAY` | Pin "today" as `YYYY-MM-DD` (demos, reports, tests) |

See `examples/config.example.env`. A worked usage guide is in
[docs/USAGE.md](docs/USAGE.md).

## Depreciation model

Current value = purchase price × (1 − rate × whole months of age / 12), with the
loss fraction capped at 0.90 (an asset never drops below 10% of its purchase
price in this model). Rates: electronics 0.20, appliances 0.15, tools 0.12,
furniture 0.10, other/unknown categories 0.10 per year. Money is `Decimal`,
quantized to cents with `ROUND_HALF_UP`. This is a bookkeeping estimate for
insurance and planning — not a market appraisal.

## Project structure

```text
assettrack/
  models.py     Asset dataclass, strict validation, warranty + depreciation math
  storage.py    Atomic JSON store, .bak backup, corruption guard
  service.py    CRUD, filtered listing, search, all-or-nothing import
  stats.py      Decimal-exact aggregates (totals, by category/room, top assets)
  exporters.py  JSON / CSV / Markdown / HTML exporters (injection-safe)
  cli.py        argparse CLI, documented exit codes, self-contained demo
  errors.py     Domain exception hierarchy
tests/
  test_assettrack.py    95 tests (unittest, stdlib only)
examples/               Sample assets (5) + config example
docs/                   Usage guide + real captured demo output
assets/demo.svg         Terminal-style banner rendered from the real demo
TESTES.md               Full test matrix generated from the actual test run
```

## Tests

```bash
python3 -m unittest discover -s tests
# Ran 95 tests — OK
```

The full matrix is in [TESTES.md](TESTES.md). Known limitations: single-user
store (no multi-process file locking), one currency per asset with totals summed
per stored currency values as entered (mixed-currency inventories are summed
as-is — keep one currency per file for meaningful totals), and depreciation is a
straight-line estimate, not a market valuation.

## Contributing

Issues and pull requests are welcome. Please keep the zero-dependency rule, add a
test for every behavior change, and regenerate `TESTES.md` when you add a test.
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Marcelo Sampaio Rego.

---

**Em português:** veja [README.pt-BR.md](README.pt-BR.md).
