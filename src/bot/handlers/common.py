"""Команды: /start, /help, /language, /preset, /stats."""

from __future__ import annotations

import contextlib
import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, FSInputFile, Message, ReplyKeyboardRemove, User

from src.bot import stats
from src.bot.keyboards import (
    app_keyboard,
    language_keyboard,
    main_keyboard,
    presets_keyboard,
    webapp_url,
    welcome_inline_keyboard,
)
from src.core.config import REPO_ROOT, settings
from src.core.i18n import DEFAULT_LANG, LANGS, lang_of, t, tokens_text, videos_word
from src.core.options import theme_label
from src.core.preset import available, load_preset
from src.core.referral import parse_code
from src.db import repo
from src.db.models import User as DbUser

log = logging.getLogger(__name__)
router = Router(name="common")
MENU_ASSETS = REPO_ROOT / "assets" / "bot"
REPLY_KEYBOARD_FLAG = "kb6"
REPLY_KEYBOARD_FLAGS = ("kb", "kb2", "kb3", "kb4", "kb5", REPLY_KEYBOARD_FLAG)


async def _upsert(user: User):
    return await repo.upsert_user(
        user.id,
        username=user.username,
        first_name=user.first_name,
        language_code=user.language_code,
        is_admin=user.id in settings.admin_ids,
    )


def offer_text(lang: str) -> str:
    """Условия одной строкой: что бесплатно и сколько стоит следующий ролик."""
    if settings.free_videos:
        # Строку «Сейчас монтаж бесплатный» владелец попросил убрать (15.11.2026):
        # режим работает, но в приветствии о нём не говорим.
        return ""
    pack = offer_pack(lang)
    if not pack:
        return ""
    key = {0: "start.offer_paid", 1: "start.offer_trial_one"}.get(
        max(0, settings.trial_videos), "start.offer_trial_many"
    )
    return t(
        key, lang,
        trial=f"{settings.trial_videos} {videos_word(settings.trial_videos, lang)}",
        cost=tokens_text(settings.tokens_per_video, lang), pack=pack,
    )


def offer_pack(lang: str) -> str:
    """Самый маленький пакет словами: «240 токенов за 1290 ₽ (879 ⭐)». Пусто — пакетов нет."""
    packages = settings.token_packages
    if not packages:
        return ""
    first = packages[0]
    return t(
        "start.pack" if first.rub else "start.pack_stars", lang,
        tokens=tokens_text(first.tokens, lang), rub=first.rub, stars=first.stars,
    )


async def can_try_first_reel(db_user: DbUser) -> bool:
    """Показывать пробу до первого ролика, если для монтажа не нужно пополнение."""
    return settings.trial_videos > 0 and db_user.videos_done == 0 and (
        db_user.balance >= settings.tokens_per_video or not settings.charges()
    ) and not await repo.clean_export_unlocked(db_user.id)


def welcome_text(lang: str) -> str:
    text = t("start.welcome" if webapp_url() else "start.upload_chat", lang)
    if settings.notify_admin_media:
        text += f"\n{t('start.privacy', lang)}"
    return text


async def apply_menu_button(bot: Bot, chat_id: int, lang: str) -> None:
    """Кнопка меню в чате пользователя под его язык.

    Русский совпадает с общей кнопкой бота, поэтому своей копии в чате НЕ
    заводим — сбрасываем чат на общую. Копия в чате хранит адрес целиком, а
    адрес туннеля новый на каждом запуске: такая копия после рестарта вела в
    мёртвый туннель, и «Монтаж» просто ничего не открывал. Общую кнопку бот
    перевешивает сам при старте, а английские копии обновляет
    `refresh_menu_buttons`.
    """
    from aiogram.types import MenuButtonDefault, MenuButtonWebApp, WebAppInfo

    url = webapp_url()
    with contextlib.suppress(Exception):  # кнопка меню — удобство, не повод ронять ответ
        if lang == DEFAULT_LANG or not url:
            await bot.set_chat_menu_button(chat_id=chat_id, menu_button=MenuButtonDefault())
            return
        await bot.set_chat_menu_button(
            chat_id=chat_id,
            menu_button=MenuButtonWebApp(text=t("btn.menu", lang), web_app=WebAppInfo(url=url)),
        )


