"""Comprehensive unittest suite for AssetTrack (stdlib only)."""

import csv
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from assettrack import __version__
from assettrack.cli import main
from assettrack.errors import NotFoundError, StorageError, ValidationError
from assettrack.exporters import to_csv, to_html, to_json, to_markdown
from assettrack.models import (Asset, add_months, resolve_today,
                               validate_money, whole_months_between)
from assettrack.service import Service
from assettrack.stats import compute_stats
from assettrack.storage import Store

TODAY = date(2026, 12, 31)


def make_asset(**overrides):
    fields = {"name": "Notebook", "category": "electronics",
              "purchase_date": "2025-01-15", "purchase_price": "2000.00",
              "_today": TODAY}
    fields.update(overrides)
    return Asset(**fields)


class ServiceCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "assets.json"
        self.svc = Service(Store(self.path, today=TODAY), today=TODAY)

    def add(self, **overrides):
        fields = {"name": "Notebook", "category": "electronics",
                  "purchase_date": "2025-01-15", "purchase_price": "2000.00"}
        fields.update(overrides)
        return self.svc.add(**fields)


class TestModels(unittest.TestCase):
    def test_valid_asset_defaults(self):
        a = make_asset()
        self.assertEqual(a.currency, "BRL")
        self.assertEqual(a.warranty_months, 12)
        self.assertEqual(a.purchase_price, Decimal("2000.00"))
        self.assertIsNone(a.id)

    def test_empty_name_rejected(self):
        with self.assertRaises(ValidationError):
            make_asset(name="   ")

    def test_empty_category_rejected(self):
        with self.assertRaises(ValidationError):
            make_asset(category="")

    def test_category_normalized_lowercase(self):
        self.assertEqual(make_asset(category="Electronics").category, "electronics")

    def test_impossible_date_rejected(self):
        with self.assertRaises(ValidationError):
            make_asset(purchase_date="2025-02-29")

    def test_leap_date_accepted(self):
        self.assertEqual(make_asset(purchase_date="2024-02-29").purchase_date, "2024-02-29")

    def test_bad_date_format_rejected(self):
        with self.assertRaises(ValidationError):
            make_asset(purchase_date="15/01/2025")

    def test_future_purchase_rejected(self):
        with self.assertRaises(ValidationError):
            make_asset(purchase_date="2027-01-01")

    def test_purchase_today_accepted(self):
        self.assertEqual(make_asset(purchase_date="2026-12-31").purchase_date, "2026-12-31")

    def test_negative_price_rejected(self):
        with self.assertRaises(ValidationError):
            make_asset(purchase_price="-1.00")

    def test_zero_price_accepted(self):
        self.assertEqual(make_asset(purchase_price="0").purchase_price, Decimal("0.00"))

    def test_price_quantized_half_up(self):
        self.assertEqual(make_asset(purchase_price="10.005").purchase_price, Decimal("10.01"))

    def test_money_rejects_nan_string(self):
        with self.assertRaises(ValidationError):
            validate_money("NaN", "purchase_price")

    def test_money_rejects_infinity_string(self):
        with self.assertRaises(ValidationError):
            validate_money("inf", "purchase_price")

    def test_money_rejects_scientific_notation(self):
        with self.assertRaises(ValidationError):
            validate_money("1e3", "purchase_price")

    def test_money_rejects_bool(self):
        with self.assertRaises(ValidationError):
            validate_money(True, "purchase_price")

    def test_money_rejects_float_nan(self):
        with self.assertRaises(ValidationError):
            validate_money(float("nan"), "purchase_price")

    def test_money_accepts_int_and_float(self):
        self.assertEqual(validate_money(42, "x"), Decimal("42.00"))
        self.assertEqual(validate_money(19.9, "x"), Decimal("19.90"))

    def test_currency_lowercase_normalized(self):
        self.assertEqual(make_asset(currency="usd").currency, "USD")

    def test_currency_invalid_rejected(self):
        for bad in ("BR", "BRLX", "B1L", ""):
            with self.assertRaises(ValidationError):
                make_asset(currency=bad)

    def test_warranty_bounds(self):
        self.assertEqual(make_asset(warranty_months=0).warranty_months, 0)
        self.assertEqual(make_asset(warranty_months=600).warranty_months, 600)
        with self.assertRaises(ValidationError):
            make_asset(warranty_months=601)
        with self.assertRaises(ValidationError):
            make_asset(warranty_months=-1)

    def test_warranty_bool_rejected(self):
        with self.assertRaises(ValidationError):
            make_asset(warranty_months=True)

    def test_tags_deduped_and_cleaned(self):
        a = make_asset(tags=[" work ", "work", "", "home"])
        self.assertEqual(a.tags, ["work", "home"])

    def test_tags_from_comma_string(self):
        self.assertEqual(make_asset(tags="a, b ,c").tags, ["a", "b", "c"])

    def test_unknown_field_rejected(self):
        with self.assertRaises(ValidationError):
            Asset.from_dict({"name": "X", "category": "tools",
                             "purchase_date": "2025-01-01", "purchase_price": "1.00",
                             "bogus": 1}, today=TODAY)

    def test_missing_required_field_rejected(self):
        with self.assertRaises(ValidationError):
            Asset.from_dict({"name": "X"}, today=TODAY)

    def test_roundtrip_dict(self):
        a = make_asset(id=7, serial="SN-1", tags=["x"], replacement_value="2500.00")
        b = Asset.from_dict(a.to_dict(), today=TODAY)
        self.assertEqual(b.to_dict(), a.to_dict())

    def test_replacement_defaults_to_purchase(self):
        self.assertEqual(make_asset().effective_replacement_value, Decimal("2000.00"))

    def test_negative_replacement_rejected(self):
        with self.assertRaises(ValidationError):
            make_asset(replacement_value="-5")


