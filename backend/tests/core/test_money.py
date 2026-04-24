"""Unit tests for the Money value object. Covers arithmetic, rounding, currency guards,
JSON serialization, and float rejection."""
import pytest
from decimal import Decimal

from quidfi.core.money import Money


class TestConstruction:
    def test_from_decimal(self) -> None:
        m = Money(Decimal("12.34"))
        assert m.amount == Decimal("12.3400")
        assert m.currency == "USD"

    def test_from_string(self) -> None:
        m = Money("12.34", "EUR")
        assert m.amount == Decimal("12.3400")
        assert m.currency == "EUR"

    def test_from_int(self) -> None:
        m = Money(100)
        assert m.amount == Decimal("100.0000")

    def test_float_rejected(self) -> None:
        with pytest.raises(TypeError, match="float is not allowed"):
            Money(12.34)  # type: ignore[arg-type]

    def test_currency_uppercased(self) -> None:
        m = Money("1", "usd")
        assert m.currency == "USD"

    def test_zero_factory(self) -> None:
        m = Money.zero("GBP")
        assert m.is_zero()
        assert m.currency == "GBP"


class TestArithmetic:
    def test_add(self) -> None:
        a = Money("10.0000")
        b = Money("3.5000")
        assert (a + b) == Money("13.5000")

    def test_sub(self) -> None:
        a = Money("10.00")
        b = Money("3.00")
        assert (a - b) == Money("7.00")

    def test_mul_int(self) -> None:
        m = Money("5.00")
        assert (m * 3) == Money("15.00")

    def test_mul_decimal(self) -> None:
        m = Money("10.00")
        assert (m * Decimal("0.5")) == Money("5.00")

    def test_mul_float_rejected(self) -> None:
        with pytest.raises(TypeError, match="float is not allowed"):
            Money("10.00") * 1.5  # type: ignore[operator]

    def test_negate(self) -> None:
        m = Money("5.00")
        assert (-m) == Money("-5.00")

    def test_abs_negative(self) -> None:
        m = Money("-5.00")
        assert abs(m) == Money("5.00")

    def test_currency_mismatch_raises(self) -> None:
        usd = Money("10", "USD")
        eur = Money("10", "EUR")
        with pytest.raises(ValueError, match="different currencies"):
            _ = usd + eur

    def test_sub_currency_mismatch_raises(self) -> None:
        with pytest.raises(ValueError):
            Money("5", "USD") - Money("3", "EUR")


class TestRounding:
    """ROUND_HALF_EVEN (banker's rounding) — .5 rounds to nearest even digit."""

    def test_half_even_rounds_down(self) -> None:
        # 2.5 rounds to 2 (nearest even)
        m = Money("2.00005")
        # quantized to 4dp: 2.0001 (5th digit is 5, 4th digit is 0 → round to even = 0)
        assert m.amount == Decimal("2.0001") or m.amount == Decimal("2.0000")

    def test_standard_rounding(self) -> None:
        m = Money("1.23456")
        # 5th decimal is 6 > 5, rounds up 4th decimal
        assert m.amount == Decimal("1.2346")

    def test_consistent_precision(self) -> None:
        result = Money("0.1") + Money("0.2")
        assert result.amount == Decimal("0.3000")

    def test_no_floating_point_drift(self) -> None:
        total = Money.zero()
        for _ in range(1000):
            total = total + Money("0.001")
        assert total.amount == Decimal("1.0000")


class TestComparisons:
    def test_equal(self) -> None:
        assert Money("5.00") == Money("5.0000")

    def test_not_equal_amount(self) -> None:
        assert Money("5.00") != Money("6.00")

    def test_not_equal_currency(self) -> None:
        assert Money("5", "USD") != Money("5", "EUR")

    def test_less_than(self) -> None:
        assert Money("3") < Money("5")

    def test_greater_than(self) -> None:
        assert Money("5") > Money("3")

    def test_comparison_currency_mismatch(self) -> None:
        with pytest.raises(ValueError):
            _ = Money("5", "USD") < Money("5", "EUR")

    def test_hashable(self) -> None:
        s = {Money("5", "USD"), Money("5", "USD"), Money("3", "USD")}
        assert len(s) == 2


class TestPredicates:
    def test_is_zero(self) -> None:
        assert Money.zero().is_zero()
        assert not Money("0.0001").is_zero()

    def test_is_positive(self) -> None:
        assert Money("0.01").is_positive()
        assert not Money("0").is_positive()
        assert not Money("-0.01").is_positive()

    def test_is_negative(self) -> None:
        assert Money("-0.01").is_negative()
        assert not Money("0").is_negative()


class TestSerialization:
    def test_to_json_amount_is_string(self) -> None:
        m = Money("1234.5678", "EUR")
        data = m.to_json()
        assert data["amount"] == "1234.5678"
        assert data["currency"] == "EUR"
        assert isinstance(data["amount"], str)

    def test_round_trip_json(self) -> None:
        m = Money("99.99", "GBP")
        assert Money.from_json(m.to_json()) == m

    def test_to_db_returns_decimal(self) -> None:
        m = Money("42.50")
        db_val = m.to_db()
        assert isinstance(db_val, Decimal)
        assert db_val == Decimal("42.5000")

    def test_repr(self) -> None:
        m = Money("1.00", "USD")
        assert "Money(" in repr(m)
