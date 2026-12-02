from datetime import UTC, datetime

from sqlmodel import Session, select

from app.models import CookSession, SavedRecipe, ShoppingList


def test_cooksession_has_feedback_default_none(user_engine):
    now = datetime(2026, 5, 30, 12, 0, tzinfo=UTC)
    with Session(user_engine) as db:
        db.add(CookSession(household_id=1, status="done", chat_id=1,
                           selected_item_ids="[]", created_at=now, expires_at=now))
        db.commit()
        row = db.exec(select(CookSession)).one()
        assert row.feedback == "none"
        assert row.feedback_at is None


def test_shopping_and_saved_tables_accept_rows(user_engine):
    now = datetime(2026, 5, 30, 12, 0, tzinfo=UTC)
    with Session(user_engine) as db:
        db.add(ShoppingList(household_id=1, name_raw="Tomatoes", name_normalized="tomatoes",
                            qty=2.0, unit="kg", added_at=now))
        db.add(SavedRecipe(household_id=1, title="Pasta", cuisine="italian",
                           source_url="https://x", ingredients_json="[]",
                           method_gist="boil", saved_at=now))
        db.commit()
        assert db.exec(select(ShoppingList)).one().name_normalized == "tomatoes"
        assert db.exec(select(SavedRecipe)).one().title == "Pasta"
