# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x | Yes |

## Reporting a vulnerability

Open a private report through the repository's security advisory flow, or
contact the maintainer (Marcelo Sampaio Rego) directly. Please do not open a
public issue for a vulnerability until a fix is available.

## Security properties of this project

- **Local-first by design:** all data lives in one JSON file on the user's
  machine (`ASSETTRACK_FILE` or `~/.assettrack/assets.json`). There is no
  network access, account system or telemetry.
- **No secrets:** AssetTrack stores inventory data only. Never put passwords,
  PINs or safe combinations in notes or any other field.
- **Safe storage:** writes are atomic (temp file + rename + fsync) with a
  `.bak` backup; a corrupted data file is reported and left untouched, never
  silently overwritten.
- **Safe exports:** CSV output neutralizes spreadsheet formula injection
  (leading `=`, `+`, `-`, `@` are prefixed), HTML output escapes all user
  data, and Markdown output escapes table pipes.
- **Strict input validation:** dates, money (no NaN/infinity/scientific
  notation), warranty ranges, currency codes and serial uniqueness are all
  validated before anything is persisted; imports are all-or-nothing.
