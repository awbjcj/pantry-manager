from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

import pytest
from aiohttp.test_utils import TestClient, TestServer
from sqlmodel import Session, create_engine

from app.models import Household, Subscription, User
from app.webapp import build_web_app
from tests.fakes import FakePaymentProvider

TOKEN = "123456:TEST_TOKEN"


def _auth(user_id: int, *, bot_token: str = TOKEN) -> str:
    values = {
        "auth_date": str(int(datetime.now(UTC).timestamp())),
        "user": json.dumps(
            {"id": user_id, "first_name": "Alex", "last_name": "Chen"},
            separators=(",", ":"),
        ),
    }
    check = "\n".join(f"{key}={values[key]}" for key in sorted(values))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    values["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return f"tma {urlencode(values)}"


@pytest.fixture
def web_state(tmp_path, sqlite_db_path):
    engine = create_engine(
        f"sqlite:///{sqlite_db_path.as_posix()}", connect_args={"check_same_thread": False}
    )

    def sessions():
        return Session(engine)

    now = datetime.now(UTC).replace(tzinfo=None)
    with sessions() as session:
        household = Household(name="The Chen kitchen", created_at=now)
        session.add(household)
        session.commit()
        session.refresh(household)
        assert household.id is not None
        session.add(
            User(
                telegram_id=42,
                chat_id=42,
                household_id=household.id,
                role="owner",
                lang="en",
                tz="America/New_York",
                llm_provider="gemini",
                created_at=now,
            )
        )
        session.add(
            Subscription(
                household_id=household.id,
                tier="free",
                status="active",
                period_start=now,
                period_end=now + timedelta(days=30),
                created_at=now,
                updated_at=now,
            )
        )
        session.commit()
    payments = FakePaymentProvider()
    app = build_web_app(
        session_factory=sessions,
        bot_token=TOKEN,
        payments=payments,
        billing_enabled=True,
        available_providers=("gemini", "openai"),
        bot_username="pantry_manager_bot",
        static_dir=Path(tmp_path / "missing-static"),
    )
    try:
        yield sessions, payments, app
    finally:
        engine.dispose()


@pytest.mark.asyncio
async def test_telegram_free_server_rejects_forged_auth_on_all_private_routes(web_state, tmp_path):
    sessions, payments, _app = web_state
    app = build_web_app(
        session_factory=sessions,
        bot_token="",
        payments=payments,
        billing_enabled=False,
        available_providers=(),
        bot_username=None,
        static_dir=tmp_path / "missing-static",
    )
    headers = {"Authorization": _auth(42, bot_token="")}
    async with TestClient(TestServer(app)) as client:
        for method, path, body in (
            ("GET", "/api/account", None),
            ("GET", "/api/workspace", None),
            ("PATCH", "/api/account", {"householdName": "forged"}),
            ("POST", "/api/workspace/actions", {"kind": "command", "command": "pantry"}),
            ("POST", "/api/workspace/photo", None),
            ("POST", "/api/checkout", {"sku": "family_monthly"}),
            ("POST", "/api/subscription/cancel", {}),
        ):
            response = await client.request(method, path, headers=headers, json=body)
            assert response.status == 401, (method, path, await response.text())
        assert (await client.get("/healthz")).status == 200
    with sessions() as session:
        household = session.get(Household, 1)
        assert household is not None and household.name == "The Chen kitchen"
    assert payments.checkouts == []


@pytest.mark.asyncio
async def test_account_api_uses_signed_identity_and_canonical_billing_data(web_state):
    _sessions, _payments, app = web_state
    async with TestClient(TestServer(app)) as client:
        response = await client.get(
            "/api/account", headers={"Authorization": _auth(42)}
        )
        assert response.status == 200
        assert response.headers["Cache-Control"] == "no-store"
        body = await response.json()
        assert body["user"]["name"] == "Alex Chen"
        assert body["household"]["name"] == "The Chen kitchen"
        assert body["plan"]["tier"] == "free"
        assert datetime.fromisoformat(body["plan"]["periodEnd"]).tzinfo == UTC
        assert body["plans"][1]["code"] == "family_monthly"
        assert body["hostedFeaturesEnabled"] is True


@pytest.mark.parametrize("method,path", [
    ("PATCH", "/api/account"), ("POST", "/api/checkout"), ("POST", "/api/subscription/cancel"),
])
async def test_old_account_form_cannot_modify_a_new_membership(web_state, method, path):
    sessions, payments, app = web_state
    headers = {"Authorization": _auth(42)}
    async with TestClient(TestServer(app)) as client:
        account = await (await client.get("/api/account", headers=headers)).json()
        workspace = await (await client.get("/api/workspace", headers=headers)).json()
        version = account["membershipVersion"]
        assert version and workspace["membershipVersion"] == version
        # Leaving and rejoining the same household must invalidate open forms too.
        with sessions() as session:
            session.get(User, 42).membership_generation += 1
            session.commit()
        response = await client.request(
            method, path, headers={**headers, "X-Membership-Version": version},
            json={
                "householdName": "Old draft", "timeZone": "UTC", "digestHour": 10,
                "language": "fr", "provider": "openai", "sku": "family_monthly",
            },
        )
        assert response.status == 412
        current = await (await client.get("/api/account", headers=headers)).json()
        assert current["membershipVersion"] != version
        assert current["household"]["name"] == "The Chen kitchen"
        assert current["user"]["language"] == "en"
        assert not payments.checkouts and not payments.cancellations


@pytest.mark.asyncio
async def test_account_api_represents_unlimited_quota_with_null_limits(web_state):
    sessions, _payments, app = web_state
    with sessions() as session:
        sub = session.get(Subscription, 1)
        assert sub is not None
        sub.tier = "unlimited"
        session.add(sub)
        session.commit()

    async with TestClient(TestServer(app)) as client:
        response = await client.get(
            "/api/account", headers={"Authorization": _auth(42)}
        )
        assert response.status == 200
        body = await response.json()
        assert body["plan"]["tier"] == "unlimited"
        assert body["quota"]["receiptsLimit"] is None
        assert body["quota"]["actionsLimit"] is None


@pytest.mark.asyncio
async def test_unlimited_account_cannot_open_a_checkout(web_state):
    sessions, payments, app = web_state
    with sessions() as session:
        sub = session.get(Subscription, 1)
        assert sub is not None
        sub.tier = "unlimited"
        session.add(sub)
        session.commit()

    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/api/checkout",
            headers={"Authorization": _auth(42)},
            json={"sku": "family_monthly"},
        )
        assert response.status == 409
        assert payments.checkouts == []


