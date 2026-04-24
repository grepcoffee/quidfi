from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation


@dataclass
class ParsedRow:
    date: date
    amount: Decimal
    payee: str
    memo: str
    raw: dict[str, str]


@dataclass
class ParseError:
    row: int
    field: str
    message: str


@dataclass
class ParseResult:
    rows: list[ParsedRow]
    errors: list[ParseError]
    headers: list[str]


DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%d/%m/%Y", "%Y%m%d"]


def _parse_date(value: str) -> date | None:
    from datetime import datetime
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _parse_amount(value: str) -> Decimal | None:
    cleaned = value.strip().replace(",", "").replace("$", "").replace("€", "").replace("£", "")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def parse_csv(
    content: str | bytes,
    date_col: str,
    amount_col: str,
    payee_col: str,
    memo_col: str | None = None,
) -> ParseResult:
    if isinstance(content, bytes):
        content = content.decode("utf-8-sig")  # strip BOM if present

    reader = csv.DictReader(io.StringIO(content))
    headers = list(reader.fieldnames or [])
    rows: list[ParsedRow] = []
    errors: list[ParseError] = []

    for i, raw in enumerate(reader, start=2):  # row 1 is header
        row_errors: list[ParseError] = []

        raw_date = raw.get(date_col, "")
        parsed_date = _parse_date(raw_date)
        if parsed_date is None:
            row_errors.append(ParseError(i, date_col, f"Cannot parse date: {raw_date!r}"))

        raw_amount = raw.get(amount_col, "")
        parsed_amount = _parse_amount(raw_amount)
        if parsed_amount is None:
            row_errors.append(ParseError(i, amount_col, f"Cannot parse amount: {raw_amount!r}"))

        if row_errors:
            errors.extend(row_errors)
            continue

        rows.append(ParsedRow(
            date=parsed_date,  # type: ignore[arg-type]
            amount=parsed_amount,  # type: ignore[arg-type]
            payee=raw.get(payee_col, "").strip(),
            memo=raw.get(memo_col, "").strip() if memo_col else "",
            raw=dict(raw),
        ))

    return ParseResult(rows=rows, errors=errors, headers=headers)


def detect_columns(headers: list[str]) -> dict[str, str | None]:
    """Heuristic: guess which columns map to date/amount/payee/memo."""
    lower = {h.lower(): h for h in headers}

    def find(*candidates: str) -> str | None:
        for c in candidates:
            if c in lower:
                return lower[c]
        return None

    return {
        "date_col": find("date", "transaction date", "trans date", "posted date"),
        "amount_col": find("amount", "debit", "credit", "transaction amount"),
        "payee_col": find("payee", "description", "merchant", "name", "memo"),
        "memo_col": find("memo", "notes", "reference", "note"),
    }
