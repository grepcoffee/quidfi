"""
Money value object. All arithmetic uses Decimal with ROUND_HALF_EVEN (banker's rounding).
Amounts are stored as NUMERIC(19,4) in the database — never float.
JSON transport uses string-encoded decimals to avoid JS float rounding.
"""
from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any


_QUANTIZE = Decimal("0.0001")  # 4 decimal places matches NUMERIC(19,4)


class Money:
    """Immutable money value object with explicit currency."""

    __slots__ = ("_amount", "_currency")

    def __init__(self, amount: Decimal | str | int, currency: str = "USD") -> None:
        if isinstance(amount, float):
            raise TypeError("float is not allowed for money — use Decimal or str")
        self._amount: Decimal = Decimal(amount).quantize(_QUANTIZE, rounding=ROUND_HALF_EVEN)
        self._currency: str = currency.upper()

    @classmethod
    def zero(cls, currency: str = "USD") -> "Money":
        return cls(Decimal("0"), currency)

    @classmethod
    def from_string(cls, value: str, currency: str = "USD") -> "Money":
        return cls(Decimal(value), currency)

    @property
    def amount(self) -> Decimal:
        return self._amount

    @property
    def currency(self) -> str:
        return self._currency

    def _check_currency(self, other: "Money") -> None:
        if self._currency != other._currency:
            raise ValueError(
                f"Cannot operate on different currencies: {self._currency} vs {other._currency}"
            )

    def __add__(self, other: "Money") -> "Money":
        self._check_currency(other)
        return Money(self._amount + other._amount, self._currency)

    def __sub__(self, other: "Money") -> "Money":
        self._check_currency(other)
        return Money(self._amount - other._amount, self._currency)

    def __mul__(self, factor: Decimal | int) -> "Money":
        if isinstance(factor, float):
            raise TypeError("float is not allowed in money multiplication")
        return Money(self._amount * Decimal(factor), self._currency)

    def __neg__(self) -> "Money":
        return Money(-self._amount, self._currency)

    def __abs__(self) -> "Money":
        return Money(abs(self._amount), self._currency)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Money):
            return NotImplemented
        return self._amount == other._amount and self._currency == other._currency

    def __lt__(self, other: "Money") -> bool:
        self._check_currency(other)
        return self._amount < other._amount

    def __le__(self, other: "Money") -> bool:
        self._check_currency(other)
        return self._amount <= other._amount

    def __gt__(self, other: "Money") -> bool:
        self._check_currency(other)
        return self._amount > other._amount

    def __ge__(self, other: "Money") -> bool:
        self._check_currency(other)
        return self._amount >= other._amount

    def __repr__(self) -> str:
        return f"Money({self._amount!r}, {self._currency!r})"

    def __str__(self) -> str:
        return f"{self._currency} {self._amount}"

    def __hash__(self) -> int:
        return hash((self._amount, self._currency))

    def is_zero(self) -> bool:
        return self._amount == Decimal("0")

    def is_positive(self) -> bool:
        return self._amount > Decimal("0")

    def is_negative(self) -> bool:
        return self._amount < Decimal("0")

    def to_json(self) -> dict[str, Any]:
        """Serialize for JSON transport. Amount is a string to avoid JS float rounding."""
        return {"amount": str(self._amount), "currency": self._currency}

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Money":
        return cls(data["amount"], data["currency"])

    def to_db(self) -> Decimal:
        """Return Decimal for storage in NUMERIC(19,4) column."""
        return self._amount
