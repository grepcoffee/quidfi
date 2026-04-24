from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import TYPE_CHECKING

from quidfi.domain.rule_engine import RuleSpec, TransactionCandidate, apply_rules
from quidfi.domain.transaction_categorizer import CategorizationSuggestion

if TYPE_CHECKING:
    import uuid
    from decimal import Decimal


_LEADING_NOISE_TOKENS = {
    "aplpay",
    "apple",
    "pay",
    "tst",
    "sq",
    "dd",
    "sp",
    "bt",
    "pos",
    "visa",
    "mc",
    "dbt",
    "debit",
    "purchase",
    "online",
    "checkcard",
}

_GENERIC_TOKENS = {
    "a",
    "an",
    "and",
    "by",
    "card",
    "cards",
    "city",
    "com",
    "dba",
    "for",
    "from",
    "id",
    "inc",
    "llc",
    "of",
    "on",
    "online",
    "payment",
    "plan",
    "plans",
    "premium",
    "rebill",
    "standard",
    "store",
    "stores",
    "the",
    "to",
    "web",
    "www",
}

_STATE_TOKENS = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "dc", "de", "fl", "ga", "hi", "ia",
    "id", "il", "in", "ks", "ky", "la", "ma", "md", "me", "mi", "mn", "mo", "ms",
    "mt", "nc", "nd", "ne", "nh", "nj", "nm", "nv", "ny", "oh", "ok", "or", "pa",
    "ri", "sc", "sd", "tn", "tx", "ut", "va", "vt", "wa", "wi", "wv", "wy",
}

_KEYWORD_SPECS: list[tuple[str, tuple[tuple[str, str], ...], str]] = [
    (
        r"\bamerican express ach pmt\b",
        (("Transfer", "Credit Card Payment"), ("Transfer", "Transfer")),
        "credit card payment keyword",
    ),
    (
        r"\bzelle payment to\b",
        (("Transfer", "Transfer"),),
        "person-to-person transfer keyword",
    ),
    (
        r"\bzelle payment from international pentecostal assemb\b|\bou health pr payment\b",
        (("Income", "Business Income"), ("Income", "Salary / Wages")),
        "income keyword",
    ),
    (
        r"\bzelle payment from\b",
        (("Income", "Gifts Received"), ("Income", "Other Income")),
        "incoming zelle keyword",
    ),
    (
        r"\bokc utility\b|\bverizon\b|\btmobile\b",
        (("Housing", "Utilities"), ("Housing", "Phone / Mobile")),
        "utility keyword",
    ),
    (
        r"\b(pikepass|passny|toll)\b",
        (("Transport", "Toll"), ("Transport", "Parking & Tolls")),
        "toll keyword",
    ),
    (
        r"\b(shell|racetrac|chevron|exxon|phillips|conoco|qt\b|quicktrip)\b",
        (("Transport", "Gas"),),
        "gas keyword",
    ),
    (
        r"\b(airbnb|avis|viator|resort|marriott|honua kai)\b",
        (("Transport", "Flights & Travel"),),
        "travel keyword",
    ),
    (
        r"\b(capcut|adobe|envato|planningcenter\w*|nanit|ring|ccli|anthropic|walmart\+ member)\b",
        (("Entertainment", "Subscriptions"),),
        "subscription keyword",
    ),
    (
        r"\bspotify\b",
        (("Entertainment", "Music"), ("Entertainment", "Subscriptions")),
        "music keyword",
    ),
    (
        r"\b(arvest mortgage|mortgage)\b",
        (("Housing", "Rent / Mortgage"),),
        "mortgage keyword",
    ),
    (
        r"\bgoldman sachs\b.*\btransfer\b|\btransfer\b.*\bgoldman sachs\b",
        (("Transfer", "Transfer"), ("Transfer", "Credit Card Payment")),
        "bank transfer keyword",
    ),
    (
        r"\b(starbucks|swig|gong cha|akamai coffee|maestro cafe|mocha house coffee|"
        r"wild hero coffee|sharetea|summer moon|feng cha|island vintage|"
        r"all about cha|tous les jours|palmieri cafe|enoon cafe|cafe kac)\b",
        (("Food", "Coffee & Cafes"), ("Food", "Restaurants")),
        "coffee keyword",
    ),
    (
        r"\b(whataburger|chick[\s-]*fil[\s-]*a|olive garden|pei ?wei|pizza hut|slim chicken|"
        r"door ?dash|old school bagel|velvet taco|birdies|taj cuisine|sushi bar|"
        r"boulevard steakhouse|cafe kacao|paia fish|leodas|dukes|birdhouse|"
        r"all about cha|ono tacos|carlettis|hummus|riserva|san martin bakery|"
        r"braum|texas roadhou|jimmy johns|sonic|the loka|sandoitch|"
        r"harvey b|gray owl|zamzam)\b",
        (("Food", "Restaurants"), ("Food", "Takeout & Delivery")),
        "restaurant keyword",
    ),
    (
        r"\b(wholefds|whole foods|aldi|costco|trader joe|wal[\s-]*mart supercenter)\b",
        (("Food", "Groceries"),),
        "grocery keyword",
    ),
    (
        r"\bmercy pharmacy\b",
        (("Health", "Pharmacy"),),
        "pharmacy keyword",
    ),
    (
        r"\b(warwick animal|northwest pediatrics|ou health|radiology consultant|pt billing)\b",
        (("Health", "Doctor Visits"),),
        "doctor visit keyword",
    ),
    (
        r"\b(orthofx|1[\s-]*800 contact)\b",
        (("Health", "Dental & Vision"),),
        "vision keyword",
    ),
    (
        r"\b(babylist|carter)\b",
        (("Children", "Baby & Kids Supplies"),),
        "children keyword",
    ),
    (
        r"\b(ross stores|ross dress)\b",
        (("Personal", "Clothing"), ("Housing", "Shopping")),
        "clothing keyword",
    ),
    (
        r"\bb[& ]h photo\b",
        (("Shopping", "Electronics"), ("Housing", "Shopping")),
        "electronics keyword",
    ),
    (
        r"\blowe'?s\b",
        (("Housing", "Repairs & Maintenance"), ("Housing", "Shopping")),
        "home improvement keyword",
    ),
    (
        r"\bikea\b",
        (("Housing", "Furniture & Decor"), ("Housing", "Shopping")),
        "furniture keyword",
    ),
    (
        r"\b(charlies car wash|shine factory|orr nissan)\b",
        (("Transport", "Car Repairs"),),
        "car care keyword",
    ),
    (
        r"\b(smartecarte|airport|port irving)\b",
        (("Transport", "Flights & Travel"),),
        "airport travel keyword",
    ),
    (
        r"\b(zoo|ssa oklahoma city zoo)\b",
        (("Entertainment", "Sports & Recreation"), ("Entertainment", "Movies & Events")),
        "recreation keyword",
    ),
    (
        r"\b(prose)\b",
        (("Personal", "Personal Care"),),
        "personal care keyword",
    ),
    (
        r"\b(whalers general|havens maui|gift card)\b",
        (("Housing", "Shopping"), ("Shopping", "Gifts & Donations")),
        "shopping keyword",
    ),
    (
        r"\b(renewal membership fee)\b",
        (("Financial", "Interest & Charges"), ("Entertainment", "Subscriptions")),
        "fee keyword",
    ),
]


