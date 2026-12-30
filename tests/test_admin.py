"""Real Telegram routing with a fake API, and transactional admin actions on Postgres."""

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramForbiddenError, TelegramNetworkError
from aiogram.methods import AnswerPreCheckoutQuery, EditMessageText, SendMessage
from aiogram.types import Message, Update

from src.bot.handlers import admin as panel, payments
from src.bot.middlewares.audit import OperationalAudit
from src.db import admin, audit, repo
from src.db.models import AdminAction, Job, JobStatus, LLMCall, Payment, User

# В режиме asyncio_mode=auto тест и фикстура db должны работать в одном
# цикле pytest-asyncio. Маркер anyio создавал второй цикл для asyncpg.


async def test_first_purchase_counts_only_mature_cohort_and_confirmed_money(db):
    now = datetime.now(timezone.utc)
    signup = now - timedelta(days=10)

    def payment(uid, at, *, stars=0, rub=0):
        return Payment(user_id=uid, telegram_charge_id=f"{uid}:{at}", payload="tokens:23",
                       tokens=23, stars=stars, rub=rub, created_at=at)

    async with repo.session() as session:
        session.add_all([
            User(id=1, created_at=signup), User(id=2, created_at=signup),
            User(id=3, created_at=signup, balance=23), User(id=4, created_at=now - timedelta(days=1)),
            User(id=5, created_at=signup, is_admin=True), User(id=6, created_at=signup),
            User(id=7, created_at=signup), User(id=8, created_at=now - timedelta(days=20)),
        ])
        await session.flush()
        session.add_all([
            payment(1, signup, stars=136), payment(1, signup + timedelta(days=2), rub=199),
            payment(2, signup + timedelta(days=7), stars=136),  # right boundary is exclusive
            payment(3, signup + timedelta(days=1)),  # no actual money
            payment(4, now - timedelta(hours=2), rub=199),
            payment(5, signup, stars=136), payment(6, signup, rub=199),
            payment(7, signup + timedelta(days=6), rub=199), payment(8, signup, stars=136),
        ])
        session.add_all([
            Job(user_id=1, status=JobStatus.DONE, created_at=signup, finished_at=signup + timedelta(days=1)),
            Job(user_id=2, status=JobStatus.DONE, created_at=signup, finished_at=signup + timedelta(days=8)),
            Job(user_id=3, kind="cover", status=JobStatus.DONE, created_at=signup, finished_at=signup),
        ])
    assert await admin.activation_funnel(now, 7, [6]) == admin.ActivationFunnel(4, 2, 1, 2)


async def action(request_id):
    async with repo.session() as session:
        return await session.get(AdminAction, request_id)


async def test_admin_starting_balance_is_only_granted_on_creation(db):
    assert (await repo.upsert_user(42, is_admin=True)).balance == 1000
    await admin.grant_tokens(42, 123, actor_id=42, request_id="self-grant")
    assert (await repo.upsert_user(42, is_admin=True)).balance == 1123

    await repo.upsert_user(43)
    assert (await repo.upsert_user(43, is_admin=True)).balance == 0


async def test_grant_is_atomic_idempotent_and_survives_first_start(db, monkeypatch):
    monkeypatch.setattr(repo.default_settings, "trial_videos", 1)
    request = {"actor_id": 9, "request_id": "manual-credit", "create_missing": True}

    results = await asyncio.gather(*(admin.grant_tokens(42, 1500, **request) for _ in range(4)))
    assert sum(result.applied for result in results) == 1
    assert {result.balance for result in results} == {1500}
    assert (await repo.upsert_user(42, first_name="Clip")).balance == 1500

    audit = await action("manual-credit")
    assert (audit.actor_id, audit.user_id, audit.tokens, audit.balance_after) == (9, 42, 1500, 1500)
    with pytest.raises(ValueError):
        await admin.grant_tokens(42, 1501, **request)
    with pytest.raises(admin.BalanceLimit):
        await admin.grant_tokens(42, admin.MAX_BALANCE, actor_id=9, request_id="too-much")
    with pytest.raises(admin.UserNotFound):
        await admin.grant_tokens(77, 100, actor_id=9, request_id="no-recipient")
    assert await action("too-much") is None
    assert await action("no-recipient") is None
    assert (await repo.get_user(42)).balance == 1500


