"""Язык интерфейса: русский и английский. Все тексты, которые видит пользователь, — здесь.

Переводится только ИНТЕРФЕЙС: сообщения бота, приложение, стадии и ошибки
монтажа. Язык речи в роликах от этого выбора не зависит (`WHISPER_LANGUAGE`).

Пайплайн пользовательских фраз не пишет: он поднимает `JobError` с кодом, а
фразу по коду и языку собирает тот, кто показывает её человеку. Иначе русский
текст ошибки, записанный в Redis воркером, англоязычный пользователь увидел бы
как есть.
"""

from __future__ import annotations

from typing import Any

LANGS = ("ru", "en")
DEFAULT_LANG = "ru"

# Кому по умолчанию русский, пока язык не выбран руками. Telegram отдаёт язык
# клиента; из СНГ-клиентов русский интерфейс понятнее английского.
_RU_CLIENTS = {"ru", "uk", "be", "kk", "uz", "ky", "tg", "hy", "az"}

LANG_NAMES = {"ru": "🇷🇺 Русский", "en": "🇬🇧 English"}


def guess_lang(language_code: str | None) -> str:
    code = (language_code or "").lower().split("-")[0]
    if not code:
        return DEFAULT_LANG
    return "ru" if code in _RU_CLIENTS else "en"


def lang_of(user: Any) -> str:
    """Выбранный язык пользователя, а если не выбран — угаданный по клиенту."""
    if user is None:
        return DEFAULT_LANG
    chosen = getattr(user, "lang", None)
    if chosen in LANGS:
        return chosen
    return guess_lang(getattr(user, "language_code", None))


def normalize(lang: str | None) -> str:
    return lang if lang in LANGS else DEFAULT_LANG


def t(key: str, lang: str | None = None, **params: Any) -> str:
    """Текст по ключу. Нет перевода — русский; нет ключа — сам ключ, а не падение."""
    entry = TEXTS.get(key)
    if entry is None:
        return key
    text = entry.get(normalize(lang)) or entry[DEFAULT_LANG]
    return text.format(**params) if params else text


def plural(n: int, lang: str | None, forms_ru: tuple[str, str, str], forms_en: tuple[str, str]) -> str:
    if normalize(lang) == "en":
        return forms_en[0] if abs(n) == 1 else forms_en[1]
    a = abs(n) % 100
    if 11 <= a <= 14:
        return forms_ru[2]
    return {1: forms_ru[0], 2: forms_ru[1], 3: forms_ru[1], 4: forms_ru[1]}.get(a % 10, forms_ru[2])


def people_word(n: int, lang: str | None) -> str:
    return plural(n, lang, ("человек", "человека", "человек"), ("person", "people"))


def videos_word(n: int, lang: str | None) -> str:
    return plural(n, lang, ("ролик", "ролика", "роликов"), ("video", "videos"))


def tokens_word(n: int, lang: str | None) -> str:
    return plural(n, lang, ("токен", "токена", "токенов"), ("token", "tokens"))


def tokens_text(n: int, lang: str | None) -> str:
    """«240 токенов», «1 token»."""
    return f"{n} {tokens_word(n, lang)}"


def money_text(kopecks: int, lang: str | None) -> str:
    """Копейки → «329,70 ₽», «1 099 ₽», «0 ₽»; копейки — только когда они есть."""
    rub, kop = divmod(max(0, kopecks), 100)
    whole = f"{rub:,}".replace(",", "\u00a0")
    if not kop:
        return f"{whole}\u00a0₽"
    sep = "." if normalize(lang) == "en" else ","
    return f"{whole}{sep}{kop:02d}\u00a0₽"


# Коды ошибок монтажа. Пайплайн знает только код, фразу подставляет интерфейс.
ERROR_CODES = (
    "source_lost", "edl_missing", "too_short", "too_long", "no_audio",
    "long_video_size", "long_video_format", "long_video_space",
    "no_speech", "edl_invalid", "cut_broken", "crop_broken", "worker_lost", "failed",
    "cover_failed", "unsupported_language", "edit_music_lost",
    "photo_input", "photo_unavailable", "photo_moderation", "photo_timeout", "photo_failed",
)

STAGE_KEYS = (
    "download", "join", "probe", "asr", "clean", "direct", "broll", "prepare", "cut",
    "audio", "crop", "design", "analysis", "plan", "render", "cover", "save", "upload",
    "preview", "retakes", "fps", "photo_generate", "photo_edit", "done",
)


