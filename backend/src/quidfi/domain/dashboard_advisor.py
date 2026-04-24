from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

import httpx

if TYPE_CHECKING:
    from decimal import Decimal


@dataclass(slots=True)
class SpendingCategorySnapshot:
    name: str
    group_name: str | None
    spent: Decimal
    tx_count: int
    share_of_spend: float


@dataclass(slots=True)
class DashboardAdviceInput:
    days: int
    total_spent: Decimal
    total_income: Decimal
    net_cashflow: Decimal
    net_worth: Decimal
    liability_balance: Decimal
    categories: list[SpendingCategorySnapshot]


@dataclass(slots=True)
class DashboardAdvice:
    headline: str
    summary: str
    focus_category_name: str | None
    ideas: list[str]
    wealth_moves: list[str]
    disclaimer: str
    generated_by: str


@dataclass(slots=True)
class CategoryAnalysis:
    category: SpendingCategorySnapshot
    profile: str
    actionability_weight: float
    focus_score: float
    is_fixed_cost: bool
    is_discretionary: bool


_OLLAMA_TIMEOUT_SECONDS = 25.0

_PROMPT = """\
You are Quidfi Coach, a supportive budgeting coach.

Use ONLY the financial snapshot provided. Do not invent numbers.
This is educational budgeting guidance, not legal, tax, or professional investment advice.
Be specific, practical, and kind. Avoid shaming language.

Return ONLY valid JSON with this exact shape:
{{
  "headline": "short punchy title",
  "summary": "1-2 short sentences",
  "focus_category_name": "Restaurants or null"
}}

Rules:
- Mention the biggest spending category when useful, but do not default to fixed costs.
- Prefer repeatable, flexible categories such as restaurants, coffee, shopping,
  subscriptions, delivery, and entertainment when they are meaningful.
- Avoid telling the user to cut rent, mortgage, taxes, insurance, utilities,
  debt payments, or medical costs first unless there is no meaningful flexible category.
- Favor categories with many transactions or recurring charges because they are easier
  to adjust quickly.
- Encourage reviewing recurring charges and automating savings when the snapshot supports it.
- Keep the whole response short.
- Do not recommend specific securities or promise returns.
- Output JSON only.

Snapshot:
{snapshot_json}
"""


async def generate_dashboard_advice(
    data: DashboardAdviceInput,
    *,
    ollama_url: str,
    model: str,
) -> DashboardAdvice:
    fallback = _build_fallback_advice(data)
    if not data.categories:
        return fallback

    analyses = _analyze_categories(data.categories)
    payload = {
        "days": data.days,
        "total_spent": str(data.total_spent),
        "total_income": str(data.total_income),
        "net_cashflow": str(data.net_cashflow),
        "net_worth": str(data.net_worth),
        "liability_balance": str(data.liability_balance),
        "categories": [
            {
                "name": analysis.category.name,
                "group_name": analysis.category.group_name,
                "spent": str(analysis.category.spent),
                "tx_count": analysis.category.tx_count,
                "share_of_spend": round(analysis.category.share_of_spend, 4),
                "profile": analysis.profile,
                "actionability_weight": round(analysis.actionability_weight, 2),
                "focus_score": round(analysis.focus_score, 2),
            }
            for analysis in analyses[:8]
        ],
    }

    async with httpx.AsyncClient(timeout=_OLLAMA_TIMEOUT_SECONDS) as client:
        try:
            await client.get(f"{ollama_url}/api/tags")
            response = await client.post(
                f"{ollama_url}/api/chat",
                json={
                    "model": model,
                    "messages": [
                        {
                            "role": "user",
                            "content": _PROMPT.format(
                                snapshot_json=json.dumps(payload, ensure_ascii=True)
                            ),
                        }
                    ],
                    "stream": False,
                    "format": "json",
                    "options": {
                        "temperature": 0.1,
                        "num_predict": 120,
                    },
                },
            )
            response.raise_for_status()
        except Exception:
            return fallback

    raw_content = response.json().get("message", {}).get("content", "")
    json_match = re.search(r"\{.*\}", raw_content, re.DOTALL)
    if not json_match:
        return fallback

    try:
        parsed = json.loads(json_match.group())
    except json.JSONDecodeError:
        return fallback

    ai_fields = _parse_ai_fields(parsed)
    if ai_fields is None:
        return fallback
    return DashboardAdvice(
        headline=ai_fields["headline"],
        summary=ai_fields["summary"],
        focus_category_name=ai_fields["focus_category_name"],
        ideas=fallback.ideas,
        wealth_moves=fallback.wealth_moves,
        disclaimer=fallback.disclaimer,
        generated_by="ollama",
    )