class TestWarrantyAndDepreciation(unittest.TestCase):
    def test_add_months_clamps_month_end(self):
        self.assertEqual(add_months(date(2025, 1, 31), 1), date(2025, 2, 28))
        self.assertEqual(add_months(date(2024, 1, 31), 1), date(2024, 2, 29))

    def test_add_months_year_rollover(self):
        self.assertEqual(add_months(date(2025, 11, 15), 3), date(2026, 2, 15))

    def test_warranty_until(self):
        a = make_asset(purchase_date="2025-01-15", warranty_months=24)
        self.assertEqual(a.warranty_until, date(2027, 1, 15))

    def test_warranty_active_and_expired(self):
        active = make_asset(purchase_date="2026-06-01", warranty_months=12)
        expired = make_asset(purchase_date="2024-06-01", warranty_months=12)
        self.assertTrue(active.warranty_active(TODAY))
        self.assertFalse(expired.warranty_active(TODAY))

    def test_warranty_zero_months_expires_on_purchase_day(self):
        a = make_asset(purchase_date="2025-01-15", warranty_months=0)
        self.assertEqual(a.warranty_until, date(2025, 1, 15))
        self.assertTrue(a.warranty_active(date(2025, 1, 15)))
        self.assertFalse(a.warranty_active(date(2025, 1, 16)))

    def test_whole_months_partial_month_not_counted(self):
        self.assertEqual(whole_months_between(date(2025, 1, 15), date(2025, 2, 14)), 0)
        self.assertEqual(whole_months_between(date(2025, 1, 15), date(2025, 2, 15)), 1)

    def test_depreciation_new_asset_full_value(self):
        a = make_asset(purchase_date="2026-12-31")
        self.assertEqual(a.current_value(TODAY), Decimal("2000.00"))

    def test_depreciation_one_year_electronics(self):
        # 12 months at 20%/year -> 20% loss on 2000.00
        a = make_asset(purchase_date="2025-12-31")
        self.assertEqual(a.current_value(TODAY), Decimal("1600.00"))

    def test_depreciation_six_months_furniture(self):
        # furniture 10%/year, 6 months -> 5% loss
        a = make_asset(category="furniture", purchase_date="2026-06-30",
                       purchase_price="1000.00")
        self.assertEqual(a.current_value(TODAY), Decimal("950.00"))

    def test_depreciation_partial_month_ignored(self):
        a = make_asset(purchase_date="2025-12-15")  # 12 whole months by Dec 31? no: 12
        self.assertEqual(a.current_value(TODAY), Decimal("1600.00"))
        b = make_asset(purchase_date="2026-01-01")  # 11 whole months
        # 11/12 * 20% = 18.333...% loss -> 2000 * 0.81666.. = 1633.33
        self.assertEqual(b.current_value(TODAY), Decimal("1633.33"))

    def test_depreciation_capped_at_90_percent(self):
        a = make_asset(purchase_date="2015-01-01", purchase_price="1000.00")
        self.assertEqual(a.current_value(TODAY), Decimal("100.00"))

    def test_depreciation_unknown_category_uses_other_rate(self):
        a = make_asset(category="vehicles", purchase_date="2025-12-31",
                       purchase_price="1000.00")
        self.assertEqual(a.current_value(TODAY), Decimal("900.00"))

    def test_depreciation_appliances_and_tools_rates(self):
        ap = make_asset(category="appliances", purchase_date="2025-12-31",
                        purchase_price="1000.00")
        tl = make_asset(category="tools", purchase_date="2025-12-31",
                        purchase_price="1000.00")
        self.assertEqual(ap.current_value(TODAY), Decimal("850.00"))
        self.assertEqual(tl.current_value(TODAY), Decimal("880.00"))


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "assets.json"

    def test_missing_file_loads_empty(self):
        self.assertEqual(Store(self.path, today=TODAY).load(), [])

    def test_save_load_roundtrip_and_backup(self):
        store = Store(self.path, today=TODAY)
        svc = Service(store, today=TODAY)
        svc.add(name="TV", category="electronics", purchase_date="2025-05-01",
                purchase_price="3000.00")
        first = self.path.read_text(encoding="utf-8")
        svc.add(name="Desk", category="furniture", purchase_date="2025-05-02",
                purchase_price="800.00")
        backup = self.path.with_suffix(".json.bak")
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_text(encoding="utf-8"), first)
        loaded = Store(self.path, today=TODAY).load()
        self.assertEqual([a.name for a in loaded], ["TV", "Desk"])

    def test_corrupted_file_raises_and_is_preserved(self):
        self.path.write_text("{ not json", encoding="utf-8")
        with self.assertRaises(StorageError):
            Store(self.path, today=TODAY).load()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{ not json")

    def test_wrong_schema_version_raises(self):
        self.path.write_text(json.dumps({"version": 99, "assets": []}), encoding="utf-8")
        with self.assertRaises(StorageError):
            Store(self.path, today=TODAY).load()

    def test_duplicate_serial_in_file_raises(self):
        rows = [make_asset(id=1, serial="SN-1").to_dict(),
                make_asset(id=2, serial="sn-1").to_dict()]
        self.path.write_text(json.dumps({"version": 1, "assets": rows}), encoding="utf-8")
        with self.assertRaises(StorageError):
            Store(self.path, today=TODAY).load()

    def test_no_temp_files_left_after_save(self):
        svc = Service(Store(self.path, today=TODAY), today=TODAY)
        svc.add(name="TV", category="electronics", purchase_date="2025-05-01",
                purchase_price="10.00")
        leftovers = [p.name for p in Path(self.tmp.name).iterdir()
                     if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])


