"""Data model, validation, warranty and depreciation logic for assets.

All money is handled with :class:`decimal.Decimal`. Dates are strict
``YYYY-MM-DD`` calendar dates. "Today" can be pinned with the
``ASSETTRACK_TODAY`` environment variable so demos and tests are
fully deterministic.
"""

from __future__ import annotations

import calendar
import os
import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .errors import ValidationError

CENT = Decimal("0.01")

# Annual straight-line depreciation rates by (lower-cased) category.
# Unknown categories fall back to the "other" rate.
DEPRECIATION_RATES = {
    "electronics": Decimal("0.20"),
    "furniture": Decimal("0.10"),
    "appliances": Decimal("0.15"),
    "tools": Decimal("0.12"),
    "other": Decimal("0.10"),
}
MAX_LOSS_FRACTION = Decimal("0.90")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_CURRENCY_RE = re.compile(r"^[A-Za-z]{3}$")
# Plain decimal notation only: optional sign, digits, optional fraction.
# Scientific notation ("1e3"), NaN and infinities are rejected on purpose.
_MONEY_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")


def resolve_today() -> date:
    """Return today's date, honouring the ASSETTRACK_TODAY override."""
    env = os.environ.get("ASSETTRACK_TODAY")
    if env:
        try:
            return parse_date(env, "ASSETTRACK_TODAY")
        except ValidationError as exc:
            raise ValidationError(
                f"ASSETTRACK_TODAY must be a real YYYY-MM-DD date, got: {env!r}"
            ) from exc
    return date.today()


def parse_date(value, field_name: str = "purchase_date") -> date:
    """Parse a strict YYYY-MM-DD date, rejecting impossible dates."""
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not _DATE_RE.match(value.strip()):
        raise ValidationError(f"{field_name} must use YYYY-MM-DD format, got: {value!r}")
    try:
        return date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValidationError(f"{field_name} is not a real calendar date: {value!r}") from exc


def validate_money(value, field_name: str) -> Decimal:
    """Validate a money amount: Decimal >= 0, finite, plain notation."""
    if isinstance(value, bool):
        raise ValidationError(f"{field_name} must be a number, got: {value!r}")
    if isinstance(value, Decimal):
        amount = value
    elif isinstance(value, int):
        amount = Decimal(value)
    elif isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValidationError(f"{field_name} must be a finite number, got: {value!r}")
        amount = Decimal(str(value))
    elif isinstance(value, str):
        text = value.strip()
        if not _MONEY_RE.match(text):
            raise ValidationError(
                f"{field_name} must be a plain decimal number (no scientific "
                f"notation, NaN or infinity), got: {value!r}")
        try:
            amount = Decimal(text)
        except InvalidOperation as exc:
            raise ValidationError(f"{field_name} must be a number, got: {value!r}") from exc
    else:
        raise ValidationError(f"{field_name} must be a number, got: {value!r}")
    if not amount.is_finite():
        raise ValidationError(f"{field_name} must be a finite number, got: {value!r}")
    if amount < 0:
        raise ValidationError(f"{field_name} must not be negative")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def validate_text(value, field_name: str, max_len: int, required: bool = False) -> str:
    cleaned = (value or "").strip() if isinstance(value, str) or value is None else None
    if cleaned is None:
        raise ValidationError(f"{field_name} must be text, got: {value!r}")
    if required and not cleaned:
        raise ValidationError(f"{field_name} must not be empty")
    if len(cleaned) > max_len:
        raise ValidationError(f"{field_name} must be at most {max_len} characters")
    return cleaned


def validate_warranty_months(value) -> int:
    if isinstance(value, bool):
        raise ValidationError(f"warranty_months must be an integer, got: {value!r}")
    try:
        months = int(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"warranty_months must be an integer, got: {value!r}") from exc
    if isinstance(value, float) and value != months:
        raise ValidationError(f"warranty_months must be an integer, got: {value!r}")
    if isinstance(value, str) and value.strip() not in (str(months), f"+{months}"):
        raise ValidationError(f"warranty_months must be an integer, got: {value!r}")
    if months < 0 or months > 600:
        raise ValidationError("warranty_months must be between 0 and 600")
    return months


def validate_tags(value) -> list:
    if value is None:
        return []
    if isinstance(value, str):
        raw = value.split(",")
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raise ValidationError(f"tags must be a list of strings, got: {value!r}")
    tags: list[str] = []
    for entry in raw:
        if not isinstance(entry, str):
            raise ValidationError(f"each tag must be text, got: {entry!r}")
        tag = entry.strip()
        if not tag:
            continue
        if len(tag) > 30:
            raise ValidationError("each tag must be at most 30 characters")
        if tag not in tags:
            tags.append(tag)
    if len(tags) > 20:
        raise ValidationError("at most 20 tags per asset")
    return tags


