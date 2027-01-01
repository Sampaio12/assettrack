# Contributing to AssetTrack

Thanks for your interest in improving AssetTrack.

## Ground rules

- **Zero dependencies.** Only the Python 3.11+ standard library.
- **Money is Decimal.** Never introduce float arithmetic for prices or values.
- **Determinism.** Anything that depends on "today" must accept an explicit
  date or the `ASSETTRACK_TODAY` override so tests are reproducible.
- **Safety first.** Exports must stay injection-safe (CSV formula starters
  neutralized, HTML escaped, Markdown pipes escaped) and storage must stay
  atomic with the corruption guard intact.

## Workflow

1. Fork and create a feature branch.
2. Make your change with tests: every behavior change needs a test in
   `tests/test_assettrack.py`.
3. Run the full suite and make sure it passes:

   ```bash
   python3 -m unittest discover -s tests
   ```

4. Regenerate `TESTES.md` if you added or renamed tests.
5. Open a pull request describing the change and its test evidence.

## Style

- Follow the existing module layout (`models`, `storage`, `service`,
  `stats`, `exporters`, `cli`, `errors`).
- Keep validation in `models.py`; the service layer orchestrates, the CLI
  only parses and prints.
- User-facing errors go through the exception hierarchy in `errors.py` so
  the CLI can map them to exit code 1.
