from __future__ import annotations

# ruff: noqa: TC001,TC003
import datetime
import uuid
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel

from quidfi.api.deps import CurrentHouseholdDep, CurrentUserIdDep, DbDep
from quidfi.core.config import settings
from quidfi.domain.rule_engine import RuleSpec
from quidfi.domain.transaction_categorizer import (
    CategorizationCategory,
    CategorizationRule,
    CategorizationTransaction,
    categorize_with_ollama,
    search_payee_descriptions,
)
from quidfi.repositories.transactions import TransactionRepository

router = APIRouter(prefix="/transactions", tags=["transactions"])


class SplitIn(BaseModel):
    category_id: uuid.UUID | None = None
    amount: Decimal
    memo: str = ""


class SplitOut(BaseModel):
    id: uuid.UUID
    category_id: uuid.UUID | None
    amount: str
    memo: str


class TransactionCreate(BaseModel):
    account_id: uuid.UUID
    date: datetime.date
    amount: Decimal
    payee: str = ""
    memo: str = ""
    category_id: uuid.UUID | None = None
    cleared: bool = False


class TransactionUpdate(BaseModel):
    date: datetime.date | None = None
    amount: Decimal | None = None
    payee: str | None = None
    memo: str | None = None
    category_id: uuid.UUID | None = None
    cleared: bool | None = None
    reconciled: bool | None = None


class TransactionOut(BaseModel):
    id: uuid.UUID
    account_id: uuid.UUID
    date: datetime.date
    amount: str
    payee: str
    memo: str
    category_id: uuid.UUID | None
    category_source: str | None
    cleared: bool
    reconciled: bool
    splits: list[SplitOut]


class ReclassifyPayeeRequest(BaseModel):
    payee: str
    new_category_id: uuid.UUID


class CategorizeTransactionsRequest(BaseModel):
    transaction_ids: list[uuid.UUID]


class CategorizeTransactionsResponse(BaseModel):
    updated: int
    skipped: int
    errors: list[str]


def _to_out(tx: object) -> TransactionOut:
    from quidfi.db.models import Transaction
    assert isinstance(tx, Transaction)
    return TransactionOut(
        id=tx.id,
        account_id=tx.account_id,
        date=tx.date,
        amount=str(tx.amount),
        payee=tx.payee,
        memo=tx.memo,
        category_id=tx.category_id,
        category_source=tx.category_source,
        cleared=tx.cleared,
        reconciled=tx.reconciled,
        splits=[
            SplitOut(
                id=s.id,
                category_id=s.category_id,
                amount=str(s.amount),
                memo=s.memo,
            )
            for s in tx.splits
        ],
    )


@router.get("", response_model=list[TransactionOut])
async def list_transactions(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    account_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    date_from: datetime.date | None = None,
    date_to: datetime.date | None = None,
    search: str | None = None,
    cleared: bool | None = None,
    cursor: uuid.UUID | None = None,
    limit: int = Query(default=50, le=200),
) -> list[TransactionOut]:
    repo = TransactionRepository(db)
    txs = await repo.list(
        household_id=household_id,
        account_id=account_id,
        category_id=category_id,
        date_from=date_from,
        date_to=date_to,
        search=search,
        cleared=cleared,
        cursor=cursor,
        limit=limit,
    )
    return [_to_out(tx) for tx in txs]