async def test_pages_and_case_insensitive_lookup(db):
    for user_id in range(1, 24):
        await repo.upsert_user(user_id, username=f"Clip{user_id}")
    first = await admin.list_users()
    assert [user.id for user in first.users] == [23, 22, 21, 20, 19]
    assert not first.has_newer and first.has_older

    await repo.upsert_user(24)
    pages = [first]
    while pages[-1].has_older:
        pages.append(await admin.list_users(pages[-1].users[-1].id))
    assert [user.id for page in pages for user in page.users] == list(range(23, 0, -1))
    assert pages[-1].has_newer and not pages[-1].has_older
    back = await admin.list_users(pages[-1].users[0].id, newer=True)
    assert [user.id for user in back.users] == [user.id for user in pages[-2].users]
    assert (await admin.find_user("@cLiP20")).id == 20
    assert (await admin.find_user("20")).id == 20
    assert await admin.find_user(str(2**63)) is None
    await repo.upsert_user(100, first_name="Кирилл")
    await repo.upsert_user(50, first_name="Кирилл Седой")
    await admin.set_blocked(50, True, actor_id=9, request_id="blocked-filter")
    assert [user.id for user in (await admin.list_users()).users[:2]] == [50, 100]
    assert [user.id for user in (await admin.list_users(blocked=True)).users] == [50]
    assert [user.id for user in await admin.search_users("КИРИЛЛ")] == [50, 100]
    assert await admin.search_users("%_") == []