@dataclass(slots=True)
class DeterministicTransaction:
    id: uuid.UUID
    account_id: uuid.UUID
    amount: Decimal
    payee: str
    memo: str


@dataclass(slots=True)
class HistoricalCategorization:
    payee: str
    category_id: uuid.UUID


@dataclass(slots=True)
class DeterministicCategorizationResult:
    suggestions: list[CategorizationSuggestion]
    unmatched_transaction_ids: set[uuid.UUID]


def categorize_transactions_deterministically(
    transactions: list[DeterministicTransaction],
    categories: list[object],
    categorized_history: list[HistoricalCategorization],
    rules: list[RuleSpec],
) -> DeterministicCategorizationResult:
    if not transactions:
        return DeterministicCategorizationResult(suggestions=[], unmatched_transaction_ids=set())

    exact_index, first_three_index, first_two_index, brand_index = _build_history_indexes(
        categorized_history
    )
    keyword_rules = _build_keyword_rules(categories)

    suggestions: list[CategorizationSuggestion] = []
    unmatched_ids: set[uuid.UUID] = set()

    for tx in transactions:
        candidate = TransactionCandidate(
            account_id=tx.account_id,
            amount=tx.amount,
            payee=tx.payee,
            memo=tx.memo,
        )
        ruled = apply_rules(candidate, rules)
        if ruled.category_id is not None:
            suggestions.append(
                CategorizationSuggestion(
                    transaction_id=tx.id,
                    category_id=ruled.category_id,
                    reason="matched saved rule",
                    source="rule",
                )
            )
            continue

        tokens = _significant_tokens(tx.payee)
        full_key = " ".join(tokens)

        if full_key:
            category_id = _pick_confident_category(
                exact_index.get(full_key),
                min_hits=1,
                min_share=1.0,
            )
            if category_id is not None:
                suggestions.append(
                    CategorizationSuggestion(
                        transaction_id=tx.id,
                        category_id=category_id,
                        reason="matched prior merchant",
                        source="history",
                    )
                )
                continue

        first_three = " ".join(tokens[:3])
        if first_three:
            category_id = _pick_confident_category(
                first_three_index.get(first_three),
                min_hits=2,
                min_share=1.0,
            )
            if category_id is not None:
                suggestions.append(
                    CategorizationSuggestion(
                        transaction_id=tx.id,
                        category_id=category_id,
                        reason="matched merchant family",
                        source="history",
                    )
                )
                continue

        first_two = " ".join(tokens[:2])
        if first_two:
            category_id = _pick_confident_category(
                first_two_index.get(first_two),
                min_hits=2,
                min_share=1.0,
            )
            if category_id is not None:
                suggestions.append(
                    CategorizationSuggestion(
                        transaction_id=tx.id,
                        category_id=category_id,
                        reason="matched merchant family",
                        source="history",
                    )
                )
                continue

        brand_key = tokens[0] if tokens else ""
        if len(brand_key) >= 4:
            category_id = _pick_confident_category(
                brand_index.get(brand_key),
                min_hits=3,
                min_share=1.0,
            )
            if category_id is not None:
                suggestions.append(
                    CategorizationSuggestion(
                        transaction_id=tx.id,
                        category_id=category_id,
                        reason="matched merchant brand",
                        source="history",
                    )
                )
                continue

        category_id, reason = _match_keyword_rule(tx.payee, keyword_rules)
        if category_id is not None:
            suggestions.append(
                CategorizationSuggestion(
                    transaction_id=tx.id,
                    category_id=category_id,
                    reason=reason,
                    source="history",
                )
            )
            continue

        unmatched_ids.add(tx.id)

    return DeterministicCategorizationResult(
        suggestions=suggestions,
        unmatched_transaction_ids=unmatched_ids,
    )