@router.post("", response_model=TransactionOut, status_code=status.HTTP_201_CREATED)
async def create_transaction(
    body: TransactionCreate,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> TransactionOut:
    repo = TransactionRepository(db)
    tx = await repo.create(
        household_id=household_id,
        user_id=user_id,
        account_id=body.account_id,
        date=body.date,
        amount=body.amount,
        payee=body.payee,
        memo=body.memo,
        category_id=body.category_id,
        cleared=body.cleared,
    )
    await db.commit()
    tx = await repo.get(household_id, tx.id)
    return _to_out(tx)


@router.post("/reclassify-payee", status_code=status.HTTP_204_NO_CONTENT)
async def reclassify_payee(
    body: ReclassifyPayeeRequest,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    tx_repo = TransactionRepository(db)
    rule_repo = RuleRepository(db)
    await tx_repo.bulk_update_by_payee(
        household_id=household_id,
        user_id=user_id,
        payee=body.payee,
        new_category_id=body.new_category_id,
    )
    await rule_repo.upsert_for_payee(
        household_id=household_id,
        payee=body.payee,
        category_id=body.new_category_id,
    )
    await db.commit()


@router.get("/{tx_id}", response_model=TransactionOut)
async def get_transaction(
    tx_id: uuid.UUID, db: DbDep, household_id: CurrentHouseholdDep
) -> TransactionOut:
    repo = TransactionRepository(db)
    tx = await repo.get(household_id, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    return _to_out(tx)


@router.patch("/{tx_id}", response_model=TransactionOut)
async def update_transaction(
    tx_id: uuid.UUID,
    body: TransactionUpdate,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> TransactionOut:
    repo = TransactionRepository(db)
    tx = await repo.get(household_id, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    updates = body.model_dump(exclude_none=True)
    if "category_id" in updates:
        updates["category_source"] = "manual"
    tx = await repo.update(tx, user_id=user_id, **updates)
    await db.commit()
    tx = await repo.get(household_id, tx_id)
    return _to_out(tx)


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_transaction(
    tx_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    repo = TransactionRepository(db)
    tx = await repo.get(household_id, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    await repo.delete(tx, user_id=user_id)
    await db.commit()


@router.post("/{tx_id}/splits", response_model=TransactionOut)
async def set_splits(
    tx_id: uuid.UUID,
    splits: list[SplitIn],
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> TransactionOut:
    repo = TransactionRepository(db)
    tx = await repo.get(household_id, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    tx = await repo.set_splits(
        tx,
        user_id=user_id,
        splits=[s.model_dump() for s in splits],
    )
    await db.commit()
    tx = await repo.get(household_id, tx_id)
    return _to_out(tx)


@router.post("/categorize-uncategorized", response_model=CategorizeTransactionsResponse)
async def categorize_all_uncategorized(
    request: Request,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> CategorizeTransactionsResponse:
    from quidfi.services.categorization import run_categorization
    updated, skipped, errors = await run_categorization(
        db, request.app.state.redis, household_id, user_id, tx_ids=None,
    )
    return CategorizeTransactionsResponse(updated=updated, skipped=skipped, errors=errors)


@router.post("/categorize", response_model=CategorizeTransactionsResponse)
async def categorize_transactions(
    body: CategorizeTransactionsRequest,
    request: Request,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
    use_web_search: bool = Query(default=False),
) -> CategorizeTransactionsResponse:
    tx_ids = list(dict.fromkeys(body.transaction_ids))
    if not tx_ids:
        return CategorizeTransactionsResponse(updated=0, skipped=0, errors=[])

    if use_web_search:
        # Web search path still uses the old inline flow so we can inject payee_descriptions
        from quidfi.repositories.categories import CategoryRepository as CR
        from quidfi.repositories.rules import RuleRepository as RR
        tx_repo = TransactionRepository(db)
        all_txs = await tx_repo.list_all(household_id)
        targets = [t for t in all_txs if t.id in set(tx_ids) and t.category_id is None]
        if not targets:
            return CategorizeTransactionsResponse(updated=0, skipped=len(tx_ids), errors=[])
        categories = await CR(db).list(household_id)
        cat_by_id = {c.id: c for c in categories}
        raw_rules = await RR(db).list(household_id)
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
        payee_descriptions = await search_payee_descriptions([tx.payee for tx in targets])
        ollama_result = await categorize_with_ollama(
            transactions=[
                CategorizationTransaction(
                    id=tx.id, date=tx.date.isoformat(),
                    amount=tx.amount, payee=tx.payee, memo=tx.memo,
                ) for tx in targets
            ],
            categories=[
                CategorizationCategory(id=c.id, name=c.name, group_name=c.group_name, type=c.type.value)
                for c in categories
            ],
            ollama_url=settings.ollama_url,
            model=settings.ollama_model,
            payee_descriptions=payee_descriptions or None,
            learned_rules=learned_rules or None,
        )
        for s in ollama_result.suggestions:
            s.source = "ai_web"
        updated = 0
        tx_by_id = {tx.id: tx for tx in targets}
        for s in ollama_result.suggestions:
            if s.category_id is None:
                continue
            tx = tx_by_id.get(s.transaction_id)
            if tx:
                await tx_repo.update(tx, user_id=user_id, category_id=s.category_id, category_source="ai_web")
                updated += 1
        await db.commit()
        return CategorizeTransactionsResponse(
            updated=updated,
            skipped=len(targets) - updated,
            errors=ollama_result.errors,
        )

    from quidfi.services.categorization import run_categorization
    updated, skipped, errors = await run_categorization(
        db, request.app.state.redis, household_id, user_id, tx_ids=[uuid.UUID(str(i)) for i in tx_ids],
    )
    return CategorizeTransactionsResponse(updated=updated, skipped=skipped, errors=errors)


def _to_rule_spec(rule: object) -> RuleSpec:
    return RuleSpec(
        id=rule.id,
        priority=rule.priority,
        match_payee_regex=rule.match_payee_regex,
        match_amount_min=rule.match_amount_min,
        match_amount_max=rule.match_amount_max,
        match_account_id=rule.match_account_id,
        action_category_id=rule.action_category_id,
        action_payee=rule.action_payee,
    )


# ── Transfer detection ────────────────────────────────────────────────────────

class TransferProposal(BaseModel):
    tx1_id: uuid.UUID
    tx2_id: uuid.UUID
    tx1_date: datetime.date
    tx2_date: datetime.date
    tx1_payee: str
    tx2_payee: str
    tx1_account_id: uuid.UUID
    tx2_account_id: uuid.UUID
    amount: str
    date_diff_days: int
    confidence: str  # "high" | "medium"


class DetectTransfersResponse(BaseModel):
    auto_linked: int
    proposals: list[TransferProposal]


class LinkTransferRequest(BaseModel):
    paired_tx_id: uuid.UUID


@router.post("/detect-transfers", response_model=DetectTransfersResponse)
async def detect_transfers(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
    auto_link_days: int = Query(default=1, ge=0, le=3),
    propose_days: int = Query(default=5, ge=1, le=14),
) -> DetectTransfersResponse:
    tx_repo = TransactionRepository(db)
    all_txs = await tx_repo.list_all(household_id)

    unlinked = [tx for tx in all_txs if tx.transfer_id is None]
    proposals: list[TransferProposal] = []
    auto_linked = 0
    linked_ids: set[uuid.UUID] = set()

    for i, tx1 in enumerate(unlinked):
        if tx1.id in linked_ids:
            continue
        for tx2 in unlinked[i + 1:]:
            if tx2.id in linked_ids:
                continue
            if tx1.account_id == tx2.account_id:
                continue
            # Amount must be exactly opposite (true internal transfer) or both negative
            # (credit card payment: checking debit + credit card payment both negative)
            diff = abs(tx1.amount + tx2.amount)
            amount_matches = diff < Decimal("0.02")
            if not amount_matches:
                continue
            date_diff = abs((tx1.date - tx2.date).days)
            if date_diff > propose_days:
                continue

            confidence = "high" if date_diff <= auto_link_days else "medium"

            if confidence == "high":
                await tx_repo.update(tx1, user_id=user_id, transfer_id=tx2.id)
                await tx_repo.update(tx2, user_id=user_id, transfer_id=tx1.id)
                linked_ids.add(tx1.id)
                linked_ids.add(tx2.id)
                auto_linked += 1
                break
            else:
                proposals.append(TransferProposal(
                    tx1_id=tx1.id,
                    tx2_id=tx2.id,
                    tx1_date=tx1.date,
                    tx2_date=tx2.date,
                    tx1_payee=tx1.payee,
                    tx2_payee=tx2.payee,
                    tx1_account_id=tx1.account_id,
                    tx2_account_id=tx2.account_id,
                    amount=str(abs(tx1.amount)),
                    date_diff_days=date_diff,
                    confidence=confidence,
                ))
                break

    await db.commit()
    # Deduplicate proposals and cap to top 50
    proposals = proposals[:50]
    return DetectTransfersResponse(auto_linked=auto_linked, proposals=proposals)


@router.post("/{tx_id}/link-transfer", status_code=status.HTTP_204_NO_CONTENT)
async def link_transfer(
    tx_id: uuid.UUID,
    body: LinkTransferRequest,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    tx_repo = TransactionRepository(db)
    tx1 = await tx_repo.get(household_id, tx_id)
    tx2 = await tx_repo.get(household_id, body.paired_tx_id)
    if not tx1 or not tx2:
        raise HTTPException(status_code=404, detail="Transaction not found")
    await tx_repo.update(tx1, user_id=user_id, transfer_id=tx2.id)
    await tx_repo.update(tx2, user_id=user_id, transfer_id=tx1.id)
    await db.commit()


@router.delete("/{tx_id}/link-transfer", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_transfer(
    tx_id: uuid.UUID,
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> None:
    tx_repo = TransactionRepository(db)
    tx = await tx_repo.get(household_id, tx_id)
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")
    if tx.transfer_id:
        paired = await tx_repo.get(household_id, tx.transfer_id)
        if paired:
            await tx_repo.update(paired, user_id=user_id, transfer_id=None)
    await tx_repo.update(tx, user_id=user_id, transfer_id=None)
    await db.commit()


# ── Merchant normalization ────────────────────────────────────────────────────

class ApplyRulesResponse(BaseModel):
    updated_payee: int
    updated_category: int


@router.post("/apply-rules", response_model=ApplyRulesResponse)
async def apply_rules_to_all(
    db: DbDep,
    household_id: CurrentHouseholdDep,
    user_id: CurrentUserIdDep,
) -> ApplyRulesResponse:
    """Re-run the rule engine over all transactions, updating payee and category where rules match."""
    from quidfi.domain.rule_engine import TransactionCandidate, apply_rules
    tx_repo = TransactionRepository(db)
    raw_rules = await RuleRepository(db).list(household_id)
    rule_specs = [_to_rule_spec(r) for r in raw_rules]
    if not rule_specs:
        return ApplyRulesResponse(updated_payee=0, updated_category=0)

    all_txs = await tx_repo.list_all(household_id)
    updated_payee = 0
    updated_category = 0

    for tx in all_txs:
        candidate = TransactionCandidate(
            account_id=tx.account_id,
            amount=tx.amount,
            payee=tx.payee,
            memo=tx.memo,
        )
        result = apply_rules(candidate, rule_specs)
        updates: dict = {}
        if result.payee != tx.payee:
            updates["payee"] = result.payee
            updated_payee += 1
        if result.category_id is not None and result.category_id != tx.category_id:
            updates["category_id"] = result.category_id
            updates["category_source"] = "rule"
            updated_category += 1
        if updates:
            await tx_repo.update(tx, user_id=user_id, **updates)

    await db.commit()
    return ApplyRulesResponse(updated_payee=updated_payee, updated_category=updated_category)
