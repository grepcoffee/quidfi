"""
PDF bank statement parser using pdfplumber.

Primary strategy: section-aware text parsing.
  1. Extract full text from all pages.
  2. Detect the statement year from the header line.
  3. Walk through sections — section headers determine transaction sign
     (deposits/credits = positive, withdrawals/checks/fees = negative).
  4. Skip non-transaction sections (balances, service charges, summaries).
  5. Parse each transaction line: starts with a date, ends with an amount.

Fallback: pdfplumber table extraction for banks that use real bordered tables.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

import pdfplumber

from quidfi.domain.csv_parser import ParseError, ParseResult, ParsedRow

# ---------------------------------------------------------------------------
# Section classification
# ---------------------------------------------------------------------------

# Sections to skip entirely (not real transactions)
_SKIP_SECTION_FRAGMENTS = [
    "daily ending balance",
    "service charge",
    "checking summary",
    "savings summary",
    "account summary",
    "interest summary",
    "fee summary",
    "balance summary",
    "overdraft",
    "account number",
    "customer service",
    "important information",
    "message from",
    "beginning balance",
    "ending balance",
]

# Sections whose amounts are debits (positive numbers in PDF = money out = negative)
_DEBIT_SECTION_FRAGMENTS = [
    "checks paid",
    "other withdrawal",
    "withdrawal",
    "fees & charges",
    "fees and charges",
    "cash advance",
    "balance transfer",
    "interest charge",
    "interest charged",
    "purchase",        # credit card purchases are debits
    "new charge",      # Amex "NEW CHARGES"
    "charge",          # generic charges section
    "transaction",     # generic — may be overridden
]

# Sections whose amounts are credits (positive = money in = positive)
_CREDIT_SECTION_FRAGMENTS = [
    "deposit",
    "addition",
    "credit",
    "payment",         # Amex "PAYMENTS, CREDITS AND ADJUSTMENTS" — payments reduce balance
    "reward",
]


def _classify_section(header: str) -> str:
    """Return 'skip', 'debit', 'credit', or 'unknown'."""
    h = header.lower()
    for frag in _SKIP_SECTION_FRAGMENTS:
        if frag in h:
            return "skip"
    for frag in _CREDIT_SECTION_FRAGMENTS:
        if frag in h:
            return "credit"
    for frag in _DEBIT_SECTION_FRAGMENTS:
        if frag in h:
            return "debit"
    return "unknown"


# ---------------------------------------------------------------------------
# Year extraction from statement header
# ---------------------------------------------------------------------------

_YEAR_RE = re.compile(r"\b((?:19|20)\d{2})\b")
_MONTH_NAMES = (
    "january", "february", "march", "april", "may", "june",
    "july", "august", "september", "october", "november", "december",
)
_MONTH_NAME_RE = re.compile(
    r"(" + "|".join(_MONTH_NAMES) + r")\s+\d{1,2},?\s+((?:19|20)\d{2})",
    re.IGNORECASE,
)


def _extract_year(text: str) -> int | None:
    # Prefer "Month DD, YYYY" pattern from statement header
    m = _MONTH_NAME_RE.search(text)
    if m:
        return int(m.group(2))
    # Fall back to any 4-digit year
    years = _YEAR_RE.findall(text)
    if years:
        return int(years[0])
    return None


# ---------------------------------------------------------------------------
# Amount / date parsing
# ---------------------------------------------------------------------------

_STRIP_RE = re.compile(r"[$€£,\s]")
_PAREN_RE = re.compile(r"^\(([0-9.]+)\)$")
_CR_RE    = re.compile(r"^([\d.]+)\s*CR$", re.I)


def _parse_amount(raw: str) -> Decimal | None:
    s = raw.strip()
    if not s:
        return None
    m = _PAREN_RE.match(s)
    if m:
        try:
            return -Decimal(m.group(1))
        except InvalidOperation:
            return None
    m = _CR_RE.match(s)
    if m:
        try:
            return Decimal(m.group(1))
        except InvalidOperation:
            return None
    cleaned = _STRIP_RE.sub("", s)
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


_DATE_FORMATS = [
    "%m/%d/%Y", "%m/%d/%y", "%m/%d",
    "%Y-%m-%d",
    "%d/%m/%Y", "%d/%m/%y",
    "%b %d, %Y", "%b %d %Y",
    "%d %b %Y", "%d %b %y",
    "%Y%m%d",
]


def _parse_date(raw: str, fallback_year: int | None = None) -> date | None:
    s = raw.strip()
    if not s:
        return None
    for fmt in _DATE_FORMATS:
        try:
            d = datetime.strptime(s, fmt).date()
            if d.year == 1900 and fallback_year:
                d = d.replace(year=fallback_year)
            return d
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------------------
# Section-aware text parser (primary strategy)
# ---------------------------------------------------------------------------

# Matches a transaction line: starts with date, ends with a money amount.
# Handles: "07/02   Deposit   $17,120.00"  and  "07/11   Some Merchant   8,928.00"
# The description can be empty (e.g., checks with only check number).
_TX_LINE_RE = re.compile(
    r"^(\d{1,2}[/\-]\d{1,2}(?:[/\-]\d{2,4})?)"   # date at start
    r"(.+?)"                                         # description (may be empty)
    r"\s+(\(?\$?-?[\d,]+\.\d{2}\)?(?:\s*CR)?)"     # amount at end
    r"(?:\s+\(?\$?[\d,]+\.\d{2}\)?)?$"             # optional trailing balance — ignored
)

# Section header: all-caps line (possibly with some punctuation), no date at start
_SECTION_RE = re.compile(r"^[A-Z][A-Z\s,&/\-]{4,}$")

# Lines to skip: totals, pure column-header rows, page numbers
_SKIP_LINE_RE = re.compile(
    r"^(total|subtotal|page\s+\d|instances\b)",
    re.IGNORECASE,
)

# Words that appear in column-header rows but NOT in section headers
_COL_HEADER_WORDS = frozenset({
    "date", "description", "amount", "balance", "debit", "credit",
    "deposit", "withdrawal", "check", "number", "type", "paid",
    "post", "trans", "transaction", "instances", "resulting",
    "running", "ending", "beginning", "additions",
})


def _is_column_header_row(line: str) -> bool:
    """True if every word is a known column-header word (not a real section title)."""
    words = re.findall(r"[a-zA-Z]+", line.lower())
    return bool(words) and all(w in _COL_HEADER_WORDS for w in words)


def _parse_sections(full_text: str, fallback_year: int | None) -> ParseResult:
    rows: list[ParsedRow] = []
    errors: list[ParseError] = []
    row_num = 0

    current_section_type = "unknown"  # credit / debit / skip / unknown

    for line in full_text.splitlines():
        line = line.strip()
        if not line:
            continue

        # Detect section header first (before skip patterns, so "DEPOSITS AND ADDITIONS" isn't eaten)
        if _SECTION_RE.match(line) and not _TX_LINE_RE.match(line):
            if _is_column_header_row(line):
                continue  # "DATE DESCRIPTION AMOUNT" etc — not a real section header
            current_section_type = _classify_section(line)
            continue

        # Skip non-transaction sections entirely
        if current_section_type == "skip":
            continue

        # Skip totals and page numbers
        if _SKIP_LINE_RE.match(line):
            continue

        m = _TX_LINE_RE.match(line)
        if not m:
            continue

        row_num += 1
        parsed_date = _parse_date(m.group(1), fallback_year)
        if parsed_date is None:
            continue

        raw_amount_str = m.group(3)
        parsed_amount = _parse_amount(raw_amount_str)
        if parsed_amount is None:
            errors.append(ParseError(row_num, "amount", f"Cannot parse: {raw_amount_str!r}"))
            continue

        # Apply sign based on section — but respect explicit negatives already in the value
        if parsed_amount > 0:
            if current_section_type == "debit":
                parsed_amount = -parsed_amount
            # credit / unknown: leave positive

        payee = m.group(2).strip()
        rows.append(ParsedRow(date=parsed_date, amount=parsed_amount, payee=payee, memo="", raw={}))

    return ParseResult(rows=rows, errors=errors, headers=[])


# ---------------------------------------------------------------------------
# Table-based extraction (fallback for bordered tables like some Amex/Citi PDFs)
# ---------------------------------------------------------------------------

_COL_SPECS: list[tuple[str, list[str]]] = [
    ("date",    ["trans date", "transaction date", "date posted", "posted date", "post date", "date"]),
    ("payee",   ["description", "transaction description", "details", "payee", "merchant", "memo", "activity"]),
    ("amount",  ["amount", "transaction amount", "charge"]),
    ("debit",   ["withdrawal", "debit", "payment", "out"]),
    ("credit",  ["deposit", "credit", "addition", "in"]),
    ("balance", ["balance", "ending balance", "running balance", "resulting balance", "daily balance"]),
]


def _find_col(headers: list[str], col_name: str) -> int | None:
    candidates = next((c for n, c in _COL_SPECS if n == col_name), [])
    lower = [h.lower().strip() for h in headers]
    for candidate in candidates:
        for i, h in enumerate(lower):
            if candidate in h:
                return i
    return None


def _extract_from_tables(tables: list[list[list[str | None]]], fallback_year: int | None) -> ParseResult:
    rows: list[ParsedRow] = []
    errors: list[ParseError] = []

    for table in tables:
        if not table or len(table) < 2:
            continue
        headers = [str(c or "").strip() for c in (table[0] or [])]
        if not any(headers):
            continue

        date_idx    = _find_col(headers, "date")
        payee_idx   = _find_col(headers, "payee")
        amount_idx  = _find_col(headers, "amount")
        debit_idx   = _find_col(headers, "debit")
        credit_idx  = _find_col(headers, "credit")
        balance_idx = _find_col(headers, "balance")

        if date_idx is None:
            continue
        if amount_idx is None and debit_idx is None and credit_idx is None:
            continue

        for row_num, raw_row in enumerate(table[1:], start=2):
            cells = [str(c or "").strip() for c in raw_row]
            if not cells or len(cells) <= date_idx:
                continue

            non_empty = [c for c in cells if c]
            if len(non_empty) <= 1:
                continue

            raw_date = cells[date_idx]
            parsed_date = _parse_date(raw_date, fallback_year)
            if parsed_date is None:
                continue

            parsed_amount: Decimal | None = None
            if amount_idx is not None and amount_idx < len(cells) and cells[amount_idx]:
                parsed_amount = _parse_amount(cells[amount_idx])
            if parsed_amount is None:
                dv = _parse_amount(cells[debit_idx])  if debit_idx  is not None and debit_idx  < len(cells) else None
                cv = _parse_amount(cells[credit_idx]) if credit_idx is not None and credit_idx < len(cells) else None
                if dv:
                    parsed_amount = -abs(dv)
                elif cv:
                    parsed_amount = abs(cv)
            if parsed_amount is None:
                continue

            payee = cells[payee_idx].strip() if payee_idx is not None and payee_idx < len(cells) else ""
            rows.append(ParsedRow(date=parsed_date, amount=parsed_amount, payee=payee, memo="", raw={}))

    return ParseResult(rows=rows, errors=errors, headers=[])


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def parse_pdf(content: bytes) -> ParseResult:
    import io as _io

    all_tables: list[list[list[str | None]]] = []
    all_text_pages: list[str] = []
    fallback_year: int | None = None

    with pdfplumber.open(_io.BytesIO(content)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            all_text_pages.append(text)
            if fallback_year is None:
                fallback_year = _extract_year(text)
            tables = page.extract_tables() or []
            all_tables.extend(tables)

    # 1. Try section-aware text parsing first (handles Chase and most US bank statements)
    full_text = "\n".join(all_text_pages)
    text_result = _parse_sections(full_text, fallback_year)
    if text_result.rows:
        return text_result

    # 2. Fall back to table extraction (handles some Amex / Citi / bordered-table PDFs)
    if all_tables:
        table_result = _extract_from_tables(all_tables, fallback_year)
        if table_result.rows:
            return table_result

    # 3. Return whatever errors we have so the UI can show a helpful message
    return ParseResult(
        rows=[],
        errors=text_result.errors or [
            ParseError(0, "parse", "No transactions found. Try exporting a CSV from your bank.")
        ],
        headers=[],
    )