async def refresh_menu_buttons(bot: Bot) -> int:
    """После смены адреса приложения — привести кнопки в чатах к свежему адресу.

    Касается пользователей с явно выбранным языком и тех, у кого язык
    клиента определён автоматически как английский: их кнопка обновляется,
    а русским с явным выбором своя копия сбрасывается на общую. Второе
    чинит чаты, где копию с русской подписью успела завести прошлая версия, — у владельца бота кнопка
    вела именно в такой мёртвый туннель.

    Идёт фоном и медленно: у Telegram лимит на частоту запросов, а старт бота
    из-за сотни чатов задерживаться не должен.
    """
    import asyncio

    ids = await repo.user_ids_with_menu_lang()
    for user_id, lang in ids:
        await apply_menu_button(bot, user_id, lang)
        await asyncio.sleep(0.05)
    if ids:
        log.info("кнопка меню обновлена в чатах: %d", len(ids))
    return len(ids)


@router.message(CommandStart())
async def on_start(message: Message, command: CommandObject | None = None, bot: Bot | None = None) -> None:
    user = message.from_user
    if user is None:
        return
    db_user = await _upsert(user)
    # `?start=r…` — пришёл по приглашению. Привязка молчаливая: правила
    # (один раз, только новичок, не себя) живут в `attach_referrer`, а
    # человеку, пришедшему по ссылке, нечего сообщать — он просто открыл бота.
    referrer = parse_code(command.args if command else None)
    if referrer is not None and settings.referral_percent > 0:
        with contextlib.suppress(Exception):  # приглашение не повод ронять приветствие
            if await repo.attach_referrer(user.id, referrer):
                log.info("приглашение: %s пришёл от %s", user.id, referrer)
    # Ручной выбор важнее языка Telegram; без него определяем язык автоматически.
    # NULL в users.lang сохраняем: это признак автоматического режима, а не
    # ручной выбор, и при смене языка клиента интерфейс должен следовать ему.
    lang = lang_of(db_user)
    await greet_with_menu(message, lang, db_user)
    if bot is not None:
        await apply_menu_button(bot, message.chat.id, lang)


async def greet_with_menu(
    message: Message, lang: str, db_user: DbUser, *, remove_keyboard: bool = False,
) -> None:
    """Одна карточка с прямыми переходами, в том числе после смены языка."""
    # Telegram хранит нижнюю клавиатуру до явного снятия. ReplyKeyboardRemove
    # нельзя совместить с inline-кнопками, поэтому удаляем служебное сообщение.
    saved = db_user.settings or {}
    flags = {key: 0 for key in REPLY_KEYBOARD_FLAGS if saved.get(key)}
    if flags or remove_keyboard:
        try:
            notice = await message.answer(
                t("fallback.keyboard_removed", lang), reply_markup=ReplyKeyboardRemove(),
                disable_notification=True,
            )
            with contextlib.suppress(TelegramBadRequest):
                await notice.delete()
            if flags:
                await repo.set_user_settings(db_user.id, **flags)
        except Exception as exc:  # noqa: BLE001 — старое меню не должно мешать запуску
            log.warning("Не удалось снять старую клавиатуру: %s", type(exc).__name__)

    caption = welcome_text(lang)
    markup = welcome_inline_keyboard(lang)
    banner = MENU_ASSETS / f"menu-{lang}.jpg"
    if banner.is_file():
        try:
            await message.answer_photo(photo=FSInputFile(banner), caption=caption, reply_markup=markup)
            return
        except (OSError, TelegramBadRequest) as exc:
            log.warning("Не удалось отправить баннер меню: %s", type(exc).__name__)
    await message.answer(caption, reply_markup=markup)


