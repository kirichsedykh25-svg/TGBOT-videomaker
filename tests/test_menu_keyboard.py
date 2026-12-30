"""Стартовая карточка, клавиатура /help и совместимость со старыми кнопками."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import FSInputFile, Message, ReplyKeyboardRemove
from PIL import Image

from src.bot.handlers import common, fallback, menu
from src.bot.keyboards import main_keyboard, set_webapp_url
from src.core.i18n import LANGS, t
from src.db import repo

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _tunnel_url():
    """Адрес приложения живёт в модуле — возвращаем его после каждого теста."""
    from src.bot import keyboards

    was = keyboards.webapp_url()
    set_webapp_url("https://example.trycloudflare.com")
    yield
    set_webapp_url(was)


def test_the_keyboard_is_three_rows_like_the_reference():
    """Раскладка как у Brandly (27.11.2026): «Начать монтаж» во всю ширину,
    «Баланс · Мои ролики», «Реф. программа · Поддержка»."""
    kb = main_keyboard("ru")
    assert [len(row) for row in kb.keyboard] == [1, 2, 2]
    assert [b.text for row in kb.keyboard for b in row] == [
        "Начать монтаж", "Баланс", "Мои ролики", "Реф. программа", "Поддержка",
    ]
    # Без этих двух клавиатура либо занимает пол-экрана, либо исчезает после
    # первого нажатия — и пользователь остаётся без навигации.
    assert kb.resize_keyboard and kb.is_persistent


def test_every_label_is_recognised_in_every_language():
    """Клавиатура остаётся в чате после смены языка: Telegram хранит её, пока
    бот не пришлёт другую. Значит подписи надо узнавать на всех языках сразу."""
    for lang in LANGS:
        for action in menu.ACTIONS:
            assert menu.action_for(t(f"kb.{action}", lang)) == action, (lang, action)
    assert menu.action_for("привет") is None
    assert menu.action_for(None) is None


def test_labels_do_not_collide_between_languages():
    """Одна подпись — одно действие. Совпадение означало бы, что кнопка делает
    разное в зависимости от языка, на котором её завели."""
    seen: dict[str, tuple[str, str]] = {}
    for lang in LANGS:
        for action in menu.ACTIONS:
            key = menu._norm(t(f"kb.{action}", lang))
            assert key not in seen or seen[key][1] == action, (key, seen.get(key), lang, action)
            seen[key] = (lang, action)


@pytest.mark.parametrize("url", ["", "https://reels.example"])
def test_reply_keyboard_uses_text_even_with_permanent_url(monkeypatch, url):
    """Telegram не даёт initData при прямом старте с reply-клавиатуры."""
    from src.bot import keyboards

    monkeypatch.setattr(common.settings, "webapp_url", url)
    for lang in LANGS:
        button = main_keyboard(lang).keyboard[0][0]
        assert button.web_app is None
        assert menu.action_for(button.text) == "start"
        direct = keyboards.welcome_inline_keyboard(lang).inline_keyboard[0][0]
        assert direct.web_app.url == "https://example.trycloudflare.com/?screen=edit"


async def test_legacy_web_app_button_returns_signed_launch_via_inline_button(monkeypatch):
    from aiogram.types import WebAppData

    user = SimpleNamespace(lang="ru", videos_done=1)
    monkeypatch.setattr(menu, "_db_user", AsyncMock(return_value=user))
    answer = AsyncMock()
    monkeypatch.setattr(Message, "answer", answer)
    msg = _message().model_copy(update={
        "web_app_data": WebAppData(data="cliply:edit", button_text="Начать монтаж"),
    })
    await menu.router.message.trigger(msg, bot=None)
    answer.assert_awaited_once()
    button = answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.web_app.url == "https://example.trycloudflare.com/?screen=edit"
    msg = msg.model_copy(update={"web_app_data": WebAppData(data="other", button_text="Начать монтаж")})
    await menu.router.message.trigger(msg, bot=None)
    answer.assert_awaited_once()


def test_the_old_keyboard_handler_keeps_its_hands_off_the_new_buttons():
    """«Начать монтаж» есть и на старой клавиатуре, и на новой. Если бы его
    забирал fallback, ответом было бы «кнопки обновились» вместе со снятием
    самой клавиатуры — и так на каждое нажатие."""
    for action in menu.ACTIONS:
        for lang in LANGS:
            assert fallback.legacy_action(t(f"kb.{action}", lang)) is None
    # Настоящие старые кнопки он при этом по-прежнему узнаёт.
    assert fallback.legacy_action("📊 Моя статистика") == "stats"
    assert fallback.legacy_action("💎 Баланс") == "balance"


# ------------------------------------------------- доставка клавиатуры в старые чаты


def _message(user_id: int = 5):
    from datetime import datetime, timezone

    from aiogram.types import Chat, User

    return Message(
        message_id=1,
        date=datetime.now(timezone.utc),
        chat=Chat(id=user_id, type="private"),
        from_user=User(id=user_id, is_bot=False, first_name="Т"),
    )


# ------------------------------------------------------------ «Наш канал»


def test_buttons_gone_from_the_keyboard_still_work_on_old_keyboards():
    """«Наш канал» с клавиатуры ушёл, но у людей висит прежняя. «Мои ролики»
    27.11.2026 вернулись на клавиатуру."""
    labels = {b.text for row in main_keyboard("ru").keyboard for b in row}
    assert t("kb.videos", "ru") in labels
    assert t("kb.channel", "ru") not in labels
    for action in ("videos", "channel"):
        assert menu.action_for(t(f"kb.{action}", "ru")) == action


async def test_the_channel_button_opens_the_channel(monkeypatch):
    sent = []

    class Msg:
        from_user = SimpleNamespace(id=5, username=None, first_name="Т", language_code="ru")
        text = "Наш канал"

        async def answer(self, text, **k):
            sent.append((text, k.get("reply_markup")))

    async def upsert(*a, **k):
        return SimpleNamespace(id=5, lang="ru", language_code="ru", interface_lang=None, balance=0)

    monkeypatch.setattr(repo, "upsert_user", upsert)
    monkeypatch.setattr(menu.settings, "channel_url", "https://t.me/cliply_channel")
    await menu.on_button(Msg(), bot=None)
    text, markup = sent[-1]
    assert markup.inline_keyboard[0][0].url == "https://t.me/cliply_channel"

    monkeypatch.setattr(menu.settings, "channel_url", "")
    await menu.on_button(Msg(), bot=None)
    text, markup = sent[-1]
    assert markup is None and text == t("menu.channel_soon", "ru")


# ------------------------------------------------ /start без строки-носителя


@pytest.fixture
def starter(monkeypatch):
    user = SimpleNamespace(id=5, lang="ru", language_code="ru", settings=None)
    monkeypatch.setattr(common, "_upsert", AsyncMock(return_value=user))
    monkeypatch.setattr(common, "apply_menu_button", AsyncMock())
    monkeypatch.setattr(common.settings, "notify_admin_media", False)
    monkeypatch.setattr(repo, "set_user_settings", AsyncMock())
    monkeypatch.setattr(repo, "set_user_lang", AsyncMock())
    for method in ("answer", "answer_photo", "delete"):
        monkeypatch.setattr(Message, method, AsyncMock())
    return user


@pytest.mark.parametrize("trial_videos,balance,videos_done,unlocked,trial", [
    (1, 23, 0, False, True),
    (1, 23, 1, False, False),
    (1, 0, 0, False, False),
    (0, 23, 0, False, False),
    (1, 46, 0, True, False),
])
async def test_trial_eligibility_for_chat_instructions(
    monkeypatch, starter, trial_videos, balance, videos_done, unlocked, trial,
):
    monkeypatch.setattr(common.settings, "trial_videos", trial_videos)
    monkeypatch.setattr(common.settings, "tokens_per_video", 23)
    monkeypatch.setattr(common.settings, "free_videos", False)
    monkeypatch.setattr(repo, "clean_export_unlocked", AsyncMock(return_value=unlocked))
    starter.videos_done, starter.balance = videos_done, balance
    assert await common.can_try_first_reel(starter) == trial


@pytest.mark.parametrize("chosen,client_language,expected", [
    (None, "ru", "ru"),
    (None, "en-US", "en"),
    (None, "de", "en"),
    (None, "kk", "ru"),
    (None, None, "ru"),
    ("en", "ru", "en"),
    ("ru", "en-US", "ru"),
])
async def test_start_is_one_localized_photo_with_direct_links(starter, chosen, client_language, expected):
    starter.lang, starter.language_code = chosen, client_language
    msg = _message()
    bot = object()
    await common.on_start(msg, bot=bot)
    msg.answer.assert_not_awaited()
    msg.answer_photo.assert_awaited_once()
    card = msg.answer_photo.await_args.kwargs
    assert isinstance(card["photo"], FSInputFile)
    assert card["photo"].path.name == f"menu-{expected}.jpg"
    with Image.open(card["photo"].path) as image:
        assert image.format == "JPEG" and image.width > 2 * image.height
        image.verify()
    assert card["caption"] == t("start.welcome", expected)
    rows = card["reply_markup"].inline_keyboard
    assert [len(row) for row in rows] == [1, 1, 1]
    assert all(row[0].web_app and not row[0].callback_data for row in rows)
    common.apply_menu_button.assert_awaited_once_with(bot, 5, expected)
    repo.set_user_lang.assert_not_awaited()
    repo.set_user_settings.assert_not_awaited()


async def test_start_keeps_referrals_and_conditional_privacy_link(monkeypatch, starter):
    from aiogram.filters import CommandObject

    monkeypatch.setattr(common.settings, "notify_admin_media", True)
    monkeypatch.setattr(common.settings, "referral_percent", 10)
    monkeypatch.setattr(repo, "attach_referrer", AsyncMock(return_value=True))
    msg = _message()
    await common.on_start(msg, CommandObject(command="start", args="r7"))
    repo.attach_referrer.assert_awaited_once_with(5, 7)
    assert msg.answer_photo.await_args.kwargs["caption"] == (
        "👇 Выбирай, что хочешь сделать:\n" + t("start.privacy", "ru")
    )
    msg.answer.assert_not_awaited()


async def test_start_removes_previous_keyboard_once_and_deletes_the_notice(starter):
    starter.settings = {"kb5": 1, "kb6": 1, "accent": "theme"}
    msg = _message()
    await common.on_start(msg)
    assert isinstance(msg.answer.await_args.kwargs["reply_markup"], ReplyKeyboardRemove)
    assert msg.answer.await_args.kwargs["disable_notification"]
    msg.answer.return_value.delete.assert_awaited_once()
    repo.set_user_settings.assert_awaited_once_with(5, kb5=0, kb6=0)
    starter.settings.update(repo.set_user_settings.await_args.kwargs)
    await common.on_start(msg)
    msg.answer.assert_awaited_once()
    assert msg.answer_photo.await_count == 2


async def test_old_keyboard_cleanup_failure_does_not_hide_menu(starter):
    starter.settings = {"kb": 1}
    msg = _message()
    msg.answer.side_effect = RuntimeError("unavailable")
    await common.on_start(msg)
    msg.answer_photo.assert_awaited_once()
    repo.set_user_settings.assert_not_awaited()


async def test_without_mini_app_the_card_explains_chat_upload(starter):
    set_webapp_url(None)
    msg = _message()
    await common.on_start(msg)
    card = msg.answer_photo.await_args.kwargs
    assert card["caption"] == t("start.upload_chat", "ru")
    [[button]] = card["reply_markup"].inline_keyboard
    assert button.callback_data == "menu:start" and not button.web_app


@pytest.mark.parametrize("missing", [True, False])
async def test_banner_failure_keeps_all_buttons(monkeypatch, tmp_path, starter, missing):
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.methods import SendPhoto

    msg = _message()
    if missing:
        monkeypatch.setattr(common, "MENU_ASSETS", tmp_path)
    else:
        msg.answer_photo.side_effect = TelegramBadRequest(
            method=SendPhoto(chat_id=5, photo="bad"), message="PHOTO_INVALID_DIMENSIONS",
        )
    await common.on_start(msg)
    msg.answer.assert_awaited_once()
    assert msg.answer.await_args.args == (t("start.welcome", "ru"),)
    assert len(msg.answer.await_args.kwargs["reply_markup"].inline_keyboard) == 3


async def test_help_still_offers_secondary_actions(starter):
    msg = _message()
    await common.on_help(msg)
    msg.answer.assert_awaited_once_with(t("help.text", "ru"), reply_markup=main_keyboard("ru"))
    repo.set_user_settings.assert_awaited_once_with(5, kb6=1)


async def test_picking_a_language_replaces_the_picker_with_one_localized_card(starter):
    msg = _message()
    callback = SimpleNamespace(data="lang:en", from_user=msg.from_user, message=msg, answer=AsyncMock())
    await common.on_language_pick(callback, bot=None)
    repo.set_user_lang.assert_awaited_once_with(5, "en")
    msg.delete.assert_awaited_once()
    msg.answer.assert_not_awaited()
    msg.answer_photo.assert_awaited_once()
    card = msg.answer_photo.await_args.kwargs
    assert card["caption"] == t("start.welcome", "en")
    assert card["photo"].path.name == "menu-en.jpg"
    assert card["reply_markup"].inline_keyboard[0][0].text == "🎬 Edit a reel"


async def test_language_command_is_still_available_and_marks_detected_language(starter):
    starter.lang, starter.language_code = None, "en-US"
    msg = _message()
    await common.on_language(msg)
    assert msg.answer.await_args.args == (t("lang.pick", "en"),)
    row = msg.answer.await_args.kwargs["reply_markup"].inline_keyboard[0]
    assert [b.callback_data for b in row] == ["lang:ru", "lang:en"]
    assert row[1].text.startswith("● ")
