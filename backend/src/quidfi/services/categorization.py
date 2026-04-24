"""
Shared categorization service.

Pipeline per batch:
  1. Check Redis payee cache → assign cached categories instantly
  2. Deterministic categorizer (rules + history matching) on the rest
  3. Ollama AI on whatever is still unmatched
  4. Write Ollama results back to Redis cache

The Redis cache means any payee Ollama has seen before is never sent
to Ollama again, even across container restarts (as long as Redis is up).
Rules and historical categorizations live in PostgreSQL and survive all
container restarts without Redis.
"""
from __future__ import annotations

import logging
import uuid
from typing import TYPE_CHECKING

import redis.asyncio as aioredis

from quidfi.core.config import settings
from quidfi.domain.deterministic_categorizer import (
    DeterministicTransaction,
    HistoricalCategorization,
    categorize_transactions_deterministically,
)
from quidfi.domain.transaction_categorizer import (
    CategorizationCategory,
    CategorizationRule,
    CategorizationTransaction,
    categorize_with_ollama,
)
from quidfi.repositories.categories import CategoryRepository
from quidfi.repositories.rules import RuleRepository
from quidfi.repositories.transactions import TransactionRepository

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)

_PAYEE_CACHE_TTL = 60 * 60 * 24 * 30  # 30 days
_PAYEE_PREFIX = "payee_cat"


def _payee_key(household_id: uuid.UUID, payee: str) -> str:
    return f"{_PAYEE_PREFIX}:{household_id}:{payee.lower().strip()}"


async def _get_cached(
    redis: aioredis.Redis,  # type: ignore[type-arg]
    household_id: uuid.UUID,
    payee: str,
) -> uuid.UUID | None:
    raw = await redis.get(_payee_key(household_id, payee))
    if raw:
        try:
            return uuid.UUID(raw if isinstance(raw, str) else raw.decode())
        except ValueError:
            pass
    return None


async def _set_cached(
    redis: aioredis.Redis,  # type: ignore[type-arg]
    household_id: uuid.UUID,
    payee: str,
    category_id: uuid.UUID,
) -> None:
    await redis.set(_payee_key(household_id, payee), str(category_id), ex=_PAYEE_CACHE_TTL)


async def _warm_cache_from_history(
    redis: aioredis.Redis,  # type: ignore[type-arg]
    household_id: uuid.UUID,
    all_txs: list,
) -> None:
    """Pre-populate cache from all already-categorized transactions.
    Uses a pipeline for efficiency. Only sets keys that don't exist yet."""
    pipe = redis.pipeline()
    for tx in all_txs:
        if tx.category_id and tx.payee:
            key = _payee_key(household_id, tx.payee)
            pipe.set(key, str(tx.category_id), ex=_PAYEE_CACHE_TTL, nx=True)
    await pipe.execute()