def _build_history_indexes(
    categorized_history: list[HistoricalCategorization],
) -> tuple[
    dict[str, Counter],
    dict[str, Counter],
    dict[str, Counter],
    dict[str, Counter],
]:
    exact_index: dict[str, Counter] = defaultdict(Counter)
    first_three_index: dict[str, Counter] = defaultdict(Counter)
    first_two_index: dict[str, Counter] = defaultdict(Counter)
    brand_index: dict[str, Counter] = defaultdict(Counter)

    for tx in categorized_history:
        tokens = _significant_tokens(tx.payee)
        if not tokens:
            continue
        exact_index[" ".join(tokens)][tx.category_id] += 1
        if len(tokens) >= 3:
            first_three_index[" ".join(tokens[:3])][tx.category_id] += 1
        if len(tokens) >= 2:
            first_two_index[" ".join(tokens[:2])][tx.category_id] += 1
        brand_index[tokens[0]][tx.category_id] += 1

    return exact_index, first_three_index, first_two_index, brand_index


def _significant_tokens(payee: str) -> list[str]:
    cleaned = payee.lower().replace("&", " and ")
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned)
    tokens = [token for token in cleaned.split() if token]

    while tokens and (tokens[0] in _LEADING_NOISE_TOKENS or _is_numeric_token(tokens[0])):
        tokens.pop(0)

    significant: list[str] = []
    for token in tokens:
        if _is_numeric_token(token):
            continue
        if token in _GENERIC_TOKENS:
            continue
        if token in _STATE_TOKENS and significant:
            break
        if len(token) <= 1:
            continue
        significant.append(token)

    return significant[:6]


def _is_numeric_token(token: str) -> bool:
    return bool(re.fullmatch(r"\d+", token))


def _pick_confident_category(
    counts: Counter | None,
    *,
    min_hits: int,
    min_share: float,
) -> uuid.UUID | None:
    if not counts:
        return None
    ranked = counts.most_common(2)
    top_category, top_hits = ranked[0]
    total_hits = sum(counts.values())
    second_hits = ranked[1][1] if len(ranked) > 1 else 0

    if top_hits < min_hits:
        return None
    if total_hits <= 0 or (top_hits / total_hits) < min_share:
        return None
    if second_hits and top_hits <= second_hits:
        return None
    return top_category


def _build_keyword_rules(categories: list[object]) -> list[tuple[re.Pattern[str], object, str]]:
    compiled: list[tuple[re.Pattern[str], object, str]] = []
    for pattern, aliases, reason in _KEYWORD_SPECS:
        category_id = _resolve_category_id(categories, aliases)
        if category_id is None:
            continue
        compiled.append((re.compile(pattern, re.IGNORECASE), category_id, reason))
    return compiled


def _resolve_category_id(
    categories: list[object],
    aliases: tuple[tuple[str, str], ...],
) -> object | None:
    for group_name, name in aliases:
        for category in categories:
            category_group = str(getattr(category, "group_name", "") or "").casefold()
            category_name = str(getattr(category, "name", "")).casefold()
            if category_group == group_name.casefold() and category_name == name.casefold():
                return category.id
    return None


def _match_keyword_rule(
    payee: str,
    keyword_rules: list[tuple[re.Pattern[str], object, str]],
) -> tuple[object | None, str]:
    for pattern, category_id, reason in keyword_rules:
        if pattern.search(payee):
            return category_id, reason
    return None, ""