def _parse_ai_fields(parsed: dict[str, object]) -> dict[str, str | None] | None:
    headline = str(parsed.get("headline", "")).strip()
    summary = str(parsed.get("summary", "")).strip()
    focus_raw = parsed.get("focus_category_name")
    focus_category_name = str(focus_raw).strip() if focus_raw not in (None, "", "null") else None

    if not headline or not summary:
        return None

    return {
        "headline": headline[:120],
        "summary": summary[:280],
        "focus_category_name": focus_category_name[:80] if focus_category_name else None,
    }


def _build_fallback_advice(data: DashboardAdviceInput) -> DashboardAdvice:
    focus = _pick_focus_categories(data.categories)
    focus_category = focus[0].category if focus else None
    top_category = data.categories[0] if data.categories else None
    supporting_categories = [analysis.category for analysis in focus]
    ideas = _saving_ideas_for_categories(data.categories, supporting_categories)
    wealth_moves = _wealth_moves(data)

    if focus_category is None:
        headline = "Start tracking a little longer."
        summary = (
            "I need a bit more recent spending history to spot patterns. "
            "As transactions roll in, I’ll highlight where your money is going."
        )
    else:
        focus_names = _human_join([category.name for category in supporting_categories])
        focus_spend = sum((category.spent for category in supporting_categories), data.total_spent * 0)
        focus_tx_count = sum(category.tx_count for category in supporting_categories)
        fixed_leader = top_category is not None and top_category.name != focus_category.name
        focus_label = "category" if len(supporting_categories) == 1 else "categories"
        focus_verb = "was" if len(supporting_categories) == 1 else "were"
        if data.net_cashflow > 0:
            headline = f"{focus_category.name} spending looks like the clearest place to save right now."
            if fixed_leader:
                summary = (
                    f"{top_category.name} was your biggest bill, but {focus_names} {focus_verb} the more adjustable "
                    f"{focus_label}: {_format_currency(focus_spend)} across {focus_tx_count} transactions in the "
                    f"last {data.days} days. Small trims there are usually easier than trying to cut a fixed cost."
                )
            else:
                summary = (
                    f"{focus_names} added up to {_format_currency(focus_spend)} across {focus_tx_count} transactions "
                    f"in the last {data.days} days. That kind of repeat spending is usually the fastest place "
                    "to free up cash without overhauling your whole budget."
                )
        else:
            headline = f"{focus_names} need the first trim."
            if fixed_leader:
                summary = (
                    f"{top_category.name} was your biggest bill, but {focus_names} were the most flexible "
                    f"categories at {_format_currency(focus_spend)} over {focus_tx_count} transactions. "
                    "Those are the cleanest places to pull spending down quickly."
                )
            else:
                summary = (
                    f"{focus_names} drove a big share of recent spending and are easier to adjust than fixed bills. "
                    "A tighter cap there should help restore breathing room fastest."
                )

    return DashboardAdvice(
        headline=headline,
        summary=summary,
        focus_category_name=focus_category.name if focus_category else None,
        ideas=ideas,
        wealth_moves=wealth_moves,
        disclaimer="Educational only, not professional financial advice.",
        generated_by="heuristic",
    )


