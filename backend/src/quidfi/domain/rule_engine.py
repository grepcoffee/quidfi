from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass
class TransactionCandidate:
    account_id: uuid.UUID
    amount: Decimal
    payee: str
    memo: str
    category_id: uuid.UUID | None = None


@dataclass
class RuleSpec:
    id: uuid.UUID
    priority: int
    match_payee_regex: str | None
    match_amount_min: Decimal | None
    match_amount_max: Decimal | None
    match_account_id: uuid.UUID | None
    action_category_id: uuid.UUID | None
    action_payee: str | None


def apply_rules(
    tx: TransactionCandidate,
    rules: list[RuleSpec],
) -> TransactionCandidate:
    """Apply rules in priority order (highest first), returning updated candidate.

    First matching rule wins for each field — subsequent rules are skipped
    once category and payee are both resolved.
    """
    sorted_rules = sorted(rules, key=lambda r: r.priority, reverse=True)
    category_set = False
    payee_set = False

    for rule in sorted_rules:
        if category_set and payee_set:
            break
        if not _matches(tx, rule):
            continue
        if not category_set and rule.action_category_id is not None:
            tx = TransactionCandidate(
                account_id=tx.account_id,
                amount=tx.amount,
                payee=tx.payee,
                memo=tx.memo,
                category_id=rule.action_category_id,
            )
            category_set = True
        if not payee_set and rule.action_payee is not None:
            tx = TransactionCandidate(
                account_id=tx.account_id,
                amount=tx.amount,
                payee=rule.action_payee,
                memo=tx.memo,
                category_id=tx.category_id,
            )
            payee_set = True

    return tx


def _matches(tx: TransactionCandidate, rule: RuleSpec) -> bool:
    if rule.match_account_id is not None and tx.account_id != rule.match_account_id:
        return False
    if rule.match_amount_min is not None and tx.amount < rule.match_amount_min:
        return False
    if rule.match_amount_max is not None and tx.amount > rule.match_amount_max:
        return False
    if rule.match_payee_regex is not None:
        try:
            if not re.search(rule.match_payee_regex, tx.payee, re.IGNORECASE):
                return False
        except re.error:
            return False
    return True
