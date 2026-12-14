"""Transaction fee rules for Project Nebula.

A transaction carries a fee of 1% of the amount by default. The fee is
computed with ``Decimal`` and rounded half up to eight places, so a decimal
amount such as 0.1 gets an exact fee and no binary float error. The database
recomputes the fee when it stores a transaction, so a caller cannot choose a
fee that the settings do not allow.

The administrator password protects the fee settings. It is stored as a
PBKDF2-HMAC-SHA256 hash with a random salt, never as plain text.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Optional, Tuple

DEFAULT_FEE_PERCENT = Decimal("1")
MAX_FEE_PERCENT = Decimal("100")
# Coins use eight decimal places, so a fee is exact to the smallest unit.
AMOUNT_QUANT = Decimal("0.00000001")
PERCENT_QUANT = Decimal("0.0001")

MIN_PASSWORD_LENGTH = 4
PBKDF2_ITERATIONS = 200_000


class FeeError(ValueError):
    """A fee value that cannot be used."""


def to_decimal(value) -> Decimal:
    """Return an exact Decimal, or raise FeeError for text and NaN."""
    if isinstance(value, Decimal):
        result = value
    else:
        try:
            result = Decimal(str(value).strip())
        except (InvalidOperation, ValueError, TypeError) as error:
            raise FeeError(f"'{value}' is not a number.") from error
    if not result.is_finite():
        raise FeeError("The number must be finite.")
    return result


def quantize_amount(value) -> Decimal:
    """Round an amount to eight decimal places, half up."""
    return to_decimal(value).quantize(AMOUNT_QUANT, rounding=ROUND_HALF_UP)


def validate_amount(value) -> Decimal:
    """Return a usable transaction amount. Zero is allowed, a minus is not."""
    amount = quantize_amount(value)
    if amount < 0:
        raise FeeError("The transaction amount cannot be negative.")
    return amount


def validate_fee_percent(value) -> Decimal:
    """Return a fee percentage between 0 and 100."""
    percent = to_decimal(value).quantize(PERCENT_QUANT,
                                         rounding=ROUND_HALF_UP)
    if percent < 0 or percent > MAX_FEE_PERCENT:
        raise FeeError("The fee must be between 0 and 100 percent.")
    return percent


@dataclass(frozen=True)
class FeeBreakdown:
    """The numbers that a user sees before and after a transaction."""

    original: Decimal
    fee_percent: Decimal
    fee_amount: Decimal
    total: Decimal
    enabled: bool

    def rate_text(self) -> str:
        """Return the fee rate for a label, for example ``1%``."""
        return f"{format_decimal(self.fee_percent, 4)}%"

    def lines(self) -> Tuple[str, str, str]:
        """Return the three breakdown lines, ready for the interface."""
        if self.enabled:
            fee_line = (f"Transaction fee ({self.rate_text()}): "
                        f"{format_decimal(self.fee_amount)}")
        else:
            fee_line = "Transaction fee: off (0)"
        return (
            f"Original transaction amount: {format_decimal(self.original)}",
            fee_line,
            f"Total amount payable: {format_decimal(self.total)}",
        )

    def as_dict(self) -> dict:
        """Return the stored record fields as plain text."""
        return {
            "original": format_decimal(self.original),
            "fee_percent": format_decimal(self.fee_percent, 4),
            "fee_amount": format_decimal(self.fee_amount),
            "total": format_decimal(self.total),
            "fee_enabled": bool(self.enabled),
        }


def calculate_fee(amount, fee_percent=DEFAULT_FEE_PERCENT,
                  enabled: bool = True) -> FeeBreakdown:
    """Return the fee and the total for one amount.

    The formula is ``fee = amount * percent / 100``. The fee is rounded to
    eight places, half up, and the total is the exact sum of the rounded
    numbers, so the lines that the user sees always add up.
    """
    original = validate_amount(amount)
    percent = validate_fee_percent(fee_percent)
    if enabled:
        fee = quantize_amount(original * percent / Decimal(100))
    else:
        fee = Decimal("0.00000000")
    total = quantize_amount(original + fee)
    return FeeBreakdown(original=original, fee_percent=percent,
                        fee_amount=fee, total=total, enabled=bool(enabled))


def format_decimal(value, places: int = 8) -> str:
    """Show a Decimal with fixed places, or a short form when it is smaller."""
    number = to_decimal(value)
    text = f"{number:.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def parse_stored(value, default: str = "0") -> Decimal:
    """Read a Decimal from a stored text value, or return the default."""
    try:
        return to_decimal(value if value not in (None, "") else default)
    except FeeError:
        return to_decimal(default)


# --------------------------------------------------------------- password

def hash_password(password: str) -> str:
    """Return a salted PBKDF2 hash in one storable string."""
    text = (password or "").strip()
    if len(text) < MIN_PASSWORD_LENGTH:
        raise FeeError(
            f"The administrator password needs at least "
            f"{MIN_PASSWORD_LENGTH} characters.")
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", text.encode("utf-8"),
                                 bytes.fromhex(salt), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Return True when the password matches the stored hash."""
    text = (password or "").strip()
    stored = (stored or "").strip()
    if not text or not stored:
        return False
    parts = stored.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", text.encode("utf-8"), salt,
                                 iterations)
    return hmac.compare_digest(digest, expected)


def password_is_usable(password: Optional[str]) -> bool:
    """Return True when a password is long enough to store."""
    return len((password or "").strip()) >= MIN_PASSWORD_LENGTH
