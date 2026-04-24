"""
Ollama fallback parser for bank statement PDFs.
Called only when the heuristic parser returns 0 rows.
All processing is local — no data leaves the machine.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

import httpx

from quidfi.domain.csv_parser import ParseError, ParseResult, ParsedRow

_PROMPT = """\
Extract every transaction from this bank statement text.

Output ONLY a valid JSON object in this exact format:
{
  "transactions": [
    {"date": "YYYY-MM-DD", "amount": "-45.99", "payee": "Merchant name"}
  ]
}

Rules:
- date must be YYYY-MM-DD. If only MM/DD is given, infer the year from the statement header.
- amount must be a decimal string. Use NEGATIVE for withdrawals, debits, charges, fees, purchases. Use POSITIVE for deposits, credits, payments received.
- payee is the merchant name or description. Keep it concise.
- SKIP: balance rows, running totals, section headers, summary rows, service charge rows.
- Output ONLY the JSON object. No explanation, no markdown.

Bank statement text:
"""

_DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m/%d", "%Y%m%d"]


def _parse_date_str(s: str) -> str | None:
    """Normalise whatever the model returns to YYYY-MM-DD."""
    s = s.strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


async def parse_with_ollama(
    pages_text: list[str],
    ollama_url: str,
    model: str,
) -> ParseResult:
    rows: list[ParsedRow] = []
    errors: list[ParseError] = []

    # Process up to 6 pages; send each page separately to stay within context
    async with httpx.AsyncClient(timeout=120.0) as client:
        # Quick reachability check
        try:
            await client.get(f"{ollama_url}/api/tags")
        except Exception as exc:
            return ParseResult(
                rows=[],
                errors=[ParseError(0, "ollama", f"Ollama not reachable at {ollama_url}: {exc}")],
                headers=[],
            )

        for page_num, page_text in enumerate(pages_text[:6], start=1):
            page_text = page_text.strip()
            if not page_text:
                continue

            # Trim to ~3000 chars to stay within small-model context
            trimmed = page_text[:3000]

            try:
                resp = await client.post(
                    f"{ollama_url}/api/chat",
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": _PROMPT + trimmed}],
                        "stream": False,
                        "format": "json",
                        "options": {"temperature": 0},
                    },
                )
                resp.raise_for_status()
            except httpx.HTTPError as exc:
                errors.append(ParseError(page_num, "ollama", f"Request failed: {exc}"))
                continue

            raw_content = resp.json().get("message", {}).get("content", "")

            # Extract JSON from the response (model may wrap in markdown)
            json_match = re.search(r"\{.*\}", raw_content, re.DOTALL)
            if not json_match:
                errors.append(ParseError(page_num, "ollama", "No JSON in model response"))
                continue

            try:
                parsed = json.loads(json_match.group())
                transactions = parsed.get("transactions", [])
            except json.JSONDecodeError as exc:
                errors.append(ParseError(page_num, "ollama", f"Invalid JSON: {exc}"))
                continue

            for i, tx in enumerate(transactions):
                date_str = _parse_date_str(str(tx.get("date", "")))
                if not date_str:
                    errors.append(ParseError(page_num, "date", f"Bad date: {tx.get('date')!r}"))
                    continue

                try:
                    amount = Decimal(str(tx.get("amount", "0")).replace(",", ""))
                except InvalidOperation:
                    errors.append(ParseError(page_num, "amount", f"Bad amount: {tx.get('amount')!r}"))
                    continue

                from datetime import date as date_type
                parsed_date = datetime.strptime(date_str, "%Y-%m-%d").date()
                rows.append(ParsedRow(
                    date=parsed_date,
                    amount=amount,
                    payee=str(tx.get("payee", "")).strip(),
                    memo="",
                    raw={},
                ))

    return ParseResult(rows=rows, errors=errors, headers=[])