class TestService(ServiceCase):
    def test_add_assigns_incremental_ids(self):
        a = self.add()
        b = self.add(name="Second")
        self.assertEqual((a.id, b.id), (1, 2))

    def test_get_missing_raises(self):
        with self.assertRaises(NotFoundError):
            self.svc.get(999)

    def test_duplicate_serial_rejected_case_insensitive(self):
        self.add(serial="SN-100")
        with self.assertRaises(ValidationError):
            self.add(name="Other", serial="sn-100")

    def test_empty_serials_do_not_conflict(self):
        self.add()
        self.add(name="No serial either")
        self.assertEqual(len(self.svc.list_assets()), 2)

    def test_update_changes_fields(self):
        a = self.add()
        updated = self.svc.update(a.id, room="Kitchen", purchase_price="1500.00")
        self.assertEqual(updated.room, "Kitchen")
        self.assertEqual(updated.purchase_price, Decimal("1500.00"))
        self.assertEqual(self.svc.get(a.id).room, "Kitchen")

    def test_failed_update_preserves_original(self):
        a = self.add()
        with self.assertRaises(ValidationError):
            self.svc.update(a.id, purchase_price="-10")
        self.assertEqual(self.svc.get(a.id).purchase_price, Decimal("2000.00"))

    def test_update_serial_conflict_rejected_and_preserved(self):
        self.add(serial="AAA")
        b = self.add(name="B", serial="BBB")
        with self.assertRaises(ValidationError):
            self.svc.update(b.id, serial="aaa")
        self.assertEqual(self.svc.get(b.id).serial, "BBB")

    def test_update_missing_raises(self):
        with self.assertRaises(NotFoundError):
            self.svc.update(42, room="X")

    def test_remove(self):
        a = self.add()
        removed = self.svc.remove(a.id)
        self.assertEqual(removed.name, "Notebook")
        with self.assertRaises(NotFoundError):
            self.svc.get(a.id)

    def test_remove_missing_raises(self):
        with self.assertRaises(NotFoundError):
            self.svc.remove(42)

    def test_list_filters(self):
        self.add(room="Office", tags=["work"])
        self.add(name="Sofa", category="furniture", room="Living Room", tags=["home"])
        self.assertEqual(len(self.svc.list_assets(category="furniture")), 1)
        self.assertEqual(len(self.svc.list_assets(room="office")), 1)
        self.assertEqual(len(self.svc.list_assets(tag="work")), 1)
        self.assertEqual(len(self.svc.list_assets(search="sofa")), 1)
        self.assertEqual(len(self.svc.list_assets(category="electronics",
                                                  room="Living Room")), 0)

    def test_search_matches_brand_serial_and_tags(self):
        self.add(brand="Dell", serial="XYZ-9", tags=["essential"])
        self.assertEqual(len(self.svc.search("dell")), 1)
        self.assertEqual(len(self.svc.search("xyz-9")), 1)
        self.assertEqual(len(self.svc.search("ESSENTIAL")), 1)
        self.assertEqual(self.svc.search("nonexistent"), [])

    def test_search_empty_query_rejected(self):
        with self.assertRaises(ValidationError):
            self.svc.search("   ")


