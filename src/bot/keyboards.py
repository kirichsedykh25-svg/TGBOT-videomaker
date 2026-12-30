"""Клавиатуры. Ничего, кроме разметки."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardMarkup,
    InputFile,
    InputMediaPhoto,
    InputRichBlockButtons,
    InputRichBlockParagraph,
    InputRichBlockPhoto,
    InputRichBlockUnion,
    InputRichMessage,
    KeyboardButton,
    ReplyKeyboardMarkup,
    RichMessageButton,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from src.bot import icons
from src.core.i18n import LANG_NAMES, LANGS, t
from src.core.options import theme_label
from src.core.preset import available, load_preset


def _titles(lang: str | None = None) -> list[tuple[str, str]]:
    """Темы в порядке ленты приложения: `order`, а не алфавит.

    Порядок один на оба входа — чат и Mini App, — иначе «третья слева» значит
    в них разное, а выбирают люди глазами, а не по имени файла.

    Подпись кнопки — понятная (`options.theme_label`), а не название темы: в
    чате нет превью, и «Chisel» там не говорит человеку ничего.
    """
    items = []
    for name in available():
        try:
            preset = load_preset(name)
        except Exception:  # noqa: BLE001 — битый пресет не должен ронять меню
            items.append((100, name, name))
            continue
        items.append((preset.order, name, theme_label(name, lang, preset.title or name)))
    items.sort()
    return [(name, title) for _, name, title in items]


def presets_keyboard(current: str, lang: str | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for name, title in _titles(lang):
        mark = "● " if name == current else "○ "
        kb.button(text=f"{mark}{title}", callback_data=f"preset:{name}")
    kb.adjust(2)
    return kb.as_markup()


def result_keyboard(job_id: str, current: str, lang: str | None = None, *, trial: bool = False) -> InlineKeyboardMarkup | None:
    """Под готовым роликом — одна кнопка «Редактировать»: открывает его в
    редакторе сцен приложения. Там же, в «Общих», меняется стиль.

    Кнопок стилей под роликом больше нет (просьба владельца 28.11.2026): стена
    из двадцати названий заслоняла главное действие. Под роликами, присланными
    раньше, они остались — их нажатие по-прежнему обслуживает `on_rerender`.
    Без адреса приложения кнопки нет вовсе.
    """
    if not _webapp_url:
        return None
    kb = InlineKeyboardBuilder()
    if trial:
        kb.button(text=t("btn.unlock_original", lang),
                  web_app=WebAppInfo(url=f"{_webapp_url}/?screen=videos&unlock_job={job_id}"),
                  style="success")
    kb.button(text=t("btn.edit", lang), web_app=WebAppInfo(url=f"{_webapp_url}/?screen=editor&job={job_id}"))
    kb.adjust(1)
    return kb.as_markup()


def language_keyboard(current: str | None = None) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for code in LANGS:
        mark = "● " if code == current else ""
        kb.button(text=f"{mark}{LANG_NAMES[code]}", callback_data=f"lang:{code}")
    kb.adjust(2)
    return kb.as_markup()


# Адрес Mini App известен только после старта: туннель выдаёт его на запуске и
# на каждом запуске новый. Хендлеры берут его отсюда, а не из настроек.
_webapp_url: str | None = None


def set_webapp_url(url: str | None) -> None:
    global _webapp_url
    _webapp_url = url.rstrip("/") if url else None


def webapp_url() -> str | None:
    return _webapp_url


def _app_url(section: str | None) -> str | None:
    if not _webapp_url:
        return None
    # Вкладка — параметром запроса: фрагмент адреса Telegram занимает своими
    # параметрами запуска, и `#balance` там не доживёт до приложения.
    return f"{_webapp_url}/?screen={section}" if section else _webapp_url


def app_keyboard(
    section: str | None = None, lang: str | None = None,
    label: str = "btn.open_app", icon: str = "app", *, style: str | None = None,
) -> InlineKeyboardMarkup | None:
    """Кнопка «открыть приложение». Без адреса приложения — без кнопки, а не с битой.

    `label` и `icon` — подпись и значок: кнопка под балансом зовёт пополнить,
    под тремя шагами — приступить, а открывают обе одно и то же приложение.
    """
    url = _app_url(section)
    if not url:
        return None
    kb = InlineKeyboardBuilder()
    kb.button(text=t(label, lang), web_app=WebAppInfo(url=url),
              icon_custom_emoji_id=icons.icon(icon), style=style or icons.STYLES.get(icon))
    return kb.as_markup()


def share_keyboard(link: str, lang: str | None = None, *, partner: bool = False) -> InlineKeyboardMarkup:
    """Под ссылкой приглашения, как у Brandly: «Поделиться» (акцентная), затем
    «Стать партнёром» и «Условия программы» — каждая в своей строке. Партнёру
    «Стать партнёром» не показываем: он уже.

    Telegram сам предложит выбрать чат для «Поделиться».
    """
    from urllib.parse import quote

    kb = InlineKeyboardBuilder()
    kb.button(text=t("menu.referral_share", lang),
              url=f"https://t.me/share/url?url={quote(link, safe='')}", style="primary")
    if not partner:
        kb.button(text=t("btn.partner", lang), callback_data="menu:partner")
    kb.button(text=t("btn.ref_terms", lang), callback_data="menu:ref_terms")
    kb.adjust(1)
    return kb.as_markup()


def welcome_inline_keyboard(lang: str | None = None) -> InlineKeyboardMarkup:
    """Монтаж и фото открывают Mini App, видео показывает уведомление в чате."""
    kb = InlineKeyboardBuilder()
    if _webapp_url:
        for section, label in (("edit", "btn.edit_reel"), ("photo", "btn.generate_photo")):
            kb.button(text=t(label, lang), web_app=WebAppInfo(url=_app_url(section)), style="success")
        kb.button(text=t("btn.generate_video", lang), callback_data="menu:video_soon", style="success")
    else:
        kb.button(text=t("btn.send_help", lang), callback_data="menu:start", style="success")
    kb.adjust(1)
    return kb.as_markup()


def welcome_card(text: str, menu: InlineKeyboardMarkup, photo: InputFile | None) -> InputRichMessage:
    """Кнопки — блоки внутри сообщения, а не отдельная клавиатура под ним."""
    blocks: list[InputRichBlockUnion] = []
    if photo is not None:
        blocks.append(InputRichBlockPhoto(photo=InputMediaPhoto(media=photo, parse_mode=None)))
    blocks.append(InputRichBlockParagraph(text=text))
    for row in menu.inline_keyboard:
        blocks.append(InputRichBlockButtons(buttons=[
            RichMessageButton(
                text=button.text, style=button.style,
                web_app=button.web_app, callback_data=button.callback_data,
            )
            for button in row
        ]))
    return InputRichMessage(blocks=blocks)


def balance_keyboard(lang: str | None = None) -> InlineKeyboardMarkup:
    """Под балансом: зелёная «Пополнить баланс» (в приложение) и «Пригласить друга»."""
    kb = InlineKeyboardBuilder()
    url = _app_url("balance")
    if url:
        kb.button(text=t("btn.topup", lang), web_app=WebAppInfo(url=url),
                  icon_custom_emoji_id=icons.icon("topup"), style="success")
    kb.button(text=t("btn.invite", lang), callback_data="menu:referral",
              icon_custom_emoji_id=icons.icon("referral"))
    kb.adjust(1)
    return kb.as_markup()


def support_keyboard(lang: str | None = None) -> InlineKeyboardMarkup:
    """Под «Поддержкой»: FAQ, оператор и переключатель языка — столбиком."""
    other = next((code for code in LANGS if code != lang), None)
    kb = InlineKeyboardBuilder()
    kb.button(text=t("btn.faq", lang), callback_data="menu:faq", icon_custom_emoji_id=icons.icon("faq"))
    kb.button(text=t("btn.operator", lang), callback_data="menu:operator",
              icon_custom_emoji_id=icons.icon("support"))
    if other:
        kb.button(text=t("btn.switch_lang", lang), callback_data=f"lang:{other}")
    kb.button(text=t("promo.button_settings", lang), callback_data="promo:show")
    kb.adjust(1)
    return kb.as_markup()


# Подписи кнопок нижней клавиатуры: действие → ключ перевода. Порядок задаёт
# раскладку — как у Brandly (скриншот владельца 27.11.2026): «Начать монтаж»
# во всю ширину, под ней «Баланс · Мои ролики» и «Реф. программа · Поддержка».
# «Наш канал» с клавиатуры ушёл, но его подпись бот по-прежнему узнаёт
# (`menu.ACTIONS`): старая клавиатура живёт у людей, пока её не заменят.
MAIN_BUTTONS: tuple[tuple[str, ...], ...] = (
    ("start",),
    ("balance", "videos"),
    ("referral", "support"),
)


def main_keyboard(lang: str | None = None) -> ReplyKeyboardMarkup:
    """Клавиатура под полем ввода по команде /help: пять кнопок в три ряда.

    Telegram не передаёт initData при запуске из KeyboardButton.web_app.
    Поэтому «Начать монтаж» отправляет текст, а бот отвечает inline-кнопкой
    с текущим адресом и поддержкой подписанного входа.
    """
    rows = [
        [
            KeyboardButton(
                text=t(f"kb.{name}", lang),
                icon_custom_emoji_id=icons.icon(name),
                style=icons.STYLES.get(name),
            )
            for name in row
        ]
        for row in MAIN_BUTTONS
    ]
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True, is_persistent=True)
