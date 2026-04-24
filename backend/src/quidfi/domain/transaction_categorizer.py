from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    import uuid
    from decimal import Decimal

_DDG_URL = "https://api.duckduckgo.com/"
_DDG_TIMEOUT = 5.0
_DDG_CONCURRENCY = 5
_DDG_DESC_MAX_LEN = 120


async def _ddg_lookup(payee: str, client: httpx.AsyncClient) -> str:
    try:
        resp = await client.get(
            _DDG_URL,
            params={"q": payee, "format": "json", "no_html": "1", "skip_disambig": "1"},
            timeout=_DDG_TIMEOUT,
        )
        resp.raise_for_status()
        data = resp.json()
        text = data.get("AbstractText", "").strip()
        if not text:
            topics = data.get("RelatedTopics", [])
            if topics and isinstance(topics[0], dict):
                text = topics[0].get("Text", "").strip()
        return text[:_DDG_DESC_MAX_LEN] if text else ""
    except Exception:
        return ""


_DDG_MAX_PAYEES = 25


async def search_payee_descriptions(payees: list[str]) -> dict[str, str]:
    """Return payee → short description for any payees DuckDuckGo recognises."""
    unique = list({p.strip() for p in payees if p and len(p.strip()) >= 2})[:_DDG_MAX_PAYEES]
    if not unique:
        return {}

    sem = asyncio.Semaphore(_DDG_CONCURRENCY)

    async def bounded(payee: str, client: httpx.AsyncClient) -> tuple[str, str]:
        async with sem:
            return payee, await _ddg_lookup(payee, client)

    async with httpx.AsyncClient() as client:
        results = await asyncio.gather(*[bounded(p, client) for p in unique])

    return {payee: desc for payee, desc in results if desc}


@dataclass(slots=True)
class CategorizationTransaction:
    id: uuid.UUID
    date: str
    amount: Decimal
    payee: str
    memo: str


@dataclass(slots=True)
class CategorizationCategory:
    id: uuid.UUID
    name: str
    group_name: str | None
    type: str


@dataclass(slots=True)
class CategorizationSuggestion:
    transaction_id: uuid.UUID
    category_id: uuid.UUID | None
    reason: str = ""
    source: str = "ai"


@dataclass(slots=True)
class CategorizationRule:
    match_payee_regex: str
    category_name: str


@dataclass(slots=True)
class CategorizationResult:
    suggestions: list[CategorizationSuggestion]
    errors: list[str]


_BATCH_SIZE = 4
_OLLAMA_TIMEOUT_SECONDS = 360.0

_PROMPT = """\
Categorize these personal finance transactions using the provided categories.

Output ONLY valid JSON in this exact shape:
{{
  "suggestions": [
    {{
      "transaction_key": "t1",
      "category_key": "c1-or-null",
      "reason": "short explanation"
    }}
  ]
}}

Rules:
- Choose the single best category for each transaction.
- Use null if none of the categories are a good fit.
- Prefer expense categories for negative amounts, income categories for positive amounts.
- Use transfer categories only for obvious transfers, card payments, account moves, or cash movement.
- If a payee_description field is present, use it to inform your choice.
- If a learned_rule matches a payee, use it — it overrides your own judgment.
- Reason must be short, under 12 words.
- Output ONLY JSON. No markdown or commentary.

Categories:
{categories_json}
{learned_rules_section}
Transactions:
{transactions_json}
"""

_LEARNED_RULES_SECTION = """\
User-confirmed categorizations (treat these as ground truth):
{rules_list}

"""