class TestStats(ServiceCase):
    def test_totals_and_warranty_counts(self):
        self.add(purchase_price="2000.00", purchase_date="2025-12-31",
                 warranty_months=24)  # current 1600.00, warranty active
        self.add(name="Old TV", purchase_price="1000.00", purchase_date="2025-12-31",
                 warranty_months=6)   # current 800.00, warranty expired
        stats = self.svc.stats()
        self.assertEqual(stats["total_count"], 2)
        self.assertEqual(stats["total_purchase_value"], Decimal("3000.00"))
        self.assertEqual(stats["total_current_value"], Decimal("2400.00"))
        self.assertEqual(stats["total_replacement_value"], Decimal("3000.00"))
        self.assertEqual(stats["warranty_active"], 1)
        self.assertEqual(stats["warranty_expired"], 1)

    def test_by_category_and_room(self):
        self.add(room="Office")
        self.add(name="Sofa", category="furniture", room="Office",
                 purchase_price="500.00")
        stats = self.svc.stats()
        self.assertEqual(stats["by_category"]["electronics"]["count"], 1)
        self.assertEqual(stats["by_room"]["Office"]["count"], 2)
        self.assertEqual(stats["by_room"]["Office"]["purchase_value"],
                         Decimal("2500.00"))

    def test_empty_stats(self):
        stats = compute_stats([], TODAY)
        self.assertEqual(stats["total_count"], 0)
        self.assertEqual(stats["total_purchase_value"], Decimal("0.00"))
        self.assertEqual(stats["top_assets"], [])

    def test_top_assets_order(self):
        self.add(name="Cheap", purchase_price="100.00", purchase_date="2026-12-30")
        self.add(name="Pricey", purchase_price="900.00", purchase_date="2026-12-30")
        top = self.svc.stats()["top_assets"]
        self.assertEqual(top[0]["name"], "Pricey")

    def test_replacement_value_used_in_totals(self):
        self.add(replacement_value="3000.00")
        self.assertEqual(self.svc.stats()["total_replacement_value"],
                         Decimal("3000.00"))