def _analyze_categories(categories: list[SpendingCategorySnapshot]) -> list[CategoryAnalysis]:
    analyses = [_analyze_category(category) for category in categories]
    analyses.sort(key=lambda analysis: analysis.focus_score, reverse=True)
    return analyses


def _analyze_category(category: SpendingCategorySnapshot) -> CategoryAnalysis:
    text = _category_text(category)
    profile = "general"
    actionability_weight = 0.55
    is_fixed_cost = False
    is_discretionary = False

    if _matches_any(text, ("rent", "mortgage", "hoa", "property tax")):
        profile = "housing"
        actionability_weight = 0.18
        is_fixed_cost = True
    elif _matches_any(text, ("insurance", "medical", "doctor", "dental", "pharmacy", "tuition")):
        profile = "essential"
        actionability_weight = 0.22
        is_fixed_cost = True
    elif _matches_any(text, ("utility", "internet", "phone", "electric", "water", "gas")):
        profile = "utilities"
        actionability_weight = 0.28
        is_fixed_cost = True
    elif _matches_any(text, ("restaurant", "takeout", "delivery", "dining")):
        profile = "restaurants"
        actionability_weight = 1.15
        is_discretionary = True
    elif _matches_any(text, ("coffee", "cafe", "cafes", "bakery")):
        profile = "coffee"
        actionability_weight = 1.05
        is_discretionary = True
    elif _matches_any(text, ("subscription", "streaming", "music", "membership")):
        profile = "subscriptions"
        actionability_weight = 1.05
        is_discretionary = True
    elif _matches_any(text, ("shopping", "clothing", "apparel", "home goods", "furniture")):
        profile = "shopping"
        actionability_weight = 0.95
        is_discretionary = True
    elif _matches_any(text, ("electronics", "computer", "device", "tech")):
        profile = "electronics"
        actionability_weight = 0.7
        is_discretionary = True
    elif _matches_any(text, ("entertainment", "movie", "movies", "games", "gaming")):
        profile = "entertainment"
        actionability_weight = 0.95
        is_discretionary = True
    elif _matches_any(text, ("travel", "flight", "airline", "hotel", "vacation")):
        profile = "travel"
        actionability_weight = 0.65
        is_discretionary = True
    elif _matches_any(text, ("grocer", "supermarket", "market")):
        profile = "groceries"
        actionability_weight = 0.55
    elif _matches_any(text, ("baby", "kids", "child", "daycare")):
        profile = "family"
        actionability_weight = 0.38

    repeatability_multiplier = 0.8 + min(category.tx_count, 24) / 24 * 0.45
    one_off_penalty = 0.55 if category.tx_count <= 1 and profile in {"electronics", "travel", "shopping"} else 1.0
    focus_score = float(category.spent) * actionability_weight * repeatability_multiplier * one_off_penalty

    return CategoryAnalysis(
        category=category,
        profile=profile,
        actionability_weight=actionability_weight,
        focus_score=focus_score,
        is_fixed_cost=is_fixed_cost,
        is_discretionary=is_discretionary,
    )


def _pick_focus_categories(categories: list[SpendingCategorySnapshot]) -> list[CategoryAnalysis]:
    analyses = _analyze_categories(categories)
    if not analyses:
        return []

    primary = analyses[0]
    threshold = primary.focus_score * 0.18
    chosen = [
        analysis
        for analysis in analyses
        if analysis.focus_score >= threshold and not analysis.is_fixed_cost
    ][:3]
    if chosen:
        return chosen
    return [primary]


