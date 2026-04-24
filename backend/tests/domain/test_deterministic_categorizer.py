from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

from quidfi.domain.deterministic_categorizer import (
    DeterministicTransaction,
    HistoricalCategorization,
    categorize_transactions_deterministically,
)
from quidfi.domain.rule_engine import RuleSpec


def _category(group_name: str, name: str) -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), group_name=group_name, name=name)


class TestDeterministicCategorizer:
    def test_matches_saved_rule_before_other_strategies(self) -> None:
        restaurants = _category("Food", "Restaurants")
        tx_id = uuid.uuid4()
        account_id = uuid.uuid4()

        result = categorize_transactions_deterministically(
            transactions=[
                DeterministicTransaction(
                    id=tx_id,
                    account_id=account_id,
                    amount=Decimal("-8.11"),
                    payee="TST* OLD SCHOOL BAGEL YUKON OK",
                    memo="",
                )
            ],
            categories=[restaurants],
            categorized_history=[],
            rules=[
                RuleSpec(
                    id=uuid.uuid4(),
                    priority=10,
                    match_payee_regex=r"OLD\ SCHOOL\ BAGEL",
                    match_amount_min=None,
                    match_amount_max=None,
                    match_account_id=None,
                    action_category_id=restaurants.id,
                    action_payee=None,
                )
            ],
        )

        assert result.unmatched_transaction_ids == set()
        assert result.suggestions[0].transaction_id == tx_id
        assert result.suggestions[0].category_id == restaurants.id
        assert result.suggestions[0].reason == "matched saved rule"

    def test_matches_history_by_merchant_family(self) -> None:
        groceries = _category("Food", "Groceries")
        tx_id = uuid.uuid4()
        account_id = uuid.uuid4()

        result = categorize_transactions_deterministically(
            transactions=[
                DeterministicTransaction(
                    id=tx_id,
                    account_id=account_id,
                    amount=Decimal("-81.12"),
                    payee="SAM'S CLUB 8117 8117 OKLAHOMA CITY OK",
                    memo="",
                )
            ],
            categories=[groceries],
            categorized_history=[
                HistoricalCategorization(
                    payee="SAM'S CLUB 8289 YUKON OK",
                    category_id=groceries.id,
                ),
                HistoricalCategorization(
                    payee="SAM'S CLUB 1450 EDMOND OK",
                    category_id=groceries.id,
                ),
            ],
            rules=[],
        )

        assert result.unmatched_transaction_ids == set()
        assert result.suggestions[0].category_id == groceries.id
        assert result.suggestions[0].reason == "matched merchant family"

    def test_matches_subscription_keyword_when_history_missing(self) -> None:
        subscriptions = _category("Entertainment", "Subscriptions")
        tx_id = uuid.uuid4()
        account_id = uuid.uuid4()

        result = categorize_transactions_deterministically(
            transactions=[
                DeterministicTransaction(
                    id=tx_id,
                    account_id=account_id,
                    amount=Decimal("-21.99"),
                    payee="CAPCUT CULVER CITY CA",
                    memo="",
                )
            ],
            categories=[subscriptions],
            categorized_history=[],
            rules=[],
        )

        assert result.unmatched_transaction_ids == set()
        assert result.suggestions[0].category_id == subscriptions.id
        assert result.suggestions[0].reason == "subscription keyword"