def add_months(start: date, months: int) -> date:
    """Add calendar months, clamping the day to the target month's end."""
    total = (start.year * 12 + (start.month - 1)) + months
    year, month_zero = divmod(total, 12)
    month = month_zero + 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def whole_months_between(start: date, end: date) -> int:
    """Whole calendar months from start to end (0 when end is before start)."""
    if end <= start:
        return 0
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return max(months, 0)


@dataclass
class Asset:
    name: str
    category: str
    purchase_date: str
    purchase_price: Decimal
    room: str = ""
    brand: str = ""
    model: str = ""
    serial: str = ""
    currency: str = "BRL"
    warranty_months: int = 12
    notes: str = ""
    tags: list = field(default_factory=list)
    replacement_value: Decimal | None = None
    id: int | None = None
    # Injected "today" for purchase-date validation; never persisted.
    _today: date | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        today = self._today or resolve_today()
        self.name = validate_text(self.name, "name", 120, required=True)
        category = validate_text(self.category, "category", 40, required=True)
        self.category = category.lower()
        self.room = validate_text(self.room, "room", 80)
        self.brand = validate_text(self.brand, "brand", 80)
        self.model = validate_text(self.model, "model", 80)
        self.serial = validate_text(self.serial, "serial", 80)
        parsed = parse_date(self.purchase_date)
        if parsed > today:
            raise ValidationError(
                f"purchase_date must not be in the future (today is "
                f"{today.isoformat()}), got: {parsed.isoformat()}")
        self.purchase_date = parsed.isoformat()
        self.purchase_price = validate_money(self.purchase_price, "purchase_price")
        if self.currency is None:
            self.currency = "BRL"
        currency = self.currency.strip() if isinstance(self.currency, str) else None
        if currency is None or not _CURRENCY_RE.match(currency):
            raise ValidationError(
                f"currency must be a 3-letter code such as BRL or USD, got: {self.currency!r}")
        self.currency = currency.upper()
        self.warranty_months = validate_warranty_months(self.warranty_months)
        self.notes = validate_text(self.notes, "notes", 1000)
        self.tags = validate_tags(self.tags)
        if self.replacement_value is not None:
            self.replacement_value = validate_money(
                self.replacement_value, "replacement_value")
        if self.id is not None:
            if isinstance(self.id, bool) or not isinstance(self.id, int) or self.id < 1:
                raise ValidationError(f"id must be a positive integer, got: {self.id!r}")

    # -- computed values ------------------------------------------------
    @property
    def purchase_day(self) -> date:
        return date.fromisoformat(self.purchase_date)

    @property
    def warranty_until(self) -> date:
        return add_months(self.purchase_day, self.warranty_months)

    def warranty_active(self, today: date) -> bool:
        return self.warranty_until >= today

    @property
    def effective_replacement_value(self) -> Decimal:
        if self.replacement_value is not None:
            return self.replacement_value
        return self.purchase_price

    def depreciation_rate(self) -> Decimal:
        return DEPRECIATION_RATES.get(self.category, DEPRECIATION_RATES["other"])

    def current_value(self, today: date) -> Decimal:
        """Straight-line depreciated value, deterministic for a given today.

        Age is measured in whole calendar months; the loss fraction is
        ``rate * months / 12`` capped at 90% of the purchase price.
        """
        months = whole_months_between(self.purchase_day, today)
        loss = self.depreciation_rate() * Decimal(months) / Decimal(12)
        if loss > MAX_LOSS_FRACTION:
            loss = MAX_LOSS_FRACTION
        value = self.purchase_price * (Decimal(1) - loss)
        return value.quantize(CENT, rounding=ROUND_HALF_UP)

    # -- serialization ----------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "room": self.room,
            "brand": self.brand,
            "model": self.model,
            "serial": self.serial,
            "purchase_date": self.purchase_date,
            "purchase_price": str(self.purchase_price),
            "currency": self.currency,
            "warranty_months": self.warranty_months,
            "notes": self.notes,
            "tags": list(self.tags),
            "replacement_value": (
                str(self.replacement_value) if self.replacement_value is not None else None),
        }

    @classmethod
    def from_dict(cls, data: dict, today: date | None = None) -> "Asset":
        if not isinstance(data, dict):
            raise ValidationError("each asset must be a JSON object")
        allowed = {
            "id", "name", "category", "room", "brand", "model", "serial",
            "purchase_date", "purchase_price", "currency", "warranty_months",
            "notes", "tags", "replacement_value",
        }
        unknown = set(data) - allowed
        if unknown:
            raise ValidationError(f"unknown asset fields: {', '.join(sorted(unknown))}")
        for required in ("name", "category", "purchase_date", "purchase_price"):
            if required not in data:
                raise ValidationError(f"each asset needs a '{required}' field")
        kwargs = dict(data)
        kwargs["_today"] = today
        return cls(**kwargs)