@pytest.mark.asyncio
async def test_local_account_omits_plan_surfaces_and_does_not_create_billing_rows(
    web_state, tmp_path
):
    sessions, payments, _hosted_app = web_state
    with sessions() as session:
        sub = session.get(Subscription, 1)
        assert sub is not None
        session.delete(sub)
        session.commit()
    app = build_web_app(
        session_factory=sessions,
        bot_token=TOKEN,
        payments=payments,
        billing_enabled=True,
        available_providers=("gemini", "openai"),
        bot_username="foodie_manager_bot",
        static_dir=Path(tmp_path / "missing-local-static"),
        hosted_features_enabled=False,
        allowed_telegram_user_id=42,
    )
    async with TestClient(TestServer(app)) as client:
        account = await client.get("/api/account", headers={"Authorization": _auth(42)})
        checkout = await client.post(
            "/api/checkout",
            headers={"Authorization": _auth(42)},
            json={"sku": "family_monthly"},
        )
        body = await account.json()
    assert account.status == 200
    assert body["hostedFeaturesEnabled"] is False
    assert body["billingEnabled"] is False
    assert body["plans"] == []
    assert body["plan"]["tier"] == "local"
    assert checkout.status == 503
    with sessions() as session:
        assert session.get(Subscription, 1) is None


@pytest.mark.asyncio
async def test_local_account_rejects_an_existing_non_bootstrap_user(
    web_state, tmp_path
):
    sessions, payments, _hosted_app = web_state
    with sessions() as session:
        owner = session.get(User, 42)
        assert owner is not None
        session.add(
            User(
                telegram_id=99,
                chat_id=99,
                household_id=owner.household_id,
                role="member",
                lang="en",
                tz="America/New_York",
                llm_provider="gemini",
                created_at=datetime.now(UTC).replace(tzinfo=None),
            )
        )
        session.commit()
    app = build_web_app(
        session_factory=sessions,
        bot_token=TOKEN,
        payments=payments,
        billing_enabled=False,
        available_providers=("gemini",),
        bot_username="foodie_manager_bot",
        static_dir=Path(tmp_path / "missing-local-static"),
        hosted_features_enabled=False,
        allowed_telegram_user_id=42,
    )
    async with TestClient(TestServer(app)) as client:
        response = await client.get(
            "/api/account", headers={"Authorization": _auth(99)}
        )
    assert response.status == 401