async def run_categorization(
    db: AsyncSession,
    redis: aioredis.Redis,  # type: ignore[type-arg]
    household_id: uuid.UUID,
    user_id: uuid.UUID,
    tx_ids: list[uuid.UUID] | None = None,
) -> tuple[int, int, list[str]]:
    """
    Categorize transactions.
    tx_ids=None means all uncategorized in the household.
    Returns (updated, skipped, errors).
    """
    tx_repo = TransactionRepository(db)
    all_txs = await tx_repo.list_all(household_id)

    if tx_ids is not None:
        id_set = set(tx_ids)
        targets = [t for t in all_txs if t.id in id_set and t.category_id is None]
    else:
        targets = [t for t in all_txs if t.category_id is None]

    if not targets:
        return 0, 0, []

    category_repo = CategoryRepository(db)
    categories = await category_repo.list(household_id)
    if not categories:
        categories = await category_repo.seed_defaults(household_id)
        await db.commit()

    cat_by_id = {c.id: c for c in categories}

    raw_rules = await RuleRepository(db).list(household_id)
    rule_specs = []
    from quidfi.domain.rule_engine import RuleSpec
    for r in raw_rules:
        rule_specs.append(RuleSpec(
            match_payee_regex=r.match_payee_regex,
            match_amount_min=r.match_amount_min,
            match_amount_max=r.match_amount_max,
            match_account_id=r.match_account_id,
            action_category_id=r.action_category_id,
            action_payee=r.action_payee,
        ))
    learned_rules = [
        CategorizationRule(
            match_payee_regex=r.match_payee_regex,
            category_name=(
                f"{cat_by_id[r.action_category_id].group_name or ''}/"
                f"{cat_by_id[r.action_category_id].name}"
            ) if r.action_category_id in cat_by_id else "",
        )
        for r in raw_rules
        if r.match_payee_regex and r.action_category_id and r.action_category_id in cat_by_id
    ]

    # Warm the Redis cache from transaction history (nx=True: don't overwrite manual choices)
    await _warm_cache_from_history(redis, household_id, all_txs)

    # Step 1: Redis cache lookup — assign instantly without touching Ollama
    cache_hits: dict[uuid.UUID, uuid.UUID] = {}   # tx_id → category_id
    cache_misses: list = []
    for tx in targets:
        cached = await _get_cached(redis, household_id, tx.payee)
        if cached and cached in cat_by_id:
            cache_hits[tx.id] = cached
        else:
            cache_misses.append(tx)

    # Step 2: Deterministic categorizer on cache misses
    deterministic = categorize_transactions_deterministically(
        transactions=[
            DeterministicTransaction(
                id=tx.id,
                account_id=tx.account_id,
                amount=tx.amount,
                payee=tx.payee,
                memo=tx.memo,
            )
            for tx in cache_misses
        ],
        categories=categories,
        categorized_history=[
            HistoricalCategorization(payee=tx.payee, category_id=tx.category_id)
            for tx in all_txs
            if tx.category_id is not None
        ],
        rules=rule_specs,
    )

    # Step 3: Ollama on whatever deterministic couldn't handle
    ollama_remaining = [
        tx for tx in cache_misses
        if tx.id in deterministic.unmatched_transaction_ids
    ]

    ollama_errors: list[str] = []
    ollama_suggestions = []
    if ollama_remaining:
        log.info(
            "running ollama categorization",
            household_id=str(household_id),
            count=len(ollama_remaining),
        )
        result = await categorize_with_ollama(
            transactions=[
                CategorizationTransaction(
                    id=tx.id,
                    date=tx.date.isoformat(),
                    amount=tx.amount,
                    payee=tx.payee,
                    memo=tx.memo,
                )
                for tx in ollama_remaining
            ],
            categories=[
                CategorizationCategory(
                    id=c.id,
                    name=c.name,
                    group_name=c.group_name,
                    type=c.type.value,
                )
                for c in categories
            ],
            ollama_url=settings.ollama_url,
            model=settings.ollama_model,
            payee_descriptions=None,
            learned_rules=learned_rules or None,
        )
        ollama_suggestions = result.suggestions
        ollama_errors = result.errors

        # Cache Ollama results so the same payee is never sent to Ollama again
        tx_map = {tx.id: tx for tx in ollama_remaining}
        for suggestion in ollama_suggestions:
            if suggestion.category_id:
                tx = tx_map.get(suggestion.transaction_id)
                if tx:
                    await _set_cached(redis, household_id, tx.payee, suggestion.category_id)

    # Apply everything to DB
    tx_by_id = {tx.id: tx for tx in targets}
    updated = 0

    for tx_id, cat_id in cache_hits.items():
        tx = tx_by_id[tx_id]
        await tx_repo.update(tx, user_id=user_id, category_id=cat_id, category_source="history")
        updated += 1

    for suggestion in [*deterministic.suggestions, *ollama_suggestions]:
        if suggestion.category_id is None:
            continue
        tx = tx_by_id.get(suggestion.transaction_id)
        if not tx or tx.category_id is not None:
            continue
        await tx_repo.update(
            tx,
            user_id=user_id,
            category_id=suggestion.category_id,
            category_source=suggestion.source,
        )
        updated += 1

    await db.commit()
    skipped = len(targets) - updated
    log.info(
        "categorization complete",
        household_id=str(household_id),
        updated=updated,
        skipped=skipped,
        errors=len(ollama_errors),
    )
    return updated, skipped, ollama_errors


async def run_categorization_background(
    redis: aioredis.Redis,  # type: ignore[type-arg]
    household_id: uuid.UUID,
    user_id: uuid.UUID,
    tx_ids: list[uuid.UUID],
) -> None:
    """Entry point for FastAPI BackgroundTasks — opens its own DB session."""
    from quidfi.db.session import get_db
    try:
        async for db in get_db():
            await run_categorization(db, redis, household_id, user_id, tx_ids)
    except Exception:
        log.exception(
            "background categorization failed",
            household_id=str(household_id),
        )
