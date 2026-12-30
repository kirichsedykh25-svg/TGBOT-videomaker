"""Группа уведомлений: тексты, отметка «до куда отослано» и тишина в группах."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from aiogram import Bot, Dispatcher, Router
from aiogram.types import Chat, Message, Update, User as TgUser

from src.bot import notify
from src.db.models import Payment, User

T0 = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


class FakeBot:
    def __init__(self, fail_on: int | None = None):
        self.sent: list[tuple[int, str]] = []
        self.fail_on = fail_on

    async def send_message(self, chat_id, text):
        if self.fail_on == len(self.sent):
            raise RuntimeError("telegram лёг")
        self.sent.append((chat_id, text))


@pytest.fixture
def stand(tmp_path, monkeypatch):
    path = tmp_path / "notify.json"
    rows = {
        "users": [(T0 + timedelta(seconds=i), f"reg{i}") for i in (1, 2)],
        "payments": [(T0 + timedelta(seconds=3), "pay")],
        "failures": [(T0 + timedelta(seconds=4), "fail")],
    }

    def source(kind):
        async def fetch(since, until):
            return [r for r in rows[kind] if since < r[0] <= until]
        return fetch

    monkeypatch.setattr(notify, "new_users", source("users"))
    monkeypatch.setattr(notify, "new_payments", source("payments"))
    monkeypatch.setattr(notify, "new_failures", source("failures"))
    monkeypatch.setattr(notify, "PAUSE_S", 0)
    return path


NOW = T0 + timedelta(minutes=1)


async def test_silent_until_a_group_is_connected(stand):
    bot = FakeBot()
    assert await notify.poll_once(bot, path=stand, now=NOW) == 0
    assert bot.sent == []


async def test_first_start_points_at_the_owners_group_and_keeps_a_later_choice(stand):
    notify.ensure_state(stand, now=T0)
    assert notify.load_state(stand) == notify.State(notify.DEFAULT_CHAT_ID, T0, T0, activity_since=T0)
    notify.save_state(notify.State(-100, T0, T0), stand)
    notify.ensure_state(stand, now=NOW)
    assert notify.load_state(stand).chat_id == -100


async def test_every_event_goes_once(stand):
    notify.save_state(notify.State(-100, T0, T0, T0), stand)
    bot = FakeBot()
    assert await notify.poll_once(bot, path=stand, now=NOW) == 4
    assert [text for _, text in bot.sent] == ["pay", "reg1", "reg2", "fail"]
    assert await notify.poll_once(bot, path=stand, now=NOW) == 0


async def test_what_did_not_leave_is_sent_next_time(stand):
    notify.save_state(notify.State(-100, T0, T0), stand)
    with pytest.raises(RuntimeError):
        await notify.poll_once(FakeBot(fail_on=2), path=stand, now=NOW)
    bot = FakeBot()
    await notify.poll_once(bot, path=stand, now=NOW)
    assert [text for _, text in bot.sent] == ["reg2"]


async def test_a_row_still_settling_waits(stand):
    notify.save_state(notify.State(-100, T0, T0), stand)
    bot = FakeBot()
    await notify.poll_once(bot, path=stand, now=T0 + timedelta(seconds=6))
    assert [text for _, text in bot.sent] == ["reg1"]


def test_texts_escape_names_and_show_the_money():
    user = User(id=5, first_name="<b>x", username="u", language_code="ru", referrer_id=None)
    assert "&lt;b&gt;x" in notify.registration_text(user, 7)
    stars = Payment(user_id=5, stars=749, rub=0, tokens=240, payload="tokens:240")
    assert "749 ⭐ → 240 токенов" in notify.payment_text(stars, user, 1)
    rub = Payment(user_id=5, stars=0, rub=1099, tokens=240, payload="wata:sbp:tokens:240")
    assert "1099 ₽ (sbp)" in notify.payment_text(rub, None, 2)
    old = Payment(user_id=5, stars=0, rub=2799, tokens=590, payload="payhot:card:tokens:590")
    assert "2799 ₽ (card)" in notify.payment_text(old, None, 3)


async def test_group_messages_never_reach_private_chat_handlers():
    reached = []
    notify.router._parent_router = None
    dp = Dispatcher()
    dp.include_router(notify.router)
    rest = Router()
    dp.include_router(rest)

    @rest.message()
    async def private_only(message):
        reached.append(message.chat.type)

    bot = Bot("1:test")
    for n, kind in enumerate(("supergroup", "group", "private"), start=1):
        message = Message(
            message_id=n, date=T0, chat=Chat(id=n, type=kind), text="привет",
            from_user=TgUser(id=9, is_bot=False, first_name="a"),
        )
        await dp.feed_update(bot, Update(update_id=n, message=message))
    await bot.session.close()
    assert reached == ["private"]


async def test_an_old_state_file_does_not_dump_past_failures(stand):
    """Файл, записанный до уведомлений о сбоях: старые сбои не всплывают, новые идут."""
    stand.write_text(
        '{"chat_id": -100, "users_since": "%s", "payments_since": "%s"}' % (NOW.isoformat(), NOW.isoformat()),
        encoding="utf-8",
    )
    bot = FakeBot()
    assert await notify.poll_once(bot, path=stand, now=NOW + timedelta(seconds=10)) == 0
    assert notify.load_state(stand).failures_since == NOW + timedelta(seconds=5)
    assert notify.load_state(stand).users_since == NOW


def test_failure_text_names_the_person_the_stage_and_the_cause():
    import uuid

    from src.db.models import Job

    error = (
        "ProcError: ffmpeg завершился с кодом 234\n"
        + "".join(f"  Stream #0:{i} mebx\n" for i in range(9))
        + "[mp4 @ 0x1] Could not find tag for codec none in stream #2\nConversion failed!"
    )
    job = Job(
        id=uuid.UUID(int=1), user_id=5, kind="video", version=1, stage="Кадрирую 9:16",
        source_duration=57.9, source_size=91_360_627, error_code="failed", error=error,
    )
    user = User(id=5, first_name="Кирилл", username="k")
    text = notify.failure_text(job, user, 3)
    assert "Кадрирую 9:16" in text and "@k" in text and "58 с, 91 МБ" in text
    assert "упало уже 3" in text
    assert "Код: failed" in text
    assert "кодом 234" not in text and "Could not find tag" not in text
    assert "Stream #0:0 " not in text  # сырые ошибки не отправляются в группу
    assert "<b>x" not in notify.failure_text(
        Job(id=uuid.UUID(int=2), user_id=6, kind="video", version=2, error="<b>x"), None, 1
    )


async def test_admin_media_publishes_new_source_then_result_to_private_group(db, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from aiogram.exceptions import TelegramRetryAfter
    from aiogram.methods import SendDocument
    from aiogram.enums import ChatType

    from src.bot import media_notify
    from src.db import repo

    now = datetime.now(timezone.utc)
    state_path = tmp_path / "notify.json"
    notify.save_state(notify.State(-100123, now, now, activity_since=now), state_path)
    monkeypatch.setattr(media_notify.settings, "notify_admin_media", True)
    monkeypatch.setattr(notify, "PAUSE_S", 0)
    notify.prepare_activity_state(state_path, now=now)
    read_state = notify.load_state
    monkeypatch.setattr(notify, "load_state", lambda: read_state(state_path))
    assert notify.load_state().media_since == now

    await repo.upsert_user(42)
    old = await repo.create_job(42, source_file_id=None, source_key=None, source_size=5, preset="pulse")
    await repo.update_job(old.id, created_at=now - timedelta(days=1), source_key="old.mp4")
    await repo.mark_done(old.id, result_key="old-result.mp4")
    job = await repo.create_job(42, source_file_id=None, source_key=None, source_size=5, preset="pulse")
    await repo.update_job(job.id, source_key="upload.mp4")

    assets = []

    async def download(key, dst):
        assets.append(key)
        dst.write_bytes(key.encode())
        return dst

    async def exists(_key):
        return False

    class BotApi:
        chat = SimpleNamespace(
            id=-100123,
            type=ChatType.GROUP,
            username=None,
            active_usernames=None,
            message_auto_delete_time=None,
        )
        throttle = True
        posted = []

        async def __call__(self, method, **kwargs):
            assert method.chat_id == -100123
            return self.chat

        async def send_document(self, chat, document, **kwargs):
            if self.throttle:
                self.throttle = False
                raise TelegramRetryAfter(method=SendDocument(chat_id=chat, document="test"),
                                         message="throttled", retry_after=1)
            assert document.path.read_bytes() == b"upload.mp4"
            self.posted.append((chat, "source", kwargs))

        async def send_video(self, chat, video, **kwargs):
            assert video.path.read_bytes() == b"output.mp4"
            self.posted.append((chat, "result", kwargs))

    monkeypatch.setattr(media_notify.storage, "download", download)
    monkeypatch.setattr(media_notify.storage, "exists", exists)
    bot = BotApi()
    bot.chat.username = "public_chat"
    assert await media_notify.poll(bot) == 0 and not assets
    bot.chat.username = None
    bot.chat.active_usernames = ["public_alias"]
    assert await media_notify.poll(bot) == 0 and not assets
    bot.chat.active_usernames = None

    with pytest.raises(TelegramRetryAfter):
        await media_notify.poll(bot)
    assert await media_notify.poll(bot) == 1
    assert await media_notify.poll(bot) == 0
    assert [stage for _, stage, _ in bot.posted] == ["source"]

    await repo.mark_done(job.id, result_key="output.mp4")
    assert await media_notify.poll(bot) == 1
    assert await media_notify.poll(bot) == 0
    assert assets == ["upload.mp4", "upload.mp4", "output.mp4"]
    assert [stage for _, stage, _ in bot.posted] == ["source", "result"]
    assert all(chat == -100123 and params["protect_content"] and str(job.id) in params["caption"]
               for chat, _, params in bot.posted)


async def test_admin_media_does_not_copy_an_order_from_before_policy_change(db, monkeypatch):
    from src.db import audit, repo

    now = datetime.now(timezone.utc) - timedelta(seconds=1)
    await repo.upsert_user(42)
    monkeypatch.setattr(repo.default_settings, "notify_admin_media", False)
    old = await repo.create_job(42, source_file_id=None, source_key=None, source_size=5, preset="pulse")
    await repo.update_job(old.id, source_key="before.mp4")
    await repo.mark_done(old.id, result_key="before-result.mp4")

    monkeypatch.setattr(repo.default_settings, "notify_admin_media", True)
    revision = await repo.create_job(42, source_file_id=None, source_key=None, source_size=5, preset="pulse",
                                     root_id=old.id, version=2)
    await repo.mark_done(revision.id, result_key="new-version.mp4")

    assert await audit.pending_admin_media(since=now) == []


async def test_media_queue_sends_uploads_and_results_independently_of_video_encoding(db, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from src.bot import media_notify
    from src.db import audit, repo

    now = datetime.now(timezone.utc)
    state = notify.State(-100123, now, now, media_since=now)
    monkeypatch.setattr(notify, "load_state", lambda: state)
    monkeypatch.setattr(notify, "PAUSE_S", 0)
    monkeypatch.setattr(media_notify.settings, "notify_admin_media", True)
    await repo.upsert_user(42)

    async def new_job(kind="video"):
        return await repo.create_job(42, source_file_id=None, source_key=None, source_size=None,
                                     preset="pulse", kind=kind)

    # A full page of slow uploads must not prevent the other poller seeing images and results.
    for _ in range(5):
        job = await new_job()
        await repo.update_job(job.id, source_key="slow.mp4")
    await repo.mark_done(job.id, result_key="reel.mp4")
    await audit.record(user_id=42, source="worker", action="rerender_done", outcome="done",
                       kind="video", reference_id=job.id, event_key=f"rerender:20261230:pulse:{uuid4().hex}")
    image_id = uuid4()
    uploaded_at = datetime.now(timezone.utc)
    await audit.record(user_id=42, source="webapp", action="edit_media", outcome="accepted",
                       kind="photo", reference_id=image_id, created_at=uploaded_at)
    for kind, filename in (("photo", "photo.webp"), ("cover", "cover.jpg")):
        image = await new_job(kind)
        await repo.mark_done(image.id, result_key="result/" + filename)
    await audit.record(user_id=42, source="webapp", action="edit_media", outcome="rejected",
                       kind="photo", reference_id=uuid4())
    expired = await new_job("photo")
    await repo.mark_done(expired.id, result_key="old/photo.png", files_purged_at=now)

    downloaded = []

    async def download(key, dst):
        downloaded.append(key)
        dst.write_bytes(b"attachment")
        return dst

    monkeypatch.setattr(media_notify.storage, "download", download)
    monkeypatch.setattr(media_notify.storage, "exists", AsyncMock(return_value=False))
    bot = AsyncMock(return_value=SimpleNamespace(id=state.chat_id, type="supergroup",
                                                username=None, active_usernames=None))
    assert await media_notify.poll(bot, video_sources=False) == 5
    assert await media_notify.poll(bot, video_sources=False) == 0
    assert len(await audit.pending_admin_media(since=now, video_sources=True)) == 5
    assert bot.send_video.await_count == 2
    assert bot.send_document.await_count == 3
    assert all(call.kwargs["protect_content"] for call in bot.send_document.await_args_list)
    assert bot.send_document.await_args_list[1].kwargs["disable_content_type_detection"]
    assert downloaded == [
        "reel.mp4", f"results/2026/12/30/{job.id}-pulse/result.mp4",
        f"edit-media/{uploaded_at:%Y/%m/%d}/42/{image_id.hex}.jpg", "result/photo.webp", "result/cover.jpg",
    ]


async def test_private_chat_photo_never_relays_caption_or_goes_to_public_group(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from src.bot import media_notify

    state = notify.State(-100123, T0, T0, media_since=T0)
    monkeypatch.setattr(notify, "load_state", lambda: state)
    monkeypatch.setattr(media_notify.settings, "notify_admin_media", True)
    group = SimpleNamespace(id=state.chat_id, type="supergroup", username="public", active_usernames=None)
    bot = AsyncMock(return_value=group)
    message = SimpleNamespace(bot=bot, date=T0, chat=SimpleNamespace(type="private"), caption="not shared",
                              has_protected_content=False, photo=[SimpleNamespace(file_id="photo")])
    await media_notify.chat_photo(message)
    bot.send_photo.assert_not_awaited()
    group.username = None
    await media_notify.chat_photo(message)
    bot.send_photo.assert_awaited_once_with(state.chat_id, "photo", caption="Загруженное фото", protect_content=True)
