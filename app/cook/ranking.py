"""Shared eligibility and ordering for Cook, More, meal plans and swaps."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date

from sqlmodel import Session

from app.cook.affinity import affinity, list_recent_signals, steering_summary
from app.cook.feedback import FeedbackSignal
from app.cook.logic import blended_score, expiry_utilization, violates_exclusions
from app.cook.models import ScoredCandidate, SourcedRecipe
from app.cook.novelty import novelty, recipe_key
from app.models import CookedMeal
from app.preference_service import PreferenceProfile, build_preference_profile

URGENT_DAYS = 5


@dataclass(frozen=True)
class RecipeRanking:
    """The household preferences used for both the search prompt and its results."""

    today: date
    exclusions: Sequence[str] = ()
    signals: Sequence[FeedbackSignal] = ()
    preferences: PreferenceProfile | None = None

    @classmethod
    def for_household(
        cls, session: Session, *, household_id: int, today: date, exclusions: Sequence[str],
    ) -> RecipeRanking:
        return cls(
            today=today,
            exclusions=tuple(exclusions),
            signals=list_recent_signals(session, household_id=household_id),
            preferences=build_preference_profile(session, household_id=household_id),
        )

    @property
    def steering(self) -> str | None:
        return steering_summary(self.signals, preferences=self.preferences) or None

    def rank(
        self,
        candidates: Iterable[SourcedRecipe],
        *,
        lots: Iterable[tuple[str, int]],
        cooks: Sequence[CookedMeal],
        meal_day: int = 0,
        taken_ids: AbstractSet[str] = frozenset(),
    ) -> list[ScoredCandidate]:
        """Each lot is (normalized name, days until expiry) relative to today.

        Urgency is relative to dinner, while novelty always uses confirmed
        cooking history as of today. Equal scores preserve provider order.
        """
        urgent = [name for name, days in lots if 0 <= days - meal_day <= URGENT_DAYS]
        ranked = []
        for sourced in candidates:
            if sourced.external_id is not None and sourced.external_id in taken_ids:
                continue
            recipe = sourced.recipe
            names = [ingredient.name for ingredient in recipe.ingredients]
            if violates_exclusions(names, exclusions=self.exclusions):
                continue
            expiry = expiry_utilization(recipe_names=names, urgent_names=urgent)
            score = blended_score(
                health_0_1=sourced.nutrition.health_score / 100.0,
                expiry_use=expiry,
                deliciousness=recipe.deliciousness,
                affinity_0_1=affinity(
                    cuisine=recipe.cuisine, ingredient_names=names,
                    signals=self.signals, preferences=self.preferences,
                ),
                novelty_0_1=novelty(recipe_key(sourced), cooks, self.today),
            )
            ranked.append(ScoredCandidate(
                recipe=recipe, nutrition=sourced.nutrition, external_id=sourced.external_id,
                expiry_use=expiry, final_score=score,
            ))
        ranked.sort(key=lambda candidate: candidate.final_score, reverse=True)
        return ranked
