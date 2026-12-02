import sqlite3

from alembic import command


def test_existing_user_and_rows_migrate_into_solo_household(migration_db, migration_config):
    # Build the pre-0007 schema and seed one user + one pantry row + one cache row.
    command.upgrade(migration_config, "0006_cook_v35")
    con = sqlite3.connect(migration_db)
    con.execute(
        "INSERT INTO user (telegram_id, chat_id, tz, digest_hour, llm_provider, "
        "diet, exclusions_json, preferred_cuisines_json, max_cook_minutes, "
        "household_size, profile_note, created_at) VALUES "
        "(7, 7, 'America/Detroit', 8, 'anthropic', 'vegan', '[\"nuts\"]', '[]', "
        "NULL, 2, 'note', '2026-05-01T00:00:00')"
    )
    con.execute(
        "INSERT INTO pantryitem (user_id, raw_name, normalized_name, category, qty, "
        "purchased_on, shelf_life_days, shelf_life_source, ingest_shelf_life_source, "
        "expires_on, status, created_via, created_at) VALUES "
        "(7, 'Milk', 'milk', 'dairy', 1.0, '2026-05-01', 5, 'llm', 'llm', "
        "'2026-05-06', 'active', 'receipt', '2026-05-01T00:00:00')"
    )
    con.execute(
        "INSERT INTO shelflifecache (user_id, normalized_name, days, confidence, "
        "learned_at, source) VALUES (7, 'milk', 5, 0.9, '2026-05-01T00:00:00', 'llm')"
    )
    con.commit()
    con.close()

    command.upgrade(migration_config, "head")

    con = sqlite3.connect(migration_db)
    cur = con.cursor()
    hh = cur.execute("SELECT id, diet, exclusions_json, household_size, profile_note "
                     "FROM household").fetchall()
    assert len(hh) == 1
    hid, diet, excl, size, note = hh[0]
    assert (diet, excl, size, note) == ("vegan", '["nuts"]', 2, "note")
    assert cur.execute("SELECT household_id FROM user WHERE telegram_id=7").fetchone()[0] == hid
    user_cols = {r[1] for r in cur.execute("PRAGMA table_info('user')").fetchall()}
    assert "diet" not in user_cols and "user_id" not in user_cols
    assert cur.execute("SELECT household_id FROM pantryitem WHERE raw_name='Milk'").fetchone()[0] == hid
    assert cur.execute("SELECT household_id FROM shelflifecache WHERE normalized_name='milk'").fetchone()[0] == hid
    pcols = {r[1] for r in cur.execute("PRAGMA table_info('pantryitem')").fetchall()}
    assert "user_id" not in pcols and "household_id" in pcols
    con.close()


def test_two_users_get_distinct_households(migration_db, migration_config):
    command.upgrade(migration_config, "0006_cook_v35")
    con = sqlite3.connect(migration_db)
    con.execute(
        "INSERT INTO user (telegram_id, chat_id, tz, digest_hour, llm_provider, "
        "diet, exclusions_json, preferred_cuisines_json, max_cook_minutes, "
        "household_size, profile_note, created_at) VALUES "
        "(1, 1, 'America/New_York', 8, 'anthropic', 'vegan', '[]', '[]', "
        "NULL, 1, '', '2026-05-01T00:00:00')"
    )
    con.execute(
        "INSERT INTO user (telegram_id, chat_id, tz, digest_hour, llm_provider, "
        "diet, exclusions_json, preferred_cuisines_json, max_cook_minutes, "
        "household_size, profile_note, created_at) VALUES "
        "(2, 2, 'America/Chicago', 8, 'anthropic', 'keto', '[]', '[]', "
        "NULL, 1, '', '2026-05-01T00:00:00')"
    )
    con.execute(
        "INSERT INTO pantryitem (user_id, raw_name, normalized_name, category, qty, "
        "purchased_on, shelf_life_days, shelf_life_source, ingest_shelf_life_source, "
        "expires_on, status, created_via, created_at) VALUES "
        "(1, 'Tofu', 'tofu', 'protein', 1.0, '2026-05-01', 7, 'llm', 'llm', "
        "'2026-05-08', 'active', 'receipt', '2026-05-01T00:00:00')"
    )
    con.execute(
        "INSERT INTO pantryitem (user_id, raw_name, normalized_name, category, qty, "
        "purchased_on, shelf_life_days, shelf_life_source, ingest_shelf_life_source, "
        "expires_on, status, created_via, created_at) VALUES "
        "(2, 'Bacon', 'bacon', 'meat', 1.0, '2026-05-01', 7, 'llm', 'llm', "
        "'2026-05-08', 'active', 'receipt', '2026-05-01T00:00:00')"
    )
    con.commit()
    con.close()

    command.upgrade(migration_config, "head")

    con = sqlite3.connect(migration_db)
    cur = con.cursor()
    hh = cur.execute("SELECT id, diet FROM household ORDER BY id").fetchall()
    assert len(hh) == 2
    diets = {diet for _, diet in hh}
    assert diets == {"vegan", "keto"}

    hid_by_diet = {diet: hid for hid, diet in hh}
    tofu_hid = cur.execute(
        "SELECT household_id FROM pantryitem WHERE raw_name='Tofu'"
    ).fetchone()[0]
    bacon_hid = cur.execute(
        "SELECT household_id FROM pantryitem WHERE raw_name='Bacon'"
    ).fetchone()[0]
    assert tofu_hid == hid_by_diet["vegan"]
    assert bacon_hid == hid_by_diet["keto"]
    assert tofu_hid != bacon_hid
    con.close()