def _saving_ideas_for_categories(
    all_categories: list[SpendingCategorySnapshot],
    focus_categories: list[SpendingCategorySnapshot],
) -> list[str]:
    ideas: list[str] = []
    for category in focus_categories:
        for idea in _saving_ideas_for_category(category.name):
            if idea not in ideas:
                ideas.append(idea)
                break

    subscription_category = next(
        (
            category
            for category in all_categories
            if _analyze_category(category).profile == "subscriptions"
        ),
        None,
    )
    if subscription_category is not None:
        subscription_idea = _saving_ideas_for_category(subscription_category.name)[0]
        if subscription_idea not in ideas:
            ideas.append(subscription_idea)

    for idea in _saving_ideas_for_category(focus_categories[0].name if focus_categories else None):
        if idea not in ideas:
            ideas.append(idea)

    return ideas[:3]


def _saving_ideas_for_category(category_name: str | None) -> list[str]:
    name = (category_name or "").casefold()

    if any(fragment in name for fragment in ("restaurant", "takeout", "delivery")):
        return [
            "Cut one restaurant meal each week and redirect the difference to savings.",
            "Set a weekly dining cap before the weekend starts.",
            "Keep one easy freezer meal at home to dodge convenience spending.",
        ]
    if any(fragment in name for fragment in ("coffee", "cafe", "bakery")):
        return [
            "Cap cafe runs to a few intentional days each week.",
            "Pre-load home coffee or snacks before busy mornings.",
            "Bundle coffee meetups with errands instead of extra trips.",
        ]
    if "grocer" in name:
        return [
            "Make one grocery list per week and stick to it.",
            "Use store brands for your top repeat items first.",
            "Plan meals around what you already have before restocking.",
        ]
    if any(fragment in name for fragment in ("shopping", "clothing", "electronics", "home goods")):
        return [
            "Use a 24-hour waiting rule before non-essential purchases.",
            "Keep a wishlist and buy only once a week.",
            "Set a monthly cap for flexible shopping before browsing.",
        ]
    if any(fragment in name for fragment in ("subscription", "streaming", "music")):
        return [
            "Cancel or pause one subscription you used the least.",
            "Rotate subscriptions instead of keeping them all active.",
            "Review recurring charges once a month on the same day.",
        ]
    if any(fragment in name for fragment in ("utility", "phone", "internet")):
        return [
            "Ask providers about loyalty, autopay, or bundle discounts.",
            "Trim unused data plans or add-ons first.",
            "Schedule a recurring bill review every quarter.",
        ]
    if any(fragment in name for fragment in ("travel", "flight")):
        return [
            "Create a travel sinking fund before booking the next trip.",
            "Set a trip budget for food and extras before you leave.",
            "Bank travel rewards or credits instead of impulse add-ons.",
        ]
    return [
        "Set one realistic weekly limit for flexible spending.",
        "Review recurring charges and cancel or pause one you barely use.",
        "Move small savings automatically so the money leaves before it gets spent.",
    ]


def _wealth_moves(data: DashboardAdviceInput) -> list[str]:
    if data.net_cashflow > 0 and data.liability_balance > 0:
        return [
            "Automate part of your monthly surplus toward high-interest debt first.",
            "Split extra cash between debt payoff and a starter emergency fund.",
        ]
    if data.net_cashflow > 0:
        return [
            "Automate a fixed transfer from checking to savings after each payday.",
            "Turn this month’s surplus into an emergency-fund or sinking-fund habit.",
        ]
    return [
        "Focus on restoring positive monthly cash flow before adding new goals.",
        "Cut one flexible category and route the savings to a cash buffer.",
    ]


def _category_text(category: SpendingCategorySnapshot) -> str:
    parts = [category.name, category.group_name or ""]
    return " ".join(part.casefold() for part in parts if part)


def _matches_any(text: str, fragments: tuple[str, ...]) -> bool:
    return any(fragment in text for fragment in fragments)


def _human_join(names: list[str]) -> str:
    if not names:
        return "your flexible categories"
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return f"{', '.join(names[:-1])}, and {names[-1]}"


def _format_currency(value: Decimal) -> str:
    amount = float(value)
    return f"${amount:,.2f}"