class TestExporters(ServiceCase):
    def setUp(self):
        super().setUp()
        self.add(name="=2+5", brand="<script>alert(1)</script>", serial="SN-1")
        self.assets = self.svc.list_assets()

    def test_json_export(self):
        data = json.loads(to_json(self.assets, TODAY))
        self.assertEqual(data[0]["name"], "=2+5")
        self.assertEqual(data[0]["warranty_until"], "2026-01-15")

    def test_csv_neutralizes_formula_injection(self):
        rows = list(csv.reader(io.StringIO(to_csv(self.assets, TODAY))))
        header, row = rows[0], rows[1]
        self.assertEqual(row[header.index("name")], "'=2+5")

    def test_csv_neutralizes_plus_minus_at(self):
        for prefix in ("+", "-", "@"):
            asset = make_asset(name=f"{prefix}evil")
            text = to_csv([asset], TODAY)
            self.assertIn(f"'{prefix}evil", text)

    def test_html_escapes_user_data(self):
        asset = make_asset(name="<script>alert(1)</script>")
        text = to_html([asset], TODAY)
        self.assertNotIn("<script>alert(1)</script>", text)
        self.assertIn("&lt;script&gt;", text)

    def test_markdown_escapes_pipes(self):
        asset = make_asset(name="A|B")
        self.assertIn("A\\|B", to_markdown([asset], TODAY))

    def test_markdown_and_html_headers(self):
        self.assertIn("# AssetTrack export", to_markdown(self.assets, TODAY))
        self.assertIn("<title>AssetTrack export</title>", to_html(self.assets, TODAY))


class TestImport(ServiceCase):
    def rows(self, *specs):
        base = {"name": "Item", "category": "tools", "purchase_date": "2025-03-01",
                "purchase_price": "100.00"}
        out = []
        for spec in specs:
            row = dict(base)
            row.update(spec)
            out.append(row)
        return out

    def test_import_assigns_ids(self):
        count = self.svc.import_assets(self.rows({"name": "A"}, {"name": "B"}))
        self.assertEqual(count, 2)
        self.assertEqual([a.id for a in self.svc.list_assets()], [1, 2])

    def test_import_keeps_explicit_ids_and_fills_gaps(self):
        self.svc.import_assets(self.rows({"name": "A", "id": 10}, {"name": "B"}))
        ids = sorted(a.id for a in self.svc.list_assets())
        self.assertEqual(ids, [1, 10])

    def test_import_duplicate_id_inside_file_aborts(self):
        with self.assertRaises(ValidationError):
            self.svc.import_assets(self.rows({"id": 5}, {"id": 5}))
        self.assertEqual(self.svc.list_assets(), [])

    def test_import_duplicate_serial_inside_file_aborts(self):
        with self.assertRaises(ValidationError):
            self.svc.import_assets(self.rows({"serial": "S1"}, {"serial": "s1"}))
        self.assertEqual(self.svc.list_assets(), [])

    def test_import_conflicting_with_existing_aborts_atomically(self):
        self.add(serial="KEEP-1")
        with self.assertRaises(ValidationError):
            self.svc.import_assets(self.rows({"name": "New", "serial": "keep-1"}))
        self.assertEqual(len(self.svc.list_assets()), 1)

    def test_import_invalid_row_aborts_everything(self):
        with self.assertRaises(ValidationError):
            self.svc.import_assets(self.rows({"name": "Good"},
                                             {"name": "Bad", "purchase_price": "-1"}))
        self.assertEqual(self.svc.list_assets(), [])

    def test_import_non_list_rejected(self):
        with self.assertRaises(ValidationError):
            self.svc.import_assets({"name": "not a list"})