@pytest.mark.asyncio
async def test_local_account_without_an_allowed_user_id_fails_closed(
    web_state, tmp_path
):
    sessions, payments, _hosted_app = web_state
    app = build_web_app(
        session_factory=sessions,
        bot_token=TOKEN,
        payments=payments,
        billing_enabled=False,
        available_providers=("gemini",),
        bot_username="foodie_manager_bot",
        static_dir=Path(tmp_path / "missing-local-static"),
        hosted_features_enabled=False,
    )
    async with TestClient(TestServer(app)) as client:
        response = await client.get(
            "/api/account", headers={"Authorization": _auth(42)}
        )
    assert response.status == 401


@pytest.mark.asyncio
async def test_account_update_validates_persists_and_reschedules(web_state, tmp_path):
    sessions, payments, _app = web_state
    rescheduled: list[int] = []
    app = build_web_app(
        session_factory=sessions,
        bot_token=TOKEN,
        payments=payments,
        billing_enabled=True,
        available_providers=("gemini", "openai"),
        bot_username="pantry_manager_bot",
        static_dir=Path(tmp_path / "missing-static"),
        reschedule=lambda user: rescheduled.append(user.id),
    )
    payload = {
        "householdName": "Chen family pantry",
        "digestHour": 9,
        "timeZone": "America/Chicago",
        "language": "fr",
        "provider": "openai",
    }
    async with TestClient(TestServer(app)) as client:
        headers = {"Authorization": _auth(42)}
        account = await (await client.get("/api/account", headers=headers)).json()
        response = await client.patch(
            "/api/account",
            headers={**headers, "X-Membership-Version": account["membershipVersion"]},
            json=payload,
        )
        assert response.status == 200
    with sessions() as session:
        user = session.get(User, 42)
        assert user is not None
        household = session.get(Household, user.household_id)
        assert household is not None
        assert household.name == "Chen family pantry"
        assert (user.digest_hour, user.tz, user.lang, user.llm_provider) == (
            9,
            "America/Chicago",
            "fr",
            "openai",
        )
    assert rescheduled == [42]


@pytest.mark.parametrize("raw", ["[]", "null", "{"])
async def test_invalid_json_requests_are_client_errors(web_state, raw):
    _, payments, app = web_state
    headers = {"Authorization": _auth(42), "Content-Type": "application/json"}
    async with TestClient(TestServer(app)) as client:
        for method, path in (("PATCH", "/api/account"), ("POST", "/api/checkout")):
            response = await client.request(method, path, headers=headers, data=raw)
            assert response.status == 400
            assert (await response.json())["error"]
    assert not payments.checkouts


@pytest.mark.parametrize("method,path", [("PATCH", "/api/account"), ("POST", "/api/checkout")])
async def test_revocation_while_reading_request_prevents_mutation(web_state, monkeypatch, method, path):
    sessions, payments, app = web_state

    async def revoked_during_read(_request, _lang):
        with sessions() as session:
            session.get(User, 42).membership_active = False
            session.commit()
        return {
            "householdName": "Changed", "timeZone": "UTC", "digestHour": 9,
            "language": "fr", "provider": "openai", "sku": "family_monthly",
        }

    monkeypatch.setattr("app.webapp._json_object", revoked_during_read)
    async with TestClient(TestServer(app)) as client:
        response = await client.request(method, path, headers={"Authorization": _auth(42)})
        assert response.status == 401
    with sessions() as session:
        assert session.get(Household, 1).name == "The Chen kitchen"
    assert not payments.checkouts


@pytest.mark.parametrize("field,value", [
    ("timeZone", ""), ("timeZone", "/invalid"),
    ("digestHour", 9.5), ("digestHour", True), ("householdName", None),
])
async def test_account_rejects_invalid_preferences_without_partial_updates(
    web_state, field, value
):
    sessions, _, app = web_state
    payload = {
        "householdName": "Changed", "timeZone": "UTC", "digestHour": 9,
        "language": "fr", "provider": "openai",
    }
    payload[field] = value
    async with TestClient(TestServer(app)) as client:
        response = await client.patch(
            "/api/account", headers={"Authorization": _auth(42)}, json=payload
        )
        assert response.status == 400
    with sessions() as session:
        household = session.get(Household, 1)
        assert household is not None and household.name == "The Chen kitchen"


