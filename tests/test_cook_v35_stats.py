from datetime import UTC, datetime

from app.models import CookSession
from app.pantry_service import Stats, compute_stats
from app.renderer import render_stats


def test_compute_stats_counts_feedback(session_factory):
    now = datetime(2026, 5, 30, 12, tzinfo=UTC)
    with session_factory() as db:
        for fb in ("liked", "liked", "disliked", "none"):
            db.add(CookSession(household_id=1, status="done", chat_id=1, selected_item_ids="[]",
                               feedback=fb, created_at=now, expires_at=now))
        db.commit()
        stats = compute_stats(db, household_id=1,
                              now=datetime(2026, 5, 30, 13, 0, tzinfo=UTC))
        assert stats.cook_feedback_count == 3  # liked+liked+disliked
        assert stats.cook_liked_count == 2


def test_render_stats_shows_cooked_line():
    stats = Stats(
        receipt_count=0, tracked_item_count=0, removed_item_count=0,
        cache_hit_percent=None, total_cost_micros_usd=0, avg_cost_micros_usd=None,
        unknown_cost_receipt_count=0, waste_rate_percent=None,
        cook_cost_micros_usd=0, cook_count=4,
        cook_feedback_count=3, cook_liked_count=2,
    )
    text = render_stats(stats)
    assert "Cooked: 3" in text
    assert "liked 2" in text


def test_stats_counts_confirmed_cooked_meals(session, household_id):
    from datetime import UTC, date, datetime

    from app.models import CookedMeal
    from app.pantry_service import compute_stats

    now = datetime(2026, 8, 14, 12, 0, tzinfo=UTC)
    session.add(
        CookedMeal(
            household_id=household_id,
            source="plan",
            recipe_key="spoon:10",
            recipe_title="Chicken Tikka",
            cooked_on=date(2026, 8, 13),
            confirmed_at=now,
        )
    )
    session.add(
        CookedMeal(
            household_id=household_id,
            source="plan",
            recipe_key="spoon:20",
            recipe_title="Korma",
            cooked_on=date(2026, 8, 13),
        )
    )
    session.commit()
    stats = compute_stats(session, household_id=household_id, now=now)
    assert stats.meals_cooked_count == 1


def test_stats_renders_the_meals_cooked_line():
    from app.i18n import t

    assert t("stats.meals_cooked", "en", count=3) == "  Meals cooked: 3"