async def test_admin_router_permissions_and_actions(db, monkeypatch):
    monkeypatch.setattr(panel.settings, "admin_ids", [9])
    await repo.upsert_user(8, is_admin=True)
    await repo.upsert_user(9, is_admin=True)
    await repo.upsert_user(42, first_name="<Clip>", username="clip")
    now = datetime.now(timezone.utc)
    async with repo.session() as session:
        owner = await session.get(User, 42)
        owner.created_at = now - timedelta(days=10)
        failed = Job(user_id=42, status=JobStatus.FAILED, error_code="worker_lost", error="private raw error")
        done = Job(user_id=42, status=JobStatus.DONE, version=2, result_duration=21,
                   result_key="private/storage/key", cost_usd=9)
        session.add_all([
            Job(user_id=42, kind="cover", status=JobStatus.RUNNING, stage="<stage>", progress=0.5),
            Job(user_id=42, kind="cover", status=JobStatus.DONE),
            failed, done,
            Payment(user_id=42, telegram_charge_id="test", stars=0, tokens=23, rub=199, payload="test"),
        ])
        await session.flush()
        session.add_all([
            LLMCall(job_id=done.id, prompt="direct", tier="fast", model="<model>",
                    cost_usd=0.125, created_at=now),
            LLMCall(job_id=done.id, prompt="title", tier="fast", model="<model>",
                    cost_usd=0.5, created_at=now - timedelta(days=14)),
            LLMCall(job_id=done.id, prompt="old", tier="fast", model="old-model",
                    cost_usd=0.25, created_at=now - timedelta(days=40)),
            LLMCall(job_id=failed.id, prompt="direct", tier="fast", model="failed-model",
                    cost_usd=0.1, created_at=now),
            LLMCall(prompt="outside", tier="fast", model="not-a-generation", cost_usd=99, created_at=now),
        ])
    actor = {"id": 9, "first_name": "Owner", "is_bot": False}
    bot_user = {"id": 123456, "first_name": "Test bot", "is_bot": True}
    private = {"id": actor["id"], "type": "private"}
    requests = []

    async def telegram(_bot, method, **_kwargs):
        requests.append(method)
        if isinstance(method, (SendMessage, EditMessageText)):
            return Message.model_validate({
                "message_id": 1000 + len(requests), "date": 0, "from": bot_user,
                "chat": {"id": method.chat_id, "type": "private"}, "text": method.text,
            })
        return True

    async with Bot("123456:TEST") as bot:
        monkeypatch.setattr(bot.session, "make_request", telegram)
        dp = Dispatcher()
        dp.callback_query.outer_middleware(OperationalAudit())
        dp.include_router(panel.router)
        dp.include_router(payments.router)
        seq = 0

        async def send(text, *, sender=actor, chat=private, reply=None):
            nonlocal seq
            seq += 1
            msg = {"message_id": seq, "date": 0, "chat": chat, "from": sender, "text": text}
            if reply is not None:
                msg["reply_to_message"] = {"message_id": reply, "date": 0, "chat": chat, "from": bot_user}
            await dp.feed_update(bot, Update.model_validate({"update_id": seq, "message": msg}))

        async def click(data, *, sender=actor):
            nonlocal seq
            seq += 1
            await dp.feed_update(bot, Update.model_validate({"update_id": seq, "callback_query": {
                "id": str(seq), "chat_instance": "test", "from": sender, "data": data,
                "message": {"message_id": 10, "date": 1, "chat": private, "from": bot_user},
            }}))

        former_admin = {**actor, "id": 8}
        await send("/admin", sender=former_admin, chat={"id": 8, "type": "private"})
        await send("/admin", chat={"id": -1, "type": "group"})
        await click("adm:block:42", sender=former_admin)
        assert not requests and not (await repo.get_user(42)).is_blocked

        def control(label):
            screen = next(method for method in reversed(requests) if isinstance(method, (EditMessageText, SendMessage))
                          and method.chat_id == private["id"] and method.reply_markup)
            return next(button.callback_data for row in screen.reply_markup.inline_keyboard
                        for button in row if button.text == label)

        await send("/admin")
        assert "Админка ClipLy" in requests[-1].text
        assert [button.text for row in requests[-1].reply_markup.inline_keyboard for button in row] == [
            "Пользователи", "Ролики", "Очередь · 1", "Воронка", "Отчёты", "Расходы", "Начислить себе +1\xa0000",
        ]
        await click(control("Расходы"))
        assert "Расходы на генерации · Всё время" in requests[-1].text
        assert "Учтено: <b>$0.975</b> · вызовов ИИ: 4" in requests[-1].text
        assert "&lt;model&gt;: $0.625" in requests[-1].text and "not-a-generation" not in requests[-1].text
        await click(control("7 дней"))
        assert "Учтено: <b>$0.225</b> · вызовов ИИ: 2" in requests[-1].text
        assert "failed-model: $0.100" in requests[-1].text
        await click(control("30 дней"))
        assert "Учтено: <b>$0.725</b> · вызовов ИИ: 3" in requests[-1].text
        await click(control("‹ Главная"))
        await click(control("Ролики"))
        assert "0:21 · v2" in requests[-1].text and "№2" not in str(requests[-1].reply_markup)
        await click(control("№1 · <Clip>"))
        assert "Ролик · версия 2" in requests[-1].text and "private/storage/key" not in requests[-1].text
        await click(control("‹ Ролики"))
        await click(control("‹ Главная"))
        await click(control("Воронка"))
        assert "Первая покупка за 7 дней" in requests[-1].text and "30 дней регистраций" in requests[-1].text
        assert "Зарегистрировались: <b>1</b>" in requests[-1].text
        assert "Завершили первый рендер (не доставка): <b>0</b>" in requests[-1].text
        assert "Впервые оплатили:</b> <b>0</b>" in requests[-1].text  # тестовая оплата была позже D7
        await click(control("7 дней"))
        assert "Зарегистрировались: <b>1</b>" in requests[-1].text
        assert "Впервые оплатили:</b> <b>0</b>" in requests[-1].text
        await click(control("‹ Главная"))
        await click(control("Очередь · 1"))
        assert "Обложка · 50% · &lt;stage&gt;" in requests[-1].text
        await click(control("№1 · <Clip>"))
        assert "Заблокировать" not in str(requests[-1].reply_markup)
        assert "Оплаты" not in requests[-1].text
        await click(control("История"))
        assert "Оплаты" in requests[-1].text
        await click(control("‹ Карточка"))
        await click(control("‹ Очередь"))
        await click(control("Ошибки"))
        assert "worker_lost" in requests[-1].text and "private raw error" not in requests[-1].text
        await click(control("‹ Главная"))
        await click(control("Пользователи"))
        assert "Пользователи" in requests[-1].text
        await click(control("Найти пользователя"))
        assert isinstance(requests[-1], EditMessageText)
        search_panel = requests[-1].message_id
        await send("не найден")
        assert isinstance(requests[-1], EditMessageText) and requests[-1].message_id == search_panel
        assert "Никого не нашли" in requests[-1].text
        await click(control("Искать снова"))
        await send("clip")
        assert "&lt;Clip&gt;" in requests[-1].text
        await send("/admin @clip")
        assert "&lt;Clip&gt;" in requests[-1].text

        await click("adm:grant:42")
        prompt_id = 1000 + len(requests)
        await send("1500", reply=prompt_id - 1)
        await send("-1", reply=prompt_id)
        assert (await repo.get_user(42)).balance == 0
        await send("1500", reply=prompt_id)
        assert (await repo.get_user(42)).balance == 0
        grant = control("Начислить токены")
        await click(grant)
        await click(grant)
        assert (await repo.get_user(42)).balance == 1500

        await click(control("Доступ"))
        await click(control("Заблокировать"))
        assert not (await repo.get_user(42)).is_blocked
        await click(control("Заблокировать"))
        assert (await repo.get_user(42)).is_blocked
        await click("adm:users:0")
        await click(control("Заблокированные"))
        await click(next(button.callback_data for row in requests[-1].reply_markup.inline_keyboard
                         for button in row if button.text.startswith("⛔")))
        await click(control("‹ Пользователи"))
        assert requests[-1].text.startswith("<b>Заблокированные</b>")
        package = panel.settings.token_packages[0]
        await dp.feed_update(bot, Update.model_validate({"update_id": 900, "pre_checkout_query": {
            "id": "already-issued", "from": {**actor, "id": 42}, "currency": "XTR",
            "total_amount": package.stars, "invoice_payload": f"tokens:{package.tokens}",
        }}))
        assert isinstance(requests[-1], AnswerPreCheckoutQuery) and requests[-1].ok is False
        await click("adm:stats:0")
        await click(control("Журнал админов"))
        assert "Заблокировано: 1" in requests[-1].text
        assert "Выдано вручную: 1\xa0500" in requests[-1].text
        await click(control("‹ Отчёты"))
        await click(control("Другие отчёты"))
        assert "Другие отчёты" in requests[-1].text
        # Старые сообщения с кнопкой «Расходы ИИ» открывают новый экран.
        await click("adm:costs:0")
        assert "Расходы на генерации · Всё время" in requests[-1].text
        await click("adm:unblock:42")
        await click(control("Разблокировать"))
        await click("adm:block:9")
        assert not (await repo.get_user(42)).is_blocked
        assert not (await repo.get_user(9)).is_blocked

        await click("adm:message:42")
        prompt_id = 1000 + len(requests)
        await send("Привет, <Clip>!", reply=prompt_id)
        assert not any(isinstance(method, SendMessage) and method.chat_id == 42 for method in requests)
        dm = control("Отправить")
        await click(dm)
        await click(dm)
        outgoing = [method for method in requests if isinstance(method, SendMessage) and method.chat_id == 42]
        assert len(outgoing) == 1 and outgoing[0].text == "Привет, <Clip>!" and outgoing[0].parse_mode is None
        assert (await action(f"prompt:9:{prompt_id}")).outcome == "sent"
        await click("adm:audit:0")
        assert "Журнал админов" in requests[-1].text
        assert "Личное сообщение: отправлено" in requests[-1].text
        assert "Привет" not in requests[-1].text

        await click("adm:home:0")
        await click(control("Начислить себе +1\xa0000"))
        assert (await repo.get_user(9)).balance == 1000
        own_grant = control("Начислить токены")
        await click(own_grant)
        await click(own_grant)
        assert (await repo.get_user(9)).balance == 2000
        assert (await repo.get_user(42)).balance == 1500
        assert not await repo.user_payments(9)

        entered = asyncio.Event()
        release = asyncio.Event()

        async def slow_home():
            entered.set()
            await release.wait()
            return "устаревший экран", panel.views.keyboard([panel.views.home_button()])

        monkeypatch.setattr(panel.views, "home", slow_home)
        record = AsyncMock()
        monkeypatch.setattr(audit, "record", record)
        first = asyncio.create_task(click("adm:home:0"))
        await entered.wait()
        start = len(requests)
        burst = [asyncio.create_task(click("adm:queue:1")) for _ in range(6)]
        burst.append(asyncio.create_task(click("adm:reels:0")))
        async with asyncio.timeout(2):
            while len(requests) < start + len(burst):
                await asyncio.sleep(0)
        release.set()
        await asyncio.gather(first, *burst)
        edits = [method.text for method in requests[start:] if isinstance(method, EditMessageText)]
        assert len(edits) == 1 and "Готовые ролики" in edits[0]
        record.assert_not_awaited()


@pytest.mark.parametrize("error_cls, outcome", [(TelegramForbiddenError, "rejected"), (TelegramNetworkError, "unconfirmed")])
async def test_dm_records_failure_without_repeating_the_send(db, error_cls, outcome):
    await repo.upsert_user(42)
    method = SendMessage(chat_id=42, text="Hello")
    async with Bot("123456:TEST") as bot:
        bot.session.make_request = AsyncMock(side_effect=error_cls(method=method, message="fake error"))
        await panel._send_message(bot, 42, "Hello", 9, "test-message")
        await panel._send_message(bot, 42, "Hello", 9, "test-message")
        assert bot.session.make_request.await_count == 1
    assert (await action("test-message")).outcome == outcome


def test_additional_admin_ids_extend_existing_config(monkeypatch):
    from src.core.config import Settings

    monkeypatch.setenv("ADMIN_IDS", "[42,123]")
    monkeypatch.setenv("ADDITIONAL_ADMIN_IDS", "[123,6000000001]")
    assert Settings(_env_file=None).admin_ids == [42, 123, 6000000001]
    monkeypatch.setenv("ADDITIONAL_ADMIN_IDS", "[]")
    assert Settings(_env_file=None).admin_ids == [42, 123]
