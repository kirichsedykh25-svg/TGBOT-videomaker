"""Telegram entry and file delivery use the existing signed Mini App flow."""
from __future__ import annotations

import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.bot import keyboards
from src.bot.handlers import common, video
from src.core.i18n import t
from src.db.models import JobStatus


@pytest.mark.parametrize("lang", ["ru", "en"])
async def test_photo_command_and_help_offer_the_real_studio(monkeypatch, lang):
    monkeypatch.setattr(keyboards, "_webapp_url", "https://studio.test")
    user = SimpleNamespace(lang=lang, is_blocked=False, language_code=lang)
    monkeypatch.setattr(common, "_upsert", AsyncMock(return_value=user))
    message = SimpleNamespace(from_user=user, answer=AsyncMock())
    await common.on_photo(message)
    photo = keyboards.welcome_inline_keyboard(lang).inline_keyboard[1][0]
    assert photo.web_app.url == "https://studio.test/?screen=photo"
    assert "/photo" in t("help.text", lang)
    button = message.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.web_app.url == "https://studio.test/?screen=photo"
    assert button.text == t("btn.photo", lang)
    user.is_blocked = True
    await common.on_photo(message)
    assert message.answer.await_args.args == (t("api.blocked", lang),)
    user.is_blocked = False
    monkeypatch.setattr(keyboards, "_webapp_url", None)
    await common.on_photo(message)
    assert message.answer.await_args.args == (t("photo.no_app", lang),)
    assert "/photo" not in common.welcome_text(lang)


@pytest.fixture
def delivery(tmp_path, monkeypatch):
    job = SimpleNamespace(
        id=uuid.uuid4(), user_id=123, result_key="results/id/photo.webp", kind="photo",
        duration_seconds=25, status=JobStatus.DONE, files_purged_at=None,
    )
    monkeypatch.setattr(video.settings, "work_dir", tmp_path)
    monkeypatch.setattr(video, "_lang_for_job", AsyncMock(return_value="en"))
    monkeypatch.setattr(video.repo, "get_job", AsyncMock(return_value=job))
    monkeypatch.setattr(video.repo, "mark_delivered", AsyncMock())
    monkeypatch.setattr(video, "_fetch_delivery", AsyncMock(side_effect=AssertionError))
    monkeypatch.setattr(video.storage, "download", AsyncMock(
        side_effect=lambda key, path: path.write_bytes(b"original bytes"),
    ))
    return job, AsyncMock()


@pytest.mark.parametrize("automatic", [True, False])
@pytest.mark.parametrize("ext", ["webp", "png", "jpg"])
async def test_original_document_auto_and_manual_delivery(delivery, tmp_path, automatic, ext):
    job, bot = delivery
    job.result_key = f"results/id/photo.{ext}"
    sent = []

    async def capture(*, document, caption, chat_id, **kwargs):
        sent.append((document.filename, document.path.read_bytes(), chat_id, caption))

    bot.send_document.side_effect = capture
    if automatic:
        await video._deliver(bot, job.user_id, 42, str(job.id), "preset")
    else:
        await video.send_result(bot, job.user_id, job)
    assert sent == [(f"photo.{ext}", b"original bytes", job.user_id,
                     t("photo.caption", "en") + "\nGeneration time: 25 s")]
    video.repo.mark_delivered.assert_awaited_once()
    video._fetch_delivery.assert_not_awaited()
    bot.send_video.assert_not_awaited()
    assert not list(tmp_path.iterdir())


async def test_no_delivery_of_expired_or_foreign_photo(delivery):
    job, bot = delivery
    with pytest.raises(ValueError):
        await video.send_result(bot, 456, job)
    job.files_purged_at = object()
    await video._deliver(bot, job.user_id, 42, str(job.id), "preset")
    video.storage.download.assert_not_awaited()
    bot.send_document.assert_not_awaited()
    video.repo.mark_delivered.assert_not_awaited()


async def test_failed_upload_stays_pending_without_log_leaks(delivery, caplog, tmp_path):
    job, bot = delivery
    bot.send_document.side_effect = OSError("private data")
    await video._deliver(bot, job.user_id, 42, str(job.id), "preset")
    assert "private data" not in caplog.text
    assert bot.edit_message_text.await_args.kwargs["text"] == t("photo.not_sent", "en")
    video.repo.mark_delivered.assert_not_awaited()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("kind", ["photo", "image/jpeg", "image/webp", "image/png", "video/mp4"])
async def test_incoming_images_route_to_consent_not_video(monkeypatch, kind):
    from aiogram import Bot
    from aiogram.dispatcher.event.bases import UNHANDLED
    from aiogram.types import Message

    msg = {"message_id": 1, "date": 0, "chat": {"id": 1, "type": "private"},
           "from": {"id": 1, "is_bot": False, "first_name": "A"}}
    file = {"file_id": "a", "file_unique_id": "b"}
    if kind == "photo":
        msg["photo"] = [{**file, "width": 64, "height": 64}]
    else:
        msg["document"] = {**file, "mime_type": kind}
    monkeypatch.setattr(keyboards, "_webapp_url", "https://studio.test")
    monkeypatch.setattr(common, "_upsert", AsyncMock(return_value=SimpleNamespace(
        lang="ru", is_blocked=False, language_code="ru",
    )))
    monkeypatch.setattr(Message, "answer", AsyncMock())
    outcome = await common.router.message.trigger(Message.model_validate(msg), bot=AsyncMock(spec=Bot))
    if kind == "video/mp4":
        assert outcome is UNHANDLED
    else:
        Message.answer.assert_awaited_once()
        assert Message.answer.await_args.args == (t("photo.open", "ru"),)


@pytest.mark.parametrize("kind", ["photo", "cover"])
async def test_missing_image_delivery_does_not_log_the_key(delivery, kind, caplog):
    job, bot = delivery
    job.kind = kind
    job.result_key = f"results/2026/12/30/{job.id}/{kind}.jpg"
    video.storage.download.side_effect = FileNotFoundError(job.result_key)
    await video._deliver(bot, job.user_id, 42, str(job.id), "preset")
    assert job.result_key not in caplog.text
    bot.send_document.assert_not_awaited()
    video.repo.mark_delivered.assert_not_awaited()
    bot.edit_message_text.assert_awaited_once()
