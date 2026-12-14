"""Tests for the transaction fee.

The fee is 1% by default. These tests check the arithmetic (including decimal
amounts and rounding), the stored record, the duplicate guard and the
administrator password that protects the fee rule.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from nebula import fees
from nebula.database import NebulaDatabase


@pytest.fixture()
def db(tmp_path):
    database = NebulaDatabase(str(tmp_path / "nebula.db"))
    yield database
    database.close()


# ------------------------------------------------------------------ arithmetic

def test_default_fee_is_one_percent():
    breakdown = fees.calculate_fee("100")
    assert breakdown.fee_percent == Decimal("1")
    assert breakdown.fee_amount == Decimal("1.00000000")
    assert breakdown.total == Decimal("101.00000000")


def test_decimal_amount_keeps_eight_places():
    breakdown = fees.calculate_fee("0.1")
    assert breakdown.fee_amount == Decimal("0.00100000")
    assert breakdown.total == Decimal("0.10100000")


@pytest.mark.parametrize("amount,expected_fee", [
    ("0.0000005", "0.00000001"),   # exact half rounds up
    ("0.0000015", "0.00000002"),   # exact half rounds up
    ("1.23456789", "0.01234568"),  # 0.0123456789 rounds up
    ("123.45678901", "1.23456789"),
])
def test_fee_rounds_half_up(amount, expected_fee):
    assert fees.calculate_fee(amount).fee_amount == Decimal(expected_fee)


def test_total_is_the_sum_of_the_shown_lines():
    for amount in ("0.00000001", "0.33", "7.77", "99999.99999999"):
        breakdown = fees.calculate_fee(amount)
        assert breakdown.total == breakdown.original + breakdown.fee_amount


def test_disabled_fee_adds_nothing():
    breakdown = fees.calculate_fee("12.5", "1", enabled=False)
    assert breakdown.fee_amount == Decimal("0")
    assert breakdown.total == breakdown.original


def test_negative_amount_is_rejected():
    with pytest.raises(fees.FeeError):
        fees.calculate_fee("-1")


def test_text_amount_is_rejected():
    with pytest.raises(fees.FeeError):
        fees.calculate_fee("ten")


@pytest.mark.parametrize("percent", ["-0.01", "100.01", "abc"])
def test_bad_fee_percent_is_rejected(percent):
    with pytest.raises(fees.FeeError):
        fees.validate_fee_percent(percent)


def test_fee_percent_limits_are_inclusive():
    assert fees.validate_fee_percent("0") == Decimal("0")
    assert fees.validate_fee_percent("100") == Decimal("100")


def test_breakdown_lines_name_the_rate():
    lines = fees.calculate_fee("50", "1").lines()
    assert lines[0].endswith("50")
    assert "1%" in lines[1]
    assert lines[2].endswith("50.5")


# -------------------------------------------------------------------- records

def test_database_starts_with_one_percent(db):
    settings = db.get_fee_settings()
    assert settings["enabled"] is True
    assert settings["percent"] == Decimal("1")
    assert settings["has_password"] is False


def test_transaction_stores_the_fee_fields(db):
    result = db.record_transaction(0, 0, "200", "Payout", "ref-1")
    assert result["ok"] is True
    assert result["original"] == "200"
    assert result["fee_percent"] == "1"
    assert result["fee_amount"] == "2"
    assert result["total"] == "202"
    stored = db.get_transactions()
    assert len(stored) == 1
    row = stored[0]
    assert row["original"] == Decimal("200")
    assert row["fee_percent_value"] == Decimal("1")
    assert row["fee"] == Decimal("2")
    assert row["total"] == Decimal("202")
    assert row["note"] == "Payout"
    assert row["fee_charged"] is True


def test_same_reference_is_never_charged_twice(db):
    first = db.record_transaction(0, 0, "10", "", "same-ref")
    second = db.record_transaction(0, 0, "10", "", "same-ref")
    assert first["ok"] is True
    assert second["ok"] is False
    assert second["duplicate"] is True
    assert second["id"] == first["id"]
    assert len(db.get_transactions()) == 1


def test_duplicate_guard_survives_a_reopen(tmp_path):
    path = str(tmp_path / "nebula.db")
    first_db = NebulaDatabase(path)
    first = first_db.record_transaction(0, 0, "5", "", "keep-ref")
    first_db.close()
    second_db = NebulaDatabase(path)
    second = second_db.record_transaction(0, 0, "5", "", "keep-ref")
    assert second["id"] == first["id"]
    assert len(second_db.get_transactions()) == 1
    second_db.close()


def test_database_calculates_the_fee_from_its_own_rule(db):
    db.set_admin_password("secret")
    ok, _ = db.save_fee_settings(True, "2", "secret")
    assert ok
    result = db.record_transaction(0, 0, "10", "", "ref-2")
    assert result["fee_amount"] == "0.2"
    assert result["total"] == "10.2"


def test_a_saved_record_keeps_its_old_rate(db):
    db.set_admin_password("secret")
    db.record_transaction(0, 0, "100", "", "old-rate")
    db.save_fee_settings(True, "3", "secret")
    rows = db.get_transactions()
    assert rows[0]["fee_percent_value"] == Decimal("1")
    assert rows[0]["fee"] == Decimal("1")


def test_disabled_fee_is_stored_as_zero(db):
    db.set_admin_password("secret")
    ok, _ = db.save_fee_settings(False, "1", "secret")
    assert ok
    result = db.record_transaction(0, 0, "10", "", "no-fee")
    assert result["fee_amount"] == "0"
    assert result["total"] == "10"
    rows = db.get_transactions()
    assert rows[0]["fee_charged"] is False


def test_bad_amount_is_not_stored(db):
    result = db.record_transaction(0, 0, "-3", "", "bad")
    assert result["ok"] is False
    assert db.get_transactions() == []


# ------------------------------------------------------------------ password

def test_fee_settings_need_the_administrator_password(db):
    ok, message = db.save_fee_settings(True, "2", "")
    assert not ok
    assert message
    db.set_admin_password("secret")
    ok, _ = db.save_fee_settings(True, "2", "wrong")
    assert not ok
    ok, _ = db.save_fee_settings(True, "2", "secret")
    assert ok
    assert db.get_fee_settings()["percent"] == Decimal("2")


def test_password_is_stored_as_a_hash(db):
    db.set_admin_password("secret")
    stored = db.get_setting("transaction_fee_admin_password")
    assert stored
    assert "secret" not in stored
    assert db.verify_admin_password("secret") is True
    assert db.verify_admin_password("other") is False


def test_short_password_is_rejected(db):
    ok, _ = db.set_admin_password("abc")
    assert not ok
    assert db.has_admin_password() is False


def test_password_can_be_replaced(db):
    db.set_admin_password("secret")
    ok, _ = db.set_admin_password("newsecret", "wrong")
    assert not ok
    ok, _ = db.set_admin_password("newsecret", "secret")
    assert ok
    assert db.verify_admin_password("newsecret") is True
    assert db.verify_admin_password("secret") is False


def test_invalid_percent_never_reaches_the_database(db):
    db.set_admin_password("secret")
    ok, _ = db.save_fee_settings(True, "101", "secret")
    assert not ok
    assert db.get_fee_settings()["percent"] == Decimal("1")
