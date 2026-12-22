from datetime import UTC, date, datetime
from itertools import permutations

from app.cook import RecipeRanking
from app.cook.models import (
    NutritionScore,
    RecipeCandidate,
    RecipeIngredient,
    SourcedRecipe,
)
from app.models import CookedMeal

TODAY = date(2026, 8, 14)


def _sourced(title, external_id, *, ingredients=("chicken",)):
    return SourcedRecipe(
        recipe=RecipeCandidate(
            title=title,
            cuisine="indian",
            source_url=f"https://recipes.test/{external_id}",
            ingredients=[RecipeIngredient(name=n) for n in ingredients],
            method_gist="Cook it.",
            deliciousness=0.5,
        ),
        nutrition=NutritionScore(health_score=50, effort="easy", est_minutes=20, rationale="x"),
        external_id=external_id,
    )


def test_recently_cooked_candidate_loses_to_an_equal_fresh_one():
    cooked_yesterday = [
        CookedMeal(
            household_id=1,
            source="plan",
            recipe_key="spoon:10",
            recipe_title="Tikka",
            cooked_on=date(2026, 8, 13),
            confirmed_at=datetime.now(UTC),
        )
    ]
    ranked = RecipeRanking(today=TODAY).rank(
        [_sourced("Tikka", "spoon:10"), _sourced("Korma", "spoon:20")],
        lots=[], cooks=cooked_yesterday,
    )
    assert [candidate.recipe.title for candidate in ranked] == ["Korma", "Tikka"]


def test_with_no_cook_history_ranking_is_unchanged():
    ranked = RecipeRanking(today=TODAY).rank(
        [_sourced("Tikka", "spoon:10"), _sourced("Korma", "spoon:20")],
        lots=[], cooks=[],
    )
    assert [candidate.recipe.title for candidate in ranked] == ["Tikka", "Korma"]


def test_every_urgent_lot_counts_and_ties_keep_provider_order():
    recipes = [
        _sourced("Carrots", "C", ingredients=["carrot"]),
        _sourced("Yogurt dip", "D", ingredients=["yogurt"]),
        _sourced("Yogurt bowl", "B", ingredients=["yogurt"]),
    ]
    lots = [("yogurt", 0), ("yogurt", 5), ("carrot", 1), ("rice", 6)]
    for order in permutations(recipes):
        ranked = RecipeRanking(today=TODAY).rank(order, lots=lots, cooks=[])
        assert [c.expiry_use for c in ranked] == [2 / 3, 2 / 3, 1 / 3]
        assert [c.external_id for c in ranked[:2]] == [
            c.external_id for c in order if c.external_id != "C"
        ]


def test_ranking_uses_the_meal_date_and_keeps_candidates_without_external_ids():
    ranking = RecipeRanking(today=TODAY, exclusions=["peanut"])
    ranked = ranking.rank(
        [
            _sourced("Past", "old", ingredients=["carrot"]),
            _sourced("Taken", "used", ingredients=["beans"]),
            _sourced("Unsafe", "block", ingredients=["Peanut butter"]),
            _sourced("Rice", None, ingredients=["rice"]),
            _sourced("Beans", None, ingredients=["beans"]),
        ],
        lots=[("carrot", 1), ("rice", 7), ("beans", 2), ("pasta", 8)],
        meal_day=2, taken_ids={"used"}, cooks=[],
    )
    assert [c.recipe.title for c in ranked] == ["Rice", "Beans", "Past"]
    assert [c.expiry_use for c in ranked] == [0.5, 0.5, 0.0]