class TestTodayOverride(unittest.TestCase):
    def test_env_override(self):
        old = os.environ.get("ASSETTRACK_TODAY")
        os.environ["ASSETTRACK_TODAY"] = "2026-12-31"
        try:
            self.assertEqual(resolve_today(), date(2026, 12, 31))
        finally:
            if old is None:
                del os.environ["ASSETTRACK_TODAY"]
            else:
                os.environ["ASSETTRACK_TODAY"] = old

    def test_env_override_invalid(self):
        old = os.environ.get("ASSETTRACK_TODAY")
        os.environ["ASSETTRACK_TODAY"] = "31-12-2026"
        try:
            with self.assertRaises(ValidationError):
                resolve_today()
        finally:
            if old is None:
                del os.environ["ASSETTRACK_TODAY"]
            else:
                os.environ["ASSETTRACK_TODAY"] = old

    def test_version_constant(self):
        self.assertEqual(__version__, "1.0.0")


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = str(Path(self.tmp.name) / "cli-assets.json")
        self.env = {"ASSETTRACK_TODAY": "2026-12-31", "ASSETTRACK_FILE": self.path}
        self._old_env = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        self.addCleanup(self._restore_env)

    def _restore_env(self):
        for key, value in self._old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def add_notebook(self):
        return self.run_cli("add", "Notebook", "--category", "electronics",
                            "--purchase-date", "2025-01-15", "--price", "2000.00",
                            "--room", "Office", "--serial", "SN-1")

    def test_version_flag_and_command(self):
        with self.assertRaises(SystemExit) as ctx:
            with redirect_stdout(io.StringIO()):
                main(["--version"])
        self.assertEqual(ctx.exception.code, 0)
        code, out, _ = self.run_cli("version")
        self.assertEqual(code, 0)
        self.assertIn("1.0.0", out)

    def test_add_list_show_flow(self):
        code, out, _ = self.add_notebook()
        self.assertEqual(code, 0)
        self.assertIn("added", out)
        code, out, _ = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("Notebook", out)
        code, out, _ = self.run_cli("show", "1")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["serial"], "SN-1")
        self.assertEqual(data["warranty_until"], "2026-01-15")

    def test_add_invalid_price_exit_1(self):
        code, _, err = self.run_cli("add", "X", "--category", "tools",
                                    "--purchase-date", "2025-01-01", "--price", "-3")
        self.assertEqual(code, 1)
        self.assertIn("error:", err)

    def test_show_missing_exit_1(self):
        code, _, err = self.run_cli("show", "99")
        self.assertEqual(code, 1)
        self.assertIn("error:", err)

    def test_update_and_remove_flow(self):
        self.add_notebook()
        code, out, _ = self.run_cli("update", "1", "--room", "Kitchen")
        self.assertEqual(code, 0)
        self.assertIn("Kitchen", out)
        code, out, _ = self.run_cli("remove", "1")
        self.assertEqual(code, 0)
        self.assertIn("removed", out)
        code, out, _ = self.run_cli("list")
        self.assertIn("no assets", out)

    def test_search_and_stats(self):
        self.add_notebook()
        code, out, _ = self.run_cli("search", "notebook")
        self.assertEqual(code, 0)
        self.assertIn("Notebook", out)
        code, out, _ = self.run_cli("stats")
        self.assertEqual(code, 0)
        self.assertIn("assets: 1", out)
        self.assertIn("total purchase value:", out)

    def test_export_formats(self):
        self.add_notebook()
        for fmt in ("json", "csv", "md", "html"):
            code, out, _ = self.run_cli("export", "--format", fmt)
            self.assertEqual(code, 0, fmt)
            self.assertIn("Notebook", out)

    def test_export_to_file(self):
        self.add_notebook()
        target = str(Path(self.tmp.name) / "out.csv")
        code, out, _ = self.run_cli("export", "--format", "csv", "--out", target)
        self.assertEqual(code, 0)
        self.assertIn("exported 1 asset(s)", out)
        self.assertIn("Notebook", Path(target).read_text(encoding="utf-8"))

    def test_import_via_cli(self):
        src = Path(self.tmp.name) / "import.json"
        src.write_text(json.dumps([{"name": "Drill", "category": "tools",
                                     "purchase_date": "2025-02-01",
                                     "purchase_price": "300.00"}]), encoding="utf-8")
        code, out, _ = self.run_cli("import", str(src))
        self.assertEqual(code, 0)
        self.assertIn("imported 1 asset(s)", out)

    def test_import_bad_json_exit_1(self):
        src = Path(self.tmp.name) / "bad.json"
        src.write_text("{oops", encoding="utf-8")
        code, _, err = self.run_cli("import", str(src))
        self.assertEqual(code, 1)
        self.assertIn("error:", err)

    def test_usage_error_exit_2(self):
        with redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                main(["add", "OnlyName"])
        self.assertEqual(ctx.exception.code, 2)

    def test_demo_does_not_touch_user_store(self):
        code, out, _ = self.run_cli("demo")
        self.assertEqual(code, 0)
        self.assertIn("Notebook Dell XPS 13", out)
        self.assertIn("assets: 5", out)
        self.assertFalse(Path(self.path).exists())

    def test_corrupted_store_exit_1(self):
        Path(self.path).write_text("not json at all", encoding="utf-8")
        code, _, err = self.run_cli("list")
        self.assertEqual(code, 1)
        self.assertIn("corrupted", err)


if __name__ == "__main__":
    unittest.main()
