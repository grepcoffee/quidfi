from __future__ import annotations

from decimal import Decimal

from quidfi.domain.dashboard_advisor import (
    DashboardAdviceInput,
    SpendingCategorySnapshot,
    _build_fallback_advice,
)


class TestDashboardAdvisorFallback:
    def test_targets_restaurants_when_top_spend_is_dining(self) -> None:
        advice = _build_fallback_advice(
            DashboardAdviceInput(
                days=30,
                total_spent=Decimal("1200"),
                total_income=Decimal("2000"),
                net_cashflow=Decimal("800"),
                net_worth=Decimal("5000"),
                liability_balance=Decimal("900"),
                categories=[
                    SpendingCategorySnapshot(
                        name="Restaurants",
                        group_name="Food",
                        spent=Decimal("420"),
                        tx_count=12,
                        share_of_spend=0.35,
                    )
                ],
            )
        )

        assert advice.focus_category_name == "Restaurants"
        assert advice.generated_by == "heuristic"
        assert any("restaurant" in idea.lower() or "dining" in idea.lower() for idea in advice.ideas)
        assert any("debt" in move.lower() or "emergency" in move.lower() for move in advice.wealth_moves)

    def test_prefers_discretionary_categories_over_large_fixed_housing(self) -> None:
        advice = _build_fallback_advice(
            DashboardAdviceInput(
                days=30,
                total_spent=Decimal("5739.56"),
                total_income=Decimal("7339.44"),
                net_cashflow=Decimal("1599.88"),
                net_worth=Decimal("5000"),
                liability_balance=Decimal("900"),
                categories=[
                    SpendingCategorySnapshot(
                        name="Rent / Mortgage",
                        group_name="Home",
                        spent=Decimal("2710.38"),
                        tx_count=2,
                        share_of_spend=0.47,
                    ),
                    SpendingCategorySnapshot(
                        name="Restaurants",
                        group_name="Food",
                        spent=Decimal("1631.31"),
                        tx_count=42,
                        share_of_spend=0.28,
                    ),
                    SpendingCategorySnapshot(
                        name="Shopping",
                        group_name="Lifestyle",
                        spent=Decimal("902.44"),
                        tx_count=18,
                        share_of_spend=0.16,
                    ),
                    SpendingCategorySnapshot(
                        name="Coffee & Cafes",
                        group_name="Food",
                        spent=Decimal("361.15"),
                        tx_count=22,
                        share_of_spend=0.06,
                    ),
                ],
            )
        )

        assert advice.focus_category_name == "Restaurants"
        assert "rent / mortgage was your biggest bill" in advice.summary.lower()
        assert "restaurants, shopping, and coffee & cafes" in advice.summary.lower()

    def test_includes_subscription_cleanup_when_present(self) -> None:
        advice = _build_fallback_advice(
            DashboardAdviceInput(
                days=30,
                total_spent=Decimal("900"),
                total_income=Decimal("1200"),
                net_cashflow=Decimal("300"),
                net_worth=Decimal("5000"),
                liability_balance=Decimal("0"),
                categories=[
                    SpendingCategorySnapshot(
                        name="Restaurants",
                        group_name="Food",
                        spent=Decimal("300"),
                        tx_count=8,
                        share_of_spend=0.33,
                    ),
                    SpendingCategorySnapshot(
                        name="Subscriptions",
                        group_name="Bills",
                        spent=Decimal("120"),
                        tx_count=4,
                        share_of_spend=0.13,
                    ),
                ],
            )
        )

        assert any("subscription" in idea.lower() for idea in advice.ideas)

    def test_handles_empty_category_history(self) -> None:
        advice = _build_fallback_advice(
            DashboardAdviceInput(
                days=30,
                total_spent=Decimal("0"),
                total_income=Decimal("0"),
                net_cashflow=Decimal("0"),
                net_worth=Decimal("0"),
                liability_balance=Decimal("0"),
                categories=[],
            )
        )

        assert advice.focus_category_name is None
        assert "more recent spending history" in advice.summary.lower()