async def categorize_with_ollama(
    transactions: list[CategorizationTransaction],
    categories: list[CategorizationCategory],
    ollama_url: str,
    model: str,
    payee_descriptions: dict[str, str] | None = None,
    learned_rules: list[CategorizationRule] | None = None,
) -> CategorizationResult:
    if not transactions:
        return CategorizationResult(suggestions=[], errors=[])

    async with httpx.AsyncClient(timeout=_OLLAMA_TIMEOUT_SECONDS) as client:
        try:
            await client.get(f"{ollama_url}/api/tags")
        except Exception as exc:
            return CategorizationResult(
                suggestions=[],
                errors=[f"Ollama not reachable at {ollama_url}: {exc}"],
            )

        suggestions: list[CategorizationSuggestion] = []
        errors: list[str] = []
        for i in range(0, len(transactions), _BATCH_SIZE):
            batch = transactions[i:i + _BATCH_SIZE]
            tx_dicts = []
            for j, tx in enumerate(batch):
                d: dict = {
                    "key": f"t{j + 1}",
                    "date": tx.date,
                    "amount": str(tx.amount),
                    "payee": tx.payee,
                    "memo": tx.memo,
                }
                if payee_descriptions and (desc := payee_descriptions.get(tx.payee.strip())):
                    d["payee_description"] = desc
                tx_dicts.append(d)
            transactions_json = json.dumps(tx_dicts, ensure_ascii=True)
            category_key_map = {f"c{j + 1}": category for j, category in enumerate(categories)}
            category_prompt_json = json.dumps(
                [
                    {
                        "key": key,
                        "name": f"{category.group_name or 'Other'} / {category.name}",
                        "type": category.type,
                    }
                    for key, category in category_key_map.items()
                ],
                ensure_ascii=True,
            )
            if learned_rules:
                rules_list = "\n".join(
                    f"- {r.match_payee_regex} → {r.category_name}"
                    for r in learned_rules
                )
                learned_rules_section = _LEARNED_RULES_SECTION.format(rules_list=rules_list)
            else:
                learned_rules_section = ""

            try:
                resp = await client.post(
                    f"{ollama_url}/api/chat",
                    json={
                        "model": model,
                        "messages": [
                            {
                                "role": "user",
                                "content": _PROMPT.format(
                                    categories_json=category_prompt_json,
                                    transactions_json=transactions_json,
                                    learned_rules_section=learned_rules_section,
                                ),
                            }
                        ],
                    "stream": False,
                    "format": "json",
                    "options": {
                        "temperature": 0,
                        "num_predict": 200,
                    },
                },
            )
                resp.raise_for_status()
            except httpx.HTTPStatusError as exc:
                detail = exc.response.text[:300].strip()
                errors.append(
                    f"Categorization request failed for batch {i // _BATCH_SIZE + 1}: "
                    f"{exc.response.status_code} {detail or exc}"
                )
                continue
            except httpx.HTTPError as exc:
                errors.append(f"Categorization request failed for batch {i // _BATCH_SIZE + 1}: {exc}")
                continue

            raw_content = resp.json().get("message", {}).get("content", "")
            json_match = re.search(r"\{.*\}", raw_content, re.DOTALL)
            if not json_match:
                errors.append(f"No JSON in Ollama categorization response for batch {i // _BATCH_SIZE + 1}")
                continue

            try:
                parsed = json.loads(json_match.group())
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSON in Ollama categorization response for batch {i // _BATCH_SIZE + 1}: {exc}")
                continue

            batch_result = _parse_suggestions(parsed, batch, category_key_map)
            suggestions.extend(batch_result.suggestions)
            errors.extend(batch_result.errors)

    return CategorizationResult(suggestions=suggestions, errors=errors)


def _parse_suggestions(
    parsed: dict,
    transactions: list[CategorizationTransaction],
    category_key_map: dict[str, CategorizationCategory],
) -> CategorizationResult:
    tx_key_map = {f"t{i + 1}": tx for i, tx in enumerate(transactions)}
    suggestions: list[CategorizationSuggestion] = []
    errors: list[str] = []

    for item in parsed.get("suggestions", []):
        tx_key_raw = item.get("transaction_key")
        category_key_raw = item.get("category_key")
        reason = str(item.get("reason", "")).strip()

        tx = tx_key_map.get(str(tx_key_raw))
        if tx is None:
            errors.append(f"Unknown transaction_key from model: {tx_key_raw!r}")
            continue

        if category_key_raw in (None, "", "null"):
            category_id = None
        else:
            category = category_key_map.get(str(category_key_raw))
            if category is None:
                errors.append(f"Unknown category_key from model: {category_key_raw!r}")
                continue
            category_id = category.id

        suggestions.append(
            CategorizationSuggestion(
                transaction_id=tx.id,
                category_id=category_id,
                reason=reason,
            )
        )

    return CategorizationResult(suggestions=suggestions, errors=errors)
