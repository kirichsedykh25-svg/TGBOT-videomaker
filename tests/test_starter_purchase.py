"""One-time first purchase: provider confirmation is still always credited.

DB scenarios use the existing isolated PostgreSQL fixture (required in CI).
No real provider requests.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.bot.handlers import payments
from src.db import repo
from src.payments import orders
from src.payments.wata import Transaction


async def make_user(uid=42, **kw):
    return await repo.upsert_user(uid, username="synthetic", first_name="Test", language_code="ru", **kw)


async def starter(uid=42):
    return await repo.create_starter_wata_order(user_id=uid, tokens=46, rub=390, amount_minor=39000)


async def test_first_offer_not_consumed_by_tokens_or_referrals(db):
    await make_user()
    async with repo.session() as s:
        from sqlalchemy import update
        from src.db.models import User
        await s.execute(update(User).where(User.id == 42).values(balance=999))
    assert await repo.starter_checkout_reason(42) is None
    await repo.credit_payment(42, charge_id="test-first", stars=879, tokens=240, payload="tokens:240")
    assert await repo.starter_checkout_reason(42) == "pay.starter_used"
    with pytest.raises(repo.StarterUnavailable):
        await starter()


async def test_two_starter_wata_attempts_are_serialized(db):
    await make_user()
    results = await asyncio.gather(starter(), starter(), return_exceptions=True)
    assert sum(isinstance(x, repo.StarterUnavailable) for x in results) == 1
    assert await repo.starter_checkout_reason(42, checkout_id="stars-attempt", reserve=True) == "pay.starter_pending"


async def test_stars_reservation_prevents_competing_checkout_and_can_expire(db):
    await make_user()
    assert await repo.starter_checkout_reason(42, checkout_id="a", reserve=True) is None
    assert await repo.starter_checkout_reason(42, checkout_id="a", reserve=True) is None
    assert await repo.starter_checkout_reason(42, checkout_id="b", reserve=True) == "pay.starter_pending"
    with pytest.raises(repo.StarterUnavailable):
        await starter()
    await repo.set_user_settings(42, _starter_checkout_v1={"id": "a", "until": 1})
    order = await starter()
    assert order.rub == 390 and order.tokens == 46


async def test_late_confirmed_wata_credits_even_after_paid_stars(db):
    await make_user()
    order = await repo.create_wata_order(user_id=42, tokens=23, rub=199, amount_minor=19900)
    await repo.set_wata_link(order.id, "synthetic-link", datetime.now(timezone.utc)-timedelta(minutes=5))
    await repo.credit_payment(42, charge_id="star-paid", stars=266, tokens=46, payload="tokens:46")
    assert await repo.starter_checkout_reason(42) == "pay.starter_used"
    tx = Transaction(id="test-tx", order_id=str(order.id), status="Paid", kind="Payment",
                     amount_minor=19900, currency="RUB")
    got = await orders.settle(await repo.get_wata_order(order.id), [tx])
    assert got.credited and (await repo.get_user(42)).balance == 69
    assert not (await orders.settle(await repo.get_wata_order(order.id), [tx])).credited


async def test_admin_never_gets_first_purchase_discount(db):
    await make_user(is_admin=True)
    assert await repo.starter_checkout_reason(42) == "pay.starter_used"


@pytest.mark.parametrize("tokens,stars", [(23, 136), (46, 266)])
async def test_provider_precheckout_starter_revalidates(monkeypatch, tokens, stars):
    lookup = AsyncMock(return_value=SimpleNamespace(is_blocked=False, lang="ru"))
    monkeypatch.setattr(repo, "get_user", lookup)
    reason = AsyncMock(return_value="pay.starter_used")
    monkeypatch.setattr(repo, "starter_checkout_reason", reason)
    query = SimpleNamespace(id="star-query", from_user=SimpleNamespace(id=42),
                            invoice_payload=f"tokens:{tokens}", currency="XTR", total_amount=stars, answer=AsyncMock())
    await payments.on_pre_checkout(query)
    reason.assert_awaited_once_with(42, checkout_id="star-query", reserve=True)
    assert query.answer.await_args.kwargs["ok"] is False
    reason.return_value = None
    query.answer.reset_mock()
    await payments.on_pre_checkout(query)
    query.answer.assert_awaited_once_with(ok=True)
    reason.reset_mock()
    query.answer.reset_mock()
    query.total_amount = 136 if tokens == 46 else 266
    await payments.on_pre_checkout(query)
    reason.assert_not_awaited()
    assert query.answer.await_args.kwargs["ok"] is False


@pytest.mark.parametrize("tokens,rub", [(23, 199), (46, 390)])
async def test_open_wata_blocks_both_versions_and_parallel_settlement_credits_once(db, tokens, rub):
    await make_user()
    if tokens == 23:
        with pytest.raises(repo.StarterUnavailable):
            await repo.create_starter_wata_order(user_id=42, tokens=23, rub=199, amount_minor=19900)
        # Reconstruct a persisted order issued before the change.
        order = await repo.create_wata_order(user_id=42, tokens=23, rub=199, amount_minor=19900)
    else:
        order = await starter()
    await repo.set_wata_link(order.id, "old-or-new", datetime.now(timezone.utc) + timedelta(minutes=5))
    await repo.set_wata_status(order.id, "declined")
    assert await repo.starter_checkout_reason(42, checkout_id="stars", reserve=True) == "pay.starter_pending"
    with pytest.raises(repo.StarterUnavailable):
        await starter()
    tx = Transaction(id="tx", order_id=str(order.id), status="Paid", kind="Payment",
                     amount_minor=rub * 100, currency="RUB")
    pending = await repo.get_wata_order(order.id)
    results = await asyncio.gather(orders.settle(pending, [tx]), orders.settle(pending, [tx]))
    assert sum(r.credited for r in results) == 1
    assert (await repo.get_user(42)).balance == tokens
    saved = await repo.get_wata_order(order.id)
    assert (saved.tokens, saved.rub, saved.amount_minor, saved.credited) == (tokens, rub, rub * 100, True)
    assert await repo.starter_checkout_reason(42) == "pay.starter_used"


async def test_legacy_and_new_stars_race_with_sbp(db):
    await make_user()
    queries = [
        SimpleNamespace(id=f"query-{tokens}", from_user=SimpleNamespace(id=42), invoice_payload=f"tokens:{tokens}",
                        currency="XTR", total_amount=stars, answer=AsyncMock())
        for tokens, stars in [(23, 136), (46, 266)]
    ]
    *_, sbp = await asyncio.gather(*(payments.on_pre_checkout(q) for q in queries), starter(), return_exceptions=True)
    if isinstance(sbp, Exception):
        assert isinstance(sbp, repo.StarterUnavailable)
    assert sum(q.answer.await_args.kwargs["ok"] for q in queries) + int(not isinstance(sbp, Exception)) == 1
    assert await repo.starter_checkout_reason(42) == "pay.starter_pending"


async def test_old_sbp_transfer_pending_after_link_expiry_blocks_new_attempts(db):
    await make_user()
    order = await repo.create_wata_order(user_id=42, tokens=23, rub=199, amount_minor=19900)
    await repo.set_wata_link(order.id, "old", datetime.now(timezone.utc) - timedelta(hours=2))
    await repo.set_wata_status(order.id, "pending")
    assert await repo.starter_checkout_reason(42, checkout_id="new", reserve=True) == "pay.starter_pending"
    with pytest.raises(repo.StarterUnavailable):
        await starter()
    await repo.set_wata_status(order.id, "expired")
    assert await repo.starter_checkout_reason(42) is None


@pytest.mark.parametrize("lang,offer", [("ru", "46 токенов на 2 ролика"), ("en", "46 tokens for 2 videos")])
async def test_trial_message_uses_current_offer_without_sending(monkeypatch, tmp_path, lang, offer):
    from src.bot.handlers import video

    path = tmp_path / "synthetic.mp4"
    monkeypatch.setattr(video.fit, "for_chat", AsyncMock(return_value=path))
    upload = AsyncMock()
    monkeypatch.setattr(video, "_upload_video", upload)
    await video._send_video(None, 42, None, path, "pulse", lang, caption="Preview", trial=True)
    caption = upload.await_args.kwargs["caption"]
    assert offer in caption and "390 ₽" in caption and "266 ⭐" in caption
    assert "199 ₽" not in caption and "136 ⭐" not in caption