@router.message(Command("language"))
async def on_language(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    db_user = await _upsert(user)
    lang = lang_of(db_user)
    await message.answer(t("lang.pick", lang), reply_markup=language_keyboard(lang))


@router.callback_query(lambda c: c.data and c.data.startswith("lang:"))
async def on_language_pick(callback: CallbackQuery, bot: Bot) -> None:
    if callback.data is None or callback.from_user is None:
        return
    lang = callback.data.split(":", 1)[1]
    if lang not in LANGS:
        await callback.answer()
        return
    db_user = await _upsert(callback.from_user)
    await repo.set_user_lang(callback.from_user.id, lang)
    await callback.answer(t("lang.set", lang))
    if isinstance(callback.message, Message):
        # Вместо выбора языка — карточка меню на выбранном языке.
        with contextlib.suppress(Exception):
            await callback.message.delete()
        await apply_menu_button(bot, callback.message.chat.id, lang)
        await greet_with_menu(callback.message, lang, db_user)


@router.message(Command("help"))
async def on_help(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    db_user = await _upsert(user)
    lang = lang_of(db_user)
    await message.answer(t("help.text", lang), reply_markup=main_keyboard(lang))
    with contextlib.suppress(Exception):
        await repo.set_user_settings(user.id, **{REPLY_KEYBOARD_FLAG: 1})


@router.message(Command("photo"))
@router.message(F.photo | F.document.mime_type.in_({"image/png", "image/jpeg", "image/webp"}))
async def on_photo(message: Message) -> None:
    """Файл из чата сам по себе не даёт согласия на отправку в OpenAI и списание."""
    if message.from_user is None:
        return
    db_user = await _upsert(message.from_user)
    lang = lang_of(db_user)
    if db_user.is_blocked:
        await message.answer(t("api.blocked", lang))
        return
    markup = app_keyboard("photo", lang, "btn.photo")
    if not markup:
        await message.answer(t("photo.no_app", lang))
        return
    await message.answer(t("photo.open", lang), reply_markup=markup)


@router.message(Command("preset"))
async def on_preset(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    db_user = await repo.get_user(user.id)
    lang = lang_of(db_user) if db_user else lang_of(user)
    current = db_user.preset if db_user else settings.default_preset
    await message.answer(
        t(
            "preset.current", lang,
            current=theme_label(current, lang, current),
            names=", ".join(theme_label(name, lang, name) for name in available()),
        ),
        reply_markup=presets_keyboard(current, lang),
    )


@router.callback_query(lambda c: c.data and c.data.startswith("preset:"))
async def on_preset_pick(callback: CallbackQuery) -> None:
    if callback.data is None or callback.from_user is None:
        return
    db_user = await repo.get_user(callback.from_user.id)
    lang = lang_of(db_user) if db_user else lang_of(callback.from_user)
    name = callback.data.split(":", 1)[1]
    if name not in available():
        await callback.answer(t("preset.unknown", lang), show_alert=True)
        return
    await repo.set_user_preset(callback.from_user.id, name)
    title = theme_label(name, lang, load_preset(name).title or name)
    await callback.answer(t("preset.picked", lang, title=title))
    if isinstance(callback.message, Message):
        await callback.message.edit_reply_markup(reply_markup=presets_keyboard(name, lang))


@router.message(Command("stats"))
async def on_stats(message: Message) -> None:
    user = message.from_user
    if user is None:
        return
    db_user = await repo.get_user(user.id)
    lang = lang_of(db_user) if db_user else lang_of(user)
    if db_user is None:
        await message.answer(t("stats.empty", lang))
        return

    lines = [t("stats.done", lang, n=db_user.videos_done), t("stats.style", lang, preset=theme_label(db_user.preset, lang, db_user.preset))]
    if user.id not in settings.admin_ids:
        lines.append(t("stats.balance", lang, n=tokens_text(db_user.balance, lang)))
    else:
        lines.extend(await stats.funnel_lines(lang))
        report = await repo.cost_report(days=7)
        if report:
            lines.append(t("stats.cost_head", lang))
            total = 0.0
            for row in report:
                total += float(row["cost_usd"] or 0)
                lines.append(
                    f"  {row['prompt']:<18} {row['calls']:>4} × "
                    f"${float(row['cost_usd'] or 0):.3f}  "
                    f"(cache {int(row['cache_read_tokens'] or 0)})"
                )
            lines.append(t("stats.cost_total", lang, total=total))
        else:
            lines.append(t("stats.cost_none", lang))
    await message.answer("\n".join(lines))
