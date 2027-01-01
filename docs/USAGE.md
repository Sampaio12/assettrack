# AssetTrack — Usage Guide

This guide walks through a complete inventory workflow. All examples use
`ASSETTRACK_TODAY=2026-12-31` so the computed values match the captured demo
in `docs/demo-output.txt`; in normal use, omit it and AssetTrack uses the
real date.

## 1. Start from the sample data

```bash
export ASSETTRACK_FILE=~/.assettrack/assets.json   # optional; this is the default
assettrack import examples/sample-assets.json
# imported 5 asset(s)
assettrack list
```

Or explore without touching any data file:

```bash
assettrack demo
```

`demo` always runs against a temporary store that is deleted afterwards.

## 2. Add assets

Required: name, `--category`, `--purchase-date`, `--price`. Everything else
is optional; `--warranty-months` defaults to 12 and `--currency` to BRL.

```bash
assettrack add "Washing machine" --category appliances --room "Laundry" \
  --brand Samsung --model "WD11M" --serial WM-2026-014 \
  --purchase-date 2026-05-20 --price 2899.90 --warranty-months 24 \
  --tags home,essential --notes "Extended warranty receipt in the drawer"
```

Rules enforced on every add:

- `purchase_date` must be a real `YYYY-MM-DD` date, not in the future.
- `price` is a plain decimal (`2899.90`); scientific notation, NaN and
  infinity are rejected. Negative values are rejected.
- `serial`, when present, must be unique across the inventory
  (case-insensitive).
- `warranty_months` is an integer from 0 to 600.
- `replacement_value` defaults to the purchase price when omitted.

## 3. Find and inspect

```bash
assettrack list --category electronics
assettrack list --room Office --tag work
assettrack search "dell"          # name, brand, model, serial, room, notes, tags
assettrack show 1                 # full JSON with computed fields
```

`show` adds `warranty_until`, `warranty_active`, `current_value` and
`effective_replacement_value` to the stored record.

## 4. Update and remove

```bash
assettrack update 1 --room "Home Office" --warranty-months 36
assettrack update 1 --serial ""   # clear a serial number
assettrack remove 4
```

Updates validate the fully merged asset before saving: if the new data is
invalid or the serial collides with another asset, the stored asset is left
exactly as it was.

## 5. Statistics for insurance

```bash
assettrack stats
```

The key figure for a policy is **total replacement value**: what it would
cost to replace everything today. **Total current value** applies the
straight-line depreciation model (see the README's "Depreciation model"
section) and is the number most insurers start from.

## 6. Export and share

```bash
assettrack export --format html --out inventory.html   # readable report
assettrack export --format csv  --out inventory.csv    # spreadsheet-safe
assettrack export --format md                          # Markdown table
assettrack export --format json                        # machine-readable
```

Exports include computed warranty and current-value columns. CSV cells that
start with `=`, `+`, `-` or `@` are prefixed with `'` so a spreadsheet cannot
execute them as formulas; HTML output escapes all user data.

## 7. Import and backup

```bash
assettrack import more-assets.json
```

The import file is a JSON list of asset objects (see
`examples/sample-assets.json`). Import is all-or-nothing: duplicate ids,
duplicate serials (inside the file or against the store) or any invalid row
abort the import and change nothing. Assets without an `id` receive the next
free ids automatically.

Your data file gets a `.bak` sibling on every save (the previous state).
Back up both files together with your regular backups. If the main file is
ever corrupted, AssetTrack refuses to load it and leaves it untouched —
restore the `.bak` file over it to recover the previous state.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Domain or storage error (validation, not found, corrupted file, unreadable import) |
| 2 | Usage error (missing/invalid command-line arguments, reported by argparse) |