async def test_checkout_does_not_return_an_invoice_after_membership_changes(web_state, monkeypatch):
    sessions, payments, app = web_state
    original = payments.create_checkout

    async def switch(**kwargs):
        with sessions() as session:
            session.get(User, 42).membership_generation += 1
            session.commit()
        return await original(**kwargs)

    monkeypatch.setattr(payments, "create_checkout", switch)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/api/checkout", headers={"Authorization": _auth(42)}, json={"sku": "family_monthly"}
        )
        assert response.status == 401
        assert "invoiceUrl" not in await response.json()


async def test_expired_family_can_resubscribe_but_cannot_cancel_without_account_read(web_state):
    sessions, payments, app = web_state
    with sessions() as session:
        sub = session.get(Subscription, 1)
        assert sub is not None
        sub.tier = "family"
        sub.period_end = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=1)
        sub.period_start = sub.period_end - timedelta(days=30)
        sub.telegram_charge_id = "old"
        sub.payer_telegram_id = 42
        session.commit()

    headers = {"Authorization": _auth(42)}
    async with TestClient(TestServer(app)) as client:
        cancel = await client.post("/api/subscription/cancel", headers=headers)
        assert cancel.status == 409
        assert not payments.cancellations
        checkout = await client.post(
            "/api/checkout", headers=headers, json={"sku": "family_monthly"}
        )
        assert checkout.status == 200
        assert payments.checkouts == [("family_monthly", 1)]


@pytest.mark.asyncio
async def test_checkout_and_cancel_renewal_preserve_paid_period(web_state):
    sessions, payments, app = web_state
    async with TestClient(TestServer(app)) as client:
        checkout = await client.post(
            "/api/checkout",
            headers={"Authorization": _auth(42)},
            json={"sku": "family_monthly"},
        )
        assert checkout.status == 200
        assert (await checkout.json())["invoiceUrl"].endswith("family_monthly/1")
        assert payments.checkouts == [("family_monthly", 1)]

        with sessions() as session:
            sub = session.get(Subscription, 1)
            assert sub is not None
            sub.tier = "family"
            sub.telegram_charge_id = "charge-1"
            sub.payer_telegram_id = 42
            session.add(sub)
            session.commit()

        cancelled = await client.post(
            "/api/subscription/cancel", headers={"Authorization": _auth(42)}
        )
        assert cancelled.status == 200
    with sessions() as session:
        sub = session.get(Subscription, 1)
        assert sub is not None
        assert sub.tier == "family" and sub.status == "active"
        assert sub.cancel_at_period_end is True
        assert payments.cancellations == [(42, "charge-1")]


async def test_cancel_does_not_mark_a_replacement_subscription(web_state, monkeypatch):
    sessions, payments, app = web_state
    with sessions() as session:
        sub = session.get(Subscription, 1)
        sub.tier = "family"
        sub.telegram_charge_id = "original"
        sub.payer_telegram_id = 42
        session.commit()

    async def replace_while_cancelling(*, user_id, charge_id):
        assert (user_id, charge_id) == (42, "original")
        with sessions() as session:
            sub = session.get(Subscription, 1)
            sub.telegram_charge_id = "replacement"
            session.commit()
        return True

    monkeypatch.setattr(payments, "cancel_subscription", replace_while_cancelling)
    async with TestClient(TestServer(app)) as client:
        response = await client.post(
            "/api/subscription/cancel", headers={"Authorization": _auth(42)}
        )
        assert response.status == 409
    with sessions() as session:
        assert not session.get(Subscription, 1).cancel_at_period_end


@pytest.mark.asyncio
async def test_api_rejects_missing_or_tampered_telegram_identity(web_state):
    _sessions, _payments, app = web_state
    async with TestClient(TestServer(app)) as client:
        missing = await client.get("/api/account")
        tampered = await client.get(
            "/api/account",
            headers={"Authorization": _auth(42).replace("Alex", "Mallory")},
        )
        assert missing.status == 401
        assert tampered.status == 401


@pytest.mark.asyncio
async def test_all_mutations_authorize_before_body_or_feature_validation(web_state):
    sessions, payments, app = web_state
    with sessions() as session:
        user = session.get(User, 42)
        assert user is not None
        user.banned = True
        session.add(user)
        session.commit()

    requests = (
        ("patch", "/api/account", {"json": {}}),
        ("post", "/api/checkout", {"json": {"sku": "unknown"}}),
        ("post", "/api/subscription/cancel", {}),
    )
    async with TestClient(TestServer(app)) as client:
        for user_id in (42, 999):
            for method, path, kwargs in requests:
                response = await getattr(client, method)(
                    path,
                    headers={"Authorization": _auth(user_id)},
                    **kwargs,
                )
                assert response.status == 401

    assert payments.checkouts == []
    assert payments.cancellations == []