TEXTS: dict[str, dict[str, str]] = {
    # ------------------------------------------------------------ язык
    "lang.pick": {
        "ru": "Выберите язык интерфейса · Choose your language",
        "en": "Choose your language · Выберите язык интерфейса",
    },
    "lang.set": {"ru": "Язык интерфейса: русский", "en": "Interface language: English"},

    # ------------------------------------------------------------ добровольные промо-уведомления
    "promo.button_settings": {
        "ru": "Напоминания и предложения",
        "en": "Reminders and offers",
    },
    "promo.button_yes": {"ru": "Да, хочу", "en": "Yes, opt in"},
    "promo.button_change_timezone": {"ru": "Изменить часовой пояс", "en": "Change time zone"},
    "promo.button_skip": {"ru": "Не сейчас", "en": "Not now"},
    "promo.button_other_timezone": {"ru": "Другое время", "en": "Another time zone"},
    "promo.button_activate_zone": {"ru": "Включить · UTC{offset}", "en": "Enable · UTC{offset}"},
    "promo.inline_info": {
        "ru": "Получать рекламные предложения и напоминания о балансе и роликах? До 1 сообщения за 72 часа и 2 за 7 дней, с 10:00 до 20:00 по вашему времени. Уведомления об оплате и готовых роликах не изменятся.",
        "en": "Optional offers and reminders about your balance and reels. At most 1 message per 72 hours and 2 per 7 days, between 10:00 and 20:00 local time. Payment and editing notifications are unchanged.",
    },
    "promo.choose_timezone": {
        "ru": "Выберите смещение UTC, чтобы включить уведомления только днём.",
        "en": "Choose your UTC offset to enable daytime notifications.",
    },
    "promo.other_timezone": {
        "ru": "Отправьте /promo on +05:30, подставив своё смещение UTC.",
        "en": "Send /promo on +05:30 with your own UTC offset.",
    },
    "promo.no_change": {"ru": "Настройки не изменены.", "en": "Your preferences are unchanged."},
    "promo.status_off": {
        "ru": "Промо-уведомления выключены.",
        "en": "Promotional notifications are off.",
    },
    "promo.status_on": {
        "ru": "Промо-уведомления включены. Ваше время: UTC{offset}.",
        "en": "Promotional notifications are on. Your local time: UTC{offset}.",
    },
    "promo.help": {
        "ru": "Рекламные предложения и напоминания о балансе, роликах и скачивании без водяного знака. До 1 сообщения за 72 часа и 2 за 7 дней.\n\nВключить: /promo on +03:00 (укажите своё смещение UTC). Выключить: /promo off. Обычные уведомления не изменятся.",
        "en": "Offers and reminders about your balance, reels and watermark-free downloads. At most 1 message per 72 hours and 2 per 7 days.\n\nTurn on: /promo on +03:00 (use your UTC offset). Turn off: /promo off. Regular notifications are unchanged.",
    },
    "promo.invalid_offset": {
        "ru": "Укажите своё смещение UTC в формате +03:00 или -05:30, от -12:00 до +14:00. Например: /promo on +03:00. Согласие пока не записано.",
        "en": "Enter your UTC offset as +03:00 or -05:30, between -12:00 and +14:00. Example: /promo on +03:00. Consent has not been recorded.",
    },
    "promo.enabled": {
        "ru": "Промо включено · UTC{offset}. Отключить: /promo off.",
        "en": "Promotions on · UTC{offset}. Turn off with /promo off.",
    },
    "promo.disabled": {
        "ru": "Промо-уведомления выключены. Сообщения об оплате и готовых роликах продолжат приходить.",
        "en": "Promotional notifications are off. Payment and completed-reel messages will continue.",
    },
    "promo.blocked": {
        "ru": "Промо-уведомления недоступны для заблокированного аккаунта.",
        "en": "Promotional notifications are unavailable for a blocked account.",
    },
    "promo.button_off": {
        "ru": "Отключить промо",
        "en": "Opt out of promotions",
    },
    "promo.scenario.balance": {
        "ru": "Напоминание о балансе",
        "en": "Balance reminder",
    },
    "promo.scenario.inactivity": {
        "ru": "Возврат к монтажу",
        "en": "Return to editing",
    },
    "promo.scenario.clean_trial": {
        "ru": "Готовый ролик доступен без водяного знака",
        "en": "Watermark-free download available",
    },
    "promo.scenario.trial_offer": {
        "ru": "Открытие скачивания без водяного знака после оплаты",
        "en": "Unlock watermark-free download after payment",
    },
    "marketing.none": {
        "ru": "нет",
        "en": "none",
    },
    "marketing.denied": {
        "ru": "Команда доступна только администратору.",
        "en": "This command is admin-only.",
    },
    "marketing.disabled": {
        "ru": "Все промо-сценарии выключены.",
        "en": "All promotional scenarios are disabled.",
    },
    "marketing.gate_on": {
        "ru": "разрешена",
        "en": "allowed",
    },
    "marketing.gate_off": {
        "ru": "запрещена",
        "en": "not allowed",
    },
    "marketing.gate_closed": {
        "ru": "Рассылка запрещена настройкой сервера. Сценарии не изменены.",
        "en": "Dispatch is disabled by server configuration. No scenarios were changed.",
    },
    "marketing.bad_scenarios": {
        "ru": "Укажите один или несколько сценариев через запятую: balance,trial_offer,clean_trial,inactivity. Скидки не настроены.",
        "en": "Specify one or more scenarios separated by commas: balance,trial_offer,clean_trial,inactivity. Discounts are not configured.",
    },
    "marketing.enabled": {
        "ru": "Включены сценарии: {scenarios}. Только пользователи, явно согласившиеся на промо. Сообщения не отправляются этой командой.",
        "en": "Enabled scenarios: {scenarios}. Explicitly opted-in users only. This command sends no promotional messages.",
    },
    "marketing.status": {
        "ru": "Промо-рассылка: {dispatch}. Включённые сценарии: {scenarios}. Согласие по умолчанию выключено.",
        "en": "Promotional dispatch: {dispatch}. Enabled scenarios: {scenarios}. Consent is off by default.",
    },
    "marketing.preview": {
        "ru": "Предпросмотр подходящих получателей сейчас (по сценариям, не суммировать; 1000+ — верхняя граница подсчёта). Ничего не отправлено.",
        "en": "Eligible recipients right now (per scenario, do not sum; 1000+ is the count cap). Nothing was sent.",
    },
    "marketing.help": {
        "ru": "/marketing preview — агрегированный предпросмотр\n/marketing enable balance,trial_offer,clean_trial,inactivity — установить список сценариев\n/marketing disable — выключить все сценарии",
        "en": "/marketing preview — aggregate preview\n/marketing enable balance,trial_offer,clean_trial,inactivity — set the enabled scenarios\n/marketing disable — turn all scenarios off",
    },
    "marketing.discount_disabled": {
        "ru": "Скидки выключены: реальная акция не настроена.",
        "en": "Discounts are disabled: no actual offer has been configured.",
    },

    # ------------------------------------------------------------ старт и помощь
    "bot.description": {
        "ru": (
            "{brand} — твоя ИИ-студия в Telegram.\n\n"
            "🎬 Загрузи видео с речью. Я соберу вертикальный ролик, добавлю субтитры "
            "и по желанию уберу длинные паузы.\n\n"
            "📷 Опиши кадр — я создам фото. Или загрузи своё и скажи, что изменить.\n\n"
            "Нажми «Старт», чтобы открыть студию."
        ),
        "en": (
            "{brand} is your AI studio in Telegram.\n\n"
            "🎬 Upload a video with speech. I’ll turn it into a vertical reel with captions "
            "and trim long pauses if you like.\n\n"
            "📷 Describe a shot and I’ll create it. Or upload your own photo and tell me what to change.\n\n"
            "Tap Start to open the studio."
        ),
    },
    "start.welcome": {"ru": "Привет! Что создадим сегодня? 👇", "en": "Hi! What shall we create today? 👇"},
    "btn.edit_reel": {"ru": "🎬 Смонтировать ролик", "en": "🎬 Edit a reel"},
    "btn.generate_photo": {"ru": "📷 Генерировать фото", "en": "📷 Generate a photo"},
    "video.coming_soon": {"ru": "Скоро добавим генерацию видео!", "en": "Video generation is coming soon!"},
    "btn.generate_video": {"ru": "🎥 Генерировать видео", "en": "🎥 Generate a video"},
    "start.upload_chat": {"ru": "Пришлите видео в этот чат.", "en": "Send a video in this chat."},
    "btn.send_help": {"ru": "Как отправить видео", "en": "How to send a video"},
    "start.trial": {
        "ru": "Пробный монтаж: бесплатное превью с водяным знаком. Покупать пакет, чтобы посмотреть или сохранить превью, не нужно.",
        "en": "Try an edit for free: you can watch and save the watermarked preview without buying a pack.",
    },
    "start.steps": {
        "ru": "Выберите видео с разборчивой речью: от {min_s} с до {max_m} мин. Можно прислать его прямо сюда. Ролик придёт в этот чат; статус виден в «Моих роликах».",
        "en": "Choose a video with clear speech ({min_s} s to {max_m} min), or send it here. The reel will arrive in this chat. Check progress in My reels.",
    },
    "btn.begin": {"ru": "Выбрать видео", "en": "Choose video"},
    "btn.topup": {"ru": "Пополнить баланс", "en": "Top up"},
    "btn.invite": {"ru": "Пригласить друга", "en": "Invite a friend"},
    # Условия одной строкой под приветствием (`handlers.common.offer_text`).
    # `cost` — цена ролика в токенах, `pack` — самый маленький пакет.
    "start.offer_trial_one": {
        "ru": "Первое превью бесплатно, с водяным знаком. Дальше: {cost} за ролик. Актуальные пакеты — в «Тарифах».",
        "en": "Your first watermarked preview is free. Later edits cost {cost} each. See current packs under Pricing.",
    },
    "start.offer_trial_many": {
        "ru": "🎁 Первые {trial}: бесплатные превью с водяным знаком. Дальше ролик стоит {cost}, пакеты от {pack}.",
        "en": "🎁 Your first {trial}: free watermarked previews. After that a reel is {cost}, packs from {pack}.",
    },
    "start.offer_paid": {
        "ru": "💳 Ролик стоит {cost}, пакеты от {pack}.",
        "en": "💳 A reel is {cost}, packs from {pack}.",
    },
    # «240 токенов за 1290 ₽ (879 ⭐)»: рубли — ориентир, платят звёздами.
    "start.pack": {"ru": "{tokens} за {rub} ₽ ({stars} ⭐)", "en": "{tokens} for {rub} ₽ ({stars} ⭐)"},
    "start.pack_stars": {"ru": "{tokens} за {stars} ⭐", "en": "{tokens} for {stars} ⭐"},
    "btn.open_app": {"ru": "Открыть приложение", "en": "Open the app"},
    "btn.menu": {"ru": "Открыть", "en": "Open"},
    # Нижняя клавиатура. Эмодзи — часть подписи: по ним кнопку узнают быстрее,
    # чем по словам, а на десктопе без цветного шрифта они рисуются контуром.
    # Без эмодзи: значок кнопки — контурный кастомный эмодзи (`bot/icons.py`).
    # Прежние подписи с эмодзи узнаёт `menu.PREVIOUS_LABELS`.
    "kb.start": {"ru": "Начать монтаж", "en": "Start editing"},
    "kb.balance": {"ru": "Баланс", "en": "Balance"},
    "kb.videos": {"ru": "Мои ролики", "en": "My reels"},
    "kb.referral": {"ru": "Реф. программа", "en": "Referrals"},
    "kb.support": {"ru": "Поддержка", "en": "Support"},
    "kb.channel": {"ru": "Наш канал", "en": "Our channel"},
    "menu.channel": {
        "ru": "В нашем канале публикуем новости, примеры роликов и советы по съёмке.",
        "en": "Find news, example reels and filming tips in our channel.",
    },
    "menu.channel_soon": {"ru": "Канал пока недоступен.", "en": "The channel isn't available yet."},
    "btn.open_channel": {"ru": "Открыть канал", "en": "Open the channel"},
    "menu.videos": {
        "ru": "Готовые ролики и статус монтажа",
        "en": "Finished reels and editing status",
    },
    "btn.open_reels": {"ru": "Открыть мои ролики", "en": "Open My reels"},
    "menu.balance": {
        "ru": "Баланс: {balance}\nХватит на {enough}",
        "en": "Balance: {balance}\nEnough for {enough}",
    },
    "menu.referral": {
        "ru": (
            "Получайте {percent}% от токенов, которые покупают ваши друзья.{second}\n\n"
            "Ваша ссылка:\n{link}\n\n"
            "Приглашено: {invited}\n"
            "{second_invited}"
            "Заработано: {earned}\n\n"
            "Партнёры получают деньги вместо токенов."
        ),
        "en": (
            "Earn {percent}% of the tokens your friends buy.{second}\n\n"
            "Your link:\n{link}\n\n"
            "Invited: {invited}\n"
            "{second_invited}"
            "Earned: {earned}\n\n"
            "Partners earn cash instead of tokens."
        ),
    },
    # То же для партнёра: доход деньгами, кнопки «Стать партнёром» уже нет.
    "menu.referral_partner": {
        "ru": (
            "Вы партнёр: {percent}% с каждой покупки приглашённых друзей — деньгами.{second}\n\n"
            "Ваша ссылка:\n{link}\n\n"
            "Приглашено: {invited}\n"
            "{second_invited}"
            "Заработано: {earned}"
        ),
        "en": (
            "You earn {percent}% in cash on each purchase by a friend you invite.{second}\n\n"
            "Your link:\n{link}\n\n"
            "Invited: {invited}\n"
            "{second_invited}"
            "Earned: {earned}"
        ),
    },
    # Второй круг (просьба владельца 15.12.2026) — вставка в тексты выше; при
    # выключенном втором круге её нет вовсе. Заработок с него входит в «Заработано».
    "menu.referral_second": {
        "ru": " Оплаты тех, кого пригласят ваши друзья, принесут вам ещё {percent}%.",
        "en": " Payments by people your friends invite bring you another {percent}%.",
    },
    "menu.referral_second_invited": {
        "ru": "Друзья друзей: {invited}\n",
        "en": "Friends of friends: {invited}\n",
    },
    "btn.partner": {"ru": "💼 Стать партнёром", "en": "💼 Become a partner"},
    "btn.ref_terms": {"ru": "Условия программы", "en": "Programme terms"},
    # «Стать партнёром»: статус даётся сразу, по нажатию (просьба владельца
    # 14.12.2026). Автовывода нет — заработок только показывается деньгами.
    "menu.partner": {
        "ru": "Вы партнёр. Для выплаты напишите {contact}.",
        "en": "You're now a partner. Contact {contact} for payouts.",
    },
    # Кому писать за выплатой, когда контакт поддержки не настроен.
    "menu.payout_fallback": {"ru": "в поддержку", "en": "support"},
    # Правила — те, что проверяет `repo.attach_referrer` и начисление бонуса.
    "menu.ref_terms": {
        "ru": (
            "Условия программы приглашений\n\n"
            "1. Друг открывает бота по вашей ссылке.\n"
            "2. С каждой его успешной оплаты вам на баланс приходит {percent}% "
            "купленных им токенов. Если вы партнёр, вместо токенов вы получаете {percent}% от суммы оплаты деньгами.{second}\n"
            "3. Друг засчитывается, только если впервые открыл бота по вашей ссылке "
            "и ещё не приглашён кем-то другим.\n"
            "4. Пригласить самого себя нельзя.\n\n"
            "Бонусные токены тратятся так же, как купленные."
        ),
        "en": (
            "Referral programme terms\n\n"
            "1. Your friend opens the bot through your link.\n"
            "2. From each of their successful payments you get {percent}% "
            "of the tokens they bought, added to your balance, or, as a partner, "
            "{percent}% of the amount in money.{second}\n"
            "3. A friend counts only if they first opened the bot through your link "
            "and weren't invited by someone else.\n"
            "4. You can't invite yourself.\n\n"
            "Bonus tokens are spent just like bought ones."
        ),
    },
    # «Условия программы» у партнёра: деньги вместо токенов и как их получить.
    "menu.ref_terms_partner": {
        "ru": (
            "Условия для партнёров\n\n"
            "1. Друг открывает бота по вашей ссылке.\n"
            "2. С каждой его успешной оплаты вам начисляется {percent}% от суммы покупки "
            "деньгами, а не токенами.{second}\n"
            "3. Друг засчитывается, только если впервые открыл бота по вашей ссылке "
            "и ещё не приглашён кем-то другим.\n"
            "4. Пригласить самого себя нельзя.\n\n"
            "Заработок виден в «Реф. программе». Для выплаты напишите {contact}."
        ),
        "en": (
            "Partner terms\n\n"
            "1. Your friend opens the bot through your link.\n"
            "2. From each of their successful payments you earn {percent}% of the amount "
            "in money, not tokens.{second}\n"
            "3. A friend counts only if they first opened the bot through your link "
            "and weren't invited by someone else.\n"
            "4. You can't invite yourself.\n\n"
            "Your earnings are under “Referrals”. To get paid, write to {contact}."
        ),
    },
    # Второй круг в «Условиях» — вставка в пункт 2; при выключенном его нет.
    "menu.ref_terms_second": {
        "ru": " Оплаты тех, кого он пригласит, принесут вам ещё {percent}%. Дальше по цепочке бонус не начисляется.",
        "en": " Payments by people they invite bring you another {percent}%; it goes no further down the chain.",
    },
    "menu.referral_off": {
        "ru": "Приглашения пока недоступны.",
        "en": "Referrals aren't available right now.",
    },
    "menu.referral_share": {"ru": "Поделиться", "en": "Share"},
    "menu.support": {
        "ru": "Цены, лимиты и сроки хранения — в FAQ. Если что-то не работает, напишите оператору.",
        "en": "Pricing, limits and storage are in the FAQ. If something isn't working, contact support.",
    },
    "btn.faq": {"ru": "FAQ", "en": "FAQ"},
    "btn.operator": {"ru": "Оператор", "en": "Operator"},
    # Кнопка смены языка под «Поддержкой» — подпись на ДРУГОМ языке.
    "btn.switch_lang": {"ru": "🇬🇧 English", "en": "🇷🇺 Русский"},
    "menu.operator": {
        "ru": "Опишите проблему: {contact}",
        "en": "Describe the issue to {contact}.",
    },
    # FAQ собирается из кусков (`menu.faq_text`): цена и сроки берутся из настроек.
    "faq.title": {"ru": "Частые вопросы", "en": "FAQ"},
    "faq.cost_paid": {
        "ru": "💰 Сколько стоит ролик?\nОдин монтаж стоит {cost}.{trial} Пакеты и способы оплаты — в «Тарифах». Первая подтверждённая покупка пакета открывает скачивание сохранённых роликов без водяного знака. Токены пакета остаются на балансе.",
        "en": "💰 What does a reel cost?\nOne edit is {cost}.{trial} See packs and payment methods under Pricing. Your first confirmed pack purchase unlocks watermark-free downloads of saved reels. The pack's tokens stay in your balance.",
    },
    "faq.trial_one": {"ru": " Первое превью бесплатно, с водяным знаком.", "en": " Your first watermarked preview is free."},
    "faq.trial_many": {"ru": " Первые {trial}: бесплатные превью с водяным знаком.", "en": " Your first {trial}: free watermarked previews."},
    "faq.limits": {
        "ru": "🎬 Какие видео подходят?\nОт {min_s} с до {max_m} мин, где вы говорите на камеру. "
              "Горизонтальное видео тоже подойдёт. Кадрирую его в 9:16.",
        "en": "🎬 What videos work?\nFrom {min_s} s to {max_m} min of you talking on camera. "
              "Landscape works too. I'll crop it to 9:16.",
    },
    "faq.tokens": {
        "ru": "🪙 Когда списываются токены?\nПри запуске монтажа. Если он не удался, токены вернутся.",
        "en": "🪙 When are tokens charged?\nWhen editing starts. If it fails, the tokens are returned.",
    },
    "faq.storage": {
        "ru": "🗂 Срок хранения\n{days} на сервере. Отправленный ролик останется в чате.",
        "en": "🗂 Storage\n{days} on the server. The delivered reel stays in your chat.",
    },
    "faq.storage_forever": {
        "ru": "🗂 Сколько хранятся готовые ролики?\nНе удаляем: ролики остаются и в приложении, и в чате.",
        "en": "🗂 How long are finished reels kept?\nWe don't delete them: they stay in the app and in your chat.",
    },
    "faq.more": {
        "ru": "Не нашли ответ? Нажмите «Оператор».",
        "en": "Didn't find your answer? Tap “Operator”.",
    },
    # Контакт поддержки не задан (SUPPORT_CONTACT пуст и у владельца нет
    # @username). Покупателю — без служебных подробностей; владельцу об этом
    # пишет лог (`menu._support_contact`).
    "menu.support_unset": {
        "ru": "Контакт поддержки пока недоступен. Статус монтажа — в «Моих роликах».",
        "en": "Support contact is unavailable. Check editing status in “My reels”.",
    },
    "help.text": {
        "ru": (
            "/start: меню\n"
            "/photo: создать или отредактировать фото\n"
            "/language: язык\n"
            "/preset: стиль субтитров\n"
            "/stats: статистика\n"
            "/promo: напоминания и предложения\n\n"
            "Статус и скачивание — в «Моих роликах», пакеты — в «Балансе». Нужна помощь с роликом или оплатой? Откройте «Поддержку»."
        ),
        "en": (
            "/start: menu\n"
            "/photo: generate or edit an image\n"
            "/language: language\n"
            "/preset: caption style\n"
            "/stats: stats\n"
            "/promo: reminders and offers\n\n"
            "Check progress and downloads in My reels, or find packs under Balance. For help with a reel or payment, open Support."
        ),
    },
    "preset.current": {
        "ru": "Стиль субтитров. Сейчас: «{current}».\nДоступны: {names}",
        "en": "Caption style. Current: “{current}”.\nAvailable: {names}",
    },
    "preset.unknown": {"ru": "Такого стиля нет", "en": "No such style"},
    "preset.picked": {"ru": "Стиль: {title}", "en": "Style: {title}"},
    "ref.bonus": {
        "ru": "🎁 Друг, которого вы пригласили, оплатил пакет. Ваш бонус: +{share}. На балансе: {balance}.",
        "en": "🎁 A friend you invited bought a package. Your bonus: +{share}. Balance: {balance}.",
    },
    "ref.bonus_money": {
        "ru": "🎁 Друг, которого вы пригласили, оплатил пакет. Вам начислено: +{money}. "
              "Всего заработано: {total}.",
        "en": "🎁 A friend you invited bought a package. You earned: +{money}. Total earned: {total}.",
    },
    # Второй круг: заплатил тот, кого привёл приглашённый. Имени нет и тут —
    # чужого человека пригласившему знать незачем.
    "ref.bonus2": {
        "ru": "🎁 Друг, которого пригласил ваш друг, оплатил пакет. Ваш бонус: +{share}. На балансе: {balance}.",
        "en": "🎁 Someone your friend invited bought a package. Your bonus: +{share}. Balance: {balance}.",
    },
    "ref.bonus2_money": {
        "ru": "🎁 Друг, которого пригласил ваш друг, оплатил пакет. Вам начислено: +{money}. "
              "Всего заработано: {total}.",
        "en": "🎁 Someone your friend invited bought a package. You earned: +{money}. Total earned: {total}.",
    },
    "stats.empty": {"ru": "Пока ничего не смонтировано. Пришлите видео.", "en": "Nothing edited yet. Send me a video."},
    "stats.done": {"ru": "Готовых роликов: {n}", "en": "Reels done: {n}"},
    "stats.style": {"ru": "Стиль: {preset}", "en": "Style: {preset}"},
    "stats.balance": {"ru": "На балансе: {n}", "en": "Balance: {n}"},
    # Воронка для владельца. Доля у каждого шага — от предыдущего значимого:
    # «получили ролик» от пришедших, «вернулись» и «заплатили» от получивших,
    # «заплатили ещё раз» от заплативших.
    "stats.funnel_head": {"ru": "\nАктивность зарегистрированных за {days} дней (без окна D7):", "en": "\nActivity for users registered in the last {days} days (not a D7 cohort):"},
    "stats.funnel_users": {"ru": "  Пришли: {n}", "en": "  Joined: {n}"},
    "stats.funnel_got": {"ru": "  Есть готовый рендер: {n} ({share})", "en": "  Have a completed render: {n} ({share})"},
    "stats.funnel_second": {"ru": "  Сделали второй: {n} ({share})", "en": "  Made a second one: {n} ({share})"},
    "stats.funnel_paid": {"ru": "  Заплатили: {n} ({share})", "en": "  Paid: {n} ({share})"},
    "stats.funnel_again": {"ru": "  Заплатили ещё раз: {n} ({share})", "en": "  Paid again: {n} ({share})"},
    "stats.funnel_stars": {"ru": "  Звёзд от них: {n} ⭐", "en": "  Stars from them: {n} ⭐"},
    "stats.cost_head": {"ru": "\nРасход на модель за 7 дней:", "en": "\nModel spend, last 7 days:"},
    "stats.cost_total": {"ru": "  Итого: ${total:.2f}", "en": "  Total: ${total:.2f}"},
    "stats.cost_none": {"ru": "\nВызовов модели пока не было.", "en": "\nNo model calls yet."},

    "fallback.hint": {
        "ru": "Пришлите видео с речью или загрузите его в приложении.",
        "en": "Send a video with speech or upload one in the app.",
    },
    "fallback.keyboard_removed": {
        "ru": "Меню обновлено. Баланс и поддержка — в /help.",
        "en": "Menu updated. Find your balance and support in /help.",
    },

    # ------------------------------------------------------------ приём видео
    "video.not_video": {"ru": "Это не видео. Пришлите видеофайл.", "en": "That's not a video. Please send a video file."},
    "video.one_in_flight": {
        "ru": "Следующий ролик можно запустить, когда этот будет готов.",
        "en": "Start another reel once this one is ready.",
    },
    "video.queue_full": {"ru": "Очередь забита. Попробуйте через несколько минут.", "en": "The queue is full. Try again in a few minutes."},
    "video.long_requirements": {"ru": "Длиннее 3 мин.: до 120 МиБ суммарно, 1080p/30 к/с. Результат — до 720p/30 к/с. Файлы побольше загрузите в приложении.", "en": "Over 3 min: up to 120 MiB total, 1080p/30 fps. Output: up to 720p/30 fps. Upload larger files in the app."},
    "video.too_long": {"ru": "Видео длиннее {max_m} мин. Пришлите кусок покороче.", "en": "The video is longer than {max_m} min. Send a shorter clip."},
    "video.no_balance": {
        "ru": "Не хватает токенов. Монтаж стоит {cost}.",
        "en": "Not enough tokens. This edit costs {cost}.",
    },
    "video.accepted": {"ru": "Видео в очереди. Можно закрыть чат: я пришлю готовый ролик сюда.", "en": "Video queued. You can close the chat; I'll send the reel here when it's ready."},
    "video.status_delayed": {"ru": "Монтаж занимает больше времени. Проверьте статус в «Моих роликах». Не загружайте то же видео повторно, пока оно в работе.", "en": "This edit is taking longer. Check My reels and don't upload the same video again while it's in progress."},
    "video.admin_media_notice": {
        "ru": "Команда ClipLy может видеть исходник и готовый ролик в закрытом рабочем чате для проверки качества и разбора сбоев. <a href='https://cliply.studychinese.app/legal/privacy'>Политика конфиденциальности</a>.",
        "en": "The ClipLy team may see your source video and finished reel in a private workspace chat to check quality and investigate failures. <a href='https://cliply.studychinese.app/legal/privacy'>Privacy policy</a>.",
    },
    "video.accepted_app": {"ru": "Ролик в очереди.", "en": "Reel queued."},
    "video.too_big": {
        "ru": "Лимит — {mb} МБ. Загрузите файл в приложении или отправьте как видео со сжатием.",
        "en": "Limit: {mb} MB. Upload in the app or send as a compressed video.",
    },
    "video.download_failed": {
        "ru": "Не смог скачать файл из Telegram. Попробуйте прислать ещё раз.",
        "en": "Couldn't download the file from Telegram. Please try sending it again.",
    },
    "btn.photo": {"ru": "Открыть фотостудию", "en": "Open photo studio"},
    "photo.no_app": {
        "ru": "Фотостудия сейчас недоступна. Попробуйте открыть /photo позже.",
        "en": "The photo studio is unavailable. Try /photo again later.",
    },
    "photo.admin_media_notice": {
        "ru": "Загруженные фото и результаты доступны команде ClipLy в закрытом чате.",
        "en": "The ClipLy team can see uploaded photos and results in a private chat.",
    },
    "photo.open": {
        "ru": "<b>Фотостудия</b>\nВыберите пример или опишите, что хотите увидеть. Чтобы изменить своё фото, нажмите «+» внизу. Оригинал придёт в этот чат.",
        "en": "<b>Photo studio</b>\nChoose an example or describe what you want to see. Tap + to edit your own photo. You’ll get the full-size file here.",
    },
    "photo.caption": {
        "ru": "Фото готово. В файле — оригинал без сжатия Telegram.",
        "en": "Your image is ready. This is the original file without Telegram compression.",
    },
    "photo.not_sent": {
        "ru": "Фото готово, но отправить его в чат не удалось. Скачайте оригинал в приложении.",
        "en": "Your image is ready, but delivery failed. Download the original in the app.",
    },
    "photo.expired": {
        "ru": "Срок хранения фото истёк. Откройте /photo, чтобы создать новое.",
        "en": "This image has expired. Open /photo to create a new one.",
    },
    "stage.photo_generate": {"ru": "Создаю фото", "en": "Generating image"},
    "stage.photo_edit": {"ru": "Редактирую фото", "en": "Editing image"},
    "err.photo_input": {
        "ru": "Не удалось прочитать исходное фото. Загрузите его заново. Токены не списаны.",
        "en": "Could not read the source image. Upload it again. No tokens were charged.",
    },
    "err.photo_unavailable": {
        "ru": "Фотостудия временно недоступна. Попробуйте позже. Токены не списаны.",
        "en": "The photo studio is temporarily unavailable. Try later. No tokens were charged.",
    },
    "err.photo_moderation": {
        "ru": "Запрос не прошёл проверку безопасности. Измените описание или фото. Токены не списаны.",
        "en": "This request failed the safety check. Change the prompt or image. No tokens were charged.",
    },
    "err.photo_timeout": {
        "ru": "Не удалось обработать фото вовремя. Попробуйте позже. Токены не списаны.",
        "en": "Photo processing timed out. Try later. No tokens were charged.",
    },
    "err.photo_failed": {
        "ru": "Не получилось обработать фото. Попробуйте ещё раз. Токены не списаны.",
        "en": "Could not process your image. Try again. No tokens were charged.",
    },
    "video.done": {"ru": "Готово.", "en": "Done."},
    # Версия ролика из редактора сцен (как у Brandly: «Готова версия 3! ✨»).
    "video.accepted_edit": {"ru": "Собираю версию {n}…", "en": "Building version {n}…"},
    "video.version_ready": {"ru": "Готова версия {n}! ✨", "en": "Version {n} is ready! ✨"},
    "btn.edit": {"ru": "Редактировать", "en": "Edit"},
    # Обложка для ролика.
    "cover.accepted": {"ru": "Рисую обложку…", "en": "Making the cover…"},
    "cover.caption": {
        "ru": "Обложка готова ✨\nСохраните файл в полном размере.",
        "en": "Your cover is ready ✨\nSave the full-size image.",
    },
    "err.cover_failed": {
        "ru": "Не получилось сделать обложку. Токены вернулись на баланс.",
        "en": "Couldn't make the cover. The tokens went back to your balance.",
    },
    "stage.cover": {"ru": "Рисую обложку", "en": "Making the cover"},
    "api.cover_unavailable": {
        "ru": "Для этого ролика обложку сделать нельзя: исходное видео уже удалено с сервера. Загрузите своё фото.",
        "en": "A cover can't be made for this reel: the source video is gone from the server. Upload your own photo.",
    },
    "api.cover_missing": {"ru": "Обложка недоступна. Попробуйте открыть её позже.",
                          "en": "The cover is unavailable. Try opening it later."},
    "api.cover_bad": {"ru": "Не получилось принять заказ обложки. Попробуйте ещё раз.",
                      "en": "Couldn't take the cover order. Please try again."},
    "api.cover_disabled": {"ru": "Генерация обложек временно недоступна.",
                           "en": "Cover generation is temporarily unavailable."},
    "photo.accepted": {"ru": "Готовлю фото…", "en": "Preparing your photo…"},
    "api.photo_bad": {"ru": "Проверьте описание, параметры фото и выделенную область.",
                      "en": "Check the prompt, image settings and selected area."},
    "api.photo_disabled": {"ru": "Фотостудия пока не подключена.", "en": "The photo studio isn’t connected yet."},
    "api.photo_missing": {"ru": "Фото больше недоступно. Загрузите его заново.",
                          "en": "The photo is no longer available. Upload it again."},
    "api.photo_busy": {"ru": "Дождитесь завершения текущей задачи.",
                       "en": "Wait for your current job to finish."},
    "api.photo_queue_failed": {"ru": "Не удалось поставить фото в очередь. Попробуйте ещё раз.",
                               "en": "Couldn’t queue the photo. Please try again."},
    "api.no_balance_photo": {"ru": "На балансе не хватает токенов на фото.",
                             "en": "Not enough tokens for a photo."},
    "api.no_balance_cover": {"ru": "На балансе не хватает токенов на обложку.",
                             "en": "Not enough tokens for a cover."},
    "video.result_lost": {"ru": "Ролик готов, но файл потерялся. Напишите нам.", "en": "The reel is ready, but the file got lost. Please contact us."},
    "video.not_sent": {
        "ru": "Ролик готов. Не удалось отправить в чат — откройте «Мои ролики».",
        "en": "The reel is ready. It couldn't be sent to chat. Open “My reels”.",
    },
    "video.caption_details": {"ru": "Детали:", "en": "Details:"},
    "video.caption_durations": {"ru": "{src} с → {res} с", "en": "{src} s → {res} s"},
    "video.caption_saved": {"ru": "вырезано {n} с пауз", "en": "{n} s of pauses cut"},
    "video.caption_style": {"ru": "стиль: {preset}", "en": "style: {preset}"},
    "generation.seconds": {
        "ru": "Время генерации: {seconds} с",
        "en": "Generation time: {seconds} s",
    },
    "generation.minutes_seconds": {
        "ru": "Время генерации: {minutes} мин {seconds} с",
        "en": "Generation time: {minutes} min {seconds} s",
    },
    # Что делают кнопки под роликом, сказано один раз в подписи: названий тем
    # шестнадцать, и «Пересобрать в „X“» на каждой кнопке — это стена текста.
    "video.caption_rebuild": {
        "ru": "Тот же монтаж другим стилем:",
        "en": "The same edit in another style:",
    },
    # Человек выбрал музыку из рилса, а в сведение она не попала (трек пропал
    # из хранилища или не читается). Ролик всё равно отдан — молчать об этом
    # нельзя: человек ждал музыку.
    # «Музыка из рилса» в Mini App: почему звук по ссылке не достался.
    "music.bad_link": {"ru": "Нужна прямая HTTPS-ссылка на ваш аудио- или видеофайл.", "en": "Use a direct HTTPS link to your own audio or video file."},
    "music.no_audio": {"ru": "В этом видео нет звука.", "en": "This video has no sound."},
    "music.unavailable": {"ru": "Не получилось открыть: видео закрыто, удалено или недоступно.", "en": "Couldn't open it: the video is private, deleted or unavailable."},
    "music.instagram_down": {"ru": "Сайт не ответил, попробуйте ещё раз.", "en": "The site didn't respond, try again."},
    "music.too_big": {"ru": "Звук по этой ссылке слишком большой.", "en": "The sound at this link is too large."},
    "music.unsupported": {
        "ru": "Ссылки на страницы соцсетей и музыкальных сервисов не подходят. Загрузите свой файл или прямую HTTPS-ссылку на него.",
        "en": "Social media and streaming pages are not supported. Upload your own audio file or use its direct HTTPS link.",
    },
    "music.rights_required": {"ru": "Подтвердите, что у вас есть право использовать этот аудиофайл.",
                              "en": "Confirm that you have permission to use this audio file."},
    "music.not_media": {"ru": "По ссылке не аудио и не видео.", "en": "The link isn't an audio or video file."},
    "music.too_many": {
        "ru": "Слишком много ссылок подряд, подождите минуту",
        "en": "Too many links in a row, wait a minute",
    },
    "music.dropped": {
        "ru": "Музыка не успела подготовиться, поэтому ролик будет без неё",
        "en": "The music wasn't ready, so the video will have no music",
    },
    "video.caption_chat_copy": {
        "ru": "В чат ролик пришёл сжатым: Telegram берёт от бота файлы до 50 МБ. "
              "В полном качестве ролик доступен в приложении: «Мои ролики» → «Скачать файл».",
        "en": "The reel in the chat is compressed: Telegram takes files up to 50 MB from bots. "
              "Full quality is in the app: “My reels” → “Download the file”.",
    },
    "video.send_as_file": {
        "ru": "Совет: Telegram сжимает видео, отправленное как видео. Чтобы качество не терялось, "
              "отправляйте его файлом (📎 → Файл) или через «Приложение».",
        "en": "Tip: Telegram compresses videos sent as videos. To keep the quality, "
              "send it as a file (📎 → File) or through the app.",
    },
    "video.caption_music_lost": {
        "ru": "Музыку из рилса добавить не удалось, поэтому ролик без неё.",
        "en": "We couldn't add the reel's music, so the video has no music.",
    },
    "rerender.no_edl": {"ru": "Исходный монтаж не сохранился", "en": "The original edit wasn't saved"},
    "rerender.purged": {
        "ru": "Срок хранения исходника истёк. Пересобрать ролик уже нельзя. Пришлите видео заново.",
        "en": "The source was removed after the storage period, so it can't be rebuilt. Please send the video again.",
    },
    "rerender.toast": {"ru": "Пересобираю без повторного распознавания", "en": "Rebuilding without transcribing again"},
    "rerender.status": {"ru": "Пересобираю в «{preset}»…", "en": "Rebuilding in “{preset}”…"},
    "rerender.busy": {
        "ru": "Один ролик уже пересобирается. Дождитесь готового ролика и выбирайте следующую тему.",
        "en": "One reel is already being rebuilt. Wait for it, then pick the next theme.",
    },

    # ------------------------------------------------------------ стадии монтажа
    "stage.probe": {"ru": "Читаю файл", "en": "Reading the file"},
    "stage.asr": {"ru": "Распознаю речь", "en": "Transcribing speech"},
    "stage.clean": {"ru": "Проверяю расшифровку", "en": "Checking the transcript"},
    "stage.direct": {"ru": "Собираю монтаж", "en": "Planning the edit"},
    "stage.broll": {"ru": "Подбираю картинки", "en": "Picking images"},
    "stage.cut": {"ru": "Режу паузы", "en": "Cutting pauses"},
    "stage.audio": {"ru": "Свожу звук", "en": "Mixing audio"},
    "stage.crop": {"ru": "Кадрирую 9:16", "en": "Reframing to 9:16"},
    "stage.retakes": {"ru": "Проверяю дубли", "en": "Reviewing retakes"},
    "stage.fps": {"ru": "Меняю частоту кадров", "en": "Adjusting frame rate"},
    "stage.prepare": {"ru": "Готовлю видео", "en": "Preparing video"},
    "stage.design": {"ru": "Оформляю видео", "en": "Styling the video"},
    "stage.analysis": {"ru": "Анализирую кадры", "en": "Analyzing frames"},
    "stage.plan": {"ru": "Готовлю слои видео", "en": "Preparing video layers"},
    "stage.render": {"ru": "Рендер видео", "en": "Rendering video"},
    "stage.save": {"ru": "Готовлю файл для отправки", "en": "Preparing the file for delivery"},
    "stage.preview": {"ru": "Готовлю предпросмотр", "en": "Preparing a preview"},
    "video.step": {"ru": "Этап {step} из {total}", "en": "Step {step} of {total}"},
    "video.elapsed": {"ru": "Прошло {time}", "en": "Elapsed {time}"},
    "stage.done": {"ru": "Готово", "en": "Done"},
    "stage.download": {"ru": "Скачиваю файл", "en": "Downloading the file"},
    "stage.upload": {"ru": "Загружаю результат", "en": "Uploading the result"},
    "stage.join": {"ru": "Склеиваю видео", "en": "Joining the videos"},
    "stage.queued": {"ru": "ждёт своей очереди", "en": "waiting in the queue"},

    # ------------------------------------------------------------ ошибки монтажа
    "err.source_lost": {"ru": "Исходный файл потерялся. Пришлите видео ещё раз.", "en": "The source file got lost. Please send the video again."},
    "err.edit_music_lost": {"ru": "Аудиофайл не загрузился. Добавьте его в редакторе ещё раз.",
                            "en": "The audio file couldn't be loaded. Add it again in the editor."},
    "err.edl_missing": {"ru": "Монтажный лист не сохранился, поэтому пересобрать ролик не получится.", "en": "The edit wasn't saved, so there's nothing to rebuild."},
    "err.too_short": {"ru": "Видео короче {min_s} с не подходит для монтажа.", "en": "Videos shorter than {min_s} s are too short to edit."},
    "err.too_long": {"ru": "Видео длиннее {max_m} мин. Пришлите кусок покороче.", "en": "The video is longer than {max_m} min. Send a shorter clip."},
    "err.long_video_size": {"ru": "Для ролика длиннее 3 минут общий размер исходников должен быть не более 120 МиБ. Сожмите видео или разделите его на короткие ролики.", "en": "For videos longer than 3 minutes, the combined source size must be at most 120 MiB. Compress the video or split it into shorter reels."},
    "err.long_video_format": {"ru": "Для ролика длиннее 3 минут нужен сжатый исходник до 1080p и 30 кадров/с. Экспортируйте его в 720p или 1080p, 30 кадров/с.", "en": "Videos longer than 3 minutes require compressed sources up to 1080p and 30 fps. Export at 720p or 1080p, 30 fps."},
    "err.long_video_space": {"ru": "Сейчас недостаточно рабочего места для длинного ролика. Попробуйте позже или пришлите короткий фрагмент.", "en": "There isn't enough working space for a long video right now. Try later or send a shorter clip."},
    "err.no_audio": {"ru": "В видео нет звуковой дорожки, поэтому субтитры сделать не получится.", "en": "The video has no audio track, so there's nothing to caption."},
    "err.no_speech": {"ru": "Не удалось распознать речь. Пришлите видео, где хорошо слышно голос.", "en": "No speech detected. Send a video with a clear voice."},
    "err.unsupported_language": {"ru": "Этот язык пока не поддерживается: субтитры умеем делать на языках с кириллицей и латиницей.", "en": "This language isn't supported yet: we make captions for languages written in Cyrillic or Latin script."},
    "err.edl_invalid": {"ru": "Не удалось собрать монтаж. Попробуйте прислать видео ещё раз.", "en": "Couldn't put the edit together. Please try sending the video again."},
    "err.cut_broken": {"ru": "Нарезка прервалась из-за повреждённого файла. Пришлите видео ещё раз.", "en": "Cutting was interrupted and the file is damaged. Please send the video again."},
    "err.crop_broken": {"ru": "Кадрирование прервалось из-за повреждённого файла. Пришлите видео ещё раз.", "en": "Reframing was interrupted and the file is damaged. Please send the video again."},
    "err.worker_lost": {"ru": "Монтаж прервался на нашей стороне. Токены вернулись на баланс. Пришлите видео ещё раз.", "en": "The edit was interrupted on our side. The tokens are back in your balance. Please send the video again."},
    "err.failed": {"ru": "Не удалось смонтировать ролик. Попробуйте ещё раз.", "en": "Couldn't edit the reel. Try again."},

    # ------------------------------------------------------------ оплата
    "pay.bad_payload": {"ru": "Счёт не распознан. Откройте приложение и выберите пакет заново.", "en": "Invoice not recognised. Open the app and pick a package again."},
    "pay.stars_only": {"ru": "Оплата принимается только звёздами.", "en": "Only Telegram Stars are accepted."},
    "pay.starter_used": {"ru": "Стартовый пакет доступен только до первой подтверждённой покупки.", "en": "The starter pack is only available before your first confirmed purchase."},
    "pay.starter_pending": {"ru": "Для стартового пакета уже есть открытый счёт.", "en": "A starter pack invoice is already open."},
    "pay.price_changed": {"ru": "Цена изменилась. Откройте приложение и выберите пакет заново.", "en": "The price has changed. Open the app and pick a package again."},
    "pay.unrecognized": {"ru": "Оплата прошла, но пакет не распознан. Напишите в поддержку для зачисления.", "en": "Payment went through but the package wasn't recognized. Contact support to get it credited."},
    "pay.credited": {"ru": "Зачислено: {tokens}. На балансе: {balance}.", "en": "Added {tokens}. Balance: {balance}."},
    "pay.invoice_title": {"ru": "{tokens}", "en": "{tokens}"},
    "pay.invoice_description": {
        "ru": "Монтаж вертикальных роликов: субтитры, нарезка пауз, кадр 9:16.",
        "en": "Vertical reel editing: captions, pause cutting, 9:16 framing.",
    },
    "pay.invoice_label": {"ru": "{tokens}", "en": "{tokens}"},

    # ------------------------------------------------------------ приложение (ответы API)
    "btn.unlock_original": {"ru": "Открыть оригинал", "en": "Unlock original"},
    "video.trial_caption": {"ru": "Превью с водяным знаком. Первое пополнение откроет этот ролик в полном качестве и без знака.\nТолько при первой покупке — {tokens} на {videos} за {rub} ₽ через СБП (если доступно) или {stars} ⭐.",
                            "en": "Watermarked preview. Your first top-up unlocks this reel in full quality without the watermark.\nFirst purchase only — {tokens} for {videos}. Pay {rub} ₽ via SBP where available or {stars} ⭐."},
    "api.trial_unavailable": {"ru": "Пробная версия пока недоступна. Попробуйте открыть ролик ещё раз.",
                              "en": "The trial preview is not available yet. Please open the video again."},
    "api.empty_file": {"ru": "Пустой файл.", "en": "The file is empty."},
    "api.too_big": {"ru": "Файл больше {mb} МБ.", "en": "The file is larger than {mb} MB."},
    "api.upload_not_found": {"ru": "Загрузка не найдена. Начните заново.", "en": "Upload not found. Please start again."},
    "api.too_many_clips": {"ru": "В один ролик можно добавить не больше {n} видео.", "en": "One reel takes up to {n} videos."},
    "api.clips_with_split": {
        "ru": "В режиме «Два видео» добавьте по одному видео сверху и снизу.",
        "en": "In “Two videos” mode it's one video on top and one below.",
    },
    "api.clip_unreadable": {
        "ru": "Не получилось прочитать видео №{n}. Пришлите mp4 или mov.",
        "en": "Couldn't read video #{n}. Please upload an mp4 or mov.",
    },
    "api.too_many_uploads": {"ru": "Нельзя загрузить больше {n} файлов за раз. Дождитесь завершения загрузки или начните заново.", "en": "You can't upload more than {n} files at once. Wait for them to upload or start over."},
    "api.no_space": {"ru": "На сервере не хватает места под этот файл. Попробуйте позже или пришлите короче.", "en": "The server is out of space for this file. Try later or send a shorter one."},
    "api.bad_offset": {"ru": "Некорректный сдвиг загрузки.", "en": "Invalid upload offset."},
    "api.chunk_too_far": {"ru": "Кусок выходит за размер файла.", "en": "The chunk goes past the end of the file."},
    "api.offset_mismatch": {"ru": "Сдвиг не совпал.", "en": "Offset mismatch."},
    "api.incomplete": {"ru": "Файл загружен не полностью.", "en": "The file hasn't been fully uploaded."},
    "api.unknown_style": {"ru": "Такого стиля нет.", "en": "No such style."},
    "api.blocked": {"ru": "Доступ закрыт.", "en": "Access denied."},
    "api.top_unreadable": {"ru": "Не получилось прочитать верхнее видео. Пришлите mp4 или mov.", "en": "Couldn't read the top video. Please upload an mp4 or mov."},
    "api.unreadable": {"ru": "Не получилось прочитать видео. Пришлите mp4 или mov.", "en": "Couldn't read the video. Please upload an mp4 or mov."},
    "api.no_balance": {"ru": "На балансе не хватает токенов на ролик.", "en": "Not enough tokens for a reel."},
    "api.enqueue_failed": {"ru": "Не получилось поставить ролик в очередь. Баланс не списан.", "en": "Couldn't queue the video. Your balance was not charged."},
    "api.video_not_found": {"ru": "Ролик не найден.", "en": "Video not found."},
    # Редактор сцен.
    "api.edit_unavailable": {
        "ru": "Этот ролик нельзя открыть в редакторе.",
        "en": "This reel can't be opened in the editor.",
    },
    "api.edit_source_gone": {
        "ru": "Срок хранения исходного видео истёк, и его удалили с сервера. Собрать новую версию не получится.",
        "en": "The source video was removed after the storage period, so a new version can't be built.",
    },
    "api.edit_bad": {"ru": "Правки не применились. Обновите редактор и попробуйте ещё раз.",
                     "en": "The edits couldn't be applied. Reopen the editor and try again."},
    "api.edit_music_unavailable": {"ru": "Этот трек недоступен. Выберите другой.",
                                   "en": "This track is unavailable. Choose another."},
    "api.edit_music_bad_file": {"ru": "Не удалось прочитать аудио. Попробуйте MP3, M4A, WAV или FLAC.",
                                "en": "Couldn't read the audio. Try MP3, M4A, WAV or FLAC."},
    "api.edit_music_too_big": {"ru": "Аудиофайл должен быть не больше 25 МБ.",
                               "en": "The audio file must be 25 MB or smaller."},
    "api.edit_music_reupload": {"ru": "Аудиофайл недоступен. Загрузите его ещё раз.",
                                "en": "The audio file is unavailable. Upload it again."},
    "api.edit_text_long": {"ru": "Текст сцены слишком длинный.", "en": "The scene text is too long."},
    "api.edit_empty": {"ru": "Так в ролике ничего не останется. Оставьте хотя бы одно слово.",
                       "en": "That would leave nothing in the reel. Keep at least one word."},
    "api.edit_media_close": {
        "ru": "Картинки стоят слишком близко друг к другу. Уберите одну из соседних.",
        "en": "The pictures are too close together. Remove one of the neighbouring pictures.",
    },
    "api.edit_nothing": {"ru": "Вы ничего не поменяли.", "en": "Nothing was changed."},
    "api.edit_trim_short": {"ru": "Вырезаемый фрагмент должен длиться хотя бы 0.04 с.",
                            "en": "The piece you cut must be at least 0.04 s long."},
    # Ролик по описанию (`core/wish.py`): строки «понял так».
    "wish.sw.cut": {"ru": "Нарезка пауз", "en": "Cutting pauses"},
    "wish.cut.on": {"ru": "вырезаю паузы", "en": "cutting pauses"},
    "wish.cut.off": {"ru": "паузы не вырезаю", "en": "not cutting pauses"},
    "wish.sw.captions": {"ru": "Субтитры", "en": "Captions"},
    "wish.captions.on": {"ru": "субтитры включены", "en": "captions on"},
    "wish.captions.off": {"ru": "без субтитров", "en": "no captions"},
    "wish.sw.title": {"ru": "Заголовок в начале", "en": "Opening title"},
    "wish.title.on": {"ru": "заголовок в начале", "en": "opening title"},
    "wish.title.off": {"ru": "без заголовка", "en": "no opening title"},
    "wish.sw.broll": {"ru": "Картинки по смыслу", "en": "Pictures"},
    "wish.broll.on": {"ru": "картинки по смыслу", "en": "pictures on"},
    "wish.broll.off": {"ru": "без картинок", "en": "no pictures"},
    "wish.sw.visuals": {"ru": "Графика", "en": "Graphics"},
    "wish.visuals.on": {"ru": "графика и стикеры", "en": "graphics and stickers"},
    "wish.visuals.off": {"ru": "без графики и стикеров", "en": "no graphics or stickers"},
    "wish.sw.transitions": {"ru": "Переходы", "en": "Transitions"},
    "wish.transitions.on": {"ru": "переходы", "en": "transitions on"},
    "wish.transitions.off": {"ru": "без переходов", "en": "no transitions"},
    "wish.sw.camera": {"ru": "Движение камеры", "en": "Camera movement"},
    "wish.camera.on": {"ru": "движение камеры", "en": "camera movement"},
    "wish.camera.off": {"ru": "камера не двигается", "en": "no camera movement"},
    "wish.sw.tracking": {"ru": "Слежение за лицом", "en": "Face tracking"},
    "wish.tracking.on": {"ru": "кадр следит за лицом", "en": "face tracking"},
    "wish.tracking.off": {"ru": "кадр не следит за лицом", "en": "no face tracking"},
    "wish.sw.music": {"ru": "Фоновая музыка", "en": "Background music"},
    "wish.music.on": {"ru": "фоновая музыка", "en": "background music"},
    "wish.music.off": {"ru": "без музыки", "en": "no music"},
    "wish.sw.sfx": {"ru": "Звуковые эффекты", "en": "Sound effects"},
    "wish.sfx.on": {"ru": "звуковые эффекты", "en": "sound effects"},
    "wish.sfx.off": {"ru": "без звуковых эффектов", "en": "no sound effects"},
    "wish.sw.studio": {"ru": "Студийный звук", "en": "Studio sound"},
    "wish.studio.on": {"ru": "студийный звук", "en": "studio sound"},
    "wish.studio.off": {"ru": "голос как записан", "en": "voice as recorded"},
    "wish.sw.grade": {"ru": "Цветокоррекция", "en": "Colour grading"},
    "wish.grade.on": {"ru": "цветокоррекция", "en": "colour grading"},
    "wish.grade.off": {"ru": "без цветокоррекции", "en": "no colour grading"},
    "wish.sw.progress": {"ru": "Полоса прогресса", "en": "Progress bar"},
    "wish.progress.on": {"ru": "полоса прогресса", "en": "progress bar"},
    "wish.progress.off": {"ru": "без полосы прогресса", "en": "no progress bar"},
    "wish.sw.smooth": {"ru": "60 кадров", "en": "60 fps"},
    "wish.smooth.on": {"ru": "60 кадров в секунду", "en": "60 fps"},
    "wish.smooth.off": {"ru": "обычная частота кадров", "en": "regular frame rate"},
    "wish.sw.backdrop": {"ru": "Смена фона", "en": "Background change"},
    "wish.backdrop.on": {"ru": "фон меняется по смыслу", "en": "background changes to match the words"},
    "wish.backdrop.off": {"ru": "фон не меняется", "en": "background stays as filmed"},
    "wish.preset": {"ru": "стиль субтитров: «{name}»", "en": "caption style: “{name}”"},
    "wish.accent": {"ru": "цвет выделения: {name}", "en": "highlight colour: {name}"},
    "wish.note": {"ru": "режиссёру: {text}", "en": "to the editor: {text}"},
    "wish.note_cleared": {"ru": "пожелание режиссёру убрано", "en": "editor instructions cleared"},
    "wish.understood": {"ru": "Понял так: {lines}.", "en": "Got it: {lines}."},
    "wish.refused": {"ru": "Этого пока не умею: {lines}.", "en": "Can't do this yet: {lines}."},
    "wish.same": {"ru": "Настройки уже такие, как вы описали.", "en": "The settings already match your description."},
    "api.wish_empty": {"ru": "Опишите словами, каким должен быть ролик.", "en": "Describe in words how the reel should look."},
    "api.wish_limit": {"ru": "Слишком много описаний подряд. Попробуйте через час или настройте вручную.",
                       "en": "Too many descriptions in a row. Try again in an hour or set things up by hand."},
    "api.wish_failed": {"ru": "Не получилось разобрать описание. Попробуйте ещё раз или настройте вручную.",
                        "en": "Couldn't read the description. Try again or set things up by hand."},
    "api.media_store_failed": {"ru": "Не удалось сохранить фото. Попробуйте ещё раз, токены не списаны.",
                               "en": "Couldn’t save your photo. Try again. No tokens were charged."},
    "api.media_bad": {"ru": "Не получилось прочитать картинку. Подойдут JPG, PNG и WebP до 8 МБ.",
                      "en": "Couldn't read the picture. Use JPG, PNG or WebP up to 8 MB."},
    "api.no_balance_edit": {"ru": "На балансе не хватает токенов на новую версию.",
                            "en": "Not enough tokens for a new version."},
    "api.not_ready": {"ru": "Ролик ещё не готов.", "en": "The video isn't ready yet."},
    "api.purged": {
        "ru": "Срок хранения истёк. Если ролик был отправлен в чат, поищите его там.",
        "en": "Storage expired. If the reel was sent to chat, look for it there.",
    },
    "api.resend_failed": {
        "ru": "Не получилось отправить в чат. Напишите боту /start и попробуйте ещё раз.",
        "en": "Couldn't send it to the chat. Send /start to the bot and try again.",
    },
    "api.no_package": {"ru": "Не выбран пакет.", "en": "No package selected."},
    "api.unknown_package": {"ru": "Такого пакета нет.", "en": "No such package."},
    "api.unknown_method": {"ru": "Этот способ оплаты недоступен.", "en": "This payment method isn't available."},
    "api.pay_failed": {
        "ru": "Платёжная система не ответила. Попробуйте ещё раз или оплатите звёздами.",
        "en": "The payment system didn't respond. Try again or pay with Telegram Stars.",
    },
    "api.order_not_found": {"ru": "Заказ не найден.", "en": "Order not found."},
    "api.too_many_orders": {
        "ru": "Слишком много счетов подряд. Оплатите открытый или подождите несколько минут.",
        "en": "Too many invoices in a row. Pay the open one or wait a few minutes.",
    },
    "api.link_expired": {"ru": "Ссылка устарела.", "en": "The link has expired."},
    "api.font_not_found": {"ru": "Шрифт не найден.", "en": "Font not found."},
}


def stage_title(key: str | None, lang: str | None) -> str | None:
    if not key:
        return None
    return t(f"stage.{key}", lang) if f"stage.{key}" in TEXTS else None


def error_text(code: str | None, lang: str | None, *, min_s: float, max_m: float) -> str:
    code = code if code in ERROR_CODES else "failed"
    return t(f"err.{code}", lang, min_s=f"{min_s:.0f}", max_m=f"{max_m:.0f}")
