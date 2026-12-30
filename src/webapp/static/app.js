/* Mini App. Без сборки и фреймворка: история переходов, API на том же хосте. */
"use strict";

const tg = window.Telegram?.WebApp;
// При недоступном SDK Telegram всё равно может передать подписанную строку
// во фрагменте. Декодируем только внешний параметр; подпись проверяет сервер.
const launchParams = new URLSearchParams(location.hash.slice(1));
const initData = tg?.initData || launchParams.get("tgWebAppData");
const $ = (sel) => document.querySelector(sel);
const $$ = (sel) => Array.from(document.querySelectorAll(sel));

// Тексты интерфейса. Язык приходит с сервера (`user.lang`) и меняется в шапке и в профиле.
const I18N = {
  ru: {
    "photo.title": "Фотостудия", "photo.reset_prompt": "Очистить описание",
    "photo.all": "Все",
    "photo.presets": "Пресеты",
    "photo.custom": "Свой промпт",
    "photo.avatar": "Аватар",
    "avatar.title": "Аватар из селфи",
    "avatar.intro": "Ваш портрет с зелёной подсветкой в стиле ClipLy.",
    "avatar.pick": "Выбрать селфи",
    "avatar.look": "Сохраним черты лица и нарисуем портрет для круглой аватарки.",
    "avatar.subject": "Ваше селфи",
    "avatar.hint": "Одно лицо крупным планом, без фильтров.",
    "avatar.go": "Создать аватар",
    "ref.style": "Стиль · по желанию",
    "ref.hint": "Берём цвета, свет и композицию, но не лицо.",
    "ref.bad_file": "Выберите JPG, PNG или WebP до 8 МБ.",
    "ref.notice": "До 8 МБ на фото · Обработка в OpenAI",
    "ref.offline": "Генерация фото временно недоступна. Попробуйте позже.",
    "ref.free": "Бесплатно",
    "scene.title": "ИИ-фото",
    "scene.generated": "Фото для обложки",
    "scene.prompt": "Что показать на фото?",
    "scene.example": "Например, серфер на рассвете, тёплый свет…",
    "scene.help": "Оставим место для надписи. Её можно добавить ниже.",
    "scene.subject": "Герой · по желанию",
    "scene.hint": "Кого или что сохранить на фото.",
    "scene.free": "Оба шага бесплатны. Подтвердите каждый отдельно.",
    "scene.cost": "Фото {photo} + обложка {cover} = {total}. Каждый шаг отдельно.",
    "scene.again": "Создать другое фото",
    "scene.use": "На обложку",
    "scene.choose": "Выбрать из моих фото",
    "scene.need": "Создайте или выберите фото",
    "scene.reuse": "Фото выбрано. Осталось оформить обложку за {price}.",
    "scene.render": "Открыть обложку",
    "scene.retry": "Попробовать снова",
    "scene.error": "Не удалось создать обложку. Проверьте результаты и попробуйте снова.",
    "scene.loading": "Готовим фото",
    "scene.preview_loading": "Загружаем фото…",
    "scene.preview_error": "Не удалось показать фото. Обновите предпросмотр перед заказом.",
    "scene.preview_retry": "Обновить предпросмотр",
    "photo.edit_again": "Изменить фото",
    "photo.modes": "Режим фото",
    "photo.add": "Добавить своё фото",
    "photo.optional": "Без фото создадим новое",
    "photo.ideas": "Выберите пресет",
    "photo.looks": "Как обработать фото?",
    "photo.prompt": "Описание",
    "photo.placeholder": "Например, красный кабриолет на побережье в лучах заката…",
    "photo.change": "Что изменить?",
    "photo.edit_placeholder": "Например, замените фон на морской берег и сохраните лицо…",
    "photo.ratio": "Пропорции",
    "photo.auto": "Авто",
    "photo.select": "Выделить область",
    "photo.whole": "Изменить всё фото",
    "photo.skip": "Продолжить без фото",
    "photo.keep": "Оставить прежнее фото",
    "photo.reading": "Готовим фото…",
    "photo.uploading": "Загрузка · {n}%",
    "photo.saving": "Сохраняем фото…",
    "photo.retrying": "Повторяем загрузку…",
    "photo.upload_failed": "Фото не загрузилось. Проверьте связь и повторите. Токены не списаны.",
    "photo.remake": "Применить пресет",
    "photo.bad_file": "Не удалось открыть фото. Выберите JPG, PNG или WebP до 32 МБ.",
    "photo.preserve": "Обработай исходное фото, не заменяй его другой сценой. Сохрани главный объект, композицию, узнаваемые лица, пропорции, мелкие детали и надписи.",
    "photo.portrait": "Портрет",
    "photo.idea.portrait": "Погрудный портрет взрослой девушки с собранными волосами, прямой взгляд в камеру, лавандовый фон.",
    "photo.style.portrait": "Студийная съёмка на 85 мм, рассеянный ключевой свет и тонкий голубой контровой, мягкие тени, естественная фактура кожи без ретуши.",
    "photo.film": "Неон",
    "photo.idea.film": "Ночная улица Синдзюку сразу после дождя. Одинокий прохожий под зонтом, низкая точка съёмки.",
    "photo.style.film": "Ночной кинокадр в свете синих и розовых неоновых вывесок, цветные рефлексы, глубокие тени и мягкое свечение вокруг источников света.",
    "photo.outdoor": "Плёнка",
    "photo.idea.outdoor": "Дорога сквозь рыжие каньоны Юты в конце лета. Точка схода в центре, вечерний свет на скалах.",
    "photo.style.outdoor": "Аналоговая фотография на 35 мм. Тёплый янтарный свет, приглушённые зелёные тона, чуть выцветшие тени, мелкое плёночное зерно. Без рамки и даты.",
    "photo.warm": "Моно",
    "photo.idea.warm": "Портрет взрослой модели в тёмном пиджаке на графитовом фоне, поворот через плечо.",
    "photo.style.warm": "Чёрно-белая фотография без цветных оттенков. Скульптурный боковой свет, бархатные тени, серебристые полутона, выразительная фактура.",
    "photo.fashion": "Глянец",
    "photo.idea.fashion": "Уличная модная съёмка: взрослая модель в красной футболке и объёмном чёрном жакете на фоне ясного неба, ракурс снизу.",
    "photo.style.fashion": "Глянцевая журнальная съёмка на ярком солнце, резкие графичные тени, насыщенные красные и бирюзовые акценты, чёткие детали. Без новых надписей.",
    "photo.product": "Каталог",
    "photo.idea.product": "Минималистичные белые часы с круглым чёрным циферблатом по диагонали на светлой поверхности, вид сверху.",
    "photo.style.product": "Рекламная предметная съёмка на чистом светлом фоне. Большой софтбокс слева, реалистичная контактная тень и точная передача материалов. Не добавляй логотипов.",
    "photo.original": "Исходное фото",
    "photo.pick": "Добавить фото",
    "photo.types": "JPEG, PNG, WebP · до 32 МБ",
    "photo.replace": "Заменить",
    "photo.remove": "Удалить",
    "photo.brush": "Кисть", "photo.keyboard": "Стрелки двигают кисть, пробел наносит штрих.",
    "photo.undo": "Отменить штрих",
    "photo.reset": "Сбросить выделение",
    "photo.hint": "Закрасьте область кистью или оставьте всё фото для правки.",
    "photo.selected": "ИИ может изменить и детали за границей выделения.",
    "photo.max_mask": "Лимит выделения. Отмените штрих или увеличьте кисть.",
    "photo.notice": "Описание и исходное фото обрабатывает OpenAI.",
    "photo.offline": "Генерация фото пока недоступна. Можно подготовить описание и настройки.",
    "photo.too_long": "Сократите описание до 4000 символов.",
    "photo.go": "Создать фото",
    "photo.apply": "Применить правки",
    "photo.busy": "Отправляем…",
    "photo.failed": "Не удалось подтвердить запуск. Проверьте «Результаты» перед повтором.",
    "photo.queued": "Фото в работе. Оригинал придёт в чат.",
    "photo.ready": "Фото готово",
    "photo.created": "Фото по описанию",
    "photo.edited": "Обработка фото",
    "photo.error": "Не удалось создать фото",
    "photo.recent": "Мои фото",
    "photo.expired": "Не удалось открыть фото. Обновите результаты.",
    "jobs.photos": "Фото", "photo.progress": "в обработке",
    "motion.title": "ИИ-видео",
    "motion.soon": "Скоро",
    "motion.mode": "Источник видео",
    "motion.text": "Из текста",
    "motion.image": "Из фото",
    "motion.sample": "Пример кадра",
    "motion.frame": "Первый кадр",
    "motion.local": "Это черновик. Фото и описание остаются на устройстве, токены не списываются.",
    "motion.prompt": "Сцена и движение",
    "motion.placeholder": "По дороге едет кабриолет, пыль поднимается над асфальтом…",
    "motion.camera": "Движение камеры",
    "motion.still": "Статика",
    "motion.in": "Наезд",
    "motion.out": "Отъезд",
    "motion.pan": "Панорама",
    "motion.duration": "Длительность",
    "motion.seconds": "{n} с",
    "motion.go": "Создать видео · скоро",
    theme: "Сменить тему", back: "Назад", forward: "Вперёд", close: "Закрыть",
    "nav.invite": "Рефералка", "nav.studio": "Студия", "nav.edit": "Монтаж", "nav.videos": "Результаты",
    "nav.tariffs": "Тарифы", "nav.profile": "Профиль", "nav.collapse": "Свернуть панель",
    "title.invite": "Приглашайте друзей",
    "hero.title": "Монтаж", "hero.title2": "для Reels",
    "hero.sub": "Кадр 9:16, субтитры и удаление пауз",
    "hero.cta": "Загрузить видео",
    "hero.photo_title": "ИИ-фото", "hero.photo_sub": "Создание и изменение",
    "hero.video_sub": "Из текста или фото",
    "studio.more": "Ещё в студии",
    "studio.guide": "Как пользоваться",
    "notif.title": "Уведомления", "notif.empty": "Пока нет уведомлений",
    "notif.done": "Ролик готов", "notif.failed": "Ролик не получился", "notif.failed_sub": "Токены вернулись на баланс",
    "preview.pause": "Пауза", "preview.play": "Воспроизвести",
    "preview.place": "Новый фон",
    "preview.s1": ["это", "пример", "субтитров", "в", "стиле"],
    "preview.s2": ["выделяйте", "главные", "слова"],
    "preview.s3": ["и", "меняйте", "цвет", "текста"],
    "edit.s1_title": "Добавьте видео",
    "edit.limits": "до {mb} МБ · от {min} с до {max} мин",
    "edit.duration": "от {min} с до {max} мин",
    "edit.style": "Стиль субтитров", "edit.font": "Шрифт", "edit.color": "Цвет выделения",
    "edit.sound": "Звук", "edit.frame": "Кадр", "edit.graphics": "Графика",
    "design.help": "Что это?", "design.color": "Цвет", "design.spotlight": "Акцент в три строки",
    "wish.title": "Каким сделать ролик?", "wish.go": "Отправить сообщение", "wish.busy": "Подбираю настройки…",
    "wish.placeholder": "Опишите монтаж…", "wish.follow": "Что изменить ещё?",
    "wish.hint": "Опишите стиль и уточняйте детали. Монтаж начнётся только по кнопке «Смонтировать».",
    "wish.reset": "Начать чат заново",
    "wish.example": "Крупные субтитры", "wish.example2": "Без цветокоррекции", "wish.example3": "Без музыки",
    "wish.failed": "Не получилось применить. Попробуйте ещё раз.",
    "flow.title": "Способ настройки", "flow.manual": "Вручную",
    "mode.ai": "Чат с ИИ", "mode.effects": "Эффекты", "mode.look": "Шаблоны",
    "mix.title": "Наборы эффектов", "mix.reset": "Сбросить", "mix.none": "Без эффектов",
    "mix.calm": "Спокойно", "mix.motion": "Динамично", "mix.story": "С графикой",
    "mix.off": "Все эффекты выключены", "mix.on": "Включено: {list}",
    "design.title": "Стиль", "design.sample": "Пример", "design.words": ["Твой", "стиль"],
    "design.expand": "Увеличить пример", "design.collapse": "Вернуться к настройкам",
    "design.custom": "Без шаблона", "design.hint": "Выберите шаблон или настройте ролик вручную.",
    "design.off": "Включите субтитры, чтобы выбрать стиль и цвет.",
    "wish.got": "Применил:", "wish.cant": "Этого пока не умею:", "wish.same": "Настройки уже такие, как вы описали.",
    "music.title": "Фоновая музыка", "music.placeholder": "HTTPS-ссылка на аудиофайл", "music.paste": "Вставить",
    "music.checking": "Подготавливаем звук…", "music.ready": "Трек готов · {t}", "music.clear": "Убрать трек",
    "music.hint": "Добавьте свой аудиофайл или прямую ссылку",
    "music.off": "Без музыки", "music.auto": "Пусть ИИ выбирает", "music.own": "Своя",
    "music.upload": "Загрузить аудиофайл", "music.link_hint": "Или добавьте аудио по прямой HTTPS-ссылке.",
    "music.rights": "У меня есть право использовать это аудио", "music.check_link": "Добавить по ссылке",
    "music.need_track": "Добавьте трек или смените режим.",
    "music.need_rights": "Подтвердите право использовать это аудио.",
    "music.need_https": "Введите прямую HTTPS-ссылку на аудиофайл.",
    "music.catalog": "Треки из библиотеки", "music.current": "Оставить текущий",
    "music.pending": "Дождитесь подготовки аудио.", "music.custom_ready": "Трек готов",
    "music.dropped": "Музыка не успела подготовиться, поэтому ролик будет без неё",
    "edit.requirements": "Требования к видео",
    "edit.untitled": "Видео", "edit.remove": "Убрать видео",
    "edit.next": "Далее: оформление", "edit.next_idle": "Добавьте видео",
    "opt.cut": "Нарезка", "cut.on": "Вырезать паузы", "cut.off": "Без нарезки",
    "opt.sfx": "Звуковые эффекты", "opt.broll": "Медиа-карточки", "opt.camera": "Движение камеры",
    "opt.studio": "Студийный звук", "opt.tracking": "Слежение за головой", "opt.transitions": "Переходы",
    "opt.grade": "Цветокоррекция", "opt.smooth": "Плавность 60 к/с", "opt.visuals": "Графика и стикеры",
    "opt.title": "Заголовок в начале", "opt.progress": "Полоса прогресса в видео", "opt.music": "Фоновая музыка",
    "opt.captions": "Субтитры",
    "help.captions": ["Субтитры", "Текст вашей речи поверх видео в выбранном стиле. Если выключить субтитры, нарезка, звук, картинки и графика останутся."],
    "help.music": ["Фоновая музыка", "Выберите трек из библиотеки с помощью ИИ или загрузите своё аудио. Громкость можно настроить."],
    "help.cut": ["Нарезка", "При включении убираем затяжную тишину и уверенно распознанные заминки. Бережём короткие вдохи и границы фраз, сомнительную речь оставляем. После монтажа можно обрезать видео вручную."],
    "help.sfx": ["Звуковые эффекты", "«Whoosh» на появлении медиа-карточки, при смене крупности и на въезде кадра сбоку. Громкость голоса выравнивается в любом случае."],
    "help.studio": ["Студийный звук", "Убираем гул и шипение, приглушаем свистящие, добавляем голосу разборчивости и плотности. Выключите, если хотите сохранить исходное звучание. Тогда выровняем только громкость."],
    "help.tracking": ["Слежение за головой", "Кадр плавно едет за вами, когда вы двигаетесь, и лицо остаётся в центре. Выключите, если снимаете со штатива и хотите неподвижный кадр: он встанет по вашему обычному положению."],
    "help.transitions": ["Переходы", "На склейках и ударных словах кадр на треть секунды наезжает, въезжает сбоку или вспыхивает. Так склейка выглядит как осознанный приём, а не рывок. Выключите переходы, чтобы оставить жёсткие склейки."],
    "help.grade": ["Цветокоррекция", "Чуть больше контраста и насыщенности, чтобы видео с телефона не выглядело тёмным и плоским. В некоторых стилях добавляем лёгкое затемнение по краям. Выключите, если уже обработали цвет сами."],
    "help.smooth": ["Плавность 60 кадров/с", "Кадр, субтитры и графика двигаются вдвое плавнее. Если выключить, ролик сохранит частоту исходника (обычно 30 кадров/с), а монтаж пойдёт быстрее."],
    "opt.backdrop": "Смена фона",
    "help.backdrop": ["Смена фона", "Там, где вы говорите о другом месте или о том, чего ещё нет («здесь будет крутой дизайн», «я был на Бали»), фон за вами на пару секунд заменяется нарисованной картинкой этого места. ИИ решает, где сменить фон. Работает вместе с «Графикой и стикерами»; ролик собирается примерно на минуту дольше."],
    "help.visuals": ["Графика и стикеры", "Плашки с цифрами и ценами, стикеры и подчёркивания по смыслу сказанного. Чтобы убрать плашки и стикеры из ролика, выключите эту настройку."],
    "help.title": ["Заголовок в начале", "В первые секунды поверх видео появляется крупный заголовок, который ИИ придумывает по вашей речи. Есть не во всех стилях субтитров."],
    "help.progress": ["Полоса прогресса", "Тонкая линия вверху кадра заполняется по ходу ролика: зрителю видно, сколько осталось до конца."],
    "help.broll": ["Медиа-карточки", "Картинки и короткие клипы по смыслу сказанного. Не чаще одного раза за 8 секунд и никогда поверх субтитров."],
    "help.camera": ["Движение камеры", "На резах кадр чередует общий и крупный план, чтобы склейки читались как монтаж. Выключите, если хотите оставить один план на весь ролик."],
    "req.title": "Требования к видео",
    "req.duration": "Длительность: от {min} с до {max} мин.", "req.size": "Размер файла: до {mb} МБ.",
    "req.speaker": "Разборчивая речь. Субтитры — на кириллице или латинице.",
    "req.orientation": "Видео может быть вертикальным или горизонтальным.",
    "req.clips": "До {n} видео. Длительность считается суммарно.",
    "req.split": "Снизу — видео с речью от {min} с до {max} мин. Сверху — второе видео, звук из него не используется.",
    "clips.title": "Ваши видео · {n}", "clips.total": "всего {t}", "clips.add": "Добавить ещё видео",
    "clips.max": "В один ролик можно добавить не больше {n} видео.",
    "file.too_long": "Сервер не примет видео длиннее {max} мин.",
    "file.too_short": "Видео короче {min} с не подходит для монтажа.",
    "file.long_video_size": "Ролики длиннее {min} мин.: общий размер исходников не более {mb} МиБ.",
    "req.long_video": "Длиннее {min} мин.: до {mb} МиБ суммарно, 1080p и 30 к/с. Экспорт — до 720p и 30 к/с.",
    "size.mb": "МБ", "size.gb": "ГБ", "dur.s": "с",
    "cta.edit": "Смонтировать", "cta.choose": "Выбрать видео",
    "layout.title": "Расположение видео",
    "layout.single": "На весь экран", "layout.single_sub": "Клипы по очереди",
    "layout.split": "Два видео", "layout.split_sub": "Одно над другим",
    "split.hint": "Видео идут одновременно. Если верхнее короче, нижнее продолжится на весь экран.",
    "split.top_title": "Сверху: что показываете", "split.top_sub": "Без звука",
    "split.bottom_title": "Снизу: вы в кадре", "split.bottom_sub": "Отсюда звук и субтитры",
    "split.need_both": "Добавьте оба видео", "split.need_top": "Добавьте верхнее видео", "split.need_bottom": "Добавьте нижнее видео",
    "split.top_role": "Сверху · без звука", "split.bottom_role": "Снизу · со звуком",
    "cta.topup": "Пополнить баланс", "cta.missing": "на ролик не хватает {n}", "clips.stashed": "Ещё {n} видео в режиме «На весь экран».", "cta.one_in_flight": "Следующий монтаж — после текущего. Загрузка продолжится.",
    "file.too_big": "Файл больше {mb} МБ. Выберите видео поменьше", "cover.missing": "на обложку не хватает {n}",
    "cta.ready": "готовый ролик придёт в чат", "cta.pick": "сначала выберите видео", "cta.charge": "К списанию: {c}",
    "cta.uploading": "Загрузка {p}%", "cta.checking": "Проверяю видео…", "cta.keep_open": "не закрывайте приложение до 100%",
    "up.progress": "загружено {p}%", "up.done": "загружено ✓", "up.retry": "загрузка прервалась, повторим",
    "chat.no_music": "Музыка по ссылке добавляется только при загрузке в приложении",
    "upload.lost": "Связь оборвалась во время загрузки. Попробуйте ещё раз.",
    "draft.restored": "Черновик восстановлен",
    "draft.limited": "Не удалось сохранить видео на устройстве. Дождитесь загрузки перед выходом.",
    "draft.unavailable": "Черновик не сохранён. Если закрыть приложение, выбор файлов сбросится.",
    "draft.missing": "Файл недоступен. Удалите его и выберите заново.",
    "draft.check_jobs": "Проверьте «Мои видео»: монтаж мог уже начаться.",
    "toast.queued": "Ролик в очереди. Результат придёт в чат.",
    "err.title": "Не получилось",
    "balance.note": "Монтаж: {c}. При сбое токены вернутся.",
    "status.queued": "в очереди", "status.running": "монтируется", "status.done": "готов", "status.failed": "не получилось", "status.cancelled": "отменён",
    "jobs.step": "Этап {n} из {m}", "jobs.elapsed": "Прошло", "jobs.took": "за {time}",
    "jobs.total": "Всего {p}%", "jobs.overall": "Общий прогресс", "jobs.all": "Все",
    "jobs.empty": "Роликов пока нет", "jobs.empty_hint": "Смонтируйте первый ролик.",
    "jobs.empty_filter": "Здесь пока пусто",
    "jobs.to_edit": "К монтажу", "jobs.reel": "Монтаж", "jobs.refunded": "Токены вернулись на баланс.",
    "jobs.keep": "хранится до {d}", "jobs.purged_short": "удалён с сервера",
    "jobs.purged": "Срок хранения истёк. Если ролик был отправлен в чат, поищите его там.",
    "jobs.send": "Прислать в чат", "jobs.sent": "Отправил в чат.", "jobs.not_sent": "Не отправилось",
    "nav.editor": "Редактирование", "ed.build": "Собрать", "ed.scene_of": "{n} / {m}", "ed.general": "Общие",
    "ed.text_scene": "Текст сцены", "ed.picture": "Картинка", "ed.on_picture": "На картинке: «{w}»", "ed.own_picture": "Своё фото",
    "ed.cut_words": "Вырезать слова", "ed.cut_n": "вырезано: {n}", "ed.media": "Фото",
    "ed.media_pic": "картинка", "ed.media_own": "своё фото",
    "ed.position": "Расположение текста", "ed.size": "Размер текста",
    "ed.pos.auto": "Как в ролике", "ed.pos.top": "Сверху", "ed.pos.center": "По центру", "ed.pos.bottom": "Снизу",
    "ed.size.s": "Маленький", "ed.size.m": "Средний", "ed.size.l": "Крупный",
    "ed.trim": "Обрезать", "ed.trim_split": "Разрезать", "ed.trim_delete": "Удалить",
    "ed.trim_restore": "Вернуть", "ed.trim_done": "Готово", "ed.trim_piece": "Кусок {s} с · {t}",
    "ed.trim_piece_cut": "Вырезано {s} с · {t}", "ed.trim_pick": "Нажмите на кусок ленты, чтобы выбрать его",
    "ed.trim_hint": "Отметьте начало и конец или разрежьте ленту. Исходный ролик сохранится.",
    "ed.trim_start": "Начало, с", "ed.trim_end": "Конец, с", "ed.trim_mark": "Текущая позиция",
    "ed.trim_range": "Удалить отрезок", "ed.trim_summary": "Останется {left} · вырезано {cut} с",
    "ed.trim_invalid": "Укажите начало и конец внутри ролика, не короче 0,04 с.",
    "ed.trim_limit": "До 30 вырезов на версию. Объедините соседние отрезки.",
    "ed.progress_hint": "Показывать линию вверху готового видео. Изменится после новой сборки.",
    "ed.trim_all": "Так в ролике ничего не останется", "ed.trim_edge": "Здесь уже край куска",
    "ed.zoom_in": "Крупнее", "ed.zoom_out": "Мельче",
    "ed.layout": "Оформление", "ed.layout.backdrop": "Смена фона", "ed.layout.paper": "Белый лист",
    "ed.layout.card_top": "Доска", "ed.layout.focus_fact": "Фокус: цифры", "ed.layout.focus_quote": "Фокус: цитата", "ed.layout.focus_turn": "Фокус: переход", "ed.layout.focus_example": "Фокус: пример", "ed.layout.focus_question": "Фокус: вопрос", "ed.layout.phone": "Рамка телефона", "ed.layout_off": "убрано",
    "ed.layout_hint": "«{l}» на этом участке. Можно вернуть исходный кадр.",
    "ed.layout_back_hint": "Исходный кадр вместо «{l}».",
    "ed.layout_remove": "Убрать оформление", "ed.layout_keep": "Вернуть оформление", "ed.layout_gone": "оформление убрано",
    "ed.music.title": "Фоновая музыка", "ed.music.current": "Текущий трек", "ed.music.volume": "Громкость при сборке",
    "ed.music.preview": "Прослушать трек", "ed.music.preview_error": "Не удалось воспроизвести трек",
    "ed.music.upload": "Загрузить свой аудиофайл", "ed.music.uploading": "Загружаем аудио…", "ed.music.own": "Свой аудиофайл",
    "ed.music.quiet": "Тише", "ed.music.keep": "Как сейчас", "ed.music.default": "Обычная", "ed.music.loud": "Громче",
    "ed.music.off": "Без музыки", "ed.music.on": "Вернуть музыку",
    "ed.grade": "Цветокоррекция", "ed.grade.on": "Включена", "ed.grade.off": "Выключена",
    "ed.fix_spread": "«{a}» → «{b}»: исправится и в надписях ролика, и в других сценах",
    "ed.save": "Сохранить", "ed.done": "Готово", "ed.no_text": "Без текста", "ed.no_scenes": "В этом ролике нет речи, поэтому нет сцен для правки",
    "ed.speech": "Речь · текста в кадре нет", "ed.show_text": "Текст в кадре", "ed.show.on": "показан", "ed.show.off": "скрыт",
    "ed.cut_hint": "Нажмите на слова, чтобы убрать их из кадра и звука.",
    "ed.upload": "Добавить фото", "ed.uploading": "Загружаю фото…", "ed.remove_pic": "Убрать картинку",
    "ed.media_hint": "До {n} фото. В сцене они появятся по очереди.",
    "ed.replace_pic": "Свои фото заменят текущую картинку.", "ed.photos": "{n} фото",
    "ed.photo": "Фото {n}", "ed.earlier": "Показать фото {n} раньше", "ed.later": "Показать фото {n} позже",
    "ed.remove_photo": "Убрать фото {n}", "ed.photo_limit": "В одной сцене может быть до {n} фото.",
    "ed.upload_progress": "Загружаю фото {n} из {m}…", "ed.upload_error": "Не удалось добавить: {files}. {error}",
    "ed.title": "Заголовок в начале", "ed.sound": "Звук", "ed.undo": "Отменить", "ed.redo": "Вернуть",
    "ed.confirm": "Собрать новую версию ролика? Спишется {c}.",
    "ed.started": "Собираю версию {n}. Готовый ролик придёт в чат.", "ed.nothing": "Сначала что-нибудь поменяйте",
    "ed.leave": "Правки не сохранятся.", "ed.leave_title": "Выйти из редактора?", "ed.leave_ok": "Выйти",
    "ed.no_tokens_title": "Не хватает токенов", "ed.hint_cost": "Сборка стоит {c}.",
    "ed.no_tokens": "Сборка: {c}. Баланс: {n}. Пополните баланс — правки сохранятся.",
    "ed.confirm_title": "Новая версия", "ed.cancel": "Отмена", "ed.sending": "Отправляю правки…",
    "ed.preview": "После сборки", "ed.changed": "изменено", "ed.preview_cut": "вырезано: {w}",
    "ed.hint": "Правок: {n}.",
    "ed.global": "общие настройки для всего ролика",
    "jobs.edit": "Редактировать", "jobs.trim": "Обрезать видео", "jobs.version": "{t} · версия {n}",
    "jobs.download": "Скачать оригинал", "jobs.download_cover": "Скачать изображение",
    "trial.ready": "Ваш ролик готов",
    "trial.starter": "Стартовый пакет",
    "trial.starter_package_hint": "Только первая покупка",
    "trial.starter_terms": "Оригинал без водяного знака + {n} на {videos}.",
    "trial.pay_now": "Открыть оригинал за {price}",
    "trial.preupload": "Превью бесплатно, с водяным знаком. Оригинал — после первой оплаты.",
    "trial.preupload_starter": "Бесплатное превью с водяным знаком. При первой покупке за {price} вы получите оригинал и {n} на {videos}.",
    "trial.badge": "Пробная версия",
    "trial.subtitle": "Первое пополнение откроет ролик без водяного знака в полном качестве.",
    "trial.unlock": "Открыть оригинал",
    "trial.free_download": "Скачать с водяным знаком",
    "trial.unlocked": "Оригинал доступен",
    "trial.pay_hint": "Первое пополнение откроет все оригиналы без водяного знака.",
    "cover.title": "Баннеры и обложки", "cover.sub": "Для Reels, YouTube и соцсетей", "cover.reel": "Ролик",
    "cover.random": "Случайные", "cover.all": "Все стили", "cover.less": "Свернуть", "cover.caption": "Надпись",
    "cover.format": "Формат", "cover.who": "Источник изображения", "cover.graphic": "Графика", "cover.graphic_hint": "Фон с надписью, без фото.", "cover.need_text": "Введите надпись для баннера", "cover.from_video": "Из ролика", "cover.from_photo": "Своё фото",
    "cover.video_hint": "Выберем кадр, где хорошо видно лицо.",
    "cover.photo_hint": "Выберите фото с хорошо видимым лицом.",
    "cover.photo_pick": "Выбрать фото", "cover.photo_done": "Фото загружено · заменить",
    "cover.go": "Создать обложку", "cover.charge": "К списанию: {c}", "cover.free": "готовая обложка придёт в чат",
    "cover.need_reel": "Сначала смонтируйте ролик",
    "cover.need_photo": "сначала выберите фото",
    "cover.started": "Обложка в работе. Результат придёт в чат.", "cover.ready": "Обложка готова",
    "jobs.reels": "Ролики", "jobs.covers": "Обложки",
    "tariffs.balance": "Баланс", "tariffs.history": "История", "tariffs.package": "Пакет", "tariffs.method": "Способ оплаты",
    "pkg.per": "до {n} {w}", "pkg.rub": "≈ {n} ₽", "pkg.popular": "популярный", "pkg.save": "выгода −{n}%",
    "pay.button": "Оплатить {n} ⭐", "pay.button_rub": "Оплатить {n} ₽", "pay.sub": "{n} {w} на баланс",
    "method.applepay": "Apple Pay", "method.googlepay": "Google Pay",
    "method.card": "Visa / Mastercard (Европа) 🌍", "method.sbp": "СБП 💳", "method.crypto": "Криптовалюта 🪙",
    "method.stars": "Telegram Stars ⭐", "method.from": "от {n} ₽",
    "pay.opening": "Открываю оплату…", "pay.waiting": "После оплаты вернитесь сюда. Токены появятся в течение минуты.",
    "pay.not_paid": "Оплата не подтверждена. Если деньги списались, дождитесь обновления баланса или напишите в поддержку.",
    "pay.title": "Оплата", "pay.update": "Обновите Telegram: эта версия не поддерживает оплату звёздами.",
    "pay.failed": "Оплата не прошла", "pay.failed_text": "Звёзды не списаны. Попробуйте ещё раз.",
    "pay.crediting": "Оплачено. Зачисляю…", "pay.credited": "Зачислено: {n} {w}.", "pay.later": "Оплата прошла, баланс обновится через минуту.",
    "history.title": "История", "history.empty": "Оплат пока не было",
    "history.payment": "Покупка пакета", "history.bonus": "Бонус за друга", "history.bonus2": "Бонус за друга друга",
    "invite.lead": "{p}% от токенов, которые покупают ваши друзья.{s}",
    "invite.your_link": "Ваша ссылка", "invite.copy": "Скопировать", "invite.share": "Поделиться",
    "invite.copied": "Ссылка скопирована",
    "invite.all_time": "За всё время", "invite.came": "Пришли", "invite.paid": "Оплатили", "invite.earned": "Токенов",
    "invite.today": "+{n} сегодня",
    "invite.credit": "{n} токена накоплено. Целые токены зачисляются на баланс.",
    "invite.friends": "Приглашённые", "invite.sum_came": "пришли", "invite.sum_paid": "оплатили",
    "invite.sum_came_one": "пришёл", "invite.sum_paid_one": "оплатил",
    "invite.shown": "Показаны последние {n} из {total}",
    "invite.none_period": "За этот период приглашений нет.",
    "invite.none_all": "Поделитесь ссылкой, чтобы пригласить первого друга.",
    "invite.friend_paid": "оплатил", "invite.friend_waiting": "ещё не покупал", "invite.noname": "Без имени",
    "period.7": "7 дней", "period.30": "30 дней", "period.0": "Всё время", "period.title": "Период",
    "partner.title": "Деньги вместо токенов", "partner.terms": "Условия", "partner.become": "Стать партнёром",
    "partner.sub": "{p}% от покупок приглашённых.",
    "partner.terms_text": "{p}% с каждой оплаты приглашённых — деньгами вместо токенов.{s} Статус включается сразу.",
    "partner.you": "Вы партнёр", "partner.you_sub": "Вы получаете {p}% от оплат приглашённых деньгами.",
    "partner.earned": "Заработано", "partner.earned_foot": "{p}% · от друзей",
    "partner.earned_foot2": "{p}% + {s}% · друзья и их друзья",
    "partner.you_terms": "{p}% с каждой оплаты приглашённых.{s} Для выплаты напишите в поддержку.",
    "partner.done": "Вы партнёр",
    "invite.lead_partner": "{p}% от покупок друзей — деньгами.{s}",
    "invite.second": " Оплаты тех, кого пригласят ваши друзья, принесут вам ещё {p}%.",
    "invite.second_title": "Друзья друзей · {p}%:",
    "profile.invite_sub_partner": "{p}% с покупок друзей деньгами",
    "invite.text": "ClipLy монтирует видео для Reels: субтитры, кадр 9:16, нарезка пауз.",
    "profile.noname": "Без имени",
    "profile.language": "Язык", "profile.theme": "Тема",
    "profile.season": "Новогодний режим",
    "hero.badge_ny": "С наступающим!",
    "profile.invite": "Пригласить друга", "profile.invite_sub": "{p}% от купленных друзьями токенов",
    "profile.channel": "Официальный канал", "profile.support": "Поддержка",
    "profile.offer": "Публичная оферта", "profile.privacy": "Политика конфиденциальности",
    "blocker.title": "Откройте из Telegram", "blocker.text": "Нажмите «Открыть» в чате с ботом.",
    "blocker.failed": "Не получилось открыть",
    "blocker.legacy": "Кнопка устарела",
    "blocker.reopen": "Бот пришлёт в чат новую кнопку «Выбрать видео».",
    "blocker.request": "Получить кнопку в чате",
    "blocker.manual": "Закройте это окно и отправьте /start в чат с ботом.",
  },
  en: {
    "photo.title": "Photo studio", "photo.reset_prompt": "Clear prompt",
    "photo.all": "All",
    "photo.presets": "Presets",
    "photo.custom": "Custom prompt",
    "photo.avatar": "Avatar",
    "avatar.title": "Selfie to avatar",
    "avatar.intro": "Your illustrated portrait in ClipLy’s signature green light.",
    "avatar.pick": "Choose selfie",
    "avatar.look": "We’ll keep your features and frame your portrait for a circular crop.",
    "avatar.subject": "Your selfie",
    "avatar.hint": "One face, close up, without filters.",
    "avatar.go": "Create avatar",
    "ref.style": "Style · optional",
    "ref.hint": "Match the colours, lighting and composition, not the face.",
    "ref.bad_file": "Choose a JPG, PNG or WebP up to 8 MB.",
    "ref.notice": "Up to 8 MB per photo · Processed by OpenAI",
    "ref.offline": "Photo generation is temporarily unavailable. Try again later.",
    "ref.free": "Free",
    "scene.title": "AI photo",
    "scene.generated": "Cover photo",
    "scene.prompt": "What should the photo show?",
    "scene.example": "A surfer at sunrise in warm light…",
    "scene.help": "We’ll leave space for your caption. Add it below.",
    "scene.subject": "Subject · optional",
    "scene.hint": "Who or what to keep in the photo.",
    "scene.free": "Both steps are free. Confirm each separately.",
    "scene.cost": "Photo {photo} + cover {cover} = {total}. Confirm each step separately.",
    "scene.again": "Create another photo",
    "scene.use": "Use for a cover",
    "scene.choose": "Choose from my photos",
    "scene.need": "Create or choose a photo first",
    "scene.reuse": "Photo selected. Only the cover costs {price}.",
    "scene.render": "Open cover",
    "scene.retry": "Try again",
    "scene.error": "Couldn’t create the cover. Check your results and try again.",
    "scene.loading": "Creating photo",
    "scene.preview_loading": "Loading photo…",
    "scene.preview_error": "Couldn’t load the photo. Refresh the preview before ordering.",
    "scene.preview_retry": "Refresh preview",
    "photo.edit_again": "Edit photo",
    "photo.modes": "Photo mode",
    "photo.add": "Add your photo",
    "photo.optional": "Leave empty to create a new image",
    "photo.ideas": "Choose a preset",
    "photo.looks": "Choose a look",
    "photo.prompt": "Prompt",
    "photo.placeholder": "A red convertible on a coastal road at sunset…",
    "photo.change": "What should change?",
    "photo.edit_placeholder": "Replace the background with a rocky coast. Keep the face unchanged…",
    "photo.ratio": "Aspect ratio",
    "photo.auto": "Auto",
    "photo.select": "Select an area",
    "photo.whole": "Edit the entire photo",
    "photo.skip": "Continue without photo",
    "photo.keep": "Keep previous photo",
    "photo.reading": "Preparing photo…",
    "photo.uploading": "Uploading · {n}%",
    "photo.saving": "Saving photo…",
    "photo.retrying": "Retrying upload…",
    "photo.upload_failed": "Upload failed. Check your connection and try again. No tokens were charged.",
    "photo.remake": "Apply preset",
    "photo.bad_file": "Couldn’t open the photo. Choose a JPG, PNG or WebP up to 32 MB.",
    "photo.preserve": "Restyle the input photo, not a different scene. Preserve the subject, composition, facial identity, proportions, fine details and existing lettering.",
    "photo.portrait": "Portrait",
    "photo.idea.portrait": "Head-and-shoulders portrait of an adult woman with hair tied back looking into the camera against lavender.",
    "photo.style.portrait": "85mm studio photograph, diffused key light, delicate blue rim light, soft shadows and natural unretouched texture.",
    "photo.film": "Neon",
    "photo.idea.film": "A street in Shinjuku at night after rain. A lone pedestrian under an umbrella, low camera angle.",
    "photo.style.film": "Cinematic night shot with blue and pink neon light, colorful reflections, deep shadows and soft halation around lights.",
    "photo.outdoor": "Film",
    "photo.idea.outdoor": "Road through red Utah canyons in late summer, central vanishing point and late afternoon light on the rocks.",
    "photo.style.outdoor": "35mm analogue photograph. Warm amber light, muted greens, lifted blacks, fine film grain. No border or date stamp.",
    "photo.warm": "Mono",
    "photo.idea.warm": "Portrait of an adult model in a dark jacket looking over one shoulder against a charcoal backdrop.",
    "photo.style.warm": "Pure black and white photography with sculpted side lighting, rich blacks, silver midtones and detailed texture.",
    "photo.fashion": "Editorial",
    "photo.idea.fashion": "Street fashion: adult model in a red T-shirt and oversized black jacket against a clear sky, low angle.",
    "photo.style.fashion": "Glossy fashion editorial in bright sunlight, crisp graphic shadows, saturated red and teal accents, sharp details. No added lettering.",
    "photo.product": "Product",
    "photo.idea.product": "Minimal white watch with a round black face placed diagonally on an ivory surface, overhead view.",
    "photo.style.product": "Commercial product photography on a seamless pale background. Large softbox on the left, realistic contact shadow, accurate materials. No new logos.",
    "photo.original": "Source photo",
    "photo.pick": "Add photo",
    "photo.types": "JPEG, PNG, WebP · up to 32 MB",
    "photo.replace": "Replace",
    "photo.remove": "Remove",
    "photo.brush": "Brush", "photo.keyboard": "Move with arrow keys. Press Space to paint.",
    "photo.undo": "Undo stroke",
    "photo.reset": "Clear selection",
    "photo.hint": "Paint an area to edit, or leave the whole photo unmarked.",
    "photo.selected": "AI may also change details outside your selection.",
    "photo.max_mask": "Selection limit reached. Undo a stroke or use a bigger brush.",
    "photo.notice": "OpenAI processes the prompt and any source photo.",
    "photo.offline": "Photo generation is unavailable. You can still prepare a prompt and settings.",
    "photo.too_long": "Shorten the prompt to 4,000 characters.",
    "photo.go": "Create photo",
    "photo.apply": "Apply edits",
    "photo.busy": "Submitting…",
    "photo.failed": "Couldn’t confirm submission. Check Results before trying again.",
    "photo.queued": "Photo queued. The original will arrive in chat.",
    "photo.ready": "Your photo is ready",
    "photo.created": "Generated photo",
    "photo.edited": "Photo edit",
    "photo.error": "Photo creation failed",
    "photo.recent": "My photos",
    "photo.expired": "Can’t open this photo. Refresh your results.",
    "jobs.photos": "Photos", "photo.progress": "processing",
    "motion.title": "AI video",
    "motion.soon": "Coming soon",
    "motion.mode": "Video source",
    "motion.text": "From text",
    "motion.image": "From photo",
    "motion.sample": "Example frame",
    "motion.frame": "First frame",
    "motion.local": "This is a draft. The image and prompt stay on your device. No tokens are spent.",
    "motion.prompt": "Scene and motion",
    "motion.placeholder": "A convertible drives down the highway, dust rising from the road…",
    "motion.camera": "Camera movement",
    "motion.still": "Static",
    "motion.in": "Push in",
    "motion.out": "Pull back",
    "motion.pan": "Pan",
    "motion.duration": "Duration",
    "motion.seconds": "{n} sec",
    "motion.go": "Create video · coming soon",
    theme: "Toggle theme", back: "Back", forward: "Forward", close: "Close",
    "nav.invite": "Referrals", "nav.studio": "Studio", "nav.edit": "Editor", "nav.videos": "Results",
    "nav.tariffs": "Pricing", "nav.profile": "Profile", "nav.collapse": "Collapse sidebar",
    "title.invite": "Invite friends",
    "hero.title": "Edit videos", "hero.title2": "for Reels",
    "hero.sub": "Captions, 9:16 framing and pause removal",
    "hero.cta": "Upload video",
    "hero.photo_title": "AI photo", "hero.photo_sub": "Create or retouch",
    "hero.video_sub": "From text or a photo",
    "studio.more": "More in Studio",
    "studio.guide": "Quick guide",
    "notif.title": "Notifications", "notif.empty": "No notifications yet",
    "notif.done": "Your reel is ready", "notif.failed": "The reel failed", "notif.failed_sub": "The tokens went back to your balance",
    "preview.pause": "Pause", "preview.play": "Play",
    "preview.place": "New background",
    "preview.s1": ["these", "are", "captions", "set", "in"],
    "preview.s2": ["highlight", "key", "words"],
    "preview.s3": ["and", "change", "text", "colour"],
    "edit.s1_title": "Add a video",
    "edit.limits": "up to {mb} MB · {min} s to {max} min",
    "edit.duration": "{min} s to {max} min",
    "edit.style": "Caption style", "edit.font": "Typeface", "edit.color": "Highlight colour",
    "edit.sound": "Sound", "edit.frame": "Frame", "edit.graphics": "Graphics",
    "design.help": "What is this?", "design.color": "Colour", "design.spotlight": "Three-line accent",
    "wish.title": "How should we edit it?", "wish.go": "Send message", "wish.busy": "Choosing settings…",
    "wish.placeholder": "Describe your edit…", "wish.follow": "What else should change?",
    "wish.hint": "Describe your style and refine it here. Editing starts only when you tap “Create reel”.",
    "wish.reset": "Restart chat",
    "wish.example": "Large captions", "wish.example2": "No colour grading", "wish.example3": "No music",
    "wish.failed": "Couldn’t apply that. Please try again.",
    "flow.title": "Editing mode", "flow.manual": "Manual",
    "mode.ai": "AI chat", "mode.effects": "Effects", "mode.look": "Templates",
    "mix.title": "Effect sets", "mix.reset": "Reset", "mix.none": "No effects",
    "mix.calm": "Subtle", "mix.motion": "Dynamic", "mix.story": "Graphics",
    "mix.off": "All effects off", "mix.on": "On: {list}",
    "design.title": "Style", "design.sample": "Sample", "design.words": ["Your", "style"],
    "design.expand": "Enlarge sample", "design.collapse": "Back to settings",
    "design.custom": "No template", "design.hint": "Choose a template or customise your reel manually.",
    "design.off": "Turn captions on to choose a style and colour.",
    "wish.got": "Applied:", "wish.cant": "Can't do this yet:", "wish.same": "The settings already match your description.",
    "music.title": "Background music", "music.placeholder": "HTTPS audio file link", "music.paste": "Paste",
    "music.checking": "Preparing audio…", "music.ready": "Track ready · {t}", "music.clear": "Remove track",
    "music.hint": "Add your own audio file or a direct link",
    "music.off": "No music", "music.auto": "Let AI choose", "music.own": "My own",
    "music.upload": "Upload audio file", "music.link_hint": "Or add audio from a direct HTTPS link.",
    "music.rights": "I have the right to use this audio", "music.check_link": "Add from link",
    "music.need_track": "Add a track or change modes.",
    "music.need_rights": "Confirm that you have the right to use this audio.",
    "music.need_https": "Enter a direct HTTPS link to an audio file.",
    "music.catalog": "Tracks from the library", "music.current": "Keep current",
    "music.pending": "Wait until the audio is ready.", "music.custom_ready": "Track ready",
    "music.dropped": "The music wasn't ready, so the video will have no music",
    "edit.requirements": "Video requirements",
    "edit.untitled": "Video", "edit.remove": "Remove video",
    "edit.next": "Next: design", "edit.next_idle": "Add a video",
    "opt.cut": "Cutting", "cut.on": "Cut pauses", "cut.off": "No cutting",
    "opt.sfx": "Sound effects", "opt.broll": "Media cards", "opt.camera": "Camera movement",
    "opt.studio": "Studio sound", "opt.tracking": "Head tracking", "opt.transitions": "Transitions",
    "opt.grade": "Colour correction", "opt.smooth": "Smooth 60 fps", "opt.visuals": "Graphics and stickers",
    "opt.title": "Opening title", "opt.progress": "In-video progress bar", "opt.music": "Background music",
    "opt.captions": "Captions",
    "help.captions": ["Captions", "Your speech as text over the video, in the chosen style. Turn it off and the reel is made without captions: cuts, sound, images and graphics stay."],
    "help.music": ["Background music", "Let AI pick a track from the library or upload your own audio. Adjust its volume."],
    "help.cut": ["Cutting", "When enabled, remove extended silence and confidently detected hesitations. Preserve short breaths, phrase boundaries and uncertain speech. You can also trim manually after editing."],
    "help.sfx": ["Sound effects", "A “whoosh” when a media card appears, when the shot size changes and when the frame slides in. Voice loudness is levelled either way."],
    "help.studio": ["Studio sound", "We remove hum and hiss, soften harsh “s” sounds and make the voice clearer and fuller. If you turn it off, we'll only level the loudness and leave the rest of the sound as recorded."],
    "help.tracking": ["Head tracking", "The frame follows you smoothly as you move, keeping your face centred. Turn it off if you shoot on a tripod and want a still frame: it settles on your usual position."],
    "help.transitions": ["Transitions", "At cuts and on stressed words the frame punches in, slides in or flashes for a third of a second. This makes the cut feel deliberate rather than abrupt. Turn it off to keep hard cuts."],
    "help.grade": ["Colour correction", "A touch more contrast and saturation so phone footage doesn't look dark and flat; some styles add a slight vignette. Turn it off if you've already graded the video."],
    "help.smooth": ["Smooth 60 fps", "The frame, captions and graphics move twice as smoothly. Turn it off to keep the source frame rate (usually 30 fps) and speed up editing."],
    "opt.backdrop": "Background change",
    "help.backdrop": ["Background change", "Where you talk about another place or something that doesn't exist yet (“this will be a great design”, “I was in Bali”), the background behind you turns into a generated picture of that place for a couple of seconds. The AI decides where. Works together with “Graphics and stickers”; the reel takes about a minute longer to build."],
    "help.visuals": ["Graphics and stickers", "Number and price chips, stickers and underlines that match what's being said. Turn it off for a reel without chips and stickers."],
    "help.title": ["Opening title", "A large title appears over the video in the first few seconds. AI writes it based on what you say. Not every caption style has one."],
    "help.progress": ["Progress bar", "A thin line at the top fills as the reel plays, so viewers see how much is left."],
    "help.broll": ["Media cards", "Images and short clips that match what's being said. At most one every 8 seconds, and never over the captions."],
    "help.camera": ["Camera movement", "At cuts the frame alternates between wide and close-up so the edits read as editing. Turn it off to keep one shot throughout."],
    "req.title": "Video requirements",
    "req.duration": "Length from {min} s to {max} min.", "req.size": "Up to {mb} MB.",
    "req.speaker": "Clear speech. Captions support Cyrillic and Latin scripts.",
    "req.orientation": "Both portrait and landscape video work.",
    "req.clips": "Up to {n} videos per reel. The duration limit is for all clips combined.",
    "req.split": "Bottom: a video with speech, {min} s to {max} min long. Top: a second video that will play muted.",
    "clips.title": "Your videos · {n}", "clips.total": "{t} total", "clips.add": "Add another video",
    "clips.max": "One reel takes up to {n} videos.",
    "file.too_long": "The server won't accept videos longer than {max} min.",
    "file.too_short": "Videos shorter than {min} s are too short to edit.",
    "file.long_video_size": "Videos longer than {min} min: combined sources must be at most {mb} MiB.",
    "req.long_video": "Over {min} min: up to {mb} MiB total, 1080p and 30 fps. Export up to 720p/30 fps.",
    "size.mb": "MB", "size.gb": "GB", "dur.s": "s",
    "cta.edit": "Create reel", "cta.choose": "Choose a video",
    "layout.title": "Video layout",
    "layout.single": "Full screen", "layout.single_sub": "Clips in sequence",
    "layout.split": "Two videos", "layout.split_sub": "Top and bottom",
    "split.hint": "Both videos play together. If the top video ends first, the bottom one fills the screen.",
    "split.top_title": "Top: what you show", "split.top_sub": "Muted",
    "split.bottom_title": "Bottom: you on camera", "split.bottom_sub": "Audio and captions come from here",
    "split.need_both": "Add both videos", "split.need_top": "Add the top video", "split.need_bottom": "Add the bottom video",
    "split.top_role": "Top · muted", "split.bottom_role": "Bottom · with sound",
    "cta.topup": "Top up balance", "cta.missing": "{n} short of a reel", "clips.stashed": "{n} more videos are saved in Full screen mode.", "cta.one_in_flight": "Start another edit when this one is done. Uploading will continue.",
    "file.too_big": "The file is over {mb} MB. Pick a smaller video", "cover.missing": "{n} short of a cover",
    "cta.ready": "the finished reel arrives in the chat", "cta.pick": "pick a video first", "cta.charge": "Cost: {c}",
    "cta.uploading": "Uploading {p}%", "cta.checking": "Checking the video…", "cta.keep_open": "don't close the app until 100%",
    "up.progress": "uploaded {p}%", "up.done": "uploaded ✓", "up.retry": "upload interrupted; we'll retry",
    "chat.no_music": "Music from a link is added only when uploading in the app",
    "upload.lost": "The connection dropped during upload. Please try again.",
    "draft.restored": "Draft restored",
    "draft.limited": "Could not save video on this device. Wait for upload before closing.",
    "draft.unavailable": "Draft not saved. Closing the app will clear your selection.",
    "draft.missing": "File unavailable. Remove it and select it again.",
    "draft.check_jobs": "Check My videos: editing may have already started.",
    "toast.queued": "Reel queued. It will arrive in chat.",
    "err.title": "Something went wrong",
    "balance.note": "Edit: {c}. Tokens are returned if editing fails.",
    "status.queued": "queued", "status.running": "editing", "status.done": "ready", "status.failed": "failed", "status.cancelled": "cancelled",
    "jobs.step": "Step {n} of {m}", "jobs.elapsed": "Elapsed", "jobs.took": "in {time}",
    "jobs.total": "Overall {p}%", "jobs.overall": "Overall progress", "jobs.all": "All",
    "jobs.empty": "No videos yet", "jobs.empty_hint": "Edit your first reel.",
    "jobs.empty_filter": "Nothing here yet",
    "jobs.to_edit": "Go to editor", "jobs.reel": "Reel", "jobs.refunded": "The tokens went back to your balance.",
    "jobs.keep": "kept until {d}", "jobs.purged_short": "removed from the server",
    "jobs.purged": "Storage expired. If the reel was sent to chat, look for it there.",
    "jobs.send": "Send to chat", "jobs.sent": "Sent to the chat.", "jobs.not_sent": "Couldn't send",
    "nav.editor": "Editing", "ed.build": "Build", "ed.scene_of": "{n} / {m}", "ed.general": "General",
    "ed.text_scene": "Scene text", "ed.picture": "Picture", "ed.on_picture": "On the picture: “{w}”", "ed.own_picture": "Your photo",
    "ed.cut_words": "Cut words", "ed.cut_n": "cut: {n}", "ed.media": "Photo",
    "ed.media_pic": "picture", "ed.media_own": "your photo",
    "ed.position": "Text position", "ed.size": "Text size",
    "ed.pos.auto": "As in the reel", "ed.pos.top": "Top", "ed.pos.center": "Centre", "ed.pos.bottom": "Bottom",
    "ed.size.s": "Small", "ed.size.m": "Medium", "ed.size.l": "Large",
    "ed.trim": "Trim", "ed.trim_split": "Split", "ed.trim_delete": "Delete",
    "ed.trim_restore": "Restore", "ed.trim_done": "Done", "ed.trim_piece": "Piece {s} s · {t}",
    "ed.trim_piece_cut": "Cut {s} s · {t}", "ed.trim_pick": "Tap a piece of the strip to select it",
    "ed.trim_hint": "Mark start and end, or split the filmstrip. Your original stays saved.",
    "ed.trim_start": "Start, sec", "ed.trim_end": "End, sec", "ed.trim_mark": "Current position",
    "ed.trim_range": "Remove range", "ed.trim_summary": "Remaining {left} · removed {cut} s",
    "ed.trim_invalid": "Choose start and end within the reel, at least 0.04 s apart.",
    "ed.trim_limit": "Up to 30 cuts per version. Merge adjacent ranges.",
    "ed.progress_hint": "Show a line at the top of the finished video. Changes after rebuilding.",
    "ed.trim_all": "Nothing would be left in the reel", "ed.trim_edge": "There is already an edge here",
    "ed.zoom_in": "Zoom in", "ed.zoom_out": "Zoom out",
    "ed.layout": "Layout", "ed.layout.backdrop": "New background", "ed.layout.paper": "White sheet",
    "ed.layout.card_top": "Board", "ed.layout.focus_fact": "Focus: facts", "ed.layout.focus_quote": "Focus: quote", "ed.layout.focus_turn": "Focus: contrast", "ed.layout.focus_example": "Focus: example", "ed.layout.focus_question": "Focus: question", "ed.layout.phone": "Phone frame", "ed.layout_off": "removed",
    "ed.layout_hint": "“{l}” is on for this section. You can restore the original frame.",
    "ed.layout_back_hint": "Original frame instead of “{l}”.",
    "ed.layout_remove": "Remove the layout", "ed.layout_keep": "Bring the layout back", "ed.layout_gone": "layout removed",
    "ed.music.title": "Background music", "ed.music.current": "Current track", "ed.music.volume": "Volume in the finished video",
    "ed.music.preview": "Listen to the track", "ed.music.preview_error": "Couldn't play this track",
    "ed.music.upload": "Upload your own audio", "ed.music.uploading": "Uploading audio…", "ed.music.own": "Your audio file",
    "ed.music.quiet": "Quieter", "ed.music.keep": "As it is", "ed.music.default": "Default", "ed.music.loud": "Louder",
    "ed.music.off": "No music", "ed.music.on": "Bring the music back",
    "ed.grade": "Colour correction", "ed.grade.on": "On", "ed.grade.off": "Off",
    "ed.fix_spread": "“{a}” → “{b}”: fixed in the reel's labels and other scenes too",
    "ed.save": "Save", "ed.done": "Done", "ed.no_text": "No text", "ed.no_scenes": "This reel has no speech, so there are no scenes to edit",
    "ed.speech": "Speech · no text on screen", "ed.show_text": "Text on screen", "ed.show.on": "shown", "ed.show.off": "hidden",
    "ed.cut_hint": "Tap the words you want to remove from the video and audio.",
    "ed.upload": "Add photos", "ed.uploading": "Uploading the photo…", "ed.remove_pic": "Remove the picture",
    "ed.media_hint": "Up to {n} photos, shown in order within this scene.",
    "ed.replace_pic": "Your photos will replace the current picture.", "ed.photos": "{n} photos",
    "ed.photo": "Photo {n}", "ed.earlier": "Show photo {n} earlier", "ed.later": "Show photo {n} later",
    "ed.remove_photo": "Remove photo {n}", "ed.photo_limit": "You can add up to {n} photos per scene.",
    "ed.upload_progress": "Uploading photo {n} of {m}…", "ed.upload_error": "Couldn’t add: {files}. {error}",
    "ed.title": "Opening title", "ed.sound": "Sound", "ed.undo": "Undo", "ed.redo": "Redo",
    "ed.confirm": "Build a new version of the reel? It costs {c}.",
    "ed.started": "Building version {n}. The finished reel will arrive in the chat.", "ed.nothing": "Change something first",
    "ed.leave": "Your edits won't be saved.", "ed.leave_title": "Leave the editor?", "ed.leave_ok": "Leave",
    "ed.no_tokens_title": "Not enough tokens", "ed.hint_cost": "A build costs {c}.",
    "ed.no_tokens": "Build: {c}. Balance: {n}. Top up; your edits will be kept.",
    "ed.confirm_title": "New version", "ed.cancel": "Cancel", "ed.sending": "Sending your edits…",
    "ed.preview": "After the build", "ed.changed": "changed", "ed.preview_cut": "cut: {w}",
    "ed.hint": "Edits: {n}.",
    "ed.global": "general settings apply to the whole reel",
    "jobs.edit": "Edit", "jobs.trim": "Trim video", "jobs.version": "{t} · version {n}",
    "jobs.download": "Download original", "jobs.download_cover": "Download image",
    "trial.ready": "Your reel is ready",
    "trial.starter": "Starter pack",
    "trial.starter_package_hint": "First purchase only",
    "trial.starter_terms": "Watermark-free original + {n} for {videos}.",
    "trial.pay_now": "Unlock original for {price}",
    "trial.preupload": "Free watermarked preview. The first payment unlocks the original.",
    "trial.preupload_starter": "Free watermarked preview. Your first purchase of {price} unlocks the original and gives you {n} for {videos}.",
    "trial.badge": "Trial preview",
    "trial.subtitle": "Your first top-up unlocks the full-quality reel without a watermark.",
    "trial.unlock": "Unlock original",
    "trial.free_download": "Download with watermark",
    "trial.unlocked": "Original unlocked",
    "trial.pay_hint": "Your first top-up unlocks all originals without watermarks.",
    "cover.title": "Banners & covers", "cover.sub": "For Reels, YouTube and social media", "cover.reel": "Reel",
    "cover.random": "Shuffle", "cover.all": "All styles", "cover.less": "Show fewer", "cover.caption": "Caption",
    "cover.format": "Format", "cover.who": "Image source", "cover.graphic": "Graphic", "cover.graphic_hint": "A graphic background with text, no photo.", "cover.need_text": "Enter a banner caption", "cover.from_video": "From the reel", "cover.from_photo": "My photo",
    "cover.video_hint": "We'll pick a frame that clearly shows your face.",
    "cover.photo_hint": "Choose a photo that clearly shows your face.",
    "cover.photo_pick": "Choose a photo", "cover.photo_done": "Photo uploaded · replace",
    "cover.go": "Create cover", "cover.charge": "Cost: {c}", "cover.free": "the finished cover arrives in the chat",
    "cover.need_reel": "Edit a reel first",
    "cover.need_photo": "choose a photo first",
    "cover.started": "Cover queued. It will arrive in chat.", "cover.ready": "Your cover is ready",
    "jobs.reels": "Reels", "jobs.covers": "Covers",
    "tariffs.balance": "Balance", "tariffs.history": "History", "tariffs.package": "Package", "tariffs.method": "Payment method",
    "pkg.per": "up to {n} {w}", "pkg.rub": "≈ {n} ₽", "pkg.popular": "popular", "pkg.save": "save {n}%",
    "pay.button": "Pay {n} ⭐", "pay.button_rub": "Pay {n} ₽", "pay.sub": "{n} {w} to your balance",
    "method.applepay": "Apple Pay", "method.googlepay": "Google Pay",
    "method.card": "Visa / Mastercard (Europe) 🌍", "method.sbp": "SBP 💳", "method.crypto": "Crypto 🪙",
    "method.stars": "Telegram Stars ⭐", "method.from": "from {n} ₽",
    "pay.opening": "Opening the payment page…", "pay.waiting": "Return here after paying. Tokens should arrive within a minute.",
    "pay.not_paid": "Payment is unconfirmed. If you were charged, wait for the balance to update or contact support.",
    "pay.title": "Payment", "pay.update": "Please update Telegram. This version doesn't support payments with Stars.",
    "pay.failed": "Payment failed", "pay.failed_text": "No Stars were charged. Please try again.",
    "pay.crediting": "Paid. Adding to your balance…", "pay.credited": "Added: {n} {w}.", "pay.later": "Payment received; your balance will update in a minute.",
    "history.title": "History", "history.empty": "No payments yet",
    "history.payment": "Package purchase", "history.bonus": "Friend bonus", "history.bonus2": "Friend-of-a-friend bonus",
    "invite.lead": "{p}% of the tokens your friends buy.{s}",
    "invite.your_link": "Your link", "invite.copy": "Copy", "invite.share": "Share",
    "invite.copied": "Link copied",
    "invite.all_time": "All time", "invite.came": "Joined", "invite.paid": "Paid", "invite.earned": "Tokens",
    "invite.today": "+{n} today",
    "invite.credit": "{n} tokens accrued. Whole tokens go to your balance.",
    "invite.friends": "Invited", "invite.sum_came": "joined", "invite.sum_paid": "paid",
    "invite.sum_came_one": "joined", "invite.sum_paid_one": "paid",
    "invite.shown": "Showing the latest {n} of {total}",
    "invite.none_period": "No referrals in this period.",
    "invite.none_all": "Share your link to invite your first friend.",
    "invite.friend_paid": "paid", "invite.friend_waiting": "hasn't bought yet", "invite.noname": "No name",
    "period.7": "7 days", "period.30": "30 days", "period.0": "All time", "period.title": "Period",
    "partner.title": "Money instead of tokens", "partner.terms": "Terms", "partner.become": "Become a partner",
    "partner.sub": "{p}% of purchases by friends you invite.",
    "partner.terms_text": "{p}% in cash, not tokens, on each referral payment.{s} Partner status starts immediately.",
    "partner.you": "You're a partner", "partner.you_sub": "You earn {p}% of your invited friends' payments in money.",
    "partner.earned": "Earned", "partner.earned_foot": "{p}% · from friends",
    "partner.earned_foot2": "{p}% + {s}% · friends + their friends",
    "partner.you_terms": "{p}% on each referral payment.{s} Contact support for payouts.",
    "partner.done": "You're now a partner",
    "invite.lead_partner": "{p}% of friends' purchases, in cash.{s}",
    "invite.second": " Payments by people your friends invite bring you another {p}%.",
    "invite.second_title": "Friends of friends · {p}%:",
    "profile.invite_sub_partner": "{p}% cash on friends' purchases",
    "invite.text": "ClipLy edits videos for Reels: captions, 9:16 framing and shorter pauses.",
    "profile.noname": "No name",
    "profile.language": "Language", "profile.theme": "Theme",
    "profile.season": "New Year mode",
    "hero.badge_ny": "Happy holidays!",
    "profile.invite": "Invite a friend", "profile.invite_sub": "{p}% of the tokens your friends buy",
    "profile.channel": "Official channel", "profile.support": "Support",
    "profile.offer": "Public offer", "profile.privacy": "Privacy policy",
    "blocker.title": "Open from Telegram", "blocker.text": "Tap Open in the bot chat.",
    "blocker.failed": "Couldn't open the app",
    "blocker.legacy": "This button is out of date",
    "blocker.reopen": "The bot will send a new “Choose video” button in the chat.",
    "blocker.request": "Get button in chat",
    "blocker.manual": "Close this window and send /start in the bot chat.",
  },
};

const SCREENS = ["studio", "invite", "edit", "editor", "cover", "photo", "video-gen", "videos", "tariffs", "profile"];
// Вкладки нижней панели. У них в шапке логотип, тема, уведомления и баланс;
// у вложенных экранов (монтаж, тарифы) — «назад» и название.
const ROOT_SCREENS = ["studio", "invite", "videos", "profile"];
// Какая вкладка подсвечена на вложенном экране: монтаж открывают из «Студии».
const NAV_OF = { photo: "studio", "video-gen": "studio", edit: "studio", cover: "studio" };
// Поддерживаем старые ссылки из чата.
const SCREEN_ALIASES = { balance: "tariffs", home: "studio" };

function currentLang() {
  if (state.boot && state.boot.user && I18N[state.boot.user.lang]) return state.boot.user.lang;
  const code = ((tg && tg.initDataUnsafe && tg.initDataUnsafe.user && tg.initDataUnsafe.user.language_code) || navigator.language || "").toLowerCase();
  return ["ru", "uk", "be", "kk", "uz", "ky", "tg", "hy", "az"].includes(code.split("-")[0]) ? "ru" : "en";
}

function tr(key, params) {
  const lang = currentLang();
  let text = (I18N[lang] && I18N[lang][key]) ?? I18N.ru[key] ?? key;
  if (typeof text === "string" && params) {
    for (const [k, v] of Object.entries(params)) text = text.replaceAll(`{${k}}`, v);
  }
  return text;
}

function applyStaticTexts() {
  guide.relabel();
  document.documentElement.lang = currentLang();
  for (const node of $$("[data-i18n]")) node.textContent = tr(node.dataset.i18n);
  for (const node of $$("[data-i18n-aria]")) node.setAttribute("aria-label", tr(node.dataset.i18nAria));
  for (const node of $$("[data-i18n-placeholder]")) node.placeholder = tr(node.dataset.i18nPlaceholder);
  if (state.music) renderMusic();
}

const state = {
  boot: null,
  preset: null,
  accent: "theme",
  options: {},
  file: null,
  // «Два видео» (`pipeline.split`): `file` — нижнее, говорящий; `topFile` —
  // верхнее, то, что показывают.
  layout: "single",
  topFile: null,
  // Ролик из нескольких видео: куски в порядке склейки, `{ file, duration,
  // thumb }`. Первый кусок — он же `file`; в «Двух видео» кусок всегда один.
  clips: [],
  // Своя музыка хранится отдельно от авто-подбора. seq отбрасывает устаревшие ответы.
  music: { own: false, status: "empty", id: null, duration: null, error: null, seq: 0, url: "", preview: null },
  busy: false,
  jobs: [],
  jobsLoaded: false,
  jobsFilter: "all",
  pollTimer: null,
  screen: null,
  history: [],
  step: 1,
  pkg: null,
  payMethod: null,
  refDays: 30,
  refs: null,
  trialTarget: null,
  trialPrompted: false,
};

// ------------------------------------------------------------------ сеть

async function api(path, { method = "GET", body, raw } = {}) {
  const headers = { Authorization: `tma ${initData || ""}` };
  let payload = body;
  if (body !== undefined && !raw) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const res = await fetch(path, { method, headers, body: payload });
  let data = {};
  try { data = await res.json(); } catch (_) { /* пустой ответ */ }
  if (!res.ok) {
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

// ------------------------------------------------------------------ мелочи

function plural(n, one, few, many) {
  const a = Math.abs(n) % 100;
  if (a >= 11 && a <= 14) return many;
  return { 1: one, 2: few, 3: few, 4: few }[a % 10] || many;
}
const videosWord = (n) => (currentLang() === "en"
  ? (Math.abs(n) === 1 ? "video" : "videos")
  : plural(n, "ролик", "ролика", "роликов"));
const tokensWord = (n) => (currentLang() === "en"
  ? (Math.abs(n) === 1 ? "token" : "tokens")
  : plural(n, "токен", "токена", "токенов"));
// «240 токенов». Баланс — в токенах, ролик стоит `boot.video_cost`.
const tokensText = (n) => `${n} ${tokensWord(n)}`;
const videoCost = () => (state.boot && state.boot.video_cost) || 1;
const fmtRub = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");

// Сотые ролика → «0,5» / «0.5». Бонус за друга копится дробью: 10 % от пакета
// в 5 роликов — половина ролика.
function fmtShare(hundredths) {
  const n = (hundredths || 0) / 100;
  const text = Number.isInteger(n) ? String(n) : n.toFixed(2).replace(/0+$/, "");
  return currentLang() === "ru" ? text.replace(".", ",") : text;
}

// Сотые токена со словом: «24 токена», «177 токенов», «0,5 токена» (у дроби — «токена»).
// Пробел неразрывный: «+48» не уезжает от «токенов» на другую строку.
const shareText = (hundredths) => `${fmtShare(hundredths)}\u00a0${tokensWord(hundredths % 100 ? 2 : hundredths / 100)}`;
// Первая буква имени для кружка-аватарки — целым символом: у имени с эмодзи
// `slice(0, 1)` отрезал половину суррогатной пары, и в кружке стоял «�».
const initial = (name) => (Array.from(name)[0] || "").toUpperCase();

// Копейки → «329,70 ₽», «1 099 ₽»: заработок партнёра. Копейки — только когда есть.
function fmtMoney(kopecks) {
  const k = Math.max(0, kopecks || 0);
  const cents = k % 100;
  const whole = fmtRub(Math.floor(k / 100));
  if (!cents) return `${whole}\u00a0₽`;
  return `${whole}${currentLang() === "ru" ? "," : "."}${String(cents).padStart(2, "0")}\u00a0₽`;
}

function locale() { return currentLang() === "en" ? "en-GB" : "ru-RU"; }
function fmtWhen(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  const today = new Date();
  if (d.toDateString() === today.toDateString()) {
    return d.toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" });
  }
  return d.toLocaleString(locale(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}
function fmtDate(iso) {
  return iso ? new Date(iso).toLocaleDateString(locale(), { day: "numeric", month: "short" }) : "";
}

function haptic(kind = "selection") {
  if (!tg || !tg.HapticFeedback) return;
  try {
    if (kind === "selection") tg.HapticFeedback.selectionChanged();
    else tg.HapticFeedback.notificationOccurred(kind);
  } catch (_) { /* старый клиент */ }
}

let toastTimer = null;
function toast(text) {
  const node = $("#toast");
  node.textContent = text;
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { node.hidden = true; }, 3200);
}

function hideToast() {
  clearTimeout(toastTimer);
  $("#toast").hidden = true;
}

function popup(title, message) {
  if (tg && tg.showPopup) {
    try { tg.showPopup({ title, message, buttons: [{ type: "close" }] }); return; } catch (_) { /* ниже */ }
  }
  alert(`${title}\n\n${message}`);
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null && v !== false) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of [].concat(children)) if (c) node.append(c);
  return node;
}

// Значок из спрайта в index.html.
function icon(name, size = 20, cls) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  if (cls) svg.setAttribute("class", cls);
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", `#i-${name}`);
  svg.append(use);
  return svg;
}

// «#0B0F14» → «11, 15, 20»: плашка превью красится той же непрозрачностью, что
// в кадре, а значит цвет нужен разобранный.
function hexToRgb(hex) {
  let v = String(hex || "#000000").replace("#", "");
  if (v.length === 3) v = [...v].map((c) => c + c).join("");
  const n = parseInt(v, 16) || 0;
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255].join(", ");
}

function fmtSize(bytes) {
  if (bytes >= 1024 * 1024 * 1024) return `${(bytes / 1024 ** 3).toFixed(1)} ${tr("size.gb")}`;
  return `${Math.max(1, Math.round(bytes / 1024 / 1024))} ${tr("size.mb")}`;
}
function fmtDuration(sec) {
  if (!isFinite(sec)) return "";
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return m ? `${m}:${String(s).padStart(2, "0")}` : `${s} ${tr("dur.s")}`;
}

function openTelegram(url) {
  if (tg && tg.openTelegramLink) tg.openTelegramLink(url);
  else window.open(url, "_blank");
}

// Ссылка из настроек сервера: адрес Telegram открывает сам Telegram, остальное — браузер.
function openLink(url) {
  // Свои страницы (`/legal/…`) приходят путём: адрес туннеля знает только сам WebView.
  if (url && url.startsWith("/")) url = new URL(url, location.href).href;
  if (/^https:\/\/t\.me\//i.test(url)) openTelegram(url);
  else if (tg && tg.openLink) tg.openLink(url);
  else window.open(url, "_blank");
}

// ------------------------------------------------------------------ тема

const THEME_KEY = "reel-theme";
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  paintTelegram();
  renderThemeSeg();
}
// Шапка и фон Telegram — цвета фона приложения: у темы и у праздника он свой.
function paintTelegram() {
  const bg = getComputedStyle(document.documentElement).getPropertyValue("--bg").trim();
  if (!tg) return;
  try { tg.setHeaderColor(bg); tg.setBackgroundColor(bg); tg.setBottomBarColor && tg.setBottomBarColor(bg); } catch (_) { /* старый клиент */ }
}
function setTheme(theme) {
  try { localStorage.setItem(THEME_KEY, theme); } catch (_) { /* не критично */ }
  applyTheme(theme);
  haptic();
}
function initTheme() {
  let saved = null;
  try { saved = localStorage.getItem(THEME_KEY); } catch (_) { /* приватный режим */ }
  // Тёмная — основа: приложение про видео, и так его рисует образец. Светлая —
  // если человек выбрал её сам или так настроен его Telegram.
  const initial = saved || (tg && tg.colorScheme === "light" ? "light" : "dark");
  applyTheme(initial);
  for (const btn of $$("[data-theme-toggle]")) {
    btn.addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  }
}
function renderThemeSeg() {
  const box = $("#theme-seg");
  if (!box) return;
  const now = document.documentElement.dataset.theme;
  box.replaceChildren(...[["light", "sun"], ["dark", "moon"]].map(([key, ico]) =>
    el("button", {
      type: "button", class: key === now ? "is-active" : "", "aria-label": key,
      "aria-pressed": key === now ? "true" : "false",
      onclick: () => setTheme(key),
    }, [icon(ico, 16)])));
}

// ------------------------------------------------------------------ новогодний режим

// Украшение поверх темы: снег, гирлянда под шапкой, красные главные кнопки.
// Предлагается в декабре и январе по часам телефона, включается самим
// человеком и помнится на устройстве. Весной включённый режим гаснет сам.
const SEASON_KEY = "reel-season";
function inSeason(date = new Date()) {
  const month = date.getMonth();
  return month === 11 || month === 0;
}
function seasonWanted(saved, date = new Date()) {
  return inSeason(date) && saved === "on";
}
// Снежинки: место, размер и скорость случайны, задержка отрицательная — снег
// уже идёт с первого кадра, а не начинает падать все разом с верха.
function snowflakes(count, random) {
  return Array.from({ length: count }, () => {
    const dur = 7 + random() * 11;
    return {
      left: Math.round(random() * 1000) / 10,
      size: 3 + Math.round(random() * 9),
      dur: Math.round(dur * 10) / 10,
      delay: -Math.round(random() * dur * 10) / 10,
      alpha: Math.round((0.3 + random() * 0.7) * 100) / 100,
      drift: Math.round((random() * 2 - 1) * 24),
    };
  });
}
// Лампочка — на каждом изгибе провода, изгиб около 44 px.
function garlandBulbs(width) {
  return Math.max(4, Math.round(width / 44));
}
function fillSnow() {
  const box = $("#snow");
  if (!box || box.childElementCount) return;
  box.replaceChildren(...snowflakes(28, Math.random).map((f) => {
    const flake = el("i");
    // --p — где снежинка была бы сейчас: по нему её ставит неподвижный снег
    // (без анимации, prefers-reduced-motion).
    const at = Math.round((-f.delay / f.dur) * 1000) / 10;
    flake.style.cssText = `--x:${f.left}%;--s:${f.size}px;--d:${f.dur}s;--w:${f.delay}s;--a:${f.alpha};--drift:${f.drift}px;--p:${at}%`;
    return flake;
  }));
}
function fillGarland() {
  const box = $("#garland");
  if (!box) return;
  const n = garlandBulbs(box.clientWidth || window.innerWidth);
  if (box.childElementCount === n) return;
  box.style.setProperty("--n", n);
  box.replaceChildren(...Array.from({ length: n }, (_, i) => {
    const bulb = el("i");
    bulb.style.setProperty("--i", i);
    return bulb;
  }));
}
function applySeason(on) {
  const root = document.documentElement;
  if (on) root.dataset.season = "ny";
  else delete root.dataset.season;
  if (on) { fillSnow(); fillGarland(); }
  const sw = $("#season-switch");
  if (sw) sw.checked = on;
  paintTelegram();
}
function setSeason(on) {
  try { localStorage.setItem(SEASON_KEY, on ? "on" : "off"); } catch (_) { /* не критично */ }
  applySeason(on);
  haptic();
}
function initSeason() {
  const available = inSeason();
  const row = $("#season-row");
  if (row) row.hidden = !available;
  if (!available) return;
  let saved = null;
  try { saved = localStorage.getItem(SEASON_KEY); } catch (_) { /* приватный режим */ }
  applySeason(seasonWanted(saved));
  const sw = $("#season-switch");
  if (sw) sw.addEventListener("change", () => setSeason(sw.checked));
  window.addEventListener("resize", () => {
    if (document.documentElement.dataset.season) fillGarland();
  });
}

// ------------------------------------------------------------------ превью субтитров

// Шрифты превью объявляются по списку из /api/bootstrap: их несколько, и
// зашитый в css один означал бы, что чип выбора показывает чужой шрифт.
// Диапазон весов — тот же, что в рендере и в линейке замеров: один файл
// закрывает весь диапазон, и браузер не синтезирует жирность.
function declareFonts() {
  const faces = new Map();
  for (const p of state.boot.presets || []) {
    if (p.font_file && p.font) faces.set(p.font_file, p.font);
    // Второй шрифт темы — им набрано выделенное слово.
    if (p.accent_font) faces.set(p.accent_font.file, p.accent_font.family);
  }
  // На каждое семейство ДВА объявления с одним именем и разными наборами
  // символов. Браузер выбирает файл по тому, что реально на экране:
  //
  //   лента («Аа» и латинские названия тем) → урезанный файл, 8-19 КБ;
  //   превью (русская фраза)                → полный, и только для выбранного.
  //
  // Это снимает главную причину, по которой лента выглядела одинаковой:
  // восемнадцать полных файлов — 1406 КБ в gzip и 25 секунд по туннелю
  // (замер), и всё это время образцы рисуются одним системным шрифтом.
  // Восемнадцать урезанных весят 280 КБ на всех.
  //
  // Урезанный объявлен ВТОРЫМ: при пересечении наборов побеждает последний,
  // и буквы ленты берутся из маленького файла, а не из полного.
  const range = state.boot.font_ui_range;
  const css = [...faces].flatMap(([file, family]) => {
    const face = (src, extra) => `@font-face{font-family:"${family}";` +
      `src:url("${src}") format("truetype");font-weight:1 1000;font-display:swap;${extra}}`;
    const full = face(`/fonts/${file}`, "");
    return range ? [full, face(`/fonts/ui/${file}`, `unicode-range:${range};`)] : [full];
  }).join("\n");
  const tag = document.getElementById("font-faces") || el("style", { id: "font-faces" });
  tag.textContent = css;
  if (!tag.parentNode) document.head.appendChild(tag);

  // Просим файлы СРАЗУ, не дожидаясь, пока их потребует текст на экране.
  //
  // `@font-face` грузится лениво: пока лента выбора не нарисована, ни один
  // файл не запрошен. А рисуется она на шаге 2 — и первые секунды все
  // восемнадцать образцов показываются одним системным шрифтом, то есть
  // выглядят одинаково (замерено: ширина «Аа» у всех 25.2 px, через две
  // секунды — от 20.7 до 37.4). Здесь же загрузка начинается на первом
  // экране и идёт, пока человек выбирает видео.
  //
  if (!document.fonts) return;
  if (range) {
    // Просим ПОИМЕННО урезанные начертания, а не семейства.
    //
    // `document.fonts.load("21px \"X\"")` грузит ВСЕ подходящие начертания
    // семейства, а полное подходит к любому тексту — замерено: скачивались и
    // 17 урезанных, и 17 полных, то есть 3.2 МБ вместо 280 КБ, вдвое хуже,
    // чем было. Поэтому идём по самим объявлениям и будим только те, у
    // которых задан диапазон: полные браузер дотянет сам, когда превью
    // наберёт русскую фразу, и только для выбранного шрифта.
    for (const face of document.fonts) {
      if (face.unicodeRange && face.unicodeRange !== "U+0-10FFFF" && face.status === "unloaded") {
        face.load().catch(() => { /* нет файла — останется запасной */ });
      }
    }
    return;
  }
  // Сервер урезанных начертаний не отдаёт (старее приложения — так бывает,
  // когда статика уехала, а Python ещё нет). Тогда будим полные: ждать их
  // по-прежнему долго, но лента хотя бы не стоит одинаковой, пока человек
  // выбирает видео.
  //
  // Эта ветка не запасная вежливость, а починка: пока условие стояло на
  // `range`, при старом сервере не грузилось НИЧЕГО, и ранняя загрузка —
  // уже выложенная — в бою не работала.
  for (const family of new Set(faces.values())) {
    document.fonts.load(`21px "${family}"`).catch(() => { /* нет файла — останется запасной */ });
  }
}

function activePreset() {
  return (state.boot.presets || []).find((x) => x.name === state.preset) || null;
}

function activeThemeFamily() {
  const p = activePreset();
  return (p && p.font) || "Montserrat ExtraBold";
}


// Цвет выделения: выбранный, а иначе — задуманный темой.
function activeAccent() {
  const chosen = (state.boot.accents || []).find((a) => a.key === state.accent);
  const p = activePreset();
  return (chosen && chosen.color) || (p ? p.colors.accent : "#F3D28F");
}

// Предпросмотр берёт первый клип с устройства, не ждёт фоновой загрузки.
// Текст демонстрационный. Если WebView не знает кодек, остаётся SVG-демо.
function mountPreviewSource() {
  const source = $("#preview-source");
  if (source.children.length || !ready()) return;
  const still = state.clips[0]?.thumb;
  if (still) $(".design__stage").style.setProperty("--still", `url("${still}")`);
  const files = state.layout === "split" ? [state.topFile, state.file] : [state.file];
  if (files.some(f => f.remoteOnly)) return;
  for (const file of files) {
    const video = el("video", { playsinline: true, loop: true, preload: "auto" });
    video.muted = true;
    video.onloadeddata = () => {
      if ([...source.children].every((v) => v.readyState >= 2)) $("#preview").classList.add("has-source");
    };
    video.onerror = unmountPreviewSource;
    video.src = URL.createObjectURL(file);
    source.append(video);
  }
}

function unmountPreviewSource() {
  $(".design__stage").style.removeProperty("--still");
  $("#preview").classList.remove("has-source");
  for (const video of $$("#preview-source video")) {
    video.onloadeddata = video.onerror = null;
    video.pause();
    URL.revokeObjectURL(video.src);
    video.removeAttribute("src");
    video.load();
    video.remove();
  }
}

function expandPreview(expanded) {
  $(".design").classList.toggle("is-expanded", expanded);
  const btn = $("#preview-expand");
  btn.setAttribute("aria-expanded", String(expanded));
  btn.setAttribute("aria-label", tr(expanded ? "design.collapse" : "design.expand"));
  btn.replaceChildren(icon(expanded ? "close" : "expand"));
}

const preview = {
  timer: null,
  paused: !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches,
  step: 6,
  script() {
    const title = (activePreset() || {}).title || "Glass";
    const [a1, a2, big1, a3, a4] = tr("preview.s1");
    const [b1, b2, big2] = tr("preview.s2");
    const [c1, c2, big3, c3] = tr("preview.s3");
    return [
      { small: [a1, a2], big: big1, after: [a3, a4, title] },
      { small: [b1, b2], big: big2, after: [] },
      { small: [c1, c2], big: big3, after: [c3] },
    ];
  },
  // Кегль превью — не вкус, а пересчёт: пиксели кадра 1920 в пиксели карточки.
  // Поэтому мелкая тема (Widescreen, 46 px) здесь и выглядит мелкой, а крупная
  // (Heavyweight, 109) занимает полкадра — как и будет в ролике.
  //
  size(p) {
    const k = ($("#preview").clientHeight || 620) / 1920;
    return { k, base: p.size * k };
  },
  place(box, p, k) {
    box.style.top = "auto";
    box.style.bottom = "auto";
    box.style.transform = "none";
    if (p.position === "bottom") box.style.bottom = `${Math.round(p.margin * k)}px`;
    else if (p.position === "top") box.style.top = `${Math.round(p.margin * k)}px`;
    else { box.style.top = "50%"; box.style.transform = "translateY(-50%)"; }
  },
  render() {
    const box = $("#preview-caption");
    const p = activePreset();
    if (!p) return;
    const accent = activeAccent();
    const tx = (w) => (p.uppercase ? w.toUpperCase() : w);
    const scenes = this.script();
    const scene = scenes[Math.floor(this.step / 10) % scenes.length];
    const shown = this.step % 10; // 0..9: слова загораются по одному, потом блок гаснет
    const { k, base } = this.size(p);

    this.fx(Math.floor(this.step / 10) % scenes.length, shown, accent);
    box.replaceChildren();
    box.style.color = p.colors.text;
    box.style.fontSize = `${base}px`;
    box.style.lineHeight = p.line_height;
    box.style.letterSpacing = `${p.letter_spacing}em`;
    // Зазор между словами — число темы (пробел шрифта + разрядка + поправка),
    // то же, которым ролик раскладывает строку.
    if (typeof p.word_gap === "number") box.style.setProperty("--word-gap", `${p.word_gap}em`);
    box.style.setProperty("--cap-font", `"${activeThemeFamily()}"`);
    this.place(box, p, k);
    // Движение берётся у темы, а не зашито в стили: иначе превью обещает одно,
    // а рендер делает другое — ровно так и было, пока слово в ролике включалось
    // за кадр, а здесь плавно проявлялось.
    const motion = p.motion || {};
    box.style.setProperty("--cap-in", `${motion.word_in_ms || 0}ms`);
    box.style.setProperty("--cap-rise", `${motion.word_rise_em || 0}em`);
    box.style.setProperty("--cap-blur", `${motion.word_blur_em || 0}em`);

    let i = 0;
    const word = (w, size, color, family) => {
      const on = shown >= 1 && i < shown && shown < 9;
      i += 1;
      return el("span", {
        class: `cap-word${on ? " on" : ""}`,
        text: tx(w),
        style: `font-size:${size}px${color ? `;color:${color}` : ""}` +
          // `calt` выключен так же, как в ролике (Captions.tsx): превью
          // обязано показать те же формы букв, что будут в кадре.
          (family ? `;font-family:"${family}", system-ui, sans-serif;font-feature-settings:"calt" 0` : ""),
      });
    };
    // Второй шрифт темы — у выделенного слова.
    const pair = p.accent_font || null;
    const bigSize = base * (p.accent_scale || 1) * (pair ? pair.scale || 1 : 1);
    // Плашка — та же, что у блока в кадре: цвет, непрозрачность, радиус и
    // паддинги темы. У тем, где она приходит только над светлым фоном
    // (`opacity: 0`), в превью её и нет — фон карточки тёмный.
    const plate = el("div", { class: "cap-plate" });
    const panel = p.panel || {};
    let plateX = 0;
    if (panel.enabled && panel.opacity > 0) {
      plateX = Math.round(panel.padding_x * k);
      plate.style.background = `rgba(${hexToRgb(panel.color)}, ${panel.opacity})`;
      plate.style.padding = `${Math.round(panel.padding_y * k)}px ${plateX}px`;
      plate.style.borderRadius = `${Math.round(panel.radius * k)}px`;
    }
    plate.append(el("div", { class: "cap-line" }, scene.small.map((w) => word(w, base))));
    plate.append(el("div", { class: "cap-line" }, [word(scene.big, bigSize, accent, pair && pair.family)]));
    if (scene.after.length) {
      plate.append(el("div", { class: "cap-line" }, scene.after.map((w) => word(w, base))));
    }
    box.append(plate);

    // Строка ужимается под ширину превью, как в рендере (С1): слово «СУБТИТРОВ»
    // капсом в Bold иначе вылезает за края карточки.
    //
    // Паддинг плашки вычитается ЯВНО. Раньше тут стояло
    // `plate.offsetWidth - plate.clientWidth`, но clientWidth паддинг уже
    // включает: разность даёт рамку, а её у плашки нет — то есть вычиталось
    // всегда ноль. На единственной теме с видимой плашкой (Notebook) строка,
    // которая шире её внутренней коробки, проверку проходила и вылезала
    // словами за подложку.
    const room = box.clientWidth - 2 * plateX;
    for (const line of plate.children) {
      // Ширина строки — от левого края первого слова до правого края
      // последнего. `scrollWidth` у строки по центру считает только то, что
      // вылезло ВПРАВО: левая половина перебора терялась, строка ужималась
      // вдвое меньше нужного и первой буквой уходила за край кадра.
      const first = line.firstElementChild, last = line.lastElementChild;
      const width = first ? last.getBoundingClientRect().right - first.getBoundingClientRect().left : 0;
      const over = width / room;
      if (room > 0 && over > 1) {
        for (const w of line.children) {
          const size = parseFloat(getComputedStyle(w).fontSize);
          w.style.fontSize = `${Math.floor(size / over)}px`;
        }
      }
    }
  },
  // Приёмы на демо-кадре: что включено галочками, то и видно. Сцена 1 — стикер и
  // плашка графики, сцена 2 — смена фона, сцена 3 — картинка-вставка. Это
  // обещание «примерно так», а не раскладка ролика: место и время графики в
  // настоящем ролике выбирает модель.
  fx(scene, shown, accent) {
    const root = $("#preview");
    const o = designOptions();
    const split = state.layout === "split";
    const on = (cls, yes) => root.classList.toggle(cls, !!yes);
    const mid = shown >= 2 && shown <= 8;
    root.style.setProperty("--pv-accent", accent);
    on("fx-grade", o.grade);
    on("fx-camera", o.camera);
    on("fx-sticker", !split && o.visuals && scene === 0 && mid);
    on("fx-backdrop", !split && o.visuals && o.backdrop && scene === 1 && shown >= 1 && shown <= 8);
    on("fx-card", !split && o.broll && scene === 2 && shown >= 3 && shown <= 7);
    on("fx-progress", !split && o.progress);
    on("fx-music", o.music || (initialMusicMode() === "own" && state.music.status === "ready"));
    on("fx-nocap", o.captions === false);
    const total = 30;
    $("#pv-progress-fill").style.width = `${Math.round(((this.step % total) + 1) / total * 100)}%`;
  },
  tick() {
    this.step += 1;
    this.render();
  },
  showStyle() {
    // Сразу виден цвет главного слова, даже если поставили на паузу.
    this.step = 6;
    this.render();
  },
  start() {
    clearInterval(this.timer);
    mountPreviewSource();
    for (const video of $$("#preview-source video")) {
      if (this.paused) video.pause();
      else video.play().catch(() => { /* WebView запретил автовоспроизведение */ });
    }
    $(".design__stage").classList.toggle("is-paused", this.paused);
    $("#preview-play").setAttribute("aria-label", tr(this.paused ? "preview.play" : "preview.pause"));
    if (!this.paused) this.timer = setInterval(() => this.tick(), 280);
    this.render();
  },
  stop() {
    clearInterval(this.timer);
    this.timer = null;
    $("#music-preview").pause();
    if (state.screen !== "edit" || state.step !== 2) {
      unmountPreviewSource();
      expandPreview(false);
    } else {
      for (const video of $$("#preview-source video")) video.pause();
    }
  },
  toggle() {
    this.paused = !this.paused;
    this.start();
  },
};

// Превью живёт только на втором шаге монтажа. У спрятанного `display:none`
// высота равна нулю, масштаб уходил на запасные 620, и на возврате кадр на
// четверть секунды показывал субтитр в полтора раза крупнее, с неужатыми
// строками. Заодно это 3.6 перерисовки в секунду, которые шли бы вечно.
function syncPreview() {
  if (state.screen === "edit" && state.step === 2 && !document.hidden) preview.start();
  else preview.stop();
}

// ------------------------------------------------------------------ экран «Монтаж», шаг 2

// Плитки остаются на месте при выборе и загрузке шрифтов: меняется только
// состояние, а не состав и размеры сетки. Один набор настроек у всех вкладок.
function markChoice(group, value) {
  for (const button of group.children) {
    button.setAttribute("aria-pressed", String(button.dataset.value === value));
  }
}

function renderPresets() {
  const grid = $("#preset-tabs");
  const [first, last] = tr("design.words");
  const n = state.boot.presets.length;
  const unit = currentLang() === "ru" ? plural(n, "стиль", "стиля", "стилей") : (n === 1 ? "style" : "styles");
  $("#style-count").textContent = `${n} ${unit}`;
  grid.replaceChildren(...state.boot.presets.map((p) => {
    const label = p.name === "spotlight" ? tr("design.spotlight") : p.label || p.title;
    const scale = Math.min(1.12, Math.max(.92, p.size / 76));
    const sample = el("span", {
      class: "caption-sample", "aria-hidden": "true",
      style: `--scale:${scale};font-family:"${p.font}",sans-serif;letter-spacing:${p.letter_spacing}em;color:${p.colors.text}`,
    }, [first + " ", el("b", {
      text: last, style: `font-family:"${p.accent_font?.family || p.font}",sans-serif;--default:${p.colors.accent};` +
        `--emphasis:${Math.min(1.6, (p.accent_scale || 1) * (p.accent_font?.scale || 1))}`,
    })]);
    if (p.uppercase) sample.classList.add("is-caps");
    if (p.panel?.enabled && p.panel.opacity) {
      sample.style.background = `rgba(${hexToRgb(p.panel.color)}, ${p.panel.opacity})`;
      sample.style.borderRadius = `${Math.min(12, p.panel.radius / 3)}px`;
    }
    return el("button", {
      type: "button", class: "design-tile", "data-value": p.name,
      onclick: () => {
        state.preset = p.name;
        haptic();
        syncCaptions();
        preview.showStyle();
      },
    }, [sample, el("span", { class: "caption-label", text: label }), icon("check", 16, "tile-check")]);
  }));
}

function renderAccents() {
  const colors = $("#accent-chips");
  colors.replaceChildren(...state.boot.accents.map((a) => el("button", {
    type: "button", title: a.title, "aria-label": a.title, "data-value": a.key,
    onclick: () => {
      state.accent = a.key;
      haptic();
      syncCaptions();
      preview.showStyle();
    },
  }, [el("i", { class: "color-dot", style: a.color ? `background:${a.color}` : "" },
    [icon(a.color ? "check" : "spark", 16)])])));
}

function showPalette(open) {
  $("#accent-chips").hidden = !open;
  $("#palette-toggle").setAttribute("aria-expanded", String(open));
  if (open) $("#design-scroll").scrollTop = 0;
  else if (state.mode === "manual") revealPreset();
}

function syncCaptions() {
  const off = state.options.captions === false;
  $("#style-count").hidden = off;
  const palette = $("#palette-toggle");
  const chosen = state.boot.accents.find((a) => a.key === state.accent);
  const label = chosen?.title || tr("edit.color");
  $("#accent-name").textContent = label;
  palette.setAttribute("aria-label", `${tr("edit.color")}: ${label}`);
  palette.style.setProperty("--accent", activeAccent());
  $("#accent-chips").style.setProperty("--accent", activePreset()?.colors.accent || activeAccent());
  $("#preset-tabs").style.setProperty("--override", chosen?.color || "");
  palette.hidden = $("#preset-tabs").hidden = off;
  $("#captions-off").hidden = !off;
  if (off) showPalette(false);
  markChoice($("#preset-tabs"), state.preset);
  markChoice($("#accent-chips"), state.accent);
}

function renderOptions() {
  for (const input of $$("[data-option]")) {
    input.checked = !!state.options[input.dataset.option];
    const label = tr(`opt.${input.dataset.option}`);
    input.setAttribute("aria-label", label);
    input.closest(".toggle-row").querySelector(".help").setAttribute("aria-label", label + " — " + tr("design.help"));
  }
  renderCut();
  renderLayout();
  syncMixes();
  syncCaptions();
  syncLooks();
  renderMusic();
}

// Each workflow keeps its own local styling draft. Only the media and cut choice
// are shared; chat text is never written to storage or sent with manual edits.
const wish = { turns: [], pending: null, error: "", manual: null, ai: null };
const MODE_KEY = "reelbot:setup-mode";
// «manual» — прежнее сохранённое значение ручного выбора субтитров.
const MODES = [
  ["look", "mode.look", "looks"], ["manual", "opt.captions", "captions"],
  ["effects", "mode.effects", "sliders"], ["sound", "edit.sound", "music"],
];

function loadMode() {
  try { return localStorage.getItem(MODE_KEY); } catch (_) { return null; }
}

// A set is just a shortcut for visible effect switches, never a second
// source of truth. Collapse duplicates on servers with fewer capabilities.
const EFFECT_MIXES = {
  none: [],
  calm: ["tracking", "grade"],
  motion: ["tracking", "grade", "camera", "transitions", "smooth"],
  story: ["tracking", "grade", "title", "broll", "visuals", "progress"],
};

function effectKeys() {
  return $$("#panel-effects .toggle-row:not([hidden]) [data-option]").map(input => input.dataset.option);
}

function applyMix(name) {
  for (const key of effectKeys()) {
    state.options[key] = name === "reset" ? !!state.boot.defaults[key] : EFFECT_MIXES[name].includes(key);
  }
  haptic();
  renderOptions();
  preview.showStyle();
}

function renderMixes() {
  const keys = effectKeys();
  const seen = new Set();
  const buttons = [];
  for (const [name, mix] of Object.entries(EFFECT_MIXES)) {
    const signature = keys.filter(key => mix.includes(key)).join(",");
    if (seen.has(signature)) continue;
    seen.add(signature);
    buttons.push(el("button", { type: "button", "data-mix": name, text: tr("mix." + name), onclick: () => applyMix(name) }));
  }
  $("#effect-mixes").replaceChildren(...buttons);
  syncMixes();
}

function syncMixes() {
  const keys = effectKeys();
  for (const button of $$("#effect-mixes button")) {
    const mix = EFFECT_MIXES[button.dataset.mix];
    button.setAttribute("aria-pressed", String(keys.every(key => !!state.options[key] === mix.includes(key))));
  }
  const list = keys.filter(key => state.options[key]).map(key => tr("opt." + key)).join(", ");
  $("#mix-details").textContent = list ? tr("mix.on", {list}) : tr("mix.off");
}

function applyLook(look) {
  // Снять шаблон можно, не потеряв сделанные поверх него ручные правки.
  if (!look || state.options.look === look.key) {
    state.options.look = "";
  } else {
    state.options.look = look.key;
    if (state.boot.presets.some((p) => p.name === look.preset)) state.preset = look.preset;
    if (state.boot.accents.some((a) => a.key === look.accent)) state.accent = look.accent;
    for (const [key, value] of Object.entries(look.switches || {})) {
      if (key !== "cut" && key in state.options && typeof value === "boolean") state.options[key] = value;
    }
  }
  haptic("success");
  renderOptions();
  preview.showStyle();
}

function renderLooks() {
  const list = $("#looks-list");
  const looks = state.boot.looks || [];
  list.replaceChildren(...[...looks, null].map((look) => {
    const key = look?.key || "";
    const [bg, ink] = look?.swatch || ["var(--card-2)", "var(--text)"];
    return el("button", {
      type: "button", class: "look design-tile", "data-value": key,
      style: `--poster:${bg};--ink:${ink}`,
      onclick: () => applyLook(look && {
        ...look, switches: Object.fromEntries(Object.entries(look.switches || {}).filter(([key]) => supportsOption(key))),
      }),
    }, [
      !look && icon("sliders", 19),
      el("span", { class: "look-title", text: look?.title || tr("design.custom") }),
      icon("check", 16, "tile-check"),
    ]);
  }));
  syncLooks();
}

function syncLooks() {
  const active = state.boot.looks?.find((look) => look.key === state.options.look);
  markChoice($("#looks-list"), active?.key || "");
  const switches = Object.entries(active?.switches || {});
  const limited = switches.some(([key, on]) => on && !supportsOption(key));
  const enabled = switches.filter(([key]) => state.options[key] && supportsOption(key)).map(([key]) => tr("opt." + key));
  $("#look-description").textContent = limited && enabled.length
    ? tr("mix.on", {list: enabled.join(", ")}) : active?.blurb || tr("design.hint");
}

function selectMode(mode) {
  const changed = state.mode !== mode;
  state.mode = mode;
  for (const tab of $("#mode-seg").children) {
    const on = tab.dataset.mode === mode;
    tab.setAttribute("aria-selected", String(on));
    tab.tabIndex = on ? 0 : -1;
    $(`#panel-${tab.dataset.mode}`).hidden = !on;
  }
  if (!changed) return;
  if (state.flow === "manual") rememberMode(mode);
  if (mode !== "sound") $("#music-preview").pause();
  $("#design-scroll").scrollTop = 0;
  if (mode === "manual") showPalette(false);
}

function revealPreset() {
  const area = $("#design-scroll");
  const chosen = $('#preset-tabs [aria-pressed="true"]');
  if (!chosen || !chosen.offsetHeight) return;
  const bottom = chosen.getBoundingClientRect().bottom - area.getBoundingClientRect().bottom;
  if (bottom > 0) area.scrollTop += bottom + 8;
}

function renderMode() {
  renderMixes();
  const modes = MODES.filter(([id]) => {
    if (id === "look") return state.boot.looks?.length;
    if (id === "manual") return state.boot.presets.length && supportsOption("captions");
    if (id === "sound") return !$("#music-card").hidden || $("#panel-sound .options:not([hidden])");
    if (id === "effects") return $("#panel-effects .options:not([hidden])");
    return true;
  });
  const saved = loadMode();
  const manual = state.mode || saved;
  const mode = modes.some(([id]) => id === manual) ? manual : modes[0]?.[0] || "look";
  const tablist = $("#mode-seg");
  tablist.replaceChildren(...modes.map(([id, key, symbol]) => el("button", {
    type: "button", id: `tab-${id}`, role: "tab", "data-mode": id, "aria-controls": `panel-${id}`,
    onclick: () => { haptic(); selectMode(id); },
  }, [icon(symbol, 21), el("span", { text: tr(key) })])));
  for (const panel of $$(".dscroll > [role=tabpanel]")) panel.hidden = true;
  renderLooks();
  selectMode(mode);
  selectFlow(state.flow || (saved === "ai" ? "ai" : "manual"));
}

function rememberMode(mode) {
  try { localStorage.setItem(MODE_KEY, mode); } catch (_) { /* приватный режим */ }
}

const singleOnly = new Set($$("[data-single-only] [data-option]").map(input => input.dataset.option));

function supportsOption(key) {
  if (key === "cut") return true;
  if (state.boot.switches && !state.boot.switches.includes(key)) return false;
  if (key === "backdrop" && !supportsOption("visuals")) return false;
  return state.layout !== "split" || !singleOnly.has(key);
}

function designOptions() {
  const options = initialMusicOptions();
  for (const [key, value] of Object.entries(options)) {
    if (typeof value === "boolean" && !supportsOption(key)) options[key] = false;
  }
  if (!options.visuals) options.backdrop = false;
  if (state.flow !== "ai") options.wish = "";
  return options;
}

function captureStyle() {
  return { preset: state.preset, accent: state.accent, options: { ...state.options } };
}

function restoreStyle(style) {
  state.preset = style.preset;
  state.accent = style.accent;
  state.options = { ...style.options, cut: state.options.cut };
}

function selectFlow(flow) {
  if (state.busy) return;
  const available = state.boot.wish_enabled !== false;
  const ai = available && flow === "ai";
  if (ai && !wish.manual) {
    wish.manual = captureStyle();
    if (wish.ai) restoreStyle(wish.ai);
    else state.options.look = "";
    $("#music-preview").pause();
  } else if (!ai && wish.manual) {
    wish.pending = null;
    wish.ai = captureStyle();
    restoreStyle(wish.manual);
    wish.manual = null;
  }
  state.flow = ai ? "ai" : "manual";
  if (available) rememberMode(ai ? "ai" : state.mode);
  $("#design-flow").hidden = !available;
  $("#flow-ai").setAttribute("aria-pressed", String(ai));
  $("#flow-manual").setAttribute("aria-pressed", String(!ai));
  $("#mode-seg").hidden = ai;
  $("#panel-ai").hidden = !ai;
  for (const panel of $$(".dscroll > [role=tabpanel]")) panel.hidden = ai || panel.id !== "panel-" + state.mode;
  $("#design-scroll").scrollTop = 0;
  renderOptions();
  renderWish();
  preview.showStyle();
}

function resetWish() {
  if (wish.manual) {
    restoreStyle(wish.manual);
    state.options.look = "";
  }
  wish.ai = wish.pending = null;
  wish.turns = [];
  wish.error = state.options.wish = $("#wish-text").value = "";
  renderWish();
}

function canStartEdit() {
  return state.flow !== "ai" || (!wish.pending && wish.turns.length > 0 && !$("#wish-text").value.trim());
}

function syncComposer() {
  const text = $("#wish-text");
  text.readOnly = !!wish.pending || state.busy;
  text.placeholder = tr(wish.turns.length ? "wish.follow" : "wish.placeholder");
  $("#wish-go").disabled = text.readOnly || !text.value.trim();
  $("#wish-reset").hidden = !(wish.turns.length || wish.pending || wish.error);
  $("#wish-reset").title = tr("wish.reset");
  const status = $("#wish-status");
  status.textContent = wish.pending ? tr("wish.busy") : wish.error;
  status.hidden = !status.textContent;
  renderCta();
}

function renderWish() {
  const intro = !wish.turns.length && !wish.pending;
  $("#wish-intro").hidden = !intro;
  if (intro) {
    const prompts = [["captions", "wish.example"], ["grade", "wish.example2"], ["music", "wish.example3"]];
    $("#wish-prompts").replaceChildren(...prompts.filter(([key]) => supportsOption(key)).map(([, label]) =>
      el("button", {type: "button", text: tr(label), onclick: () => {
        const text = $("#wish-text");
        text.value = tr(label);
        text.focus();
        wish.error = "";
        syncComposer();
      }})));
  }
  const lines = [];
  const user = text => el("p", {class: "wish-user", text});
  for (const {text, summary, unsupported} of wish.turns) {
    const parts = [];
    if (summary.length) parts.push(el("p", {}, [el("b", { text: tr("wish.got") + " " }), summary.join(", ")]));
    if (unsupported.length) parts.push(el("p", { class: "is-cant" }, [el("b", { text: tr("wish.cant") + " " }), unsupported.join(", ")]));
    if (!parts.length) parts.push(el("p", {text: tr("wish.same")}));
    lines.push(user(text), el("div", {class: "wish-reply"}, parts));
  }
  if (wish.pending) lines.push(user(wish.pending.text));
  $("#wish-result").replaceChildren(...lines);
  syncComposer();
  const log = $("#wish-history");
  log.scrollTop = intro && !wish.error ? 0 : log.scrollHeight;
}

async function applyWish() {
  if (state.flow !== "ai" || wish.pending || state.busy) return;
  if (!ready()) { setStep(1); return; }
  const text = $("#wish-text").value.trim();
  if (!text) return;
  const request = {
    text, preset: state.preset, options: designOptions(), layout: state.layout,
    conversation: true, history: wish.turns.slice(-3).map(turn => turn.text),
  };
  wish.pending = request;
  wish.error = "";
  renderWish();
  try {
    const got = await api("/api/wish", {method: "POST", body: request});
    // Returning to manual, changing media or restarting invalidates this turn.
    if (wish.pending !== request) return;
    if (!got.options || !Array.isArray(got.summary) || !Array.isArray(got.unsupported)) throw new Error(tr("wish.failed"));
    for (const [key, value] of Object.entries(got.options)) {
      if (typeof value === "boolean" && typeof state.options[key] === "boolean" && supportsOption(key)) state.options[key] = value;
    }
    state.options.wish = got.wish || "";
    if (state.boot.presets.some(p => p.name === got.preset)) state.preset = got.preset;
    if (state.boot.accents.some(a => a.key === got.accent)) state.accent = got.accent;
    wish.turns.push({text, summary: got.summary, unsupported: got.unsupported});
    $("#wish-text").value = "";
    haptic("success");
    renderOptions();
    preview.showStyle();
  } catch (e) {
    if (wish.pending !== request) return;
    haptic("warning");
    wish.error = e.message || tr("wish.failed");
  } finally {
    if (wish.pending === request) {
      wish.pending = null;
      renderWish();
    }
  }
}

// Какие переключатели видны. Сервер прислал те, что у него что-то меняют
// (`boot.switches`): галочка, которая ничего не меняет, хуже отсутствующей. А в
// «Двух видео» нет картинок по смыслу, графики, переходов и полосы прогресса —
// верхнюю половину человек показывает сам (`data-single-only` в разметке).
// Карточка, в которой не осталось ни одной строки, прячется целиком.
function renderSwitches() {
  $("#caption-toggle").hidden = !supportsOption("captions");
  for (const card of $$(".card.options")) {
    let shown = 0;
    for (const row of card.querySelectorAll(".toggle-row")) {
      const key = row.querySelector("[data-option]").dataset.option;
      row.hidden = !supportsOption(key);
      if (!row.hidden) shown += 1;
    }
    card.hidden = shown === 0;
  }
}

// Раскладка кадра — выбор из двух, как нарезка. Помнится между заходами: кто
// снимает ролики «сверху товар, снизу я», снимает их подряд.
const LAYOUT_KEY = "reelbot:layout";

function loadLayout() {
  try { return localStorage.getItem(LAYOUT_KEY) === "split" ? "split" : "single"; } catch (_) { return "single"; }
}

function renderLayout() {
  const split = state.layout === "split";
  for (const input of $$("#layout-seg input")) input.checked = input.value === state.layout;
  $("#file-input").multiple = !split;
  $("#split-hint").hidden = !split;
  $("#split-frame").classList.toggle("is-split", split);
  $("#top-dropzone").hidden = !split;
  $("#drop-empty-title").textContent = tr(split ? "split.bottom_title" : "cta.choose");
  $("#drop-role").textContent = tr("split.bottom_sub");
  $("#drop-role").hidden = !split;
  $("#drop-role-chip").hidden = !split;
  renderSwitches();
  // В «Двух видео» снизу одно видео: остальные куски откладываются (а не
  // теряются молча) и возвращаются в список, когда режим снова «На весь экран».
  if (split && state.clips.length > 1) {
    state.stashedClips = state.clips.slice(1);
    state.clips.length = 1;
    toast(tr("clips.stashed", { n: state.stashedClips.length }));
  } else if (!split && state.stashedClips && state.stashedClips.length) {
    if (state.clips.length) state.clips.push(...state.stashedClips.slice(0, maxClips() - state.clips.length));
    state.stashedClips = [];
  }
  renderClips();
  renderNext();
  renderCta();
  syncUploads();
}

// Готово ли к монтажу: в «Двух видео» нужны оба файла.
function ready() {
  return !!state.file && (state.layout !== "split" || !!state.topFile);
}

// Какое поле открыть, если файла не хватает.
function missingInput() {
  return $(!state.file ? "#file-input" : "#top-input");
}

// ------------------------------------------------------------------ экран «Монтаж», шаг 1

// Нарезка — выбор из двух, а не тумблер: на образце это режимы, и «без
// нарезки» читается как осознанный выбор, а не забытая галочка. Третьего
// режима нет, пока пайплайн его не умеет (`core.options`).
function renderCut() {
  const box = $("#cut-seg");
  const on = !!state.options.cut;
  box.replaceChildren(...[[false, "cut.off"], [true, "cut.on"]].map(([value, key]) =>
    el("button", {
      type: "button", role: "radio", class: value === on ? "is-active" : "",
      "aria-checked": value === on ? "true" : "false", text: tr(key),
      onclick: () => { state.options.cut = value; haptic(); renderCut(); },
    })));
}

function renderLimits() {
  const l = state.boot.limits;
  const sizeVaries = l.long_video_seconds && l.max_minutes * 60 > l.long_video_seconds;
  $("#drop-limits").textContent = tr(sizeVaries ? "edit.duration" : "edit.limits", {
    mb: l.max_upload_mb, min: l.min_seconds, max: l.max_minutes,
  });
}

// Поля загрузки: нижнее (говорящий, оно же единственное в обычном режиме) и
// верхнее режима «Два видео».
const SLOTS = {
  bottom: { key: "file", zone: "#dropzone", thumb: "#drop-thumb", title: "#drop-title", sub: "#drop-sub", input: "#file-input", remove: "#drop-remove" },
  top: { key: "topFile", zone: "#top-dropzone", thumb: "#top-thumb", title: "#top-title", sub: "#top-sub", input: "#top-input", remove: "#top-remove" },
};

// Сколько видео склеивается в один ролик. Число даёт сервер (`pipeline.join`).
function maxClips() {
  return (state.boot && state.boot.limits.max_clips) || 1;
}

function clipOf(file) {
  return state.clips.find((c) => c.file === file);
}

// Длина ролика считается по всем кускам вместе: сервер проверяет её так же.
function warnTotalLength() {
  const lim = state.boot.limits;
  if (!state.clips.length || state.clips.some((c) => !isFinite(c.duration))) return;
  const total = state.clips.reduce((n, c) => n + c.duration, 0);
  if (total > lim.max_minutes * 60 + 1) toast(tr("file.too_long", { max: lim.max_minutes }));
  else if (state.clips.length === 1 && total < lim.min_seconds) toast(tr("file.too_short", { min: lim.min_seconds }));
  else if (lim.long_video_seconds && total > lim.long_video_seconds &&
      wantedFiles().reduce((n, file) => n + file.size, 0) > lim.long_video_max_mb * 1024 * 1024)
    toast(tr("file.long_video_size", { min: lim.long_video_seconds / 60, mb: lim.long_video_max_mb }));
}

// Добавить видео в ролик. В «Двух видео» кусок один — новый заменяет прежний.
function addClips(files) {
  if (!files.length) return;
  if (state.layout === "split") { setFile(files[0]); return; }
  const first = !state.clips.length;
  if (!first && state.clips.length < maxClips()) resetWish();
  for (const file of files) {
    if (state.clips.length >= maxClips()) { toast(tr("clips.max", { n: maxClips() })); break; }
    const clip = { file, duration: NaN, thumb: "" };
    state.clips.push(clip);
    // Первый кусок осматривает `setFile` — он же держит поле «Двух видео».
    if (state.clips[0] === clip) continue;
    inspectVideo(file, () => state.clips.includes(clip), (d) => {
      clip.duration = d;
      renderClips();
      warnTotalLength();
    }, (dataUrl) => { clip.thumb = dataUrl; renderClips(); });
  }
  if (first) setFile(state.clips[0].file);
  else { renderClips(); renderCta(); syncUploads(); }
}

function removeClip(index) {
  resetWish();
  state.clips.splice(index, 1);
  const head = state.clips[0] ? state.clips[0].file : null;
  // Убрали первый — его место занимает следующий, и поле «Двух видео» должно
  // показывать уже его.
  if (state.file !== head) setFile(head);
  else { renderClips(); renderCta(); syncUploads(); }
}

// Список видео показан вместо поля выбора, как только выбрано хотя бы одно. В
// «Двух видео» списка нет: там два поля в рамке кадра.
function renderClips() {
  const show = state.layout !== "split" && state.clips.length > 0;
  $("#clips").hidden = !show;
  $("#dropzone").hidden = show;
  if (!show) return;
  const n = state.clips.length;
  $("#clips-title").textContent = tr("clips.title", { n });
  const known = state.clips.every((c) => isFinite(c.duration));
  const total = state.clips.reduce((sum, c) => sum + (c.duration || 0), 0);
  $("#clips-total").textContent = known ? tr("clips.total", { t: fmtDuration(total) }) : "";
  $("#clips-list").replaceChildren(...state.clips.map((clip, i) => {
    const thumb = el("span", { class: `clip__thumb${clip.thumb ? " has-image" : ""}` }, [
      icon("film", 20), el("i", { class: "clip__no", text: String(i + 1) }),
    ]);
    if (clip.thumb) thumb.style.backgroundImage = `url(${clip.thumb})`;
    const meta = [isFinite(clip.duration) ? fmtDuration(clip.duration) : "", fmtSize(clip.file.size)].filter(Boolean).join(" · ");
    return el("div", { class: "clip" }, [
      thumb,
      el("span", { class: "clip__text" }, [
        el("b", { text: clip.file.name || tr("edit.untitled") }),
        el("span", { class: "muted" }, [meta, el("i", { class: "clip__up", "data-upload": String(i) })]),
      ]),
      el("button", {
        class: "clip__remove", type: "button", "aria-label": tr("edit.remove"),
        onclick: () => { if (!state.busy) { removeClip(i); haptic(); } },
      }, [icon("close", 18)]),
    ]);
  }));
  $("#clips-add").hidden = n >= maxClips();
  onUploadProgress();
}

// Длительность читаем браузером до загрузки: слишком длинное видео лучше
// отбить сразу, а не после минуты заливки по мобильной сети. Заодно снимаем
// кадр на обложку: имя файла вроде `IMG_4821.mov` не говорит, то ли это видео.
// `alive()` — файл всё ещё выбран; `onMeta(секунды)`, `onThumb(dataURL)`.
function inspectVideo(file, alive, onMeta, onThumb) {
  if (file.remoteOnly) return;
  const url = URL.createObjectURL(file);
  const probe = document.createElement("video");
  probe.preload = "metadata";
  probe.muted = true;
  probe.playsInline = true;
  // Освобождение — один раз и в любом случае. Перемотка может завершиться
  // вообще без события (`seekable` пуст — так бывает у .mkv и .webm без
  // индекса): тогда ни `seeked`, ни `error` не придут, и видео с буфером
  // осталось бы жить до перезагрузки страницы. Сторож снимает это через три
  // секунды — обложки не будет, остальное работает.
  let freed = false;
  const done = () => {
    if (freed) return;
    freed = true;
    clearTimeout(guard);
    probe.removeAttribute("src");
    // Без load() браузер ещё дочитывает отозванный blob и сыплет ошибками в консоль.
    probe.load();
    URL.revokeObjectURL(url);
  };
  const guard = setTimeout(done, 3000);
  probe.onloadedmetadata = () => {
    const d = probe.duration;
    if (!alive()) { done(); return; }
    onMeta(d);
    try { probe.currentTime = Math.min(0.5, (isFinite(d) ? d : 1) / 2); } catch (_) { done(); }
  };
  probe.onseeked = () => {
    try {
      const side = Math.min(probe.videoWidth, probe.videoHeight);
      if (side && alive()) {
        const c = document.createElement("canvas");
        c.width = c.height = 128;
        c.getContext("2d").drawImage(
          probe, (probe.videoWidth - side) / 2, (probe.videoHeight - side) / 2, side, side, 0, 0, 128, 128,
        );
        onThumb(c.toDataURL("image/jpeg", 0.72));
      }
    } catch (_) { /* кодек не отдаёт кадр в canvas — остаётся иконка */ }
    done();
  };
  probe.onerror = done;
  probe.src = url;
}

function setFile(file, which = "bottom") {
  const slot = SLOTS[which];
  if (state[slot.key] !== file) resetWish();
  state[slot.key] = file;
  // Нижнее поле и первый кусок ролика — один и тот же файл: выбор в поле
  // заводит список заново, а сброс поля его очищает.
  if (which === "bottom") {
    if (!file) state.clips = [];
    else if (!state.clips.length || state.clips[0].file !== file) state.clips = [{ file, duration: NaN, thumb: "" }];
  }
  const zone = $(slot.zone);
  const thumb = $(slot.thumb);
  zone.classList.toggle("has-file", !!file);
  thumb.style.backgroundImage = "";
  thumb.classList.remove("has-image");
  renderNext();
  renderClips();
  syncUploads();
  if (!file) {
    $(slot.input).value = "";
    renderCta();
    return;
  }
  $(slot.title).textContent = file.name || tr("edit.untitled");
  $(slot.sub).textContent = fmtSize(file.size);
  inspectVideo(file, () => state[slot.key] === file, (d) => {
    $(slot.sub).textContent = `${fmtSize(file.size)} · ${fmtDuration(d)}`;
    // Пределы длины — у речи. Верхнему они не нужны: короткое просто раньше
    // раскроет нижнее на весь экран, длинное обрежется.
    if (which !== "bottom") return;
    const clip = clipOf(file);
    if (clip) clip.duration = d;
    renderClips();
    warnTotalLength();
  }, (dataUrl) => {
    thumb.style.backgroundImage = `url(${dataUrl})`;
    thumb.classList.add("has-image");
    const clip = which === "bottom" ? clipOf(file) : null;
    if (clip) {
      clip.thumb = dataUrl;
      if (state.step === 2 && state.screen === "edit") $(".design__stage").style.setProperty("--still", `url("${dataUrl}")`);
      renderClips();
    }
  });
  renderCta();
}

function renderNext() {
  const btn = $("#next");
  btn.classList.toggle("is-idle", !ready());
  let hint = "edit.next_idle";
  if (state.layout === "split") {
    hint = state.file ? "split.need_top" : state.topFile ? "split.need_bottom" : "split.need_both";
  }
  $("#next-sub").textContent = ready() ? "" : tr(hint);
}

function setStep(step) {
  if (step !== 2) wish.pending = null;
  state.step = step;
  for (const s of $$("[data-step]")) s.hidden = Number(s.dataset.step) !== step;
  syncDesignMode();
  window.scrollTo({ top: 0 });
  renderHeader();
  syncBackButton();
  syncPreview();
  if (step === 2) {
    $("#design-scroll").scrollTop = 0;
    renderMode();
    if (state.mode === "manual") showPalette(false);
    if (document.fonts) document.fonts.ready.then(() => preview.render());
  }
}

// Шаг оформления на телефоне занимает ровно окно: превью сверху, под ним
// вкладки, и листается только открытая вкладка. Класс на <html>, потому что
// подстраивать надо и отступ под нижней панелью у .main.
function syncDesignMode() {
  document.documentElement.classList.toggle("is-design", state.screen === "edit" && state.step === 2);
}

// Высота нижней панели нужна вёрстке шага оформления: окно минус шапка минус
// панель. Меряем, а не угадываем: у неё отступ под «чёлку», а с 720 px она
// скрыта вовсе.
function syncTabbarHeight() {
  const bar = $(".tabbar");
  if (!bar) return;
  const put = () => document.documentElement.style.setProperty("--tabbar-h", `${bar.offsetHeight}px`);
  put();
  if (window.ResizeObserver) new ResizeObserver(put).observe(bar);
  addEventListener("resize", put, { passive: true });
  syncViewHeight();
}

// Высота окна для шага оформления — меряем сами. «Стабильная» высота Telegram
// на Android застревала на половине экрана (приложение открылось шторкой, потом
// развернулось), и шаг ужимался: настройки — полоска в палец, ниже пустота.
// В оформлении даём полям и кнопкам место и при открытой клавиатуре.
function syncViewHeight() {
  const root = document.documentElement;
  const put = () => {
    const a = document.activeElement;
    if (!root.classList.contains("is-design") && a && (a.tagName === "INPUT" || a.tagName === "TEXTAREA")
        && root.style.getPropertyValue("--view-h")) return;
    const h = Math.round(window.innerHeight);
    if (h > 200) root.style.setProperty("--view-h", `${h}px`);
  };
  put();
  addEventListener("resize", put, { passive: true });
  addEventListener("focusout", () => setTimeout(put, 350));
  if (tg && tg.onEvent) try { tg.onEvent("viewportChanged", put); } catch (_) { /* старый клиент */ }
}

function initEdit() {
  $("#layout-seg").addEventListener("change", (event) => {
    if (state.busy) { renderLayout(); return; }
    resetWish();
    state.layout = event.target.value;
    try { localStorage.setItem(LAYOUT_KEY, state.layout); } catch (_) { /* не критично */ }
    haptic();
    renderLayout();
  });
  $("#preview-play").addEventListener("click", () => { preview.toggle(); haptic(); });
  $("#preview-expand").addEventListener("click", () => expandPreview(!$(".design").classList.contains("is-expanded")));
  $("#palette-toggle").addEventListener("click", () => showPalette($("#accent-chips").hidden));
  $("#mode-seg").addEventListener("keydown", (event) => {
    const tabs = [...event.currentTarget.children];
    const at = tabs.indexOf(event.target);
    const index = { ArrowLeft: at - 1, ArrowRight: at + 1, Home: 0, End: tabs.length - 1 }[event.key];
    if (index == null) return;
    event.preventDefault();
    const tab = tabs[(index + tabs.length) % tabs.length];
    tab.focus();
    tab.click();
  });
  $("#requirements").addEventListener("click", () => {
    const l = state.boot.limits;
    const split = state.layout === "split";
    const requirements = [
      tr("req.speaker"),
      tr(split ? "req.split" : "req.duration", { min: l.min_seconds, max: l.max_minutes }),
      tr("req.size", { mb: l.max_upload_mb }),
      l.long_video_seconds && l.max_minutes * 60 > l.long_video_seconds
        ? tr("req.long_video", { min: l.long_video_seconds / 60, mb: l.long_video_max_mb }) : "",
      tr("req.orientation"),
      !split && maxClips() > 1 ? tr("req.clips", { n: maxClips() }) : "",
    ].filter(Boolean);
    openSheet(tr("req.title"), el("ul", { class: "requirements-list" },
      requirements.map((text) => el("li", { text }))));
  });

  for (const [which, slot] of Object.entries(SLOTS)) {
    const input = $(slot.input);
    input.addEventListener("change", () => {
      const files = Array.from(input.files || []);
      if (which !== "bottom") { setFile(files[0] || null, which); return; }
      // Нижнее поле принимает несколько видео разом и добавляет к уже
      // выбранным. Отмена выбора ничего не сбрасывает: убирают видео крестиком.
      // Значение чистим, чтобы тот же файл можно было выбрать снова.
      if (files.length && !state.busy) addClips(files);
      input.value = "";
    });
    const zone = $(slot.zone);
    $(slot.remove).addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        ev.currentTarget.click();
      }
    });
    zone.addEventListener("click", (ev) => {
      if (state[slot.key] && ev.target.closest(slot.remove)) {
        ev.preventDefault();
        if (!state.busy) { setFile(null, which); haptic(); }
      } else if (state.busy) {
        ev.preventDefault();
      }
    });
    zone.addEventListener("dragover", (ev) => { ev.preventDefault(); zone.classList.add("is-over"); });
    zone.addEventListener("dragleave", () => zone.classList.remove("is-over"));
    zone.addEventListener("drop", (ev) => {
      ev.preventDefault();
      zone.classList.remove("is-over");
      const dropped = Array.from(ev.dataTransfer.files || []);
      if (!dropped.length || state.busy) return;
      if (which === "bottom") addClips(dropped);
      else setFile(dropped[0], which);
    });
  }

  // «Добавить ещё видео»: тот же выбор файлов, что у поля, плюс перетаскивание.
  const add = $("#clips-add");
  add.addEventListener("click", () => { if (!state.busy) { haptic(); $("#file-input").click(); } });
  add.addEventListener("dragover", (ev) => { ev.preventDefault(); add.classList.add("is-over"); });
  add.addEventListener("dragleave", () => add.classList.remove("is-over"));
  add.addEventListener("drop", (ev) => {
    ev.preventDefault();
    add.classList.remove("is-over");
    const dropped = Array.from(ev.dataTransfer.files || []);
    if (dropped.length && !state.busy) addClips(dropped);
  });

  for (const box of $$("[data-option]")) {
    const row = box.closest(".toggle-row");
    row.addEventListener("click", (event) => {
      if (!event.target.closest("button, label")) box.click();
    });
    box.addEventListener("change", () => {
      const key = box.dataset.option;
      state.options[key] = box.checked;
      if (key === "backdrop" && box.checked) state.options.visuals = true;
      if (key === "visuals" && !box.checked) state.options.backdrop = false;
      if (key === "backdrop" || key === "visuals") {
        for (const input of $$('[data-option="backdrop"], [data-option="visuals"]')) {
          input.checked = state.options[input.dataset.option];
        }
      }
      syncMixes();
      haptic();
      if (box.dataset.option === "captions") {
        syncCaptions();
        if (box.checked) {
          revealPreset();
          preview.showStyle();
          return;
        }
      }
      preview.render();
    });
  }
  $("#mix-reset").addEventListener("click", () => applyMix("reset"));
  $("#flow-ai").addEventListener("click", () => selectFlow("ai"));
  $("#flow-manual").addEventListener("click", () => selectFlow("manual"));
  $("#wish-go").addEventListener("click", applyWish);
  $("#wish-reset").addEventListener("click", () => {
    if (state.busy) return;
    resetWish();
    renderOptions();
    preview.showStyle();
    $("#wish-text").focus();
  });
  $("#wish-text").addEventListener("input", () => {
    wish.error = "";
    syncComposer();
  });
  $("#wish-text").addEventListener("keydown", event => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && (event.ctrlKey || event.metaKey)) {
      event.preventDefault();
      applyWish();
    }
  });
  for (const btn of $$("[data-help]")) {
    btn.addEventListener("click", () => popup(...tr(`help.${btn.dataset.help}`)));
  }
  $("#next").addEventListener("click", () => {
    if (!ready()) { haptic("warning"); missingInput().click(); return; }
    haptic();
    setStep(2);
  });
  $("#cta").addEventListener("click", onCta);
  initMusic();
}

// ------------------------------------------------------------------ фоновая музыка

function mmss(seconds) {
  const s = Math.round(seconds || 0);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function normalizedMusicVolume(value) {
  return Number.isFinite(value) ? Math.max(0, Math.min(100, Math.round(value))) : 20;
}

function initialMusicMode() {
  return state.music.own && state.flow !== "ai" ? "own" : state.options.music ? "auto" : "off";
}

function initialMusicOptions() {
  return { ...state.options, music: initialMusicMode() === "auto", music_volume: normalizedMusicVolume(state.options.music_volume), accent: state.accent };
}

function musicReadyToStart() {
  return initialMusicMode() !== "own" || (state.music.status === "ready" && !!state.music.id);
}

function isDirectAudioUrl(raw) {
  try {
    const u = new URL(raw);
    return u.protocol === "https:" && !!u.hostname && !u.username && !u.password;
  } catch (_) { return false; }
}

function renderMusic() {
  const m = state.music;
  if (initialMusicMode() === "own") state.options.music = false;
  const card = $("#music-card");
  if (!card) return;
  const mode = initialMusicMode();
  const locked = state.busy;
  const input = $("#music-input");
  const autoAvailable = !state.boot?.switches || state.boot.switches.includes("music");
  const ownAvailable = state.boot?.music_upload !== false;
  card.hidden = !autoAvailable && !ownAvailable;
  for (const button of $$("[data-music-mode]")) {
    const active = button.dataset.musicMode === mode;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", String(active));
    button.hidden = (button.dataset.musicMode === "auto" && !autoAvailable)
      || (button.dataset.musicMode === "own" && !ownAvailable);
    button.disabled = locked || button.hidden;
  }
  card.dataset.state = m.status;
  $("#music-own-fields").hidden = mode !== "own";
  $("#music-volume-box").hidden = mode === "off";
  const volume = normalizedMusicVolume(state.options.music_volume);
  $("#music-volume").value = String(volume);
  $("#music-volume-value").textContent = `${volume}%`;
  $("#music-volume").disabled = locked;
  $("#music-file-pick").disabled = locked;
  $("#music-clear").hidden = m.status === "empty" && !input.value;
  $("#music-clear").disabled = locked;
  input.disabled = locked;
  $("#music-paste").disabled = locked;
  $("#music-rights").disabled = locked;
  $("#music-check").disabled = locked || !$("#music-rights").checked || !isDirectAudioUrl(input.value.trim()) || m.status === "checking";
  $("#music-status-text").textContent = {
    empty: tr("music.hint"),
    checking: tr("music.checking"),
    ready: m.duration == null ? tr("music.custom_ready") : tr("music.ready", { t: mmss(m.duration) }),
    error: m.error || "",
  }[m.status];
  const player = $("#music-preview");
  player.hidden = mode !== "own" || m.status !== "ready" || !m.preview;
  if (player.hidden) {
    player.pause();
    if (player.hasAttribute("src")) { player.removeAttribute("src"); player.load(); }
  } else if (player.getAttribute("src") !== m.preview) player.src = m.preview;
  try { player.volume = volume / 100; } catch (_) { /* iOS limits media playback volume */ }
  if (state.boot) renderCta();
}

function clearMusic({ preserveMode = false } = {}) {
  const own = preserveMode && state.music.own;
  state.music = { own, status: "empty", id: null, duration: null, error: null, seq: state.music.seq + 1, url: "", preview: null };
  $("#music-input").value = "";
  $("#music-file").value = "";
  $("#music-rights").checked = false;
  renderMusic();
}

function chooseMusic(mode) {
  if (state.busy || (mode === "own" && state.boot?.music_upload === false)) return;
  if (mode !== initialMusicMode()) {
    state.options.music = mode === "auto";
    // Switching away from custom invalidates pending responses as well.
    if (mode !== "own") clearMusic();
    else state.music.own = true;
  }
  renderMusic();
  preview.render();
  haptic();
}

async function loadOwnMusic(path, request, source = "") {
  if (state.busy || initialMusicMode() !== "own") return;
  const seq = state.music.seq + 1;
  state.music = { own: true, status: "checking", id: null, duration: null, error: null, seq, url: source, preview: null };
  renderMusic();
  try {
    const res = await api(path, request);
    if (state.music.seq !== seq) return;
    if (!res.music_id) throw new Error(tr("music.need_track"));
    state.music = { ...state.music, status: "ready", id: res.music_id, duration: res.duration, preview: res.url || null };
    haptic("success");
  } catch (e) {
    if (state.music.seq !== seq) return;
    state.music = { ...state.music, status: "error", error: e.message };
    haptic("error");
  }
  renderMusic();
  videoDraft.save();
}

async function checkMusic(raw) {
  const url = (raw || "").trim();
  if (!$("#music-rights").checked) { popup(tr("err.title"), tr("music.need_rights")); return; }
  if (!isDirectAudioUrl(url)) { popup(tr("err.title"), tr("music.need_https")); return; }
  await loadOwnMusic("/api/music", { method: "POST", body: { url, rights_confirmed: true } }, url);
}

function initMusic() {
  const input = $("#music-input");
  for (const button of $$("[data-music-mode]")) button.addEventListener("click", () => chooseMusic(button.dataset.musicMode));
  $("#music-volume").addEventListener("input", (ev) => {
    state.options.music_volume = normalizedMusicVolume(Number(ev.target.value));
    $("#music-volume-value").textContent = `${state.options.music_volume}%`;
    try { $("#music-preview").volume = state.options.music_volume / 100; } catch (_) {}
  });
  input.addEventListener("input", () => {
    // A changed link cannot reuse the previous confirmation or music id.
    const seq = state.music.seq + 1;
    state.music = { own: true, status: "empty", id: null, duration: null, error: null, seq, url: "", preview: null };
    $("#music-rights").checked = false;
    renderMusic();
  });
  $("#music-rights").addEventListener("change", () => {
    if (!$("#music-rights").checked && state.music.url) {
      state.music = { ...state.music, seq: state.music.seq + 1, status: "empty", id: null, url: "", preview: null };
    }
    renderMusic();
  });
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); input.blur(); } });
  $("#music-paste").addEventListener("click", async () => {
    haptic();
    try {
      const text = await navigator.clipboard.readText();
      if (text) { input.value = text.trim(); input.dispatchEvent(new Event("input")); return; }
    } catch (_) { /* Telegram WebView often restricts the clipboard */ }
    input.focus();
  });
  $("#music-check").addEventListener("click", () => checkMusic(input.value));
  $("#music-file-pick").addEventListener("click", () => { if (!state.busy) $("#music-file").click(); });
  $("#music-file").addEventListener("change", () => {
    const file = $("#music-file").files?.[0];
    $("#music-file").value = "";
    if (!file) return;
    input.value = "";
    $("#music-rights").checked = false;
    void loadOwnMusic("/api/music-upload", { method: "POST", body: file, raw: true });
  });
  $("#music-clear").addEventListener("click", () => { haptic(); clearMusic({ preserveMode: true }); });
  renderMusic();
}

// `free` в bootstrap отражает общий режим, а не роль пользователя.
function pays() {
  return !state.boot?.free;
}

function renderCta(progressText, share) {
  const btn = $("#cta");
  const u = state.boot && state.boot.user;
  const title = $("#cta-title");
  const sub = $("#cta-sub");
  $("#cta-fill").style.width = share ? `${Math.round(share * 100)}%` : "0";
  if (!u) return;
  // Пока идёт загрузка или проверка, кнопку ведёт только она: опрос баланса
  // (loadJobs → renderBalance) сбрасывал «Загрузка N%» в обычный вид.
  if (!progressText && state.busy) return;
  if (progressText) {
    title.textContent = progressText;
    sub.textContent = tr("cta.keep_open");
    btn.disabled = true;
    return;
  }
  btn.disabled = !canStartEdit();
  if (pays() && u.balance < videoCost()) {
    title.textContent = tr("cta.topup");
    sub.textContent = tr("cta.missing", { n: tokensText(videoCost() - u.balance) });
  } else {
    // Пока файла нет, нажатие открывает выбор файла, а не запускает монтаж —
    // так кнопка и должна называться.
    title.textContent = tr(ready() ? "cta.edit" : "cta.choose");
    sub.textContent = !ready()
      ? tr(state.layout === "split" ? "split.need_both" : "cta.pick")
      : (pays() ? tr("cta.charge", { c: tokensText(videoCost()) }) : tr("cta.ready"));
    // Видео ещё едет на сервер в фоне — пусть это будет видно и здесь.
    const jobs = ready() ? wantedFiles().map((f) => uploads.get(f)).filter(Boolean) : [];
    const share = jobs.length ? uploadShare() : 1;
    if (jobs.some(j => j.error?.status === 410)) sub.textContent = tr("draft.missing");
    else if (jobs.some((j) => j.error)) sub.textContent = `${tr("up.retry")} · ${sub.textContent}`;
    else if (share < 1) sub.textContent = `${tr("up.progress", { p: Math.floor(share * 100) })} · ${sub.textContent}`;
    if (ready() && !musicReadyToStart()) {
      sub.textContent = tr(state.music.status === "checking" ? "music.pending" : "music.need_track");
    }
  }
}

async function onCta() {
  if (state.busy || !canStartEdit()) return;
  const u = state.boot.user;
  if (pays() && u.balance < videoCost()) { go("tariffs"); return; }
  if (!ready()) { haptic("warning"); missingInput().click(); return; }
  if (!musicReadyToStart()) {
    selectMode("sound");
    haptic("warning");
    popup(tr("err.title"), tr(state.music.status === "checking" ? "music.pending" : "music.need_track"));
    return;
  }
  state.busy = true;
  $(".design__controls").inert = true;
  renderMusic();
  guardClosing(true);
  try {
    const res = await uploadAndStart();
    const job = res.job;
    haptic("success");
    state.stashedClips = [];
    setFile(null);
    setFile(null, "top");
    clearMusic();
    state.options.cut = state.boot.defaults.cut;
    renderCut();
    setStep(1);
    state.jobs = [job, ...state.jobs.filter((j) => j.id !== job.id)];
    state.jobsLoaded = true;
    state.jobsFilter = "reels";
    renderActivity();
    go("videos", { replace: true });
    const accepted = tr("toast.queued");
    toast(res.music_dropped ? accepted + " " + tr("music.dropped") : accepted);
  } catch (e) {
    haptic("error");
    if (e.status === 402) { await refreshBoot(); go("tariffs"); }
    popup(tr("err.title"), e.message || tr("upload.lost"));
    // Сервер стёр принятые файлы. Файл с изъяном (не видео, не та длина) —
    // ждём, пока его заменят; в остальном (баланс, сеть, очередь) заливаем
    // заново в фоне, чтобы следующее нажатие не ждало всей загрузки.
    if (![400, 413, 415, 422].includes(e.status)) syncUploads();
  } finally {
    state.busy = false;
    videoDraft.submitting(false);
    $(".design__controls").inert = false;
    guardClosing(false);
    syncComposer();
    renderMusic();
    renderCta();
  }
}

// Telegram can destroy the entire WebView, not just suspend it. Keep a small
// synchronous manifest; copy each File only once, never on progress/style changes.
// No initData, chat text, media URLs or payment data in either store.
const videoDraft = (() => {
  const ttl = 45 * 60 * 1000; // server UPLOAD_LEASE
  const refs = new Map();
  let key, db, enabled = false, warned = false, submitting = false;

  function storage() {
    if (!db) db = new Promise((resolve, reject) => {
      const open = indexedDB.open("cliply-video-drafts", 1);
      open.onupgradeneeded = () => open.result.createObjectStore("files");
      open.onsuccess = () => resolve(open.result);
      open.onerror = () => reject(open.error);
      open.onblocked = () => reject(new Error("Draft storage blocked"));
    });
    return db;
  }

  async function fileStore(method, id, file) {
    const database = await storage();
    return new Promise((resolve, reject) => {
      const tx = database.transaction("files", method === "get" ? "readonly" : "readwrite");
      const store = tx.objectStore("files");
      const request = method === "put" ? store.put(file, id) : store[method](id);
      tx.oncomplete = () => resolve(request.result);
      tx.onabort = () => reject(tx.error);
    });
  }

  function warn(message) {
    if (!warned) toast(tr(message));
    warned = true;
  }

  function remove(id) {
    fileStore("delete", id).catch(() => {});
  }

  function describe(file) {
    if (!file) return null;
    if (!refs.has(file)) {
      const id = key + ":" + crypto.getRandomValues(new Uint32Array(4)).join("-");
      refs.set(file, {id, name: file.name, size: file.size});
    }
    const ref = refs.get(file);
    const job = uploads.get(file);
    if (job?.id) ref.upload = job.id;
    return ref;
  }

  function save() {
    if (!enabled) return;
    try {
      const clips = [...state.clips, ...(state.stashedClips || [])].map(c => c.file);
      const files = new Set([...clips, state.topFile].filter(Boolean));
      for (const [file, ref] of refs) {
        if (!files.has(file)) { remove(ref.id); refs.delete(file); }
      }
      if (!files.size) { localStorage.removeItem(key); return; }
      const added = [...files].filter(f => !refs.has(f));
      const options = {...state.options};
      delete options.wish;
      const music = state.music.own ? {id: state.music.id, duration: state.music.duration} : null;
      const draft = {
        at: Date.now(), clips: clips.map(describe), top: describe(state.topFile), submitting,
        layout: state.layout, step: state.step, mode: state.mode, flow: state.flow,
        preset: state.preset, accent: state.accent, options, music,
      };
      localStorage.setItem(key, JSON.stringify(draft));
      for (const file of added) {
        if (file.size > state.boot.limits.max_upload_mb * 1024 ** 2) continue;
        fileStore("put", refs.get(file).id, file).catch(() => {
          if (refs.has(file)) warn("draft.limited");
        });
      }
    } catch (_) { warn("draft.unavailable"); }
  }

  async function restore() {
    key = "cliply-video-v1:" + state.boot.user.id;
    const draft = JSON.parse(localStorage.getItem(key));
    if (!draft) return false;
    const items = [...draft.clips, draft.top].filter(Boolean);
    if (!items.length || items.some(r => !r.id.startsWith(key + ":"))) return false;
    // A lost /finish response must not resurrect a possibly paid submission.
    if (draft.submitting || Date.now() - draft.at > ttl) {
      localStorage.removeItem(key);
      items.forEach(r => remove(r.id));
      if (draft.submitting) toast(tr("draft.check_jobs"));
      return false;
    }
    const files = await Promise.all(items.map(async ref => {
      const local = await fileStore("get", ref.id).catch(() => null);
      if (local instanceof File && local.size === ref.size) return local;
      // Quota/private WebView: a completed server upload is still usable.
      // Never fabricate a Blob, or send an empty replacement for missing bytes.
      return {name: ref.name, size: ref.size, remoteOnly: true};
    }));
    files.forEach((file, i) => refs.set(file, items[i]));
    const top = draft.top ? files.pop() : null;
    state.layout = "single";
    if (files.length) addClips(files);
    if (top) setFile(top, "top");
    state.layout = draft.layout;
    state.mode = draft.mode;
    state.flow = draft.flow;
    if (state.boot.presets.some(p => p.name === draft.preset)) state.preset = draft.preset;
    if (state.boot.accents.some(a => a.key === draft.accent)) state.accent = draft.accent;
    state.options = {...state.options, ...draft.options};
    if (draft.music && state.boot.music_upload !== false) {
      Object.assign(state.music, {id: draft.music.id, duration: draft.music.duration,
        own: true, status: draft.music.id ? "ready" : "empty"});
    }
    renderOptions();
    if (draft.step === 2 && ready()) state.step = 2;
    return true;
  }

  async function init() {
    let restored = false;
    try { restored = await restore(); } catch (_) { /* absent or unavailable storage */ }
    enabled = true;
    for (const event of ["click", "change", "input"]) {
      $('[data-screen="edit"]').addEventListener(event, save);
    }
    addEventListener("pagehide", save);
    document.addEventListener("visibilitychange", () => { if (document.hidden) save(); });
    if (restored) toast(tr("draft.restored"));
    return restored;
  }

  return {init, save, uploadId: file => refs.get(file)?.upload,
    submitting(value) { submitting = value; save(); }};
})();

// Повторить через пять секунд или сразу при возвращении в приложение.
function waitInBackground() {
  return new Promise((done) => {
    const finish = () => {
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", back);
      done();
    };
    const back = () => { if (!document.hidden) finish(); };
    const timer = setTimeout(finish, 5000);
    document.addEventListener("visibilitychange", back);
  });
}

// Telegram переспросит, пока передача не завершена: локальная копия может
// ещё записываться, а в некоторых WebView хранилище недоступно.
function guardClosing(on) {
  if (!tg) return;
  try {
    if (on) tg.enableClosingConfirmation && tg.enableClosingConfirmation();
    else tg.disableClosingConfirmation && tg.disableClosingConfirmation();
  } catch (_) { /* старый клиент */ }
}

// Кусок — через XHR, а не fetch: у fetch нет прогресса отправки, и полоса
// стояла на «0%», пока не уйдут целые 8 МБ (на мобильной сети — десятки секунд).
function putChunk(path, blob, onSent, job) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("PUT", path);
    x.setRequestHeader("Authorization", `tma ${initData || ""}`);
    // Зависшая часть блокирует всё окно. Ограничиваем простой, а не время
    // передачи: на медленном канале один кусок может ехать дольше минуты.
    let idle;
    const watch = () => {
      clearTimeout(idle);
      idle = setTimeout(() => x.abort(), 60000);
    };
    job.xhrs = job.xhrs || new Set();
    job.xhrs.add(x);
    x.onloadend = () => { clearTimeout(idle); job.xhrs.delete(x); };
    x.upload.onprogress = (ev) => { watch(); onSent(ev.loaded); };
    x.onload = () => {
      let data = {};
      try { data = JSON.parse(x.responseText || "{}"); } catch (_) { /* пустой ответ */ }
      if (x.status >= 200 && x.status < 300) { resolve(data); return; }
      const err = new Error(data.error || `HTTP ${x.status}`);
      err.status = x.status;
      err.data = data;
      reject(err);
    };
    x.onerror = x.ontimeout = x.onabort = () => reject(new Error(tr("upload.lost")));
    x.send(blob);
    watch();
  });
}

// В HTTP/1 оставляем одно из шести соединений браузера свободным для API.
// В HTTP/2 и HTTP/3 запросы делят одно соединение.
function uploadStreams() {
  const protocol = performance.getEntriesByType?.("navigation")[0]?.nextHopProtocol;
  return protocol === "h2" || protocol === "h3" ? 6 : 5;
}

// Размер от сервера — потолок. Делим файл на равные части, чтобы короткий
// ролик тоже шёл параллельно, а в конце не оставался один большой кусок.
function uploadChunkBytes(size, limit, streams) {
  const lanes = Math.min(streams, Math.max(1, Math.floor(size / (1024 * 1024))));
  const rounds = Math.ceil(size / (limit * lanes));
  return Math.ceil(size / (rounds * lanes));
}

async function waitUploadRetry(job, error, failures) {
  if (job.cancelled) throw CANCELLED;
  if (error.status && error.status < 500 && ![408, 499].includes(error.status)) throw error;
  // Телефон мог приостановить сеть: пока приложение свёрнуто, попытки не считаем.
  if (document.hidden) {
    await waitInBackground();
    return 0;
  }
  if (failures >= 8) throw new Error(tr("upload.lost"));
  await new Promise((r) => setTimeout(r, Math.min(8000, 500 * 2 ** failures)));
  return failures + 1;
}

async function uploadParts(file, onBytes, job) {
  let next = job.received;
  let landed = job.received;
  let stopped = false;
  const active = new Set();
  const report = () => {
    let n = landed;
    for (const part of active) n += part.sent;
    // XHR сообщает об отправке, а не о записи на сервер. 100% — только после ответа.
    onBytes(job.received >= file.size ? file.size : Math.min(file.size - 1, n));
  };
  const send = async (part) => {
    const { at, blob } = part;
    let failures = 0;
    // Повторяем только сорванную часть. Если потерялся ответ, другой
    // запрос уже мог подтвердить её в составе непрерывного префикса.
    while (job.received < at + blob.size) {
      if (stopped || job.cancelled) throw CANCELLED;
      try {
        const res = await putChunk(`/api/uploads/${job.id}?offset=${at}&ahead=1`, blob, (n) => {
          part.sent = Math.max(part.sent, n);
          report();
        }, job);
        job.received = Math.max(job.received, res.received || 0);
        return;
      } catch (e) {
        if (stopped) throw CANCELLED;
        if (job.received >= at + blob.size) return;
        failures = await waitUploadRetry(job, e, failures);
      }
    }
  };
  report();
  try {
    for (;;) {
      // При медленной первой части не уходим за окно сервера: там следующие
      // PUT получили бы 409 уже ПОСЛЕ передачи всего тела запроса.
      while (active.size < job.streams && next < file.size && next <= job.received + job.window) {
        if (job.cancelled) throw CANCELLED;
        const blob = file.slice(next, next + job.chunk);
        const part = { at: next, blob, sent: 0 };
        next += blob.size;
        active.add(part);
        part.done = send(part).then(() => part);
      }
      if (!active.size) return;
      const done = await Promise.race(Array.from(active, (part) => part.done));
      active.delete(done);
      landed += done.blob.size;
      report();
      // Последний ответ может подтвердить и те части, чьи ответы потерялись.
      if (job.received >= file.size) return;
    }
  } finally {
    stopped = true;
    if (active.size) abortChunks(job);
  }
}

// У задания остаются номер приёма и принятые подряд байты: после обрыва
// продолжаем с того же места, а не новым приёмом с нуля.
async function uploadOne(file, onBytes, job = {}) {
  const size = file.size;
  let failures = 0;
  for (;;) {
    if (job.cancelled) throw CANCELLED;
    if (!job.id) {
      try {
        let start;
        if (job.resumeId) {
          try {
            start = await api("/api/uploads/" + encodeURIComponent(job.resumeId));
            if (start.size !== size || start.upload_id !== job.resumeId) start = null;
          } catch (e) { if (e.status !== 404) throw e; }
          job.resumeId = null;
        }
        if (file.remoteOnly && start?.received !== size) {
          throw Object.assign(new Error(tr("draft.missing")), {status:410});
        }
        if (!start) {
          if (job.fingerprint === undefined) job.fingerprint = await fileFingerprint(file);
          if (job.cancelled) throw CANCELLED;
          start = await api("/api/uploads", { method: "POST", body: { size, name: file.name, fingerprint: job.fingerprint } });
        }
        job.id = start.upload_id;
        job.onStarted?.();
        job.received = start.received || 0;
        const ahead = start.ahead_parts ?? 8; // прежний сервер не присылал размер окна
        job.streams = Math.min(uploadStreams(), ahead + 1);
        job.chunk = uploadChunkBytes(size, start.chunk_bytes, job.streams);
        job.window = ahead * job.chunk;
        failures = 0;
      } catch (e) { failures = await waitUploadRetry(job, e, failures); continue; }
    }
    if (job.received >= size) return job.id;
    const base = job.received;
    try {
      await uploadParts(file, onBytes, job);
    } catch (e) {
      if (job.cancelled) throw CANCELLED;
      if (e.status === 404) { job.id = null; job.received = 0; continue; }
      if (e.status !== 409 || typeof e.data?.received !== "number") throw e;
      job.received = e.data.received;
    }
    // Сервер потерял отложенную часть — досылаем с его смещения.
    if (job.received > base) failures = 0;
    else failures = await waitUploadRetry(job, new Error(tr("upload.lost")), failures);
  }
}

// Отпечаток файла — размер и три окна по мегабайту (начало, середина, конец):
// тот же счёт ведёт сервер (`file_fingerprint`). Не хеш целиком: телефон читал
// бы гигабайт в память. Нечем считать (старый WebView) — файл грузится как обычно.
const FINGERPRINT_WINDOW = 1024 * 1024;

async function fileFingerprint(file) {
  try {
    const size = file.size;
    const w = FINGERPRINT_WINDOW;
    const parts = [new TextEncoder().encode(`${size}:`)];
    const windows = size <= 3 * w ? [[0, size]] : [0, Math.floor(size / 2), size - w].map((at) => [at, at + w]);
    for (const [from, to] of windows) parts.push(new Uint8Array(await file.slice(from, to).arrayBuffer()));
    const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
    let at = 0;
    for (const p of parts) { all.set(p, at); at += p.length; }
    const digest = await crypto.subtle.digest("SHA-256", all);
    return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  } catch (_) {
    return null;
  }
}

function abortChunks(job) {
  for (const x of [...(job.xhrs || [])]) {
    try { x.abort(); } catch (_) { /* уже завершён */ }
  }
}

// Когда сеть вернётся (или через полминуты, если браузер не знает о сети), — ещё раз.
function whenOnline(fn) {
  if (navigator.onLine === false) addEventListener("online", () => setTimeout(fn, 800), { once: true });
  else setTimeout(fn, 30000);
}

// ---- Фоновая загрузка. Видео начинает уходить на сервер, как только его
// выбрали: пока человек выбирает стиль и цвет, байты уже едут, и к «Смонтировать»
// ждать почти нечего (так делает и Brandly). Деньги списывает только `finish`,
// так что ранняя загрузка ничего не стоит. Файлы идут по одному — первый
// догружается раньше, чем если бы все делили канал.
const CANCELLED = new Error("cancelled");
const uploads = new Map(); // File → { sent, done, error, id, promise, xhr, cancelled }
let uploadChain = Promise.resolve();
const tooBigWarned = new WeakSet();

// Какие файлы нужны ролику сейчас: нижнее и верхнее в «Двух видео», иначе все куски.
function wantedFiles() {
  return (state.layout === "split" ? [state.file, state.topFile] : state.clips.map((c) => c.file)).filter(Boolean);
}

function startUpload(file, job = { sent: 0, done: false, error: null, id: null, received: 0, xhr: null, cancelled: false }) {
  if (!uploads.has(file)) job.resumeId = videoDraft.uploadId(file);
  job.onStarted = videoDraft.save;
  uploads.set(file, job);
  job.error = null;
  job.promise = uploadChain = uploadChain.then(async () => {
    if (job.cancelled) return;
    try {
      await uploadOne(file, (n) => { job.sent = n; onUploadProgress(); }, job);
      job.sent = file.size;
      job.done = true;
      videoDraft.save();
    } catch (e) {
      if (e === CANCELLED) return;
      job.error = e;
      if (e.status === 410) toast(e.message);
      // Сорвалась по сети — пробуем сами, когда сеть вернётся, с того же байта.
      if (!e.status || e.status >= 500) whenOnline(() => { if (uploads.get(file) === job && job.error) startUpload(file, job); });
    }
    onUploadProgress();
  });
  guardClosing(true);
}

// Файл убрали из ролика: загрузка останавливается, а принятое сервер стирает
// сразу — иначе брошенные заявки съедали бы квоту открытых загрузок.
function cancelUpload(file) {
  const job = uploads.get(file);
  if (!job) return;
  uploads.delete(file);
  job.cancelled = true;
  abortChunks(job);
  job.promise.then(() => {
    if (job.id) api(`/api/uploads/${job.id}`, { method: "DELETE" }).catch(() => { /* уберёт уборщик */ });
  });
}

// Привести загрузки к выбранным файлам. Зовётся после каждого изменения выбора.
function syncUploads() {
  const want = new Set(wantedFiles());
  // Выбранное, но сейчас не нужное (верхнее видео в «Одном видео», куски,
  // отложенные на время «Двух видео») не отменяем: вернутся — не грузить заново.
  const keep = new Set([...want, state.topFile, ...(state.stashedClips || []).map((c) => c.file)]);
  for (const file of [...uploads.keys()]) if (!keep.has(file)) cancelUpload(file);
  const mb = (state.boot && state.boot.limits.max_upload_mb) || Infinity;
  for (const file of want) {
    if (uploads.has(file)) continue;
    // Больше предела сервер не примет — сказать сразу, а не после «Смонтировать».
    if (file.size > mb * 1024 * 1024) {
      if (!tooBigWarned.has(file)) { tooBigWarned.add(file); toast(tr("file.too_big", { mb })); }
      continue;
    }
    startUpload(file);
  }
  onUploadProgress();
  videoDraft.save();
}

// После `finish` (удачного или нет) сервер свои приёмы уже забрал или стёр.
function forgetUploads() {
  for (const job of uploads.values()) job.cancelled = true;
  uploads.clear();
}

function uploadShare(files = wantedFiles()) {
  const total = files.reduce((n, f) => n + f.size, 0);
  if (!total) return 1;
  const sent = files.reduce((n, f) => {
    const job = uploads.get(f);
    return n + (!job ? 0 : job.done ? f.size : job.sent);
  }, 0);
  return sent / total;
}

let progressFrame = 0;
function onUploadProgress() {
  if (progressFrame) return;
  progressFrame = requestAnimationFrame(() => {
    progressFrame = 0;
    const busy = [...uploads.values()].some((j) => !j.done && !j.error);
    if (!busy && !state.busy) guardClosing(false);
    for (const row of $$("[data-upload]")) {
      const clip = state.clips[Number(row.dataset.upload)];
      const job = clip && uploads.get(clip.file);
      row.textContent = !job ? "" : job.done ? tr("up.done")
        : job.error?.status === 410 ? tr("draft.missing") : job.error ? tr("up.retry")
        : tr("up.progress", { p: Math.floor((job.sent / clip.file.size) * 100) });
      row.classList.toggle("is-done", !!(job && job.done));
    }
    if (state.uploadView) state.uploadView();
    else if (!state.busy) renderCta();
  });
}

// Дождаться всех нужных файлов. Сорвавшуюся фоновую загрузку пробуем ещё раз:
// между выбором и нажатием могла пропасть сеть.
async function awaitUploads(files) {
  const ids = [];
  for (const f of files) {
    let job = uploads.get(f);
    if (!job) { startUpload(f); job = uploads.get(f); }
    else if (job.error) startUpload(f, job); // тот же приём, с принятого байта
    await job.promise;
    if (job.error) throw job.error;
    ids.push(job.id);
  }
  return ids;
}

// Нижнее видео, затем верхнее («Два видео»), и одна задача на оба. Полоса —
// общая по байтам: два прогресса подряд читались бы как «загрузилось и
// началось заново».
async function uploadAndStart() {
  const split = state.layout === "split";
  const files = wantedFiles();
  state.uploadView = () => {
    const share = uploadShare(files);
    renderCta(tr("cta.uploading", { p: Math.floor(share * 100) }), share);
  };
  state.uploadView();
  let ids;
  try {
    ids = await awaitUploads(files);
  } finally {
    state.uploadView = null;
  }
  renderCta(tr("cta.checking"), 1);
  const body = {
    preset: state.preset,
    // Шрифта в опциях нет: его задаёт стиль (отдельный выбор убран).
    options: designOptions(),
  };
  // Второй файл — верх «Двух видео», а в обычном режиме остальные файлы —
  // продолжение ролика: сервер склеит их по порядку в один исходник.
  if (split) { if (ids[1]) body.top_upload_id = ids[1]; }
  else if (ids.length > 1) body.extra_upload_ids = ids.slice(1);
  // Своя музыка — только подтверждённый id; авто и без музыки не передают файл.
  if (initialMusicMode() === "own") body.music_id = state.music.id;
  try {
    videoDraft.submitting(true);
    const made = await api(`/api/uploads/${ids[0]}/finish`, { method: "POST", body });
    resetWish();
    return made;
  } finally {
    // Удачный `finish` забрал приёмы себе, неудачный их стёр (или они
    // недогружены — 409): в любом случае следующее нажатие заливает заново.
    forgetUploads();
  }
}

// ------------------------------------------------------------------ Задачи

function jobTitle(j) {
  if (j?.photo?.mode === "cover") return tr("scene.generated");
  if (j?.photo?.mode === "avatar") return tr("photo.avatar");
  if (j && isPhoto(j)) return tr(j.photo?.mode === "edit" ? "photo.edited" : "photo.created");
  if (j && j.kind === "cover") return tr("cover.title");
  const title = tr("jobs.reel");
  // Версия из редактора сцен называет себя: «Монтаж · версия 3».
  return j && j.version > 1 ? tr("jobs.version", { t: title, n: j.version }) : title;
}

const isActive = (j) => j.status === "queued" || j.status === "running";

function fmtClock(iso) {
  return iso ? new Date(iso).toLocaleTimeString(locale(), { hour: "2-digit", minute: "2-digit" }) : "";
}
function fmtDay(iso) {
  return iso ? new Date(iso).toLocaleDateString(locale(), { day: "numeric", month: "long" }) : "";
}

// Та же кривая, что в core.progress.display_progress у бота. Оценка
// замедляется у границы этапа и не заменяет замеры самого кодировщика.
function jobPercent(j) {
  const measured = j.progress || 0;
  const motion = j.progress_motion;
  let share = measured;
  if (motion) {
    j.receivedAt ??= performance.now();
    const age = Math.max(0, motion.age + (performance.now() - j.receivedAt) / 1000);
    share = Math.max(measured, motion.start + (motion.end - motion.start) * age / (age + motion.scale));
  }
  const value = Math.max(j.percentFloor || 0, Math.min(99.9, Math.round(share * 1000) / 10));
  const approx = value > Math.round(measured * 1000) / 10;
  const label = (approx ? "≈" : "") + value.toLocaleString(locale());
  return { value, label };
}

function updateJobProgress(row, j) {
  const { value, label } = jobPercent(j);
  const stage = j.stage || tr(isPhoto(j) ? "photo.progress" : "status.running");
  const detail = Number.isFinite(j.stage_progress) ? ` · ${Math.round(j.stage_progress * 100)}%` : "";
  const total = tr("jobs.total", { p: label });
  row.querySelector(".list-row__text .muted").textContent = j.step && j.steps
    ? tr("jobs.step", { n: j.step, m: j.steps }) : tr(isPhoto(j) ? "photo.progress" : "status.running");
  row.querySelector(".job-stage span").textContent = stage + detail;
  row.querySelector(".job-stage b").textContent = total;
  const bar = row.querySelector(".bar");
  bar.setAttribute("aria-valuenow", value);
  bar.setAttribute("aria-valuetext", total);
  bar.firstChild.style.width = value + "%";
}

function elapsedClock(seconds) {
  const n = Math.max(0, Math.floor(seconds));
  const pad = (v) => String(v).padStart(2, "0");
  const hours = Math.floor(n / 3600);
  return (hours ? hours + ":" : "") + pad(Math.floor(n / 60) % 60) + ":" + pad(n % 60);
}

// Один таймер для всех карточек. Сервер даёт прошедшее время, между
// опросами считаем по монотонным часам, а не по числу срабатываний таймера.
let jobTick = null;
function jobClock(j) {
  const now = performance.now();
  j.receivedAt ??= now;
  return elapsedClock(j.elapsed_seconds + (now - j.receivedAt) / 1000);
}

function updateJobClocks() {
  if (document.hidden) return;
  for (const node of $$("[data-job-progress]")) {
    const j = state.jobs.find((item) => item.id === node.dataset.jobProgress);
    if (j?.status !== "running") continue;
    if (node.classList.contains("job-row")) updateJobProgress(node, j);
    else node.textContent = jobSub(j);
  }
  for (const node of $$("[data-job-clock]")) {
    const j = state.jobs.find((item) => item.id === node.dataset.jobClock);
    if (j && isActive(j) && Number.isFinite(j.elapsed_seconds)) node.textContent = jobClock(j);
  }
}

function jobTimer(j) {
  if (!isActive(j) || !Number.isFinite(j.elapsed_seconds)) return null;
  return el("span", { class: "job-timer" }, [
    icon("clock", 15), el("span", { "data-job-clock": j.id, role: "timer", "aria-label": tr("jobs.elapsed"), text: jobClock(j) }),
  ]);
}

function jobSub(j) {
  if (j.status === "queued") return tr("status.queued");
  if (j.status === "running") return `${jobPercent(j).label}% · ${j.stage || tr(isPhoto(j) ? "photo.progress" : "status.running")}`;
  const parts = [fmtClock(j.created_at)];
  if (j.status !== "done") parts.push(tr(`status.${j.status}`));
  else if (j.purged) parts.push(tr("jobs.purged_short"));
  else {
    if (j.watermarked) parts.push(tr("trial.badge"));
    if (j.expires_at) parts.push(tr("jobs.keep", { d: fmtDate(j.expires_at) }));
  }
  if (j.status === "done" && Number.isFinite(j.elapsed_seconds)) parts.push(tr("jobs.took", { time: elapsedClock(j.elapsed_seconds) }));
  return parts.filter(Boolean).join(" · ");
}

// Адрес миниатюры подписан сроком и в каждом ответе сервера новый, а кадр тот
// же. Держим первый адрес: иначе браузер тянул бы картинку заново на каждую
// перерисовку списка, и строки мигали бы.
const thumbUrls = new Map();
function thumbOf(j) {
  if (!j.thumb_url) return "";
  if (!thumbUrls.has(j.id)) thumbUrls.set(j.id, j.thumb_url);
  return thumbUrls.get(j.id);
}

function jobThumb(j) {
  const box = el("span", { class: isImage(j) ? "thumb thumb--image" : "thumb" });
  const fallback = () => icon(isActive(j) ? "clock" : isImage(j) ? "photo" : "film", 20);
  const url = thumbOf(j);
  if (url) {
    const img = el("img", { src: url, alt: "", loading: "lazy", decoding: "async" });
    img.addEventListener("load", () => box.classList.add("has-image"));
    // Подпись истекла или кадр не снялся — покажем значок, а адрес спросим заново.
    img.addEventListener("error", () => { img.replaceWith(fallback()); thumbUrls.delete(j.id); });
    box.append(img);
  } else {
    box.append(fallback());
  }
  return box;
}

const isCover = (j) => j.kind === "cover";
const isPhoto = (j) => j.kind === "photo";
const isImage = (j) => isCover(j) || isPhoto(j);
const playable = (j) => j.status === "done" && !!(isImage(j) ? j.image_url : j.video_url) && !j.purged;

// Нажатие на ролик: готовый открывается в плеере, остальные ведут в «Результаты».
function openJob(j) {
  if (playable(j)) openPlayer(j);
  else go("videos");
}

async function sendToChat(j, btn) {
  if (btn) btn.disabled = true;
  try {
    await api(`/api/jobs/${j.id}/send`, { method: "POST" });
    haptic("success");
    toast(tr("jobs.sent"));
  } catch (e) {
    haptic("error");
    popup(tr("jobs.not_sent"), e.message);
  } finally {
    if (btn) btn.disabled = false;
  }
}

// «Скачать файл»: мастер в полном качестве, мимо сжатия Telegram (Кирилл
// 13.12.2026: «можем сделать файлом, чтобы качество не терялось?»). Новые
// клиенты Telegram показывают своё окно загрузки (`downloadFile`, Bot API 8.0),
// старые открывают ссылку в браузере.
function downloadJob(j) {
  j = state.jobs.find((item) => item.id === j.id) || j;
  haptic();
  const mediaUrl = isImage(j) ? j.image_url : j.video_url;
  if (!mediaUrl) return;
  const target = new URL(mediaUrl, location.href);
  target.searchParams.set("dl", "1");
  const url = target.href;
  const photoExt = { jpeg: "jpg", png: "png", webp: "webp" }[j.photo?.output_format] || "png";
  const ext = isPhoto(j) ? photoExt : isCover(j) ? "jpg" : "mp4";
  const name = `ClipLy-${String(j.id).slice(0, 8)}${j.watermarked ? "-trial" : ""}.${ext}`;
  try {
    if (tg && tg.downloadFile && tg.isVersionAtLeast && tg.isVersionAtLeast("8.0")) {
      tg.downloadFile({ url, file_name: name });
      return;
    }
  } catch (_) { /* старый клиент — ниже ссылкой */ }
  if (tg && tg.openLink) tg.openLink(url);
  else window.open(url, "_blank");
}

function packageVideos(p) {
  return `${p.videos} ${videosWord(p.videos)}`;
}

// A single honest, dismissible offer, based on the actual package catalogue.
function cheapestTrialPackage() {
  const packs = packageFacts();
  const methods = state.boot.pay_methods || [];
  const usable = packs.flatMap((p) => methods.filter((m) => m.kind === "stars" ? p.stars > 0 :
    p.rub > 0 && p.rub >= (m.min_rub || 0)).map((m) => ({ p, m })));
  // Prefer the user's chosen method, then the cheapest package in each
  // currency. Do not compare different currencies as if they were equivalent.
  const chosen = usable.find(({ m }) => m.key === state.payMethod) || usable[0];
  if (!chosen) return null;
  const same = usable.filter(({ m }) => m.key === chosen.m.key);
  const price = (x) => x.m.kind === "stars" ? x.p.stars : x.p.rub;
  const cheapest = same.reduce((a, b) => price(a) <= price(b) ? a : b);
  return {
    ...cheapest,
    label: cheapest.m.kind === "stars" ? `${cheapest.p.stars} ⭐` : `${fmtRub(cheapest.p.rub)} ₽`,
  };
}

function trialTargetKey() { return `cliply-unlock-target:${state.boot.user.id}`; }

function openTrialUpsell(j) {
  const current = state.jobs.find((item) => item.id === j.id) || j;
  if (!playable(current) || !current.watermarked) { if (playable(current)) openPlayer(current); return; }
  const pkg = cheapestTrialPackage();
  const thumb = thumbOf(current);
  openSheet(tr("trial.ready"), [
    el("div", { class: "trial-offer" }, [
      el("video", { class: "player trial-offer__player", src: current.video_url, controls: true, playsinline: true, preload: "metadata", poster: thumb || "" }),
      el("p", { class: "muted", text: pkg && pkg.p.starter
        ? tr("trial.starter_terms", { n: tokensText(pkg.p.tokens), videos: packageVideos(pkg.p) }) : tr("trial.subtitle") }),
      el("button", { class: "cta cta--slim trial-offer__cta", type: "button", onclick: () => {
        state.trialTarget = current.id;
        try { localStorage.setItem(trialTargetKey(), current.id); } catch (_) {}
        if (pkg) { state.pkg = pkg.p.tokens; state.payMethod = pkg.m.key; }
        go("tariffs");
      } }, [
        el("span", { class: "cta__title", text: pkg ? tr("trial.pay_now", { price: pkg.label }) : tr("trial.unlock") }),
      ]),
      el("button", { class: "btn-soft trial-offer__secondary", type: "button",
        text: tr("trial.free_download"), onclick: () => downloadJob(current) }),
    ]),
  ]);
}

function maybeTrialOffer() {
  if (state.busy || !$("#sheet").hidden) return;
  if (state.boot.user.clean_export_unlocked) {
    if (state.trialTarget && state.screen === "videos") {
      const original = state.jobs.find((j) => j.id === state.trialTarget && playable(j) && !j.watermarked);
      if (original) {
        state.trialTarget = null;
        try { localStorage.removeItem(trialTargetKey()); } catch (_) {}
        openPlayer(original);
      }
    }
    return;
  }
  if (!["studio", "videos"].includes(state.screen)) return;
  if (state.trialTarget) {
    const target = state.jobs.find((j) => j.id === state.trialTarget && playable(j));
    if (target) {
      if (target.watermarked && !state.trialPrompted) {
        state.trialPrompted = true;
        openTrialUpsell(target);
      }
      return;
    }
    // A stale target from a purged/missing job cannot hide future offers.
    state.trialTarget = null;
    try { localStorage.removeItem(trialTargetKey()); } catch (_) {}
  }
  const ready = state.jobs.filter((j) => playable(j) && j.watermarked && !isImage(j));
  if (!ready.length || state.trialPrompted) return;
  const key = `cliply-trial-offer-v1:${state.boot.user.id}`;
  try { if (localStorage.getItem(key)) { state.trialPrompted = true; return; } } catch (_) {}
  const first = ready[ready.length - 1];
  state.trialPrompted = true;
  try { localStorage.setItem(key, first.id); } catch (_) {}
  openTrialUpsell(first);
}

function openPlayer(j) {
  j = state.jobs.find((item) => item.id === j.id) || j;
  haptic();
  openSheet(jobTitle(j), [
    isImage(j)
      ? el("img", { class: isPhoto(j) ? "player lab-result" : "player", src: j.image_url, alt: j.cover?.text || jobTitle(j) })
      // `#t=0.1` — пока ролик не запущен, плеер показывает кадр, а не чёрный прямоугольник.
      : el("video", { class: "player", src: `${j.video_url}#t=0.1`, controls: true, playsinline: true, preload: "metadata" }),
    el("p", { class: "muted small player__meta", text: jobSub(j) }),
    isPhoto(j) && j.photo?.prompt ? el("details", { class: "lab-details" }, [
      el("summary", { text: [tr("photo.prompt"), j.photo.size === "auto" ? null : j.photo.size,
        j.photo.output_format?.toUpperCase()].filter(Boolean).join(" · ") }),
      el("p", { text: j.photo.prompt }),
    ]) : null,
    j.watermarked ? el("div", { class: "trial-inline", text: tr("trial.pay_hint") }) : null,
    el("div", { class: "player__actions" }, [
      isPhoto(j) ? el("button", { class: "btn-soft", type: "button", text: tr("scene.use"),
        onclick: () => useCoverPhoto(j.id) }) : null,
      isPhoto(j) ? el("button", { class: "btn-soft", type: "button", text: tr("photo.edit_again"),
        onclick: (ev) => studio.editResult(j, ev.currentTarget) }) : null,
      j.watermarked ? el("button", { class: "cta cta--slim", type: "button", onclick: () => openTrialUpsell(j) }, [
        el("span", { class: "cta__title", text: tr("trial.unlock") }),
      ]) : null,
      el("button", { class: j.watermarked ? "btn-soft" : "cta cta--slim", type: "button", onclick: (ev) => sendToChat(j, ev.currentTarget) }, [
        el("span", { class: j.watermarked ? "" : "cta__title", text: tr("jobs.send") }),
      ]),
      j.editable ? el("button", {
        class: "btn-soft", type: "button", text: tr("jobs.edit"), onclick: () => openEditor(j.id),
      }) : null,
      j.editable ? el("button", {
        class: "btn-soft", type: "button", text: tr("jobs.trim"), onclick: () => openEditor(j.id, {trim: true}),
      }) : null,
      el("button", {
        class: "btn-soft", type: "button", text: tr(isCover(j) ? "jobs.download_cover" : j.watermarked ? "trial.free_download" : "jobs.download"), onclick: () => downloadJob(j),
      }),
    ]),
  ]);
}

// ------------------------------------------------------------------ «Студия»

function renderStudio() {
  // Стопка у строки «Обложка» — превью первых трёх стилей.
  const stack = $("#cover-stack");
  const styles = (state.boot.cover && state.boot.cover.styles) || [];
  if (!stack.childElementCount && styles.length) {
    stack.replaceChildren(...styles.slice(0, 3).map((s) => el("img", { src: s.preview, alt: "", loading: "lazy" })));
  }
}

// ------------------------------------------------------------------ «Результаты»

const JOB_FILTERS = {
  all: () => true,
  reels: (j) => !isImage(j),
  photos: isPhoto,
  covers: isCover,
};

function renderJobFilter() {
  $("#jobs-filter").replaceChildren(...Object.keys(JOB_FILTERS).map((key) =>
    el("button", {
      type: "button", role: "radio", class: key === state.jobsFilter ? "is-active" : "",
      "aria-checked": key === state.jobsFilter ? "true" : "false", text: tr(`jobs.${key}`),
      onclick: () => { state.jobsFilter = key; haptic(); renderJobs(); },
    })));
}

function renderJobs() {
  const box = $("#jobs");
  renderJobFilter();
  if (!state.jobsLoaded) {
    box.replaceChildren(...[0, 1, 2].map(() => el("div", { class: "skeleton" })));
    return;
  }
  const jobs = state.jobs.filter(JOB_FILTERS[state.jobsFilter]);
  if (!jobs.length) {
    const none = !state.jobs.length;
    const photos = state.jobsFilter === "photos";
    box.replaceChildren(el("div", { class: "card empty" }, [
      el("b", { text: tr(none && !photos ? "jobs.empty" : "jobs.empty_filter") }),
      none && !photos ? el("p", { class: "muted", text: tr("jobs.empty_hint") }) : null,
      el("button", { class: "btn-soft", type: "button", text: tr(photos ? "photo.go" : "jobs.to_edit"), onclick: () => go(photos ? "photo" : "edit") }),
    ]));
    return;
  }
  // При возврате в «Результаты» не запускаем загрузку и проявление кадра заново.
  const thumbs = new Map($$("#jobs .thumb img").map(img => [img.getAttribute("src"), img.parentElement]));
  // Ролики идут по дням: над первым роликом каждого дня — его дата.
  const out = [];
  let day = null;
  for (const j of jobs) {
    const d = j.created_at ? new Date(j.created_at).toDateString() : "";
    if (d !== day) {
      day = d;
      if (d) out.push(el("div", { class: "day-label", text: fmtDay(j.created_at) }));
    }
    out.push(jobRow(j, thumbs.get(thumbOf(j)) || jobThumb(j)));
  }
  box.replaceChildren(...out);
}

// Строка «Результатов»: миниатюра, название, срок хранения и кнопка «прислать
// в чат». У ролика в работе под строкой — этап и полоса, у упавшего — причина.
function jobRow(j, thumb) {
  const text = el("span", { class: "list-row__text" }, [
    el("b", { text: jobTitle(j) }),
    el("span", { class: "muted", text: j.status === "running" ? "" : jobSub(j) }),
  ]);
  const ready = playable(j);
  const main = ready
    ? el("button", { class: "job-row__main", type: "button", onclick: () => openPlayer(j) }, [thumb, text])
    : el("div", { class: "job-row__main" }, [thumb, text]);
  const row = el("div", { class: `card job-row job-row--${j.status}` }, [main, jobTimer(j)]);
  if (j.editable) {
    row.append(el("button", {
      class: "round-act", type: "button", "aria-label": tr("jobs.edit"), title: tr("jobs.edit"),
      onclick: () => openEditor(j.id),
    }, [icon("pencil", 18)]));
  }
  if (ready) {
    row.append(el("button", {
      class: "round-act", type: "button", "aria-label": tr("jobs.send"), title: tr("jobs.send"),
      onclick: (ev) => sendToChat(j, ev.currentTarget),
    }, [icon("download", 18)]));
  }
  const more = [];
  if (j.status === "running") {
    row.dataset.jobProgress = j.id;
    more.push(el("div", { class: "job-stage" }, [el("span"), el("b")]));
    more.push(el("div", {
      class: "bar", role: "progressbar", "aria-label": tr("jobs.overall"),
    }, [el("i")]));
  } else if (j.status === "failed") {
    if (j.error) more.push(el("div", { class: "muted", text: j.error }));
    if (j.photo?.mode === "avatar") more.push(el("button", {
      type: "button", class: "btn-soft", text: tr("scene.retry"), onclick: studio.openAvatar,
    }));
    if (pays() && (!isPhoto(j) || state.boot.photo?.cost)) more.push(el("div", { class: "muted", text: tr("jobs.refunded") }));
  } else if (j.purged) {
    more.push(el("div", { class: "muted", text: tr("jobs.purged") }));
  }
  if (more.length) row.append(el("div", { class: "job-row__more" }, more));
  if (j.status === "running") updateJobProgress(row, j);
  return row;
}

function renderActivity() {
  const active = state.jobs.some(isActive);
  if (active && jobTick === null) jobTick = setInterval(updateJobClocks, 1000);
  if (!active && jobTick !== null) { clearInterval(jobTick); jobTick = null; }
  for (const dot of $$("[data-active-dot]")) dot.hidden = !active;
  renderBell();
}

// ------------------------------------------------------------------ уведомления

// Колокольчик в шапке: готовые и упавшие ролики, свежие сверху. Точка горит,
// пока есть ролик новее последнего просмотренного — отметка лежит на устройстве.
const NOTIF_KEY = "reel-notif-seen";

function notifItems() {
  return state.jobs.filter((j) => j.status === "done" || j.status === "failed").slice(0, 20);
}
function notifSeen() {
  try { return localStorage.getItem(NOTIF_KEY) || ""; } catch (_) { return ""; }
}
function renderBell() {
  const latest = notifItems()[0];
  $("#bell-dot").hidden = !(latest && latest.created_at && latest.created_at > notifSeen());
}

function openNotifications() {
  haptic();
  const items = notifItems();
  if (items[0] && items[0].created_at) {
    try { localStorage.setItem(NOTIF_KEY, items[0].created_at); } catch (_) { /* не критично */ }
  }
  renderBell();
  if (!items.length) {
    openSheet(tr("notif.title"), el("p", { class: "muted empty-line", text: tr("notif.empty") }));
    return;
  }
  openSheet(tr("notif.title"), items.map((j) => {
    const failed = j.status === "failed";
    const refunded = failed && pays() && (!isPhoto(j) || state.boot.photo?.cost);
    const when = [fmtWhen(j.created_at), refunded ? tr("notif.failed_sub") : null].filter(Boolean).join(" · ");
    const title = isPhoto(j) ? (failed ? "photo.error" : "photo.ready")
      : failed ? "notif.failed" : isCover(j) ? "cover.ready" : "notif.done";
    return el("button", {
      class: "history-row", type: "button",
      onclick: () => { closeSheet(); openJob(j); },
    }, [
      jobThumb(j),
      el("span", { class: "list-row__text" }, [
        el("b", { text: tr(title) }),
        el("span", { class: "muted", text: when }),
      ]),
      icon("chevron", 18, "chev"),
    ]);
  }));
}

let jobsRefresh = 0;

async function loadJobs() {
  const request = ++jobsRefresh;
  try {
    const data = await api("/api/jobs");
    if (request !== jobsRefresh) return;
    const sig = (list) => JSON.stringify(list.map((j) => [j.id, j.status, j.elapsed_seconds != null, j.watermarked, !!j.purged]));
    const changed = !state.jobsLoaded || sig(data.jobs) !== sig(state.jobs);
    const receivedAt = performance.now();
    for (const j of data.jobs) {
      if (!isActive(j)) continue;
      j.receivedAt = receivedAt;
      // Сетевые задержки не должны отматывать индикатор на каждом опросе.
      const old = state.jobs.find((item) => item.id === j.id);
      if (j.status === "running" && old?.status === "running" && j.step === old.step)
        j.percentFloor = jobPercent(old).value;
    }
    state.jobs = data.jobs;
    state.jobsLoaded = true;
    state.boot.user.balance = data.balance;
    if (typeof data.clean_export_unlocked === "boolean")
      state.boot.user.clean_export_unlocked = data.clean_export_unlocked;
    renderBalance();
    renderActivity();
    // Перерисовываем только при изменениях: иначе плеер готового ролика
    // сбрасывался бы каждые три секунды посреди просмотра.
    if (changed) {
      if (state.screen === "videos") renderJobs();
      if (state.screen === "photo") studio.renderRecent();
      // AI progress updates through renderBalance → renderCoverCta. Keep the
      // editor, focused controls and signed image in place across polls.
      if (state.screen === "cover" && cover.who !== "ai") renderCover();
    } else {
      updateJobClocks();
    }
    maybeTrialOffer();
  } catch (e) {
    if (request === jobsRefresh && state.screen === "videos") toast(e.message);
  }
  if (request === jobsRefresh) schedulePoll();
}

function schedulePoll() {
  clearTimeout(state.pollTimer);
  if (state.jobs.some(isActive)) state.pollTimer = setTimeout(loadJobs, 3000);
}

// ------------------------------------------------------------------ «Тарифы»

// Пакеты токенов как их прислал сервер: «популярный» и честная выгода
// посчитаны там (`server._packages_view`), здесь только рисуем.
function packageFacts() {
  const packs = state.boot.packages || [];
  return state.boot.user.clean_export_unlocked ? packs.filter((p) => !p.starter) : packs;
}

function renderTariffs() {
  const hint = $("#trial-tariff-hint");
  hint.hidden = state.boot.user.clean_export_unlocked;
  hint.textContent = tr("trial.pay_hint");
  const facts = packageFacts();
  if (state.pkg === null || !facts.some((p) => p.tokens === state.pkg)) {
    const pop = facts.find((p) => p.starter) || facts.find((p) => p.popular) || facts[0];
    state.pkg = pop ? pop.tokens : null;
  }
  $("#packages").replaceChildren(...facts.map((p) => {
    const on = p.tokens === state.pkg;
    const rubFirst = p.rub > 0 && (state.boot.pay_methods || []).some((m) => m.key === "sbp" && p.rub >= (m.min_rub || 0));
    return el("button", {
      class: "package", type: "button", role: "radio", "aria-checked": on ? "true" : "false",
      onclick: () => { state.pkg = p.tokens; haptic(); renderTariffs(); },
    }, [
      el("span", { class: `radio${on ? " is-on" : ""}` }),
      el("span", { class: "package__main" }, [
        p.starter ? el("span", { class: "badge", text: tr("trial.starter") }) :
          p.popular ? el("span", { class: "badge", text: tr("pkg.popular") }) : null,
        el("span", { class: "package__amount" }, [el("b", { text: String(p.tokens) }), el("span", { class: "muted", text: tokensWord(p.tokens) })]),
        p.starter ? el("span", { text: packageVideos(p) }) : null,
        el("span", { class: "muted", text: p.starter ? tr("trial.starter_package_hint") :
          tr("pkg.per", { n: p.videos, w: videosWord(p.videos) }) }),
      ]),
      el("span", { class: "package__price" }, [
        el("b", { text: rubFirst ? `${fmtRub(p.rub)} ₽` : `${p.stars} ⭐` }),
        rubFirst ? el("span", { class: "muted package__stars", text: `${p.stars} ⭐` })
          : (!p.starter && p.rub ? el("span", { class: "muted", text: tr("pkg.rub", { n: fmtRub(p.rub) }) }) : null),
        p.save > 0 ? el("span", { class: "package__save", text: tr("pkg.save", { n: p.save }) }) : null,
      ]),
    ]);
  }));
  const chosen = facts.find((p) => p.tokens === state.pkg);
  const method = renderPayMethods(chosen);
  const stars = method && method.key === "stars";
  $("#pay-title").textContent = !chosen || !method ? ""
    : (stars ? tr("pay.button", { n: chosen.stars })
      : tr("pay.button_rub", { n: `${method.approx ? "≈ " : ""}${fmtRub(chosen.rub)}` }));
  $("#pay-sub").textContent = chosen ? tr("pay.sub", { n: chosen.tokens, w: tokensWord(chosen.tokens) }) : "";
  $("#pay").hidden = !chosen || !method;
}

// Способы оплаты как их прислал сервер: СБП через WATA и звёзды.
// Способ с порогом выше цены пакета виден, но выбрать его нельзя — подпись
// «от N ₽» объясняет почему. → выбранный способ или null.
function renderPayMethods(pkg) {
  const list = state.boot.pay_methods || [{ key: "stars", kind: "stars", min_rub: 0 }];
  const usable = (m) => !pkg || !m.min_rub || (pkg.rub || 0) >= m.min_rub;
  if (!list.some((m) => m.key === state.payMethod && usable(m))) {
    const first = list.find(usable);
    state.payMethod = first ? first.key : null;
  }
  $("#pay-methods").replaceChildren(...list.map((m) => {
    const ok = usable(m);
    const on = ok && m.key === state.payMethod;
    const rub = pkg && pkg.rub ? `${m.approx ? "≈ " : ""}${fmtRub(pkg.rub)} ₽` : "";
    const price = pkg && list.length > 1 ? (m.kind === "stars" ? `${pkg.stars} ⭐` : rub) : "";
    return el("button", {
      class: `pay-method${ok ? "" : " is-off"}`, type: "button", role: "radio",
      "aria-checked": on ? "true" : "false", "aria-disabled": ok ? "false" : "true",
      onclick: () => { if (!ok) return; state.payMethod = m.key; haptic(); renderTariffs(); },
    }, [
      el("span", { class: `radio${on ? " is-on" : ""}` }),
      el("span", { class: "pay-method__name", text: tr(`method.${m.key}`) }),
      el("span", { class: "muted pay-method__price", text: ok ? price : tr("method.from", { n: fmtRub(m.min_rub) }) }),
    ]);
  }));
  return list.find((m) => m.key === state.payMethod) || null;
}

// Оплата через WATA: заказ на сервере → страница оплаты в браузере → статус
// спрашиваем у сервера. Сам сервер узнаёт об оплате фоновым опросом WATA (её
// лимит — запрос раз в 45 секунд), поэтому токены приходят в пределах минуты
// после оплаты. Возврат из браузера сам по себе ничего не подтверждает.
function wataUrl(value) {
  try {
    const u = new URL(value);
    // WATA's API owns the returned checkout address; its exact hosted path
    // is not a public contract. Never derive a URL from any client input.
    return u.protocol === "https:" && u.hostname && !u.username && !u.password ? u.href : null;
  } catch (_) { return null; }
}
let wataWatch = null;
async function buyWata(tokens) {
  haptic();
  toast(tr("pay.opening"));
  let order;
  try {
    order = await api("/api/wata/orders", { method: "POST", body: { tokens } });
  } catch (e) {
    hideToast();
    if (e.status === 409) { await refreshBoot().catch(() => {}); if (state.screen === "tariffs") renderTariffs(); }
    popup(tr("err.title"), e.message);
    return;
  }
  const url = wataUrl(order.url);
  if (!url || order.tokens !== tokens) {
    hideToast();
    popup(tr("pay.title"), tr("pay.not_paid"));
    return;
  }
  if (tg && tg.openLink) tg.openLink(url);
  else window.open(url, "_blank", "noopener,noreferrer");
  watchWata(order.order_id, tokens);
}

function watchWata(orderId, tokens) {
  if (wataWatch) wataWatch.stop();
  const started = Date.now();
  let timer = null;
  let stopped = false;
  let checking = false;
  const stop = () => { stopped = true; clearTimeout(timer); document.removeEventListener("visibilitychange", now); };
  const check = async () => {
    if (stopped || checking) return;
    checking = true;
    clearTimeout(timer);
    try {
      const st = await api(`/api/wata/orders/${orderId}`);
      if (stopped) return;
      if (st.credited) {
        stop();
        haptic("success");
        await refreshBoot();
        toast(tr("pay.credited", { n: tokens, w: tokensWord(tokens) }));
        return;
      }
      if (st.final && st.status !== "paid") {
        stop();
        if (st.status !== "mismatch") popup(tr("pay.failed"), tr("pay.not_paid"));
        return;
      }
    } catch (_) { /* сеть мигнула — спросим ещё раз */ }
    finally {
      checking = false;
      if (!stopped && Date.now() - started < 75 * 60 * 1000) timer = setTimeout(check, 4000);
    }
  };
  // Вернулись из браузера — спрашиваем сразу, не дожидаясь таймера.
  const now = () => { if (document.visibilityState === "visible") { clearTimeout(timer); check(); } };
  document.addEventListener("visibilitychange", now);
  wataWatch = { stop };
  toast(tr("pay.waiting"));
  timer = setTimeout(check, 4000);
}

async function buy(tokens) {
  haptic();
  if (!tg || !tg.openInvoice) { popup(tr("pay.title"), tr("pay.update")); return; }
  let link;
  try {
    link = (await api("/api/invoice", { method: "POST", body: { tokens } })).link;
  } catch (e) {
    if (e.status === 409) { await refreshBoot().catch(() => {}); if (state.screen === "tariffs") renderTariffs(); }
    popup(tr("err.title"), e.message);
    return;
  }
  const before = state.boot.user.balance;
  const beforeUnlocked = state.boot.user.clean_export_unlocked;
  tg.openInvoice(link, async (status) => {
    if (status !== "paid") {
      if (status === "failed") popup(tr("pay.failed"), tr("pay.failed_text"));
      return;
    }
    haptic("success");
    toast(tr("pay.crediting"));
    // Зачисляет бот по сообщению Telegram об оплате, а не этот ответ клиента,
    // поэтому ждём, пока баланс действительно вырастет.
    for (let i = 0; i < 15; i += 1) {
      await refreshBoot();
      if (state.boot.user.balance > before || (!beforeUnlocked && state.boot.user.clean_export_unlocked)) { toast(tr("pay.credited", { n: tokens, w: tokensWord(tokens) })); return; }
      await new Promise((r) => setTimeout(r, 1000));
    }
    toast(tr("pay.later"));
  });
}

// ------------------------------------------------------------------ редактор сцен

// Ролик открыт в редакторе: сцены с сервера (`/api/jobs/<id>/scenes`) и правки
// поверх них. Сервер получает только правки — новый монтажный лист собирает он
// сам (`core/edit.py`), здесь лишь показ и ввод.
const editor = {
  jobId: null,
  data: null,
  edits: { scenes: {} },
  musicFiles: new Map(),
  preset: null,
  accent: null,
  grade: true,
  progress: true,
  trimOnOpen: false,
  photoThumbs: new Map(),
  past: [],
  future: [],
  current: 0,
  busy: false,
  // «Вырезать»: разрезы на ленте (только разметка экрана), выбранный кусок, масштаб.
  splits: [],
  pick: null,
  zoom: 3,
  // До этого момента прокрутка ленты карточек — наша собственная, а не палец:
  // на неё текущую сцену не переключаем, иначе лента и плеер гоняют друг друга.
  quietUntil: 0,
};

function openEditor(jobId, {trim = false} = {}) {
  haptic();
  editor.trimOnOpen = trim;
  editor.jobId = jobId;
  editor.data = null;
  go("editor");
}

function edSnapshot() {
  return JSON.stringify({ edits: editor.edits, preset: editor.preset, accent: editor.accent, grade: editor.grade, progress: editor.progress });
}
function edRestore(raw) {
  const saved = JSON.parse(raw);
  editor.edits = saved.edits;
  editor.preset = saved.preset;
  editor.accent = saved.accent;
  editor.grade = saved.grade;
  editor.progress = saved.progress !== false;
}
// Любая правка идёт через это место: так у неё есть «отменить».
function edCommit(change) {
  const before = edSnapshot();
  change();
  if (edSnapshot() === before) return;
  editor.past.push(before);
  editor.future = [];
  haptic();
  const video = $("#ed-video");
  if (video && !video.paused) video.pause();
  renderEditor();
}
function edUndo() {
  if (!editor.past.length) return;
  editor.future.push(edSnapshot());
  edRestore(editor.past.pop());
  haptic();
  renderEditor();
}
function edRedo() {
  if (!editor.future.length) return;
  editor.past.push(edSnapshot());
  edRestore(editor.future.pop());
  haptic();
  renderEditor();
}

function edDirty() {
  return edChanges() > 0;
}

// Сцена, какой она станет после правок.
function edScene(n) {
  const s = editor.data.scenes[n];
  const e = editor.edits.scenes[s.i] || {};
  const cut = new Set(e.cut || []);
  const words = s.words.filter((w) => !cut.has(w.idx));
  const base = words.map((w) => w.text).join(" ");
  let media = s.media;
  if (e.media) media = e.media.op === "set" ? { custom: true, word: words[0] ? words[0].text : "" } : null;
  const photos = e.media ? (e.media.keys || []) : (s.photo_keys || []);
  return {
    s, e, cut, words, base,
    // Скрытая сцена — речь без текста в кадре (вшитые субтитры исходника,
    // выключенная галочка): текст появится, если его показать или написать.
    shown: !s.hidden || !!e.show || !!e.text,
    text: e.text !== undefined ? e.text : base,
    position: e.position || s.position,
    size: e.size || s.size,
    media, photos,
    photoLabel: photos.length > 1 ? tr("ed.photos", { n: photos.length }) : tr("ed.own_picture"),
  };
}

// Записать правку сцены; правка, вернувшая сцену к исходному виду, стирается.
function edPatch(n, patch) {
  edCommit(() => {
    const s = editor.data.scenes[n];
    const e = { ...(editor.edits.scenes[s.i] || {}), ...patch };
    for (const k of Object.keys(e)) if (e[k] === undefined) delete e[k];
    if (e.cut && !e.cut.length) delete e.cut;
    if (e.position === s.position) delete e.position;
    if (e.size === s.size) delete e.size;
    // Своё фото поставили и убрали на сцене, где картинки не было, — правки нет.
    if (e.media && e.media.op === "remove" && !s.media) delete e.media;
    if (e.media?.op === "set" && JSON.stringify(e.media.keys) === JSON.stringify(s.photo_keys)) delete e.media;
    const cut = new Set(e.cut || []);
    const base = s.words.filter((w) => !cut.has(w.idx)).map((w) => w.text).join(" ");
    if (s.hidden) {
      // Текст скрытой сцены: тот же, что звучит, — «показать как есть»; свой —
      // показывается сам; стёртый — сцена снова без текста.
      if (e.text !== undefined) {
        const typed = e.text.trim().replace(/\s+/g, " ");
        if (!typed) { delete e.text; delete e.show; } else if (typed === base) e.show = true; else delete e.show;
      }
      if (!e.show) delete e.show;
      if (!base) delete e.show;
      // Место и размер есть только у текста, который в кадре.
      if (!e.show && !e.text) { delete e.position; delete e.size; }
    }
    if (e.text !== undefined && e.text.trim().replace(/\s+/g, " ") === base) delete e.text;
    if (Object.keys(e).length) editor.edits.scenes[s.i] = e;
    else delete editor.edits.scenes[s.i];
  });
}

async function loadEditor() {
  const box = $("#ed-cards");
  editor.edits = { scenes: {} };
  editor.musicFiles.clear();
  editor.past = [];
  editor.future = [];
  editor.current = 0;
  editor.photoThumbs = new Map();
  const openTrim = editor.trimOnOpen;
  editor.trimOnOpen = false;
  editor.trimMode = false;
  editor.splits = [];
  editor.pick = null;
  edClearRange();
  renderEdTrim();
  $("#ed-count").textContent = "";
  $("#ed-line").replaceChildren();
  box.replaceChildren(el("div", { class: "skeleton ed-card" }));
  renderEdBuild();
  const id = editor.jobId;
  let data;
  try {
    data = await api(`/api/jobs/${id}/scenes`);
  } catch (e) {
    if (state.screen !== "editor" || editor.jobId !== id) return;
    popup(tr("err.title"), e.message);
    goBack();
    return;
  }
  if (state.screen !== "editor" || editor.jobId !== id) return;
  editor.data = data;
  editor.preset = data.preset;
  editor.accent = data.accent;
  editor.grade = data.grade !== false;
  editor.progress = data.progress !== false;
  editor.trimMode = openTrim;
  // Ленту кадров для «Вырезать» сервер снимает при первом запросе (до полуминуты
  // на длинном ролике) — просим её сразу, к нажатию «Вырезать» она уже готова.
  if (data.strip && data.strip.url) new Image().src = data.strip.url;
  edAttachVideo();
  renderEditor();
}

function edAttachVideo(at = 0.1) {
  const url = editor.data && editor.data.job.video_url;
  $("#ed-player").classList.add("is-loading");
  // `#t=…` — плеер показывает кадр, а не чёрный прямоугольник, ещё до запуска.
  $("#ed-video").src = url ? `${url}#t=${Math.max(0.1, at).toFixed(2)}` : "";
}

function edStop() {
  const video = $("#ed-video");
  if (!video) return;
  video.pause();
  video.removeAttribute("src");
  video.load();
}

function edTime(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function renderEdBuild() {
  const btn = $("#ed-build");
  btn.classList.toggle("is-on", edDirty() && !editor.busy);
  btn.disabled = !editor.data || editor.busy;
  $("#ed-trim").disabled = !editor.data;
  $("#ed-general").disabled = !editor.data;
  $("#ed-undo").disabled = !editor.past.length;
  $("#ed-redo").disabled = !editor.future.length;
}

function renderEditor() {
  renderEdBuild();
  const d = editor.data;
  if (!d) return;
  const box = $("#ed-cards");
  if (!d.scenes.length) {
    editor.current = 0;
    box.replaceChildren(el("div", { class: "card ed-card empty" }, [el("b", { text: tr("ed.no_scenes") })]));
  } else {
    editor.current = Math.min(editor.current, d.scenes.length - 1);
    // Цвет выделенного слова на карточках — тот же, что в ролике.
    box.style.setProperty("--ed-accent", edAccentColor());
    box.replaceChildren(...d.scenes.map((_, n) => edCard(n)));
    // Центрируем карточку мгновенно, не полагаясь на helper старого интерфейса.
    const card = box.children[editor.current];
    const was = box.style.scrollBehavior;
    box.style.scrollBehavior = "auto";
    box.scrollLeft = card ? card.offsetLeft - (box.clientWidth - card.offsetWidth) / 2 : 0;
    box.style.scrollBehavior = was;
  }
  // Даже без субтитров/сцен остаются видео, шкала и ручная нарезка.
  renderEdLine();
  renderEdCount();
  renderEdTrim();
}

// Цвет выделенного слова, каким он будет после сборки: выбранный в «Общих»,
// а у «как в теме» — цвет самой темы.
function edAccentColor() {
  const chosen = (state.boot.accents || []).find((a) => a.key === editor.accent);
  const preset = (state.boot.presets || []).find((p) => p.name === editor.preset);
  return (chosen && chosen.color) || (preset && preset.colors.accent) || "#F3D28F";
}

// Сколько всего правок: по сценам плюс общие (стиль, цвет, заголовок, музыка,
// цветокоррекция) и убранные оформления.
function edChanges() {
  const d = editor.data;
  if (!d) return 0;
  return Object.keys(editor.edits.scenes).length + (editor.edits.title !== undefined ? 1 : 0)
    + edTrims().length + edDropped().length
    + (editor.edits.music || editor.edits.music_track || editor.edits.music_upload || editor.edits.music_auto || editor.edits.music_volume !== undefined ? 1 : 0)
    + (editor.preset !== d.preset ? 1 : 0) + (editor.accent !== d.accent ? 1 : 0)
    + (editor.grade !== d.grade ? 1 : 0)
    + (editor.progress !== (d.progress !== false) ? 1 : 0);
}

// ------------------------------------------------------------------ оформление сцен

// Смена раскладки кадра на несколько секунд — смена фона, доска, лист, рамка
// телефона (`core/edit.layouts_of`). Кирилл 11.12.2026: «белый фон появляется…
// я не смогу его вообще убрать». Здесь его убирают: правка `drop_layouts`.
function edDropped() {
  return editor.edits.drop_layouts || [];
}

function edLayoutsIn(s) {
  return ((editor.data && editor.data.layouts) || []).filter((l) => l.start < s.end - 0.05 && l.end > s.start + 0.05);
}

function edLayoutName(l) {
  return tr(`ed.layout.${l.layout}`) === `ed.layout.${l.layout}` ? l.layout : tr(`ed.layout.${l.layout}`);
}

function edLayoutSheet(l) {
  const off = edDropped().includes(l.n);
  const name = edLayoutName(l);
  openSheet(tr("ed.layout"), [
    el("p", { class: "muted small", text: tr(off ? "ed.layout_back_hint" : "ed.layout_hint", { l: name }) }),
    el("button", {
      class: off ? "cta cta--slim" : "btn-soft ed-remove", type: "button",
      text: tr(off ? "ed.layout_keep" : "ed.layout_remove"),
      onclick: () => {
        closeSheet();
        edCommit(() => {
          const left = edDropped().filter((n) => n !== l.n);
          if (!off) left.push(l.n);
          if (left.length) editor.edits.drop_layouts = left.sort((a, b) => a - b);
          else delete editor.edits.drop_layouts;
        });
      },
    }),
  ]);
}

// Предпросмотр текущей сцены поверх кадра. Готовое видео правок не знает —
// субтитр в нём прежний, — поэтому кадр затемняется и поверх рисуется сцена
// такой, какой её соберёт сервер: текст, место, размер, цвет выделения.
function renderEdPreview() {
  const d = editor.data;
  const box = $("#ed-preview");
  const hint = $("#ed-hint");
  const total = edChanges();
  hint.hidden = !total;
  // Цена сборки — до нажатия, а не после него.
  const price = d && d.cost ? ` ${tr("ed.hint_cost", { c: tokensText(d.cost) })}` : "";
  hint.textContent = total ? tr("ed.hint", { n: total }) + price : "";
  if (!d || !d.scenes.length) { box.hidden = true; return; }
  const v = edScene(editor.current);
  const global = editor.preset !== d.preset || editor.accent !== d.accent
    || editor.grade !== d.grade || editor.edits.music !== undefined || editor.edits.music_track !== undefined
    || editor.edits.music_upload !== undefined || editor.edits.music_auto !== undefined || editor.edits.music_volume !== undefined;
  const gone = edLayoutsIn(v.s).some((l) => edDropped().includes(l.n));
  const touched = Object.keys(v.e).length > 0 || gone;
  box.hidden = !(touched || global);
  if (box.hidden) return;
  box.dataset.position = v.position === "auto" ? (v.s.position === "auto" ? "bottom" : v.s.position) : v.position;
  box.dataset.size = v.size;
  const text = $("#ed-preview-text");
  const accent = edAccentColor();
  if (!v.shown) {
    text.replaceChildren(tr("ed.no_text"));
  } else if (v.e.text !== undefined) {
    text.replaceChildren(v.text || tr("ed.no_text"));
  } else {
    text.replaceChildren(...v.words.flatMap((w, k) => [
      k ? " " : null,
      el("span", { text: w.text, style: w.em ? `color:${accent}` : null }),
    ]).filter(Boolean));
    if (!v.words.length) text.replaceChildren(tr("ed.no_text"));
  }
  const notes = [];
  if (v.cut.size) notes.push(tr("ed.preview_cut", { w: v.s.words.filter((w) => v.cut.has(w.idx)).map((w) => w.text).join(" ") }));
  if (v.e.media) notes.push(v.media ? v.photoLabel : tr("ed.remove_pic"));
  if (gone) notes.push(tr("ed.layout_gone"));
  if (global) notes.push(tr("ed.global"));
  $("#ed-preview-note").textContent = notes.join(" · ");
}

function renderEdCount() {
  const d = editor.data;
  $("#ed-count").textContent = d && d.scenes.length ? tr("ed.scene_of", { n: editor.current + 1, m: d.scenes.length }) : "";
  for (const [n, seg] of [...$("#ed-line").querySelectorAll(".ed-seg")].entries()) {
    seg.classList.toggle("is-active", n === editor.current);
  }
  for (const [n, card] of [...$("#ed-cards").children].entries()) card.classList.toggle("is-active", n === editor.current);
  renderEdPreview();
}

// Шкала: отрезок на сцену, бегунок — время плеера.
function renderEdLine() {
  const d = editor.data;
  const total = d.duration || 1;
  const line = $("#ed-line");
  line.replaceChildren(...[
    ...d.scenes.map((s, n) => {
      const view = edScene(n);
      return el("i", {
        class: `ed-seg${view.words.length ? "" : " is-gone"}${view.shown ? "" : " is-hidden"}`,
        style: `left:${(s.start / total) * 100}%;width:${Math.max(0.6, ((s.end - s.start) / total) * 100)}%`,
      });
    }),
    ...edTrims().map(([a, b]) => el("i", {
      class: "ed-cut", style: `left:${(a / total) * 100}%;width:${((b - a) / total) * 100}%`,
    })),
    editor.trimMode && editor.pick ? el("i", {
      class: "ed-sel", style: `left:${(editor.pick.a / total) * 100}%;width:${((editor.pick.b - editor.pick.a) / total) * 100}%`,
    }) : null,
    el("i", { class: "ed-range", id: "ed-range-line", hidden: true }),
    el("i", { class: "ed-knob", id: "ed-knob" }),
  ].filter(Boolean));
  renderEdRange();
  syncEdClock();
}

function syncEdClock() {
  const d = editor.data;
  const video = $("#ed-video");
  if (!d) return;
  const total = d.duration || video.duration || 0;
  const now = Math.min(video.currentTime || 0, total);
  $("#ed-time").textContent = `${edTime(now)} / ${edTime(total)}`;
  const knob = $("#ed-knob");
  if (knob && total) knob.style.left = `${(now / total) * 100}%`;
  edStripFollow(now);
}

function edSceneAt(time) {
  const scenes = editor.data.scenes;
  let found = 0;
  for (let n = 0; n < scenes.length; n += 1) if (scenes[n].start <= time + 0.05) found = n;
  return found;
}

function edSetCurrent(n, { seek = false, scroll = false } = {}) {
  const d = editor.data;
  if (!d || !d.scenes[n]) return;
  editor.current = n;
  renderEdCount();
  if (seek) {
    const video = $("#ed-video");
    try { video.currentTime = Math.min(d.scenes[n].start + 0.02, Math.max(0, (video.duration || d.duration) - 0.05)); } catch (_) { /* видео ещё не готово */ }
    syncEdClock();
  }
  if (scroll) {
    const box = $("#ed-cards");
    const card = box.children[n];
    if (card) {
      editor.quietUntil = Date.now() + 700;
      const to = card.offsetLeft - (box.clientWidth - card.offsetWidth) / 2;
      try { box.scrollTo({ left: to, behavior: "smooth" }); } catch (_) { box.scrollLeft = to; }
    }
  }
}

function edRow(label, value, onclick, disabled) {
  return el("button", { class: "ed-row", type: "button", disabled: !!disabled, onclick }, [
    el("span", { class: "ed-row__label", text: label }),
    value ? el("span", { class: "ed-row__value muted", text: value }) : null,
    icon("chevron", 18, "chev"),
  ]);
}

function edCard(n) {
  const v = edScene(n);
  const textBox = el("button", { class: "ed-text", type: "button", onclick: () => edTextSheet(n) }, [
    el("span", { class: `ed-text__value${v.text && v.shown ? "" : " is-empty"}` },
      // Выделенное слово — цветом, как в ролике; у переписанного текста выделение расставит сервер.
      v.e.text === undefined && v.words.length
        ? v.words.flatMap((w, k) => [k ? " " : null, el("span", { class: w.em ? "ed-accent" : "", text: w.text })])
        : [v.text || tr("ed.no_text")]),
    icon("pencil", 17, "ed-text__pen"),
  ]);
  const mediaValue = v.photos.length > 1 ? v.photoLabel : v.media ? tr(v.media.custom ? "ed.media_own" : "ed.media_pic") : "";
  const rows = [
    edRow(tr("ed.cut_words"), v.cut.size ? tr("ed.cut_n", { n: v.cut.size }) : "", () => edCutSheet(n)),
    edRow(tr("ed.media"), mediaValue, () => edMediaSheet(n), !v.words.length && !v.media),
  ];
  for (const l of edLayoutsIn(v.s)) {
    const off = edDropped().includes(l.n);
    rows.push(edRow(tr("ed.layout"), edLayoutName(l) + (off ? ` · ${tr("ed.layout_off")}` : ""), () => edLayoutSheet(l)));
  }
  if (v.s.hidden) {
    rows.push(edRow(tr("ed.show_text"), tr(v.shown ? "ed.show.on" : "ed.show.off"),
      () => edPatch(n, v.shown ? { show: undefined, text: undefined } : { show: true }), !v.words.length));
  }
  if (v.shown) {
    if (v.s.movable) rows.push(edRow(tr("ed.position"), tr(`ed.pos.${v.position}`), () => edChoiceSheet(n, "position", ["auto", "top", "center", "bottom"], "ed.pos.")));
    rows.push(edRow(tr("ed.size"), tr(`ed.size.${v.size}`), () => edChoiceSheet(n, "size", ["s", "m", "l"], "ed.size.")));
  }
  return el("div", {
    class: `card ed-card${n === editor.current ? " is-active" : ""}`,
    onclick: () => { if (n !== editor.current) edSetCurrent(n, { seek: true, scroll: true }); },
  }, [
    el("div", { class: "ed-card__label" }, [
      tr(v.media ? "ed.picture" : v.shown ? "ed.text_scene" : "ed.speech"),
      Object.keys(v.e).length ? el("i", { class: "ed-card__mark", text: tr("ed.changed") }) : null,
    ]),
    textBox,
    v.media
      ? el("div", { class: "ed-card__note muted", text: v.media.custom ? v.photoLabel : tr("ed.on_picture", { w: v.media.word }) })
      : null,
    el("div", { class: "ed-rows" }, rows),
  ]);
}

function edTextSheet(n) {
  const v = edScene(n);
  const limit = (editor.data.limits && editor.data.limits.text) || 160;
  const area = el("textarea", { class: "ed-area", rows: "3", maxlength: String(limit), enterkeyhint: "done" });
  area.value = v.text;
  const count = el("span", { class: "muted small" });
  const sync = () => { count.textContent = `${area.value.length} / ${limit}`; };
  area.addEventListener("input", sync);
  sync();
  openSheet(tr("ed.text_scene"), [
    area,
    el("div", { class: "ed-sheet__foot" }, [count]),
    el("button", { class: "cta cta--slim", type: "button", onclick: () => {
      const text = area.value.trim().replace(/\s+/g, " ");
      closeSheet();
      edPatch(n, { text });
      const fix = edNameFix(v.words.map((w) => w.text), text.split(" "));
      if (fix) toast(tr("ed.fix_spread", fix));
    } },
      [el("span", { class: "cta__title", text: tr("ed.save") })]),
  ]);
  area.focus();
}

// Исправленное название («CJ» → «SJ»): сервер разнесёт его по плашкам и
// другим сценам (`core/edit._spread_fixes`) — человек должен об этом знать.
// Здесь грубая сверка слово в слово; решает всё равно сервер.
function edNameFix(before, after) {
  if (before.length !== after.length) return null;
  const core = (t) => t.replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, "");
  for (let k = 0; k < before.length; k += 1) {
    const a = core(before[k]);
    const b = core(after[k]);
    if (a && b && a.toLowerCase() !== b.toLowerCase() && /[A-Za-z0-9]/.test(a + b)) return { a, b };
  }
  return null;
}

function edCutSheet(n) {
  const v = edScene(n);
  const cut = new Set(v.cut);
  const chips = el("div", { class: "ed-words" }, v.s.words.map((w) => {
    const chip = el("button", { class: `ed-word${cut.has(w.idx) ? " is-cut" : ""}`, type: "button", text: w.text, "aria-pressed": cut.has(w.idx) ? "true" : "false" });
    chip.addEventListener("click", () => {
      if (cut.has(w.idx)) cut.delete(w.idx); else cut.add(w.idx);
      chip.classList.toggle("is-cut", cut.has(w.idx));
      chip.setAttribute("aria-pressed", cut.has(w.idx) ? "true" : "false");
      haptic();
    });
    return chip;
  }));
  openSheet(tr("ed.cut_words"), [
    el("p", { class: "muted small", text: tr("ed.cut_hint") }),
    chips,
    el("button", {
      class: "cta cta--slim", type: "button",
      // Слова сцены меняются — переписанный текст к ним уже не приложить, он сбрасывается.
      onclick: () => { closeSheet(); edPatch(n, { cut: [...cut].sort((a, b) => a - b), text: undefined }); },
    }, [el("span", { class: "cta__title", text: tr("ed.done") })]),
  ]);
}

// «Вырезать» (`edits.trim`): куски [с, по] в секундах ролика, каким его видит
// человек; сервер переводит их в секунды исходника (`core/edit.py`).
//
// Устроено как в CapCut и VN (Кирилл 11.12.2026: «вот как в капкате хорошо…
// если убирать лишнее, то очень легко и просто; у нас не понимаешь, какие места
// ты удаляешь»). Под плеером — лента кадров ролика, по центру — белая черта.
// Ленту листают пальцем, плеер стоит на кадре под чертой. «Разрезать» ставит
// разрез под чертой; нажатый кусок выделяется, и его можно удалить или вернуть.
// Вырезанное на ленте заштриховано, при просмотре перескакивается. Разрезы —
// только разметка экрана: на сервер уходят куски.
const TRIM_MIN = 0.04;
const TRIM_MAX = 30; // совпадает с ограничением сервера, core/edit.py
// Масштаб ленты, точек на секунду ролика; кнопки «крупнее» и «мельче».
const STRIP_ZOOM = [10, 16, 24, 40, 64, 100, 160];
const STRIP_HEIGHT = 56;

function edTrims() {
  return editor.edits.trim || [];
}

function edTotal() {
  return (editor.data && editor.data.duration) || $("#ed-video").duration || 0;
}

// 62.35 → «1:02.35».
function edClock(sec) {
  const cs = Math.round(Math.max(0, sec || 0) * 100);
  const m = Math.floor(cs / 6000);
  const s = Math.floor(cs / 100) % 60;
  return `${m}:${String(s).padStart(2, "0")}.${String(cs % 100).padStart(2, "0")}`;
}

function edMergedTrims(spans) {
  const sorted = spans.map(([a, b]) => [Math.round(a * 1000) / 1000, Math.round(b * 1000) / 1000])
    .sort((x, y) => x[0] - y[0]);
  const merged = [];
  for (const [a, b] of sorted) {
    const last = merged[merged.length - 1];
    if (last && a <= last[1] + 0.001) last[1] = Math.max(last[1], b);
    else merged.push([a, b]);
  }
  return merged;
}

function edRemoved(spans = edTrims()) {
  return spans.reduce((sum, [a, b]) => sum + b - a, 0);
}

function edCommitTrims(spans) {
  const merged = edMergedTrims(spans);
  if (merged.length > TRIM_MAX) { haptic("warning"); toast(tr("ed.trim_limit")); return false; }
  if (edTotal() - edRemoved(merged) < 0.5 - 1e-6) { haptic("warning"); toast(tr("ed.trim_all")); return false; }
  edCommit(() => {
    if (merged.length) editor.edits.trim = merged;
    else delete editor.edits.trim;
  });
  return true;
}

// Точные координаты в секундах готового ролика, а не исходника.
function edRangeValue(input) {
  const raw = input.value.trim().replace(",", ".");
  if (!/^\d+(?:\.\d{0,3})?$/.test(raw)) return null;
  const sec = Number(raw);
  return Number.isFinite(sec) && sec >= 0 && sec <= edTotal() ? Math.round(sec * 1000) / 1000 : null;
}

function edDraftRange() {
  if (!editor.trimMode || !editor.data) return null;
  const a = edRangeValue($("#ed-trim-start")), b = edRangeValue($("#ed-trim-end"));
  return a !== null && b !== null && Math.round((b - a) * 1000) >= Math.round(TRIM_MIN * 1000) ? [a, b] : null;
}

function edClearRange() {
  $("#ed-trim-start").value = $("#ed-trim-end").value = "";
}

function renderEdRange() {
  const range = edDraftRange();
  const total = editor.data ? edTotal() : 0;
  const button = $("#ed-trim-range-delete");
  button.disabled = !range;
  const line = $("#ed-range-line"), film = $("#ed-range-strip");
  if (line) {
    line.hidden = !range;
    if (range && total) { line.style.left = `${range[0] / total * 100}%`; line.style.width = `${(range[1] - range[0]) / total * 100}%`; }
  }
  if (film) {
    film.hidden = !range;
    if (range) { film.style.left = `${Math.round($("#ed-strip").clientWidth / 2) + range[0] * edPps()}px`; film.style.width = `${Math.max(2, (range[1] - range[0]) * edPps())}px`; }
  }
  if (editor.data && editor.trimMode) {
    $("#ed-trim-summary").textContent = tr("ed.trim_summary", {left: edClock(Math.max(0, total - edRemoved())), cut: edRemoved().toFixed(2)});
  }
}

function edMarkRange(which) {
  if (!editor.trimMode) return;
  $("#ed-trim-" + which).value = edStripTime().toFixed(3);
  haptic();
  renderEdRange();
}

function edDeleteRange() {
  const range = edDraftRange();
  if (!range) { haptic("warning"); toast(tr("ed.trim_invalid")); return; }
  if (edCommitTrims([...edTrims(), range])) {
    edClearRange();
    renderEdRange();
  }
}

// Пока плеер играет, вырезанное перескакивается: ролик звучит так, как соберётся.
function edSkipTrims(video) {
  if (video.paused) return;
  const t = video.currentTime;
  for (const [a, b] of edTrims()) {
    if (t >= a - 0.01 && t < b) {
      try { video.currentTime = b; } catch (_) { /* видео ещё не готово */ }
      return;
    }
  }
}

// Границы кусков: начало, конец, разрезы и края вырезанного.
function edBounds() {
  const total = edTotal();
  const out = [];
  const all = [0, total, ...editor.splits, ...edTrims().flat()].sort((a, b) => a - b);
  for (const t of all) {
    if (t < 0 || t > total + 1e-6) continue;
    if (!out.length || t - out[out.length - 1] > 0.02) out.push(Math.min(t, total));
  }
  return out;
}

function edPieces() {
  const bounds = edBounds();
  const trims = edTrims();
  const pieces = [];
  for (let k = 0; k + 1 < bounds.length; k += 1) {
    const a = bounds[k];
    const b = bounds[k + 1];
    const mid = (a + b) / 2;
    pieces.push({ a, b, cut: trims.some(([x, y]) => mid >= x && mid <= y) });
  }
  return pieces;
}

const samePiece = (p, q) => !!p && !!q && Math.abs(p.a - q.a) < 1e-3 && Math.abs(p.b - q.b) < 1e-3;

// Вернуть [a, b] из вырезанного: кусок снова в ролике.
function edUncut(a, b) {
  const out = [];
  for (const [x, y] of edTrims()) {
    if (y <= a + 1e-3 || x >= b - 1e-3) { out.push([x, y]); continue; }
    if (x < a - 1e-3) out.push([x, a]);
    if (y > b + 1e-3) out.push([b, y]);
  }
  return out.filter(([x, y]) => y - x >= TRIM_MIN - 1e-9);
}

function edPps() {
  return STRIP_ZOOM[Math.max(0, Math.min(STRIP_ZOOM.length - 1, editor.zoom))];
}

function edTrimToggle() {
  if (!editor.data) return;
  const video = $("#ed-video");
  if (!video.paused) video.pause();
  editor.trimMode = !editor.trimMode;
  editor.pick = null;
  edClearRange();
  renderEdTrim();
  renderEdLine();
  if (editor.trimMode) edStripFollow(video.currentTime || 0);
}

// Время под белой чертой.
function edStripTime() {
  const strip = $("#ed-strip");
  return Math.min(edTotal(), Math.max(0, (strip.scrollLeft || 0) / edPps()));
}

// Браузер округляет и ограничивает scrollLeft. Запоминаем фактическую
// позицию, чтобы отличить прокрутку плеера от ручной даже на соседних кадрах.
function edPositionStrip(strip, time) {
  strip.scrollLeft = Math.max(0, time) * edPps();
  editor.autoStripLeft = strip.scrollLeft;
}

function edStripFollow(t) {
  const strip = $("#ed-strip");
  if (!editor.trimMode || !strip || editor.stripTouch) return;
  edPositionStrip(strip, t);
  renderEdTrimFoot();
}

// Лента целиком: кадры, куски, разрезы. Перерисовывается на правку и смену
// масштаба; на каждый кадр плеера только едет прокрутка.
function renderEdStrip() {
  const strip = $("#ed-strip");
  const track = $("#ed-strip-track");
  const total = edTotal();
  const pps = edPps();
  const pad = Math.round(strip.clientWidth / 2);
  const width = Math.max(1, total * pps);
  track.style.width = `${width + 2 * pad}px`;
  const s = editor.data.strip;
  const cell = Math.max(16, Math.round(STRIP_HEIGHT * (s ? s.w / s.h : 9 / 16)));
  const frames = [];
  for (let x = 0; x < width; x += cell) {
    const style = [`left:${pad + x}px`, `width:${Math.min(cell, width - x)}px`];
    if (s && s.url) {
      // Кадр ячейки — тот, что под её левым краем; спрайт — сетка `cols` в ряд.
      const k = Math.min(s.count - 1, Math.floor(x / pps / s.step));
      const k2 = STRIP_HEIGHT / s.h;
      style.push(
        `background-image:url("${s.url}")`,
        `background-size:${(s.cols * s.w * k2).toFixed(1)}px auto`,
        `background-position:${(-(k % s.cols) * s.w * k2).toFixed(1)}px ${(-Math.floor(k / s.cols) * STRIP_HEIGHT).toFixed(1)}px`,
      );
    }
    frames.push(el("i", { class: "ed-strip__frame", style: style.join(";") }));
  }
  const pieces = edPieces().map((p) => el("i", {
    class: `ed-strip__piece${p.cut ? " is-cut" : ""}${samePiece(p, editor.pick) ? " is-picked" : ""}`,
    style: `left:${pad + p.a * pps}px;width:${Math.max(2, (p.b - p.a) * pps)}px`,
  }));
  const marks = edBounds().slice(1, -1).map((t) => el("i", { class: "ed-strip__split", style: `left:${pad + t * pps}px` }));
  track.replaceChildren(...frames, ...pieces, ...marks, el("i", {class: "ed-strip__range", id: "ed-range-strip", hidden: true}));
  renderEdRange();
}

function renderEdTrimFoot() {
  if (!editor.trimMode) return;
  const pick = editor.pick;
  const del = $("#ed-trim-del");
  del.disabled = !pick;
  del.textContent = tr(pick && pick.cut ? "ed.trim_restore" : "ed.trim_delete");
  del.classList.toggle("is-restore", !!(pick && pick.cut));
  $("#ed-trim-len").textContent = pick
    ? tr(pick.cut ? "ed.trim_piece_cut" : "ed.trim_piece", { s: (pick.b - pick.a).toFixed(2), t: `${edClock(pick.a)}–${edClock(pick.b)}` })
    : edClock(edStripTime());
}

function renderEdTrim() {
  const panel = $("#ed-trim-panel");
  if (!panel) return;
  panel.hidden = !editor.trimMode;
  $("#ed-trim").classList.toggle("is-on", !!editor.trimMode);
  if (!editor.trimMode || !editor.data) return;
  // Выбранный кусок после правки или отмены: тот же, если ещё есть, — с новым
  // «вырезан ли», иначе выбор снимается.
  editor.pick = edPieces().find((p) => samePiece(p, editor.pick)) || null;
  const keep = edStripTime();
  renderEdStrip();
  edPositionStrip($("#ed-strip"), keep);
  renderEdTrimFoot();
}

function edTrimSplit() {
  const t = edStripTime();
  const total = edTotal();
  if (t < 0.05 || t > total - 0.05 || edBounds().some((b) => Math.abs(b - t) < TRIM_MIN)) {
    haptic("warning");
    toast(tr("ed.trim_edge"));
    return;
  }
  editor.splits = [...editor.splits, Math.round(t * 1000) / 1000].sort((a, b) => a - b);
  // Только что отрезанный кусок слева от черты — его чаще всего и удаляют.
  editor.pick = null;
  haptic();
  renderEdTrim();
  renderEdLine();
}

function edTrimDelete() {
  const pick = editor.pick;
  if (!pick) { toast(tr("ed.trim_pick")); return; }
  edCommitTrims(pick.cut ? edUncut(pick.a, pick.b) : [...edTrims(), [pick.a, pick.b]]);
}

function edTrimZoom(step) {
  const t = edStripTime();
  const next = Math.max(0, Math.min(STRIP_ZOOM.length - 1, editor.zoom + step));
  if (next === editor.zoom) return;
  editor.zoom = next;
  haptic();
  renderEdStrip();
  edPositionStrip($("#ed-strip"), t);
}

function edChoiceSheet(n, field, values, prefix) {
  const v = edScene(n);
  openSheet(tr(`ed.${field}`), values.map((value) =>
    el("button", {
      class: `option-row${v[field] === value ? " is-active" : ""}`, type: "button",
      onclick: () => { closeSheet(); edPatch(n, { [field]: value }); },
    }, [el("span", { text: tr(`${prefix}${value}`) }), v[field] === value ? icon("check", 18) : null])));
}

// Фото с телефона — десятки мегапикселей; серверу и ролику столько не нужно.
async function shrinkImage(file) {
  try {
    const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
    const k = Math.min(1, 1600 / Math.max(bitmap.width, bitmap.height));
    const canvas = el("canvas");
    canvas.width = Math.round(bitmap.width * k);
    canvas.height = Math.round(bitmap.height * k);
    canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.88));
    return blob || file;
  } catch (_) {
    return file; // браузер не разобрал — пусть попробует сервер
  }
}

async function uploadPicture(file) {
  const body = await shrinkImage(file);
  return api("/api/edit-media", { method: "POST", body, raw: true });
}

function edMediaSheet(n) {
  const data = editor.data;
  const thumbs = editor.photoThumbs;
  const limit = data.limits.photos;
  const hint = el("p", { class: "muted small" });
  const list = el("div", { class: "clips__list ed-photos" });
  const input = el("input", { type: "file", accept: "image/*", multiple: true, hidden: true });
  const pick = el("button", { class: "cta cta--slim", type: "button", onclick: () => input.click() }, [
    el("span", { class: "cta__title", "aria-live": "polite", text: tr("ed.upload") }),
  ]);
  const remove = el("button", {
    class: "btn-soft ed-remove", type: "button", text: tr("ed.remove_pic"), onclick: () => save([]),
  });
  const done = el("button", {
    class: "btn-soft ed-remove", type: "button", text: tr("ed.done"), onclick: closeSheet,
  });

  function save(keys) {
    edPatch(n, { media: keys.length ? { op: "set", keys } : { op: "remove" } });
    render();
  }

  function render() {
    const { photos, media, words } = edScene(n);
    remove.hidden = !media || !!photos.length;
    done.hidden = !photos.length;
    pick.hidden = photos.length >= limit || !words.length;
    hint.textContent = tr("ed.media_hint", { n: limit }) + (remove.hidden ? "" : " " + tr("ed.replace_pic"));
    list.replaceChildren(...photos.map((key, i) => {
      const number = { n: i + 1 };
      const thumb = el("span", { class: "clip__thumb" }, [icon("film", 20)]);
      // Только для уже собранной версии: новые миниатюры приходят с загрузкой.
      if (!thumbs.has(key)) {
        thumbs.set(key, api(`/api/edit-media?key=${encodeURIComponent(key)}`)
          .then((res) => res.thumb).catch(() => { thumbs.delete(key); }));
      }
      thumbs.get(key).then((url) => {
        if (!url) return;
        thumb.style.backgroundImage = `url(${url})`;
        thumb.classList.add("has-image");
      });
      function move(delta) {
        const keys = photos.slice();
        [keys[i], keys[i + delta]] = [keys[i + delta], keys[i]];
        save(keys);
      }
      return el("div", { class: "clip" }, [
        thumb,
        el("span", { class: "clip__text" }, [el("b", { text: tr("ed.photo", number) })]),
        el("button", {
          class: "clip__remove", type: "button", "aria-label": tr("ed.earlier", number),
          disabled: i === 0, onclick: () => move(-1),
        }, [icon("arrow", 18, "ed-earlier")]),
        el("button", {
          class: "clip__remove", type: "button", "aria-label": tr("ed.later", number),
          disabled: i === photos.length - 1, onclick: () => move(1),
        }, [icon("arrow", 18, "ed-later")]),
        el("button", {
          class: "clip__remove", type: "button", "aria-label": tr("ed.remove_photo", number),
          onclick: () => save(photos.filter((_, j) => i !== j)),
        }, [icon("close", 18)]),
      ]);
    }));
  }

  input.addEventListener("change", async () => {
    const files = Array.from(input.files || []);
    input.value = "";
    if (!files.length || pick.disabled) return;
    const keys = edScene(n).photos.slice();
    if (keys.length + files.length > limit) {
      popup(tr("err.title"), tr("ed.photo_limit", { n: limit }));
      return;
    }
    pick.disabled = remove.disabled = done.disabled = true;
    list.inert = true;
    const failed = [];
    let error = "";
    // По одному: сохраняем порядок выбора и не декодируем сразу несколько
    // больших фото на телефоне. Вся пачка отменяется одним нажатием.
    for (const [i, file] of files.entries()) {
      pick.firstChild.textContent = tr("ed.upload_progress", { n: i + 1, m: files.length });
      try {
        const got = await uploadPicture(file);
        keys.push(got.key);
        thumbs.set(got.key, Promise.resolve(got.thumb));
      } catch (e) {
        failed.push(file.name);
        error = e.message;
      }
      // Лист закрыли или открыли другой ролик, пока шёл запрос.
      if (!input.isConnected || data !== editor.data) return;
    }
    pick.disabled = remove.disabled = done.disabled = false;
    list.inert = false;
    pick.firstChild.textContent = tr("ed.upload");
    if (failed.length < files.length) save(keys);
    if (failed.length) popup(tr("err.title"), tr("ed.upload_error", { files: failed.join(", "), error }));
  });
  render();
  openSheet(tr("ed.media"), [hint, list, input, pick, remove, done]);
}

function editorMusicSource(d, edits) {
  if (edits.music === "off") return "off";
  if (edits.music_auto) return "auto";
  if (edits.music_upload || edits.music_track) return "own";
  return d.music && (!d.music.off || edits.music === "on") ? "current" : "off";
}

function clearEditorMusicSource(edits) {
  for (const key of ["music", "music_auto", "music_upload", "music_track"]) delete edits[key];
}

function edMusicSettings(d) {
  const tracks = d.music_catalog || [];
  if (!tracks.length && !d.music && !d.music_upload && !d.music_auto) return [];

  const current = tracks.find((track) => track.key === d.music?.track);
  const baseVolume = normalizedMusicVolume(d.music?.volume);
  let draftOwn = false;
  let busy = false;
  const modeButtons = ["off", "auto", "own"].map((mode) => el("button", {
    type: "button", text: tr(`music.${mode}`), "data-editor-music-mode": mode,
    onclick: () => selectMode(mode),
  }));
  if (d.music) modeButtons.unshift(el("button", {
    type: "button", text: tr("music.current"), "data-editor-music-mode": "current",
    onclick: () => selectMode("current"),
  }));
  const modes = el("div", { class: "seg seg--wide music__modes ed-music-modes", role: "group", "aria-label": tr("music.title") }, modeButtons);
  const fileInput = el("input", { type: "file", accept: "audio/*,.mp3,.m4a,.wav,.flac,.ogg,.opus,.aac", hidden: true });
  const uploadButton = el("button", {
    class: "btn-soft music__upload", type: "button", text: tr("music.upload"), onclick: () => fileInput.click(),
  });
  const linkInput = el("input", {
    class: "ed-input", type: "url", inputmode: "url", autocomplete: "off", autocapitalize: "off", spellcheck: "false",
    placeholder: tr("music.placeholder"), "aria-label": tr("music.placeholder"),
  });
  const rightsInput = el("input", { type: "checkbox" });
  const rights = el("label", { class: "music__rights" }, [rightsInput, el("span", { text: tr("music.rights") })]);
  const linkButton = el("button", { type: "button", class: "btn-soft music__upload", text: tr("music.check_link"), onclick: () => {
    if (!rightsInput.checked || !isDirectAudioUrl(linkInput.value.trim())) return;
    void loadTrack("music-link", { body: { url: linkInput.value.trim(), rights_confirmed: true } }, tr("music.custom_ready"));
  } });
  const picker = el("select", { id: "ed-music-track", class: "ed-input", "aria-label": tr("music.catalog") });
  const uploadStatus = el("p", { class: "music__hint", role: "status", "aria-live": "polite" });
  const own = el("div", { class: "music__own" }, [
    d.music_upload ? fileInput : null, d.music_upload ? uploadButton : null,
    d.music_upload ? el("p", { class: "music__hint", text: tr("music.link_hint") }) : null,
    d.music_upload ? linkInput : null, d.music_upload ? rights : null, d.music_upload ? linkButton : null,
    uploadStatus, picker,
  ].filter(Boolean));
  const player = el("audio", {
    class: "ed-music-preview", controls: true, preload: "metadata", "aria-label": tr("ed.music.preview"),
    onplay: () => $("#ed-video").pause(),
  });
  const playbackError = el("p", { class: "muted", role: "status", hidden: true, text: tr("ed.music.preview_error") });
  player.addEventListener("error", () => { playbackError.hidden = false; });
  const level = el("input", { type: "range", id: "ed-music-volume", min: "0", max: "100", step: "1", "aria-label": tr("ed.music.volume") });
  const value = el("output", { for: "ed-music-volume" });
  const volume = el("div", { class: "music__volume" }, [
    el("label", { for: "ed-music-volume" }, [el("span", { text: tr("ed.music.volume") }), value]), level,
  ]);

  function updateControls() {
    const source = editorMusicSource(d, editor.edits);
    const mode = draftOwn ? "own" : source;
    const { music_track: libraryKey, music_upload: uploadId } = editor.edits;
    for (const button of modeButtons) {
      const key = button.dataset.editorMusicMode;
      button.classList.toggle("is-active", key === mode);
      button.setAttribute("aria-pressed", String(key === mode));
      button.disabled = busy || (key === "auto" && !d.music_auto) || (key === "own" && !d.music_upload && !tracks.length);
    }
    own.hidden = mode !== "own";
    picker.hidden = !tracks.length && !editor.musicFiles.size;
    // A manually picked local catalog track remains available.
    picker.replaceChildren(el("option", { value: "", text: tr("music.catalog") }),
      ...tracks.map((track) => el("option", { value: track.key, text: track.title })),
      ...Array.from(editor.musicFiles, ([id, file]) => el("option", { value: `upload:${id}`, text: file.name })),
    );
    picker.value = uploadId ? `upload:${uploadId}` : libraryKey || "";
    picker.disabled = busy;
    uploadButton.disabled = busy;
    rightsInput.disabled = busy;
    linkInput.disabled = busy;
    linkButton.disabled = busy || !rightsInput.checked || !isDirectAudioUrl(linkInput.value.trim());
    uploadStatus.textContent = busy ? tr("music.checking") : draftOwn ? tr("music.need_track") : uploadId || libraryKey ? tr("music.custom_ready") : "";

    volume.hidden = source === "off" || draftOwn;
    const n = normalizedMusicVolume(editor.edits.music_volume ?? baseVolume);
    level.value = String(n);
    value.textContent = `${n}%`;
    level.disabled = busy;
    const url = draftOwn || source === "off" || source === "auto" ? null
      : uploadId ? editor.musicFiles.get(uploadId)?.url
      : libraryKey ? tracks.find((t) => t.key === libraryKey)?.url : current?.url || d.music?.upload_url;
    player.hidden = !url;
    if (url && player.getAttribute("src") !== url) {
      player.pause();
      playbackError.hidden = true;
      player.src = url;
    } else if (!url && player.hasAttribute("src")) {
      player.pause(); player.removeAttribute("src"); player.load(); playbackError.hidden = true;
    }
    try { player.volume = n / 100; } catch (_) {}
  }

  function selectMode(mode) {
    if (busy) return;
    if (mode === "own") {
      draftOwn = editorMusicSource(d, editor.edits) !== "own";
      updateControls();
      return;
    }
    draftOwn = false;
    edCommit(() => {
      clearEditorMusicSource(editor.edits);
      if (mode === "off") {
        if (d.music && !d.music.off) editor.edits.music = "off";
        delete editor.edits.music_volume;
      } else if (mode === "auto") {
        editor.edits.music_auto = true;
        editor.edits.music_volume = normalizedMusicVolume(editor.edits.music_volume ?? baseVolume);
      } else if (mode === "current") {
        if (d.music?.off) editor.edits.music = "on";
        if (editor.edits.music_volume === baseVolume) delete editor.edits.music_volume;
      }
    });
    updateControls();
  }

  function pickTrack(key) {
    if (!key) { draftOwn = true; updateControls(); return; }
    draftOwn = false;
    edCommit(() => {
      clearEditorMusicSource(editor.edits);
      if (key.startsWith("upload:")) editor.edits.music_upload = key.slice("upload:".length);
      else editor.edits.music_track = key;
      editor.edits.music_volume = normalizedMusicVolume(editor.edits.music_volume ?? baseVolume);
    });
    updateControls();
  }

  async function loadTrack(route, request, name) {
    if (busy || editor.busy) return;
    busy = true;
    updateControls();
    try {
      const saved = await api(`/api/jobs/${editor.jobId}/${route}`, { method: "POST", ...request });
      if (!own.isConnected || editor.data !== d || editor.busy) return;
      if (!saved.id) throw new Error(tr("music.need_track"));
      editor.musicFiles.set(saved.id, { name, url: saved.url });
      pickTrack(`upload:${saved.id}`);
    } catch (e) {
      if (own.isConnected && editor.data === d) popup(tr("err.title"), e.message);
    } finally {
      busy = false;
      if (own.isConnected && editor.data === d) updateControls();
    }
  }

  level.addEventListener("input", () => {
    const n = normalizedMusicVolume(Number(level.value));
    value.textContent = `${n}%`;
    try { player.volume = n / 100; } catch (_) {}
  });
  level.addEventListener("change", () => {
    const n = normalizedMusicVolume(Number(level.value));
    edCommit(() => {
      if (n === baseVolume && !editor.edits.music_auto && !editor.edits.music_track && !editor.edits.music_upload) delete editor.edits.music_volume;
      else editor.edits.music_volume = n;
    });
  });
  picker.addEventListener("change", () => pickTrack(picker.value));
  fileInput.addEventListener("change", () => {
    const file = fileInput.files?.[0];
    fileInput.value = "";
    if (file) void loadTrack("music-upload", { body: file, raw: true }, file.name);
  });
  linkInput.addEventListener("input", () => { rightsInput.checked = false; updateControls(); });
  rightsInput.addEventListener("change", updateControls);
  updateControls();
  return [el("div", { class: "label", text: tr("ed.music.title") }), modes, own, player, playbackError, volume];
}

function edGeneralSheet() {
  const d = editor.data;
  if (!d) return;
  const parts = [];
  if (d.progress_available) {
    const box = el("input", {type: "checkbox", role: "switch", id: "ed-progress-switch", "aria-label": tr("opt.progress"), checked: editor.progress});
    box.addEventListener("change", () => edCommit(() => { editor.progress = box.checked; }));
    parts.push(el("div", {class: "toggle-row ed-progress-toggle"}, [
      el("label", {class: "toggle-row__label", for: "ed-progress-switch"}, [
        el("b", {text: tr("opt.progress")}), el("span", {class: "muted small", text: tr("ed.progress_hint")}),
      ]), el("label", {class: "switch"}, [box, el("span")]),
    ]));
  }
  if (d.title !== null && d.title !== undefined) {
    const limit = (d.limits && d.limits.title) || 80;
    const input = el("input", { class: "ed-input", type: "text", maxlength: String(limit), enterkeyhint: "done" });
    input.value = editor.edits.title !== undefined ? editor.edits.title : d.title;
    input.addEventListener("change", () => {
      const text = input.value.trim().replace(/\s+/g, " ");
      edCommit(() => { if (text === d.title) delete editor.edits.title; else editor.edits.title = text; });
    });
    parts.push(el("div", { class: "label", text: tr("ed.title") }), input);
  }
  parts.push(...edMusicSettings(d));
  parts.push(el("div", { class: "label", text: tr("ed.grade") }));
  parts.push(...[true, false].map((on) => el("button", {
    class: `option-row${on === editor.grade ? " is-active" : ""}`, type: "button",
    onclick: () => { closeSheet(); edCommit(() => { editor.grade = on; }); },
  }, [el("span", { text: tr(on ? "ed.grade.on" : "ed.grade.off") }), on === editor.grade ? icon("check", 18) : null])));
  parts.push(el("div", { class: "label", text: tr("edit.color") }));
  parts.push(el("div", { class: "ed-words" }, state.boot.accents.map((a) =>
    el("button", {
      class: `swatch${a.key === editor.accent ? " is-active" : ""}`, type: "button",
      onclick: () => { closeSheet(); edCommit(() => { editor.accent = a.key; }); },
    }, [el("i", { class: "swatch__dot", style: `background:${a.color || "#F3D28F"}` }), el("span", { text: a.title })]))));
  parts.push(el("div", { class: "label", text: tr("edit.style") }));
  parts.push(...state.boot.presets.map((p) =>
    el("button", {
      class: `option-row${p.name === editor.preset ? " is-active" : ""}`, type: "button",
      onclick: () => { closeSheet(); edCommit(() => { editor.preset = p.name; }); },
    }, [el("span", { text: p.label || p.title }), p.name === editor.preset ? icon("check", 18) : null])));
  openSheet(tr("ed.general"), parts);
}

// Подтверждение — своим листом, а не окном Telegram: `showConfirm` на части
// клиентов молча не открывался, и «Собрать» не делала ничего (28.11.2026).
// Закрытый любым способом лист — это «нет».
let confirmDone = null;
function askConfirm(title, message, okLabel) {
  return new Promise((done) => {
    openSheet(title, [
      message ? el("p", { class: "confirm-text", text: message }) : null,
      el("button", {
        class: "cta cta--slim", type: "button",
        onclick: () => { confirmDone = null; closeSheet(); done(true); },
      }, [el("span", { class: "cta__title", text: okLabel })]),
      el("button", { class: "btn-soft ed-remove", type: "button", text: tr("ed.cancel"), onclick: () => closeSheet() }),
    ].filter(Boolean));
    confirmDone = done;
  });
}

async function edBuild() {
  const d = editor.data;
  if (!d || editor.busy) return;
  if (!edDirty()) { haptic("warning"); toast(tr("ed.nothing")); return; }
  const cost = d.cost || 0;
  // Не хватает токенов — в тарифы; правки остаются и ждут возвращения.
  if (cost > 0 && state.boot.user.balance < cost) {
    // Молча уводить в тарифы нельзя: человек нажал «Собрать» и не понял, почему ничего не собралось.
    haptic("warning");
    go("tariffs");
    popup(tr("ed.no_tokens_title"), tr("ed.no_tokens", { c: tokensText(cost), n: state.boot.user.balance }));
    return;
  }
  // Спрашиваем, только когда сборка стоит токенов: бесплатную подтверждать незачем.
  if (cost && !(await askConfirm(tr("ed.confirm_title"), tr("ed.confirm", { c: tokensText(cost) }), tr("ed.build")))) return;
  editor.busy = true;
  renderEdBuild();
  toast(tr("ed.sending"));
  try {
    const res = await api(`/api/jobs/${editor.jobId}/edit`, {
      method: "POST", body: { edits: editor.edits, preset: editor.preset, accent: editor.accent, grade: editor.grade, progress: editor.progress },
    });
    haptic("success");
    editor.data = null; // правки ушли в сборку — выходим без вопроса «правки пропадут»
    await refreshBoot();
    state.jobs = [res.job, ...state.jobs.filter((j) => j.id !== res.job.id)];
    state.jobsLoaded = true;
    toast(tr("ed.started", { n: res.job.version }));
    go("videos", { replace: true });
  } catch (e) {
    haptic("error");
    if (e.status === 402) { await refreshBoot(); go("tariffs"); }
    popup(tr("err.title"), e.message);
  } finally {
    editor.busy = false;
    renderEdBuild();
  }
}

function initEditor() {
  const video = $("#ed-video");
  const player = $("#ed-player");
  const cards = $("#ed-cards");
  // На iPhone до нажатия «играть» приходят только метаданные: ждать первого
  // кадра значило бы крутить загрузку вечно.
  for (const ready of ["loadedmetadata", "loadeddata", "canplay", "error"]) {
    video.addEventListener(ready, () => player.classList.remove("is-loading"));
  }
  video.addEventListener("waiting", () => player.classList.add("is-loading"));
  video.addEventListener("playing", () => { player.classList.remove("is-loading"); player.classList.add("is-playing"); });
  video.addEventListener("pause", () => player.classList.remove("is-playing"));
  video.addEventListener("ended", () => player.classList.remove("is-playing"));
  // Перескок вырезанного: на каждом кадре, где браузер это умеет, иначе по
  // timeupdate (4 раза в секунду — короткий кусок может проскочить).
  let skipLoop = 0;
  video.addEventListener("playing", () => {
    if (!video.requestVideoFrameCallback) return;
    const id = ++skipLoop;
    const tick = () => {
      if (id !== skipLoop || video.paused || !editor.data) return;
      edSkipTrims(video);
      // Лента едет за плеером плавно, а не скачками `timeupdate`.
      if (editor.trimMode) edStripFollow(video.currentTime);
      video.requestVideoFrameCallback(tick);
    };
    video.requestVideoFrameCallback(tick);
  });
  video.addEventListener("timeupdate", () => {
    if (!editor.data) return;
    edSkipTrims(video);
    syncEdClock();
    if (video.paused) return;
    const n = edSceneAt(video.currentTime);
    if (n !== editor.current) edSetCurrent(n, { scroll: true });
  });
  $("#ed-play").addEventListener("click", () => {
    haptic();
    if (video.paused) video.play().catch(() => { /* автозапуск запрещён — нажмут ещё раз */ });
    else video.pause();
  });
  $("#ed-mute").addEventListener("click", () => {
    video.muted = !video.muted;
    player.classList.toggle("is-muted", video.muted);
    haptic();
  });
  // Шкала тянется пальцем, а не только тыкается: указатель захватывается, и
  // движение за пределы полоски не теряется. Пока тянут, кадр и время идут за
  // пальцем, а карточка встаёт на свою сцену, когда палец отпустили — лента,
  // прокручиваясь на каждом шаге, дёргала бы весь экран.
  const line = $("#ed-line");
  let dragging = false;
  let wasPlaying = false;
  const seekTo = (ev, final) => {
    const box = line.getBoundingClientRect();
    const share = Math.min(1, Math.max(0, (ev.clientX - box.left) / box.width));
    const time = share * (editor.data.duration || video.duration || 0);
    try {
      if (!final && video.fastSeek) video.fastSeek(time);
      else video.currentTime = time;
    } catch (_) { /* видео ещё не готово */ }
    const knob = $("#ed-knob");
    if (knob) knob.style.left = `${share * 100}%`;
    const n = edSceneAt(time);
    if (final || n !== editor.current) edSetCurrent(n, { scroll: final });
    if (editor.trimMode) edStripFollow(time);
    $("#ed-time").textContent = `${edTime(time)} / ${edTime(editor.data.duration || video.duration || 0)}`;
  };
  line.addEventListener("pointerdown", (ev) => {
    if (!editor.data || (ev.pointerType === "mouse" && ev.button !== 0)) return;
    dragging = true;
    wasPlaying = !video.paused;
    if (wasPlaying) video.pause();
    try { line.setPointerCapture(ev.pointerId); } catch (_) { /* старый WebView */ }
    line.classList.add("is-dragging");
    seekTo(ev, false);
    ev.preventDefault();
  });
  line.addEventListener("pointermove", (ev) => { if (dragging) seekTo(ev, false); });
  const release = (ev) => {
    if (!dragging) return;
    dragging = false;
    line.classList.remove("is-dragging");
    if (ev.type !== "pointercancel") seekTo(ev, true);
    if (wasPlaying) video.play().catch(() => { /* автозапуск запрещён */ });
    haptic();
  };
  line.addEventListener("pointerup", release);
  line.addEventListener("pointercancel", release);
  // Палец остановил ленту — текущей становится карточка по центру.
  let settle = null;
  cards.addEventListener("scroll", () => {
    clearTimeout(settle);
    settle = setTimeout(() => {
      if (!editor.data || Date.now() < editor.quietUntil) return;
      const mid = cards.scrollLeft + cards.clientWidth / 2;
      let best = 0;
      let gap = Infinity;
      for (const [n, card] of [...cards.children].entries()) {
        const d = Math.abs(card.offsetLeft + card.offsetWidth / 2 - mid);
        if (d < gap) { gap = d; best = n; }
      }
      if (best !== editor.current) { $("#ed-video").pause(); edSetCurrent(best, { seek: true }); }
    }, 140);
  }, { passive: true });
  $("#ed-undo").addEventListener("click", edUndo);
  $("#ed-redo").addEventListener("click", edRedo);
  $("#ed-general").addEventListener("click", () => { haptic(); edGeneralSheet(); });
  $("#ed-trim").addEventListener("click", () => { haptic(); edTrimToggle(); });
  $("#ed-trim-done").addEventListener("click", () => { haptic(); edTrimToggle(); });
  $("#ed-trim-split").addEventListener("click", edTrimSplit);
  $("#ed-trim-del").addEventListener("click", edTrimDelete);
  for (const which of ["start", "end"]) {
    $("#ed-trim-" + which).addEventListener("input", renderEdRange);
    $("#ed-trim-mark-" + which).addEventListener("click", () => edMarkRange(which));
  }
  $("#ed-trim-range-delete").addEventListener("click", edDeleteRange);
  $("#ed-zoom-in").addEventListener("click", () => edTrimZoom(1));
  $("#ed-zoom-out").addEventListener("click", () => edTrimZoom(-1));
  // Лента: палец листает её, плеер встаёт на кадр под чертой. Прокрутку,
  // которую сделал сам плеер (`edStripFollow`), не считаем — иначе они гоняли
  // бы друг друга. Тап по ленте без прокрутки выбирает кусок.
  const strip = $("#ed-strip");
  let settleStrip = null;
  let frameAsked = false;
  strip.addEventListener("scroll", () => {
    if (!editor.trimMode || !editor.data || strip.scrollLeft === editor.autoStripLeft) return;
    editor.autoStripLeft = null;
    editor.stripTouch = true;
    clearTimeout(settleStrip);
    settleStrip = setTimeout(() => {
      editor.stripTouch = false;
      try { video.currentTime = edStripTime(); } catch (_) { /* видео ещё не готово */ }
      syncEdClock();
    }, 160);
    if (!video.paused) video.pause();
    if (frameAsked) return;
    frameAsked = true;
    requestAnimationFrame(() => {
      frameAsked = false;
      const t = edStripTime();
      try {
        if (video.fastSeek) video.fastSeek(t);
        else video.currentTime = t;
      } catch (_) { /* видео ещё не готово */ }
      const total = edTotal();
      const knob = $("#ed-knob");
      if (knob && total) knob.style.left = `${(t / total) * 100}%`;
      $("#ed-time").textContent = `${edTime(t)} / ${edTime(total)}`;
      const n = edSceneAt(t);
      if (n !== editor.current) edSetCurrent(n);
      renderEdTrimFoot();
    });
  }, { passive: true });
  strip.addEventListener("click", (ev) => {
    if (!editor.trimMode || !editor.data) return;
    const box = $("#ed-strip-track").getBoundingClientRect();
    const pad = Math.round(strip.clientWidth / 2);
    const t = (ev.clientX - box.left - pad) / edPps();
    const piece = edPieces().find((p) => t >= p.a && t < p.b) || null;
    editor.pick = piece && !samePiece(piece, editor.pick) ? piece : null;
    haptic();
    renderEdTrim();
    renderEdLine();
  });
  $("#ed-build").addEventListener("click", edBuild);
}

// ------------------------------------------------------------------ «Обложка»

// Заказ обложки: ролик, стиль, надпись и кто на обложке. Рисует её сервер
// (`pipeline/cover.py`), сюда приходит только готовая картинка в «Результаты».
const cover = { jobId: null, style: null, text: "", typed: false, who: "graphic", format: "portrait", photoKey: null, all: false, order: null, busy: false };

// The selected photo and both paid orders have separate lifetimes. In
// particular a failed regeneration must not discard a usable prior photo.
const scene = { refs: null, busy: false, preview: null, photoId: null, generationId: null, renderId: null };
const sceneJob = id => state.jobs.find(j => j.id === id);
const sceneActive = id => !!id && state.jobs.some(j => j.id === id && isActive(j));

function selectedPhoto() {
  const job = sceneJob(scene.photoId);
  return job && isPhoto(job) && playable(job) ? job : null;
}

function useCoverPhoto(id) {
  const job = sceneJob(id);
  if (!job || !isPhoto(job) || !playable(job)) { toast(tr("photo.expired")); return; }
  if (scene.busy || cover.busy || sceneActive(scene.generationId) || sceneActive(scene.renderId)) {
    closeSheet();
    go("cover");
    return;
  }
  scene.photoId = id;
  scene.generationId = scene.renderId = null;
  $("#scene-form").hidden = true;
  $("#scene-status").textContent = $("#scene-render-status").textContent = "";
  cover.who = "ai";
  go("cover");
}

function sceneProgress(id, target) {
  if (!id) return;
  const job = sceneJob(id);
  const active = job && isActive(job);
  const message = active ? jobSub(job) : job && playable(job) ? "" : job?.error || tr("photo.expired");
  if (target.textContent !== message) target.textContent = message;
  target.classList.toggle("lab-warning", !active && !!message);
}

function scenePreviewReady() {
  return scene.preview?.status === "ready" && scene.preview.id === selectedPhoto()?.id;
}

function renderScenePreview(photo) {
  // A reused <img> can still paint the previous selection while its new src
  // loads. Replace the element and bind confirmation to this exact decode.
  if (scene.preview?.id !== photo?.id) {
    const image = el("img", { id: "scene-preview", alt: "" });
    $("#scene-preview").replaceWith(image);
    scene.preview = null;
    if (photo) {
      const attempt = { id: photo.id, status: "loading" };
      scene.preview = attempt;
      const finish = status => {
        if (scene.preview !== attempt || scene.photoId !== attempt.id) return;
        attempt.status = status;
        renderCoverCta();
      };
      image.dataset.id = photo.id;
      image.src = photo.thumb_url || photo.image_url;
      image.decode().then(() => finish("ready"), () => finish("failed"));
    }
  }
  const ready = scenePreviewReady();
  const failed = scene.preview?.status === "failed";
  $("#scene-selected").hidden = !ready;
  $("#scene-preview-wait").hidden = !photo || ready;
  $("#scene-preview-retry").hidden = !failed;
  const status = $("#scene-preview-status");
  const message = photo && !ready ? tr(failed ? "scene.preview_error" : "scene.preview_loading") : "";
  if (status.textContent !== message) status.textContent = message;
  status.classList.toggle("lab-warning", failed);
}

async function retryScenePreview() {
  const attempt = scene.preview;
  if (attempt?.status !== "failed") return;
  attempt.status = "loading";
  renderCoverCta();
  await loadJobs(); // Refresh signed URLs only, never resubmit either paid job.
  if (scene.preview !== attempt) return;
  scene.preview = null;
  renderCoverCta();
}

function renderScene() {
  const generated = sceneJob(scene.generationId);
  const pending = sceneActive(scene.generationId);
  const renderPending = sceneActive(scene.renderId);
  const offline = !state.boot.photo?.enabled;
  const price = state.boot.photo?.cost || 0;
  const short = state.boot.user.balance < price;
  const cost = coverCost();
  const status = $("#scene-status");
  const form = $("#scene-form");
  sceneProgress(scene.generationId, status);
  sceneProgress(scene.renderId, $("#scene-render-status"));
  if (generated && playable(generated)) {
    scene.renderId = null;
    $("#scene-render-status").textContent = "";
    scene.photoId = generated.id;
    scene.generationId = null;
    if (!form.contains(document.activeElement)) form.hidden = true;
  }
  const selected = selectedPhoto();
  if (scene.photoId && !selected) {
    scene.photoId = null;
    status.textContent = tr("photo.expired");
    status.classList.add("lab-warning");
    form.hidden = false;
  }
  renderScenePreview(selected);
  $("#scene-reuse").textContent = cost ? tr("scene.reuse", { price: tokensText(cost) }) : tr("ref.free");
  $("#scene-again").hidden = !form.hidden || offline;
  $("#scene-choose").disabled = scene.busy || cover.busy || pending || renderPending;
  $("#scene").classList.toggle("is-offline", offline);
  $("#scene-cost").textContent = offline ? tr("ref.offline") : !price && !cost ? tr("scene.free") : tr("scene.cost", {
    photo: price, cover: cost, total: tokensText(price + cost),
  });
  $("#scene-go").disabled = offline || scene.busy || cover.busy || pending || renderPending ||
    !scene.refs.ready() || !$("#scene-prompt").value.trim();
  $("#scene-go").textContent = offline ? tr("photo.go") : pending ? tr("scene.loading") : studio.orderLabel(
    short ? "cta.topup" : generated ? "scene.retry" : selected ? "scene.again" : "photo.go", scene.busy);
  const result = sceneJob(scene.renderId);
  $("#scene-result").hidden = !result || !playable(result);
  $("#scene-render").hidden = !scene.renderId && !$("#scene-render-status").textContent;
}

function trackSceneJob(job) {
  state.jobs = [job, ...state.jobs.filter(j => j.id !== job.id)];
  state.jobsLoaded = true;
  haptic("success");
  loadJobs();
}

function sceneFailure(error, target) {
  haptic("error");
  target.textContent = error.data?.error || tr(target.id === "scene-status" ? "photo.failed" : "scene.error");
  target.classList.add("lab-warning");
  if (error.status === 402 && state.screen === "cover") {
    go("tariffs");
    refreshBoot().catch(() => {});
  }
}

async function createScene() {
  if ($("#scene-go").disabled || scene.busy) return;
  if (state.boot.user.balance < state.boot.photo.cost) { go("tariffs"); return; }
  const body = { mode: "cover", format: cover.format, prompt: $("#scene-prompt").value.trim() };
  scene.busy = true;
  scene.generationId = null;
  $("#scene-status").textContent = "";
  $("#scene-inputs").inert = true;
  renderCoverCta();
  try {
    await scene.refs.upload(body);
    const { job } = await api("/api/photos", { method: "POST", body });
    scene.generationId = job.id;
    trackSceneJob(job);
  } catch (e) {
    sceneFailure(e, $("#scene-status"));
  } finally {
    scene.busy = false;
    $("#scene-inputs").inert = false;
    renderCoverCta();
  }
}

function coverReels() {
  return state.jobs.filter((j) => !isImage(j) && j.status === "done");
}
function coverStyles() {
  const styles = (state.boot.cover && state.boot.cover.styles) || [];
  if (!cover.order) return styles;
  return cover.order.map((key) => styles.find((s) => s.key === key)).filter(Boolean);
}
function coverLimit() {
  return (state.boot.cover && state.boot.cover.max_text) || 80;
}

function coverPickReel(job) {
  cover.jobId = job.id;
  // Надпись по умолчанию — заголовок ролика; набранную человеком не трогаем.
  if (!cover.typed && cover.who === "video") cover.text = (job.title || "").slice(0, coverLimit());
}

function renderCover() {
  const reels = coverReels();
  const box = $("#cover-reels");
  $("#cover-reel-card").hidden = cover.who !== "video";
  $("#cover-format").replaceChildren(...[["portrait", "9:16"], ["square", "1:1"], ["landscape", "16:9"]].map(([value, label]) =>
    el("button", { type: "button", role: "radio", "data-value": value, class: value === cover.format ? "is-active" : "",
      "aria-checked": value === cover.format ? "true" : "false", text: label,
      onclick: () => { cover.format = value; haptic(); renderCover(); } })));
  if (!state.jobsLoaded) {
    box.replaceChildren(el("div", { class: "skeleton skeleton--flat" }));
  } else if (!reels.length) {
    cover.jobId = null;
    box.replaceChildren(el("div", { class: "empty-line" }, el("b", { text: tr("cover.need_reel") })));
  } else {
    if (!reels.some((r) => r.id === cover.jobId)) coverPickReel(reels[0]);
    box.replaceChildren(...reels.map((r) =>
      el("button", {
        class: `cover-reel${r.id === cover.jobId ? " is-active" : ""}`, type: "button", role: "radio",
        "aria-checked": r.id === cover.jobId ? "true" : "false", "aria-label": `${jobTitle(r)} · ${jobSub(r)}`,
        onclick: () => { if (cover.jobId !== r.id) { coverPickReel(r); haptic(); renderCover(); } },
      }, [jobThumb(r)])));
  }

  const styles = coverStyles();
  if (!styles.some((s) => s.key === cover.style)) cover.style = styles.length ? styles[0].key : null;
  const shown = cover.all ? styles : styles.slice(0, 6);
  // Выбранный стиль виден всегда: в свёрнутой сетке он занимает последнее место.
  const chosen = styles.find((s) => s.key === cover.style);
  if (chosen && !shown.includes(chosen)) shown[shown.length - 1] = chosen;
  $("#cover-grid").replaceChildren(...shown.map((s) =>
    el("button", {
      class: `cover-style${s.key === cover.style ? " is-active" : ""}`, type: "button", role: "radio",
      "aria-checked": s.key === cover.style ? "true" : "false", "aria-label": s.title, title: s.title,
      onclick: () => { cover.style = s.key; haptic(); renderCover(); },
    }, [el("img", { src: s.preview, alt: "", loading: "lazy" }), el("i", { class: "cover-style__check" }, [icon("check", 14)])])));
  const more = $("#cover-all");
  more.hidden = styles.length <= 6;
  more.replaceChildren(tr(cover.all ? "cover.less" : "cover.all"), icon(cover.all ? "down" : "chevron", 16));

  const input = $("#cover-text");
  input.maxLength = coverLimit();
  if (input.value !== cover.text) input.value = cover.text;
  $("#cover-count").textContent = `${cover.text.length} / ${coverLimit()}`;
  $("#cover-clear").hidden = !cover.text;

  $("#cover-who").replaceChildren(...[["video", "cover.from_video"], ["photo", "cover.from_photo"], ["graphic", "cover.graphic"], ["ai", "scene.title"]].map(([value, key]) =>
    el("button", {
      type: "button", role: "radio", "data-value": value, class: value === cover.who ? "is-active" : "",
      "aria-checked": value === cover.who ? "true" : "false", text: tr(key),
      onclick: () => { if (cover.who !== value) { cover.who = value; if (value === "video" && !cover.typed) { const reel = coverReels().find((r) => r.id === cover.jobId); if (reel) coverPickReel(reel); } haptic(); renderCover(); } },
    })));
  $("#cover-who-hint").hidden = cover.who === "ai";
  $("#scene").hidden = cover.who !== "ai";
  if (cover.who === "ai") scene.refs.relabel();
  $("#cover-who-hint").textContent = tr(cover.who === "video" ? "cover.video_hint" : cover.who === "photo" ? "cover.photo_hint" : "cover.graphic_hint");
  const photo = $("#cover-photo");
  photo.hidden = cover.who !== "photo";
  if (!photo.disabled) photo.textContent = tr(cover.photoKey ? "cover.photo_done" : "cover.photo_pick");
  renderCoverCta();
}

function coverCost() {
  return (state.boot.cover && state.boot.cover.cost) || 0;
}

function renderCoverCta() {
  const u = state.boot.user;
  const btn = $("#cover-go");
  const cost = coverCost();
  const short = cost > 0 && u.balance < cost;
  if (cover.who === "ai") {
    renderScene();
    const ready = scenePreviewReady();
    const busy = cover.busy || scene.busy || sceneActive(scene.generationId) || sceneActive(scene.renderId);
    btn.disabled = busy || !ready;
    btn.classList.toggle("is-idle", !ready);
    $("#cover-go-title").textContent = tr(ready && short ? "cta.topup" : "cover.go");
    $("#cover-go-sub").textContent = !ready ? $("#scene-preview-status").textContent || tr("scene.need")
      : cost ? tr("cover.charge", { c: tokensText(cost) }) : tr("ref.free");
    return;
  }
  $("#scene-render").hidden = true;
  const ready = cover.who === "video" ? !!cover.jobId : cover.who === "photo" ? !!cover.photoKey : !!cover.text.trim();
  btn.disabled = cover.busy;
  btn.classList.toggle("is-idle", !ready && !short);
  $("#cover-go-title").textContent = tr(short ? "cta.topup" : "cover.go");
  $("#cover-go-sub").textContent = short
    ? tr("cover.missing", { n: tokensText(cost - u.balance) })
    : (cover.who === "video" && !cover.jobId ? tr("cover.need_reel")
      : (!ready ? tr(cover.who === "graphic" ? "cover.need_text" : "cover.need_photo")
        : (cost ? tr("cover.charge", { c: tokensText(cost) }) : tr("cover.free"))));
}

async function coverSubmit() {
  if (cover.busy || $("#cover-go").disabled) return;
  const ai = cover.who === "ai";
  if (ai && !scenePreviewReady()) return;
  const cost = coverCost();
  if (cost > 0 && state.boot.user.balance < cost) { go("tariffs"); return; }
  if (cover.who === "video" && !cover.jobId) { haptic("warning"); go("studio"); return; }
  if (cover.who === "graphic" && !cover.text.trim()) { haptic("warning"); $("#cover-text").focus(); return; }
  if (cover.who === "photo" && !cover.photoKey) { haptic("warning"); $("#cover-photo-input").click(); return; }
  cover.busy = true;
  if (ai) {
    scene.renderId = null;
    $("#scene-render-status").textContent = "";
  }
  renderCoverCta();
  try {
    const res = await api("/api/covers", {
      method: "POST",
      body: ai ? { source: "ai", photo_job_id: scene.photoId, format: cover.format, style: cover.style, text: cover.text }
        : { job_id: cover.who === "video" ? cover.jobId : null, source: cover.who, format: cover.format, style: cover.style, text: cover.text, photo_key: cover.who === "photo" ? cover.photoKey : null },
    });
    if (ai) {
      scene.renderId = res.job.id;
      trackSceneJob(res.job);
      return;
    }
    haptic("success");
    await refreshBoot();
    state.jobs = [res.job, ...state.jobs.filter((j) => j.id !== res.job.id)];
    state.jobsLoaded = true;
    state.jobsFilter = "covers";
    toast(tr("cover.started"));
    go("videos", { replace: true });
  } catch (e) {
    if (ai) { sceneFailure(e, $("#scene-render-status")); return; }
    haptic("error");
    if (e.status === 402) { await refreshBoot(); go("tariffs"); }
    popup(tr("err.title"), e.message);
  } finally {
    cover.busy = false;
    renderCoverCta();
  }
}

function initCover() {
  scene.refs = studio.initReferences("scene", renderCoverCta);
  $("#scene-prompt").addEventListener("input", renderCoverCta);
  $("#scene-go").addEventListener("click", createScene);
  $("#scene-preview-retry").addEventListener("click", retryScenePreview);
  $("#scene-selected").addEventListener("click", () => { if (scenePreviewReady()) openPlayer(selectedPhoto()); });
  $("#scene-result").addEventListener("click", () => {
    const result = sceneJob(scene.renderId);
    if (result && playable(result)) openPlayer(result);
  });
  $("#scene-again").addEventListener("click", () => {
    $("#scene-form").hidden = false;
    renderCoverCta();
    $("#scene-prompt").focus();
  });
  $("#scene-choose").addEventListener("click", () => {
    state.jobsFilter = "photos";
    go("videos");
  });
  const input = $("#cover-text");
  input.addEventListener("input", () => {
    cover.text = input.value.slice(0, coverLimit());
    cover.typed = true;
    $("#cover-count").textContent = `${cover.text.length} / ${coverLimit()}`;
    $("#cover-clear").hidden = !cover.text;
    renderCoverCta();
  });
  input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") input.blur(); });
  $("#cover-clear").addEventListener("click", () => { cover.text = ""; cover.typed = true; haptic(); renderCover(); input.focus(); });
  $("#cover-shuffle").addEventListener("click", () => {
    const keys = ((state.boot.cover && state.boot.cover.styles) || []).map((s) => s.key);
    for (let i = keys.length - 1; i > 0; i -= 1) {
      const k = Math.floor(Math.random() * (i + 1));
      [keys[i], keys[k]] = [keys[k], keys[i]];
    }
    cover.order = keys;
    haptic();
    renderCover();
  });
  $("#cover-all").addEventListener("click", () => { cover.all = !cover.all; haptic(); renderCover(); });
  const photo = $("#cover-photo");
  const file = $("#cover-photo-input");
  photo.addEventListener("click", () => { if (!photo.disabled) file.click(); });
  file.addEventListener("change", async () => {
    const picked = file.files && file.files[0];
    file.value = "";
    if (!picked) return;
    photo.disabled = true;
    photo.textContent = tr("ed.uploading");
    try {
      cover.photoKey = (await uploadPicture(picked)).key;
      haptic("success");
    } catch (e) {
      popup(tr("err.title"), e.message);
    } finally {
      photo.disabled = false;
      renderCover();
    }
  });
  $("#cover-go").addEventListener("click", coverSubmit);
}

// ------------------------------------------------------------------ лист снизу

let sheetReturnFocus = null;
const sheetBackground = () => $$("#app > .sidebar, #app > .main, #app > .tabbar");
function openSheet(title, body) {
  guide.interrupt();
  if ($("#sheet").hidden) sheetReturnFocus = document.activeElement;
  $("#sheet-title").textContent = title;
  $("#sheet-body").replaceChildren(...[].concat(body).filter(Boolean));
  $("#sheet").hidden = false;
  for (const node of sheetBackground()) node.inert = true;
  syncBackButton();
  const close = $("#sheet [data-sheet-close].icon-btn");
  if (close) close.focus();
}
function closeSheet() {
  if ($("#sheet").hidden) return false;
  $("#sheet").hidden = true;
  for (const node of sheetBackground()) node.inert = false;
  if (confirmDone) { const done = confirmDone; confirmDone = null; done(false); }
  // Содержимое убираем: плеер в закрытом листе продолжал бы играть.
  $("#sheet-body audio")?.pause();
  $("#sheet-body").replaceChildren();
  syncBackButton();
  if (sheetReturnFocus && sheetReturnFocus.focus) sheetReturnFocus.focus();
  sheetReturnFocus = null;
  return true;
}

async function openHistory() {
  haptic();
  openSheet(tr("history.title"), el("div", { class: "skeleton" }));
  let items;
  try {
    items = (await api("/api/payments")).items;
  } catch (e) {
    $("#sheet-body").replaceChildren(el("p", { class: "muted", text: e.message }));
    return;
  }
  if (!items.length) {
    $("#sheet-body").replaceChildren(el("p", { class: "muted empty-line", text: tr("history.empty") }));
    return;
  }
  $("#sheet-body").replaceChildren(...items.map((it) => {
    const bonus = it.kind === "bonus";
    return el("div", { class: "history-row" }, [
      el("span", { class: "tile" }, [icon(bonus ? "invite" : "star", 18, bonus ? null : "star")]),
      el("span", { class: "list-row__text" }, [
        el("b", { text: tr(bonus ? (it.second ? "history.bonus2" : "history.bonus") : "history.payment") }),
        el("span", { class: "muted", text: fmtWhen(it.at) }),
      ]),
      el("span", { class: "list-row__end" }, [
        el("b", { class: "pos", text: bonus ? `+${fmtShare(it.share)}` : `+${it.tokens}` }),
        el("span", { class: "muted", text: bonus ? tokensWord(it.share % 100 ? 2 : it.share / 100) : (it.stars ? `${it.stars} ⭐` : `${fmtRub(it.rub || 0)} ₽`) }),
      ]),
    ]);
  }));
}

// ------------------------------------------------------------------ «Приглашения»

function referralLink() {
  const r = state.boot.referral;
  return r ? `https://t.me/${state.boot.bot_username}?start=${r.code}` : "";
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch (_) {
    // WebView Telegram на части клиентов не пускает в буфер обмена через
    // Clipboard API — старый путь через выделение работает почти везде.
    const area = el("textarea", { style: "position:fixed;opacity:0" });
    area.value = text;
    document.body.append(area);
    area.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (_) { ok = false; }
    area.remove();
    return ok;
  }
}

function shareInvite() {
  const share = `https://t.me/share/url?url=${encodeURIComponent(referralLink())}&text=${encodeURIComponent(tr("invite.text"))}`;
  haptic();
  openTelegram(share);
}

// Партнёр получает за приглашённых деньги, а не токены: страница та же,
// суммы на ней — в рублях.
const isPartner = () => !!(state.boot.referral && state.boot.referral.partner);
// Второй круг: с оплат тех, кого привели ваши приглашённые, — ещё `second` %.
// Фраза для вставки в тексты; ноль — второго круга нет, и фразы тоже.
const secondPercent = () => (state.boot.referral && state.boot.referral.second) || 0;
const secondRule = () => (secondPercent() > 0 ? tr("invite.second", { p: secondPercent() }) : "");

function renderInviteStatic() {
  const r = state.boot.referral;
  if (!r) return;
  const p = r.percent;
  const partner = isPartner();
  $("#invite-lead").textContent = tr(partner ? "invite.lead_partner" : "invite.lead", { p, s: secondRule() });
  $("#invite-link").textContent = referralLink();
  const credit = $("#ref-credit");
  credit.hidden = partner || !(r.credit > 0);
  credit.textContent = tr("invite.credit", { n: fmtShare(r.credit) });
  $("#ref-earned-label").textContent = tr(partner ? "partner.earned" : "invite.earned");
  $(".stats3").classList.toggle("is-money", partner);
  $("#ref-period-text").textContent = tr(`period.${state.refDays}`);
  $("#partner-title").textContent = tr(partner ? "partner.you" : "partner.title");
  $("#partner-sub").textContent = tr(partner ? "partner.you_sub" : "partner.sub", { p });
  $("#partner-go").hidden = partner;
  $("#partner-payout").hidden = !partner;
  if (partner) {
    const foot = secondPercent() > 0 ? "partner.earned_foot2" : "partner.earned_foot";
    $("#payout-foot").textContent = tr(foot, { p, s: secondPercent() });
    $("#payout-sum").textContent = `+${fmtMoney(state.refs?.stats.earned_kopecks ?? 0)}`;
  }
  fitInvite();
}

// Период списка приглашённых — выбор из трёх в листе снизу.
function openPeriod() {
  haptic();
  openSheet(tr("period.title"), [7, 30, 0].map((d) =>
    el("button", {
      class: `option-row${d === state.refDays ? " is-active" : ""}`, type: "button",
      onclick: () => {
        closeSheet();
        if (state.refDays === d) return;
        state.refDays = d;
        haptic();
        renderInviteStatic();
        loadReferrals();
      },
    }, [el("span", { text: tr(`period.${d}`) }), d === state.refDays ? icon("check", 18) : null])));
}

// «Стать партнёром»: статус включается сразу, и страница тут же переходит на
// деньги (просьба владельца 14.12.2026). Автовывода нет — только показ.
let partnerBusy = false;
async function becomePartner() {
  if (partnerBusy || isPartner()) return;
  partnerBusy = true;
  haptic();
  try {
    await api("/api/partner", { method: "POST" });
    state.boot.referral.partner = true;
    haptic("success");
    toast(tr("partner.done"));
    renderUser();
    renderInviteStatic();
    renderReferrals();
  } catch (e) {
    haptic("error");
    toast(e.message);
  } finally {
    partnerBusy = false;
  }
}
function partnerTerms() {
  haptic();
  const p = state.boot.referral ? state.boot.referral.percent : 0;
  popup(tr(isPartner() ? "partner.you" : "partner.title"),
    tr(isPartner() ? "partner.you_terms" : "partner.terms_text", { p, s: secondRule() }));
}

function renderReferrals() {
  const data = state.refs;
  if (!data) {
    $("#ref-friends").replaceChildren(el("div", { class: "skeleton" }));
    return;
  }
  const s = data.stats;
  const partner = isPartner();
  // Партнёру — деньги; токены, набежавшие до статуса, уже на балансе.
  const amount = partner ? fmtMoney : fmtShare;
  $("#ref-invited").textContent = s.invited;
  $("#ref-paid").textContent = s.paid;
  $("#ref-earned").textContent = `+${amount(partner ? s.earned_kopecks : s.earned)}`;
  $("#ref-invited-today").textContent = tr("invite.today", { n: s.invited_today });
  $("#ref-paid-today").textContent = tr("invite.today", { n: s.paid_today });
  $("#ref-earned-today").textContent = tr("invite.today", { n: amount(partner ? s.earned_kopecks_today : s.earned_today) });
  if (partner) $("#payout-sum").textContent = `+${fmtMoney(s.earned_kopecks)}`;
  fitInvite();
  // Друзья друзей — отдельной строкой: их заработок уже входит в «Заработано».
  const second = $("#ref-second");
  second.hidden = !(secondPercent() > 0 && s.second_invited > 0);
  if (!second.hidden) {
    const tokens = `+${shareText(s.second_earned)}`;
    second.replaceChildren(
      `${tr("invite.second_title", { p: secondPercent() })} `,
      ...countLine(s.second_invited, s.second_paid, partner && (s.second_earned_kopecks || !s.second_earned)
        ? `+${fmtMoney(s.second_earned_kopecks)}` : tokens),
    );
  }

  const friends = data.friends;
  const paid = friends.filter((f) => f.paid).length;
  const earnedOf = (f) => (partner ? f.earned_kopecks : f.earned);
  // Друг, оплативший до партнёрства, принёс токены, а не деньги: показываем их,
  // а не «+0 ₽», будто оплата ничего не дала.
  const friendEarned = (f) => (partner && !f.earned_kopecks && f.earned
    ? `+${shareText(f.earned)}`
    : `+${amount(earnedOf(f))}`);
  // Сводка — по всем приглашённым за период, с сервера: список ограничен
  // последними, и по нему одному у блогера выходило «50 пришли» при 60.
  const sum = data.summary || {
    came: friends.length, paid,
    earned: friends.reduce((x, f) => x + f.earned, 0),
    earned_kopecks: friends.reduce((x, f) => x + f.earned_kopecks, 0),
  };
  $("#ref-summary").replaceChildren(...countLine(sum.came, sum.paid,
    partner ? `+${fmtMoney(sum.earned_kopecks)}` : `+${shareText(sum.earned)}`));
  if (!friends.length) {
    $("#ref-friends").replaceChildren(el("p", {
      class: "muted friends-empty", text: tr(state.refDays ? "invite.none_period" : "invite.none_all"),
    }));
    return;
  }
  const rows = friends.map((f) => {
    const name = f.name || tr("invite.noname");
    return el("div", { class: "list-row" }, [
      el("span", { class: "avatar", text: initial(name) }),
      el("span", { class: "list-row__text" }, [el("b", { text: name }), el("span", { class: "muted", text: fmtDate(f.joined_at) })]),
      el("span", { class: "list-row__end" }, f.paid
        ? [el("b", { class: "pos", text: friendEarned(f) }), el("span", { class: "muted", text: tr("invite.friend_paid") })]
        : [el("span", { class: "muted", text: tr("invite.friend_waiting") })]),
    ]);
  });
  if (friends.length < sum.came) {
    rows.push(el("p", { class: "muted small friends-more", text: tr("invite.shown", { n: friends.length, total: sum.came }) }));
  }
  $("#ref-friends").replaceChildren(...rows);
}

// «3 пришли · 1 оплатил · +72 токена»: число не отрывается от слова, строка не
// начинается с «·», глагол согласован с числом («1 пришёл», «2 пришли»).
function countLine(came, paid, amount) {
  const pair = (n, key) => el("span", { class: "nowrap" }, [
    el("b", { text: String(n) }), `\u00a0${plural(n, tr(`${key}_one`), tr(key), tr(key))}`,
  ]);
  return [pair(came, "invite.sum_came"), "\u00a0· ", pair(paid, "invite.sum_paid"), "\u00a0· ",
    el("b", { class: "pos nowrap", text: amount })];
}

// Сумма партнёра («+12 345,60 ₽») шире числа токенов: шрифт уменьшается, пока
// она не влезет в свою колонку. Скрытый экран не меряется — его подгонят при показе.
function fitStat(node, min) {
  node.style.fontSize = "";
  if (!node.clientWidth) return;
  let size = parseFloat(getComputedStyle(node).fontSize);
  // Ширина текста — дробная: scrollWidth округляет её до clientWidth, и лишние
  // полпикселя уходили в многоточие («+16 006,90…» без ₽).
  const range = document.createRange();
  range.selectNodeContents(node);
  while (range.getBoundingClientRect().width > node.clientWidth && size > min) {
    size -= 1;
    node.style.fontSize = `${size}px`;
  }
}
function fitInvite() {
  fitStat($("#ref-earned"), 12);
  fitStat($("#payout-sum"), 9);
}

async function loadReferrals() {
  if (!state.boot.referral) return;
  const days = state.refDays;
  try {
    const data = await api(`/api/referrals?days=${days}&tz=${new Date().getTimezoneOffset()}`);
    if (days !== state.refDays) return; // пока шёл ответ, выбрали другой период
    state.refs = data;
    renderReferrals();
  } catch (e) {
    if (state.screen === "invite") toast(e.message);
  }
}

// ------------------------------------------------------------------ «Профиль» и общее

function renderUser() {
  const u = state.boot.user;
  const name = u.first_name || u.username || tr("profile.noname");
  for (const n of $$("[data-user-name]")) n.textContent = name;
  for (const n of $$("[data-user-handle]")) n.textContent = u.username ? `@${u.username}` : "";
  // Фото из Telegram, а без него — первая буква имени.
  const me = tg && tg.initDataUnsafe && tg.initDataUnsafe.user;
  const photo = me && /^https:\/\//.test(me.photo_url || "") ? me.photo_url : "";
  for (const n of $$("[data-avatar]")) {
    n.textContent = photo ? "" : initial(name);
    n.classList.toggle("has-photo", !!photo);
    n.style.backgroundImage = photo ? `url("${encodeURI(photo)}")` : "";
  }
  const brandName = state.boot.bot_name || "Reels";
  for (const brand of $$("[data-brand]")) {
    brand.setAttribute("aria-label", `${brandName} — ${tr("nav.studio")}`);
    brand.replaceChildren(
      brandName,
      el("i", { class: "grad-dot", text: "▶" }),
      el("span", { class: "logo__santa-hat ny-only", "aria-hidden": "true" }),
    );
  }
  for (const n of $$("[data-needs='referral']")) n.hidden = !state.boot.referral;
  const p = state.boot.referral ? state.boot.referral.percent : 0;
  const partner = isPartner();
  $("#profile-invite-sub").textContent = tr(partner ? "profile.invite_sub_partner" : "profile.invite_sub", { p });
}

function renderProfile() {
  const links = state.boot.links || {};
  // Канал и оферта — только с адресом: строка в никуда хуже отсутствующей.
  $("#open-channel").hidden = !links.channel;
  $("#open-offer").hidden = !links.offer;
  $("#open-privacy").hidden = !links.privacy;
}

function renderBalance() {
  const u = state.boot.user;
  const n = u.balance;
  // Разряды, как у цен: «999 954», а не «999954».
  const shown = Number(n).toLocaleString(locale());
  for (const node of $$("[data-balance-value], [data-balance-count]")) node.textContent = shown;
  for (const node of $$("[data-balance-unit]")) node.textContent = tokensWord(n);
  $("#balance-note").hidden = !pays();
  $("#balance-note").textContent = tr("balance.note", { c: tokensText(videoCost()) });
  const notice = $("#trial-edit-notice");
  notice.hidden = u.clean_export_unlocked || (pays() && n < videoCost());
  if (!notice.hidden) {
    const starter = cheapestTrialPackage();
    notice.textContent = starter && starter.p.starter
      ? tr("trial.preupload_starter", { n: tokensText(starter.p.tokens), videos: packageVideos(starter.p), price: starter.label })
      : tr("trial.preupload");
  }
  renderCta();
  if (state.screen === "cover") renderCoverCta();
  if (state.screen === "photo") studio.updateCta();
}

function renderLanguages() {
  const current = currentLang();
  for (const box of $$("[data-lang-seg]")) {
    box.replaceChildren(...["ru", "en"].map((code) =>
      el("button", {
        type: "button", class: code === current ? "is-active" : "", text: code.toUpperCase(),
        "aria-pressed": code === current ? "true" : "false",
        onclick: () => setLanguage(code),
      })));
  }
}

async function setLanguage(code) {
  if (code === currentLang()) return;
  haptic();
  const previous = state.boot.user.lang;
  state.boot.user.lang = code;
  rerenderAll();
  try {
    await api("/api/language", { method: "POST", body: { lang: code } });
    // Подписи шаблонов, стилей и цветов приходят на языке пользователя.
    const fresh = await api("/api/bootstrap");
    state.boot.wish_enabled = fresh.wish_enabled;
    state.boot.looks = fresh.looks;
    state.boot.cover = fresh.cover;
    state.boot.photo = fresh.photo;
    state.boot.presets = fresh.presets;
    state.boot.accents = fresh.accents;
    state.boot.user = fresh.user;
    rerenderAll();
    loadJobs();
  } catch (e) {
    state.boot.user.lang = previous;
    rerenderAll();
    popup(tr("err.title"), e.message);
  }
}

function rerenderAll() {
  applyStaticTexts();
  sidebarTitles();
  renderUser();
  renderLanguages();
  renderThemeSeg();
  renderPresets();
  renderAccents();
  renderOptions();
  renderLimits();
  renderNext();
  renderBalance();
  renderHeader();
  preview.render();
  if (state.file) setFile(state.file);
  if (state.topFile) setFile(state.topFile, "top");
  renderScreen(state.screen);
}

// ------------------------------------------------------------------ навигация

const TITLES = { photo: "photo.title", "video-gen": "motion.title", invite: "title.invite", studio: "nav.studio", edit: "nav.edit", editor: "nav.editor", cover: "jobs.covers", videos: "nav.videos", tariffs: "nav.tariffs", profile: "nav.profile" };

const isRoot = () => ROOT_SCREENS.includes(state.screen);

function renderHeader() {
  // Вкладка: логотип, уведомления, баланс. Вложенный экран: «назад»,
  // название и баланс.
  const root = isRoot();
  document.documentElement.classList.toggle("is-sub", !root);
  // Редактор сцен занимает весь экран: вместо баланса «Собрать», нижней панели нет.
  const editing = state.screen === "editor";
  document.documentElement.classList.toggle("is-editor", editing);
  $(".topbar-wallet").hidden = editing;
  $("#ed-build").hidden = !editing;
  const title = $("#page-title");
  title.hidden = root;
  for (const n of $$("[data-root-only]")) n.hidden = !root;
  const designing = state.screen === "edit" && state.step === 2;
  title.textContent = tr(designing ? "design.title" : TITLES[state.screen] || "nav.studio");
  document.title = `${tr(TITLES[state.screen] || "nav.studio")} · ${(state.boot && state.boot.bot_name) || "Reels"}`;
}

function canGoBack() {
  return !$("#sheet").hidden || !isRoot() || state.history.length > 0;
}

function goBack() {
  if (guide.active()) { guide.finish("skipped"); return; }
  if (closeSheet()) return;
  if ($(".design.is-expanded")) { expandPreview(false); return; }
  if (state.screen === "edit" && state.step === 2) { setStep(1); return; }
  if (state.screen === "editor" && edDirty()) {
    // Правки живут только здесь: уйти — значит их потерять, спрашиваем.
    askConfirm(tr("ed.leave_title"), tr("ed.leave"), tr("ed.leave_ok")).then((ok) => { if (ok) { editor.data = null; goBack(); } });
    return;
  }
  const prev = state.history.pop();
  // Вложенный экран открыли сразу (кнопкой из чата) — возвращаемся туда,
  // откуда в него попадают: монтаж из «Студии», редактор из «Результатов».
  go(prev || (state.screen === "editor" ? "videos" : "studio"), { push: false });
}

// Две кнопки «назад» — Telegram и своя в шапке — живут от одного условия:
// иначе открытый лист «Истории» закрывался одной и не закрывался другой.
function syncBackButton() {
  // Своя «назад» — только на вложенных экранах: на вкладках её место занято
  // логотипом, там возврат делает кнопка Telegram.
  $("#back").hidden = isRoot();
  if (!tg || !tg.BackButton) return;
  if (canGoBack()) tg.BackButton.show(); else tg.BackButton.hide();
}

function renderScreen(screen) {
  if (screen === "studio") renderStudio();
  if (screen === "videos") renderJobs();
  if (screen === "editor") renderEditor();
  if (screen === "cover") renderCover();
  if (screen === "photo" || screen === "video-gen") studio.render(screen);
  if (screen === "tariffs") renderTariffs();
  if (screen === "profile") renderProfile();
  if (screen === "invite") { renderInviteStatic(); renderReferrals(); }
}

function go(screen, { push = true, replace = false } = {}) {
  guide.interrupt();
  screen = SCREEN_ALIASES[screen] || screen;
  if (!SCREENS.includes(screen)) screen = "studio";
  if (screen === "invite" && !state.boot.referral) { shareInvite(); return; }
  // Редактор открывают на конкретном ролике; без него показывать нечего.
  if (screen === "editor" && !editor.jobId) screen = "videos";
  closeSheet();
  const entered = screen !== state.screen;
  if (entered && state.screen === "editor") edStop();
  if (entered && state.screen === "edit") wish.pending = null;
  if (screen !== state.screen) {
    // Студия — корень: дойдя до неё, историю дальше не копим, иначе «назад»
    // водил бы кругами по всем когда-то открытым вкладкам.
    if (screen === "studio") state.history = [];
    else if (push && !replace && state.screen) state.history.push(state.screen);
    state.screen = screen;
  }
  for (const s of $$("[data-screen]")) s.hidden = s.dataset.screen !== screen;
  for (const b of $$("[data-nav]")) b.classList.toggle("is-active", b.dataset.nav === (NAV_OF[screen] || screen));
  syncDesignMode();
  window.scrollTo({ top: 0 });
  renderHeader();
  syncBackButton();
  syncPreview();
  renderScreen(screen);
  if (["videos", "studio", "cover"].includes(screen)) loadJobs();
  if (screen === "invite") loadReferrals();
  if (screen === "editor") {
    // Тот же ролик (вернулись из тарифов) — правки на месте; другой — грузим заново.
    if (!editor.data || editor.data.job.id !== editor.jobId) loadEditor();
    else if (entered) {
      // Возврат из тарифов: та же сцена и тот же кадр. Лента была скрыта и
      // забыла прокрутку, а её обработчик выбрал бы по нулевой прокрутке
      // другую карточку — сцена «уезжала» на одну-две вперёд.
      editor.quietUntil = Date.now() + 1200;
      const scene = editor.data.scenes[editor.current];
      edAttachVideo(scene ? scene.start + 0.02 : 0.1);
      renderEditor();
    }
  }
  if (screen === "edit" && state.step === 2) setStep(2);
}

async function refreshBoot() {
  const fresh = await api("/api/bootstrap");
  const wasUnlocked = !!state.boot.user.clean_export_unlocked;
  state.boot.user = fresh.user;
  state.boot.wish_enabled = fresh.wish_enabled;
  state.boot.photo = fresh.photo;
  state.boot.cover = fresh.cover;
  state.boot.packages = fresh.packages;
  state.boot.referral = fresh.referral;
  state.boot.links = fresh.links;
  renderBalance();
  renderUser();
  if (!wasUnlocked && fresh.user.clean_export_unlocked) {
    const wanted = state.trialTarget;
    await loadJobs();
    if (wanted && state.screen === "tariffs") {
      const original = state.jobs.find((j) => j.id === wanted && playable(j) && !j.watermarked);
      if (original) {
        state.trialTarget = null;
        try { localStorage.removeItem(trialTargetKey()); } catch (_) {}
        go("videos");
        toast(tr("trial.unlocked"));
        openPlayer(original);
      }
    }
  }
}

const COLLAPSE_KEY = "reel-sidebar";
function initSidebar() {
  const shell = $("#app");
  let saved = null;
  try { saved = localStorage.getItem(COLLAPSE_KEY); } catch (_) { /* приватный режим */ }
  shell.classList.toggle("is-collapsed", saved === "1");
  $("#collapse").addEventListener("click", () => {
    const next = !shell.classList.contains("is-collapsed");
    shell.classList.toggle("is-collapsed", next);
    try { localStorage.setItem(COLLAPSE_KEY, next ? "1" : "0"); } catch (_) { /* не критично */ }
    haptic();
  });
  sidebarTitles();
}

// В свёрнутой панели подписи спрятаны — пусть живут во всплывающей подсказке.
// Отдельно, потому что язык меняется на ходу, и подсказки должны идти за ним.
function sidebarTitles() {
  for (const b of $$(".side-nav__item")) {
    const label = b.querySelector("[data-i18n]");
    if (label) b.title = label.textContent;
  }
}

async function main() {
  initTheme();
  initSeason();
  applyStaticTexts();
  tg?.ready?.();
  tg?.expand?.();
  if (!initData) {
    $("#blocker").hidden = false;
    // Сохранённая reply-клавиатура запускает Mini App без авторизации.
    // По нажатию sendData закрывает окно и просит бота прислать inline-кнопку.
    const platform = tg?.platform || launchParams.get("tgWebAppPlatform");
    if (platform && platform !== "unknown") {
      $("#blocker h2").textContent = tr("blocker.legacy");
      if (!tg?.sendData) {
        $("#blocker p").textContent = tr("blocker.manual");
        return;
      }
      $("#blocker p").textContent = tr("blocker.reopen");
      const request = $("#request-launch");
      request.hidden = false;
      request.onclick = () => {
        request.disabled = true;
        const fallback = () => {
          request.hidden = true;
          $("#blocker p").textContent = tr("blocker.manual");
        };
        try {
          tg.sendData("cliply:edit");
          setTimeout(fallback, 2000);
        } catch (_) { fallback(); }
      };
    }
    return;
  }
  try { tg?.disableVerticalSwipes?.(); } catch (_) { /* старый клиент */ }
  tg?.BackButton?.onClick(goBack);

  try {
    state.boot = await api("/api/bootstrap");
  } catch (e) {
    $("#blocker").hidden = false;
    $("#blocker h2").textContent = tr("blocker.failed");
    $("#blocker p").textContent = e.status === 401 ? tr("blocker.manual") : e.message;
    return;
  }
  const b = state.boot;
  applyStaticTexts();
  state.preset = b.presets.some((p) => p.name === b.user.preset) ? b.user.preset : (b.presets[0] || {}).name;
  state.options = { ...b.defaults, look: "" };
  state.layout = loadLayout();
  // Запомненный выбор важнее умолчания: тема уже так и работает (`user.preset`),
  // а цвет до сих пор сбрасывался на каждом открытии приложения.
  const saved = (b.user && b.user.settings) || {};
  state.accent = saved.accent || b.defaults.accent || "theme";
  // Переключатели эффектов помнятся так же (`options.REMEMBERED` на сервере).
  // Нарезка — нет: её выбирают под конкретное видео на первом шаге.
  for (const input of $$("[data-option]")) {
    const key = input.dataset.option;
    if (typeof saved[key] === "boolean") state.options[key] = saved[key];
  }
  if (typeof saved.music === "boolean") state.options.music = saved.music;
  if (b.switches && !b.switches.includes("music")) state.options.music = false;
  state.options.music_volume = normalizedMusicVolume(saved.music_volume ?? state.options.music_volume);

  declareFonts();
  renderUser();
  renderLanguages();
  renderPresets();
  renderAccents();
  renderOptions();
  renderLimits();
  renderNext();
  renderBalance();
  initEdit();
  initEditor();
  initCover();
  studio.init();
  initSidebar();
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() => {
      preview.render();
      if (state.screen === "invite") fitInvite();
    });
  }
  addEventListener("resize", () => { if (state.screen === "invite") fitInvite(); }, { passive: true });
  // Превью стоит на месте и одного размера — но размер этот зависит от высоты
  // окна (клавиатура, поворот, панель Telegram). Кегль субтитра считается от
  // высоты кадра, поэтому на смене размера кадр перерисовывается.
  if (window.ResizeObserver) {
    let h = 0;
    new ResizeObserver(([e]) => {
      const nh = Math.round(e.contentRect.height);
      if (nh && nh !== h) { h = nh; preview.render(); }
    }).observe($("#preview"));
  }
  syncTabbarHeight();
  // Вкладка в фоне — таймер не нужен; возврат к ней пересчитывает кадр.
  document.addEventListener("visibilitychange", syncPreview);

  for (const btn of $$("[data-nav]")) btn.addEventListener("click", () => { haptic(); go(btn.dataset.nav); });
  $("#back").addEventListener("click", () => { haptic(); goBack(); });
  for (const n of $$("[data-sheet-close]")) n.addEventListener("click", () => closeSheet());
  addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && !closeSheet() && $(".design.is-expanded")) expandPreview(false);
    if (ev.key !== "Tab" || $("#sheet").hidden) return;
    const focusable = $$("#sheet :is(button:not(:disabled), a[href], input:not(:disabled), summary, video[controls], audio[controls])")
      .filter((node) => node.getClientRects().length);
    const edge = ev.shiftKey ? focusable[0] : focusable.at(-1);
    if (edge && document.activeElement === edge) {
      ev.preventDefault();
      (ev.shiftKey ? focusable.at(-1) : focusable[0]).focus();
    }
  });
  $("#history-open").addEventListener("click", openHistory);
  // Пока заказ создаётся, кнопка заперта: двойное нажатие заводило два заказа.
  $("#pay").addEventListener("click", async () => {
    const btn = $("#pay");
    if (!state.pkg || !state.payMethod || btn.disabled) return;
    btn.disabled = true;
    try {
      if (state.payMethod === "stars") await buy(state.pkg);
      else await buyWata(state.pkg);
    } finally {
      btn.disabled = false;
    }
  });
  $("#invite-copy").addEventListener("click", async () => {
    const ok = await copyText(referralLink());
    haptic(ok ? "success" : "error");
    toast(ok ? tr("invite.copied") : referralLink());
  });
  $("#invite-share").addEventListener("click", shareInvite);
  $("#ref-period").addEventListener("click", openPeriod);
  $("#partner-go").addEventListener("click", becomePartner);
  $("#partner-terms").addEventListener("click", partnerTerms);
  $("#bell").addEventListener("click", openNotifications);
  const botChat = () => `https://t.me/${state.boot.bot_username}`;
  const links = () => state.boot.links || {};
  $("#open-channel").addEventListener("click", () => { haptic(); openLink(links().channel); });
  // Без контакта поддержки пишут самому боту: там есть кнопка «Поддержка».
  $("#open-support").addEventListener("click", () => { haptic(); openLink(links().support || botChat()); });
  $("#open-offer").addEventListener("click", () => { haptic(); openLink(links().offer); });
  $("#open-privacy").addEventListener("click", () => { haptic(); openLink(links().privacy); });

  // Вкладка приходит параметром `?screen=`, а не фрагментом: фрагмент занят
  // Telegram — в нём едут параметры запуска (`#tgWebAppData=…`).
  // Кнопка «Редактировать» под роликом в чате открывает `?screen=editor&job=<id>`.
  const query = new URLSearchParams(location.search);
  if (query.get("screen") === "editor") editor.jobId = query.get("job");
  if (query.get("unlock_job")) state.trialTarget = query.get("unlock_job");
  else {
    try { state.trialTarget = localStorage.getItem(trialTargetKey()); } catch (_) {}
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && state.boot && state.jobs.some(isActive)) {
      updateJobClocks();
      loadJobs();
    }
    if (document.visibilityState === "visible" && state.boot && !state.boot.user.clean_export_unlocked)
      refreshBoot().catch(() => {});
  });
  const restored = await videoDraft.init();
  const landing = state.trialTarget && state.boot.user.clean_export_unlocked ? "videos" : restored ? "edit" : "studio";
  go(query.get("screen") || landing, { push: false });
  if (!["videos", "studio", "cover"].includes(state.screen)) loadJobs();
  guide.init(query);
}

// ------------------------------------------------------------------ обзор интерфейса
// This is an optional, local UI guide, not onboarding state or a payment gate.
// Only authenticated bootstrap IDs are used, so accounts on the same device
// never inherit each other's completion. Explicit deep links never auto-start.
const guide = (() => {
  const copy = {
    ru: {
      badge: "Быстрый обзор", next: "Далее", back: "Назад", skip: "Пропустить", done: "Готово", replay: "Обзор приложения",
      showTour: "Показать по шагам",
      summary: [
        ["Добавьте видео", "Нажмите «Загрузить видео» и выберите один или несколько клипов."],
        ["Настройте монтаж", "По желанию включите «Вырезать паузы». Выберите оформление и нажмите «Смонтировать»."],
        ["Сохраните ролик", "Откройте «Результаты». Там можно поправить монтаж и скачать ролик."],
      ],
      studio: ["Ваша студия", "Загрузите видео, чтобы смонтировать ролик для Reels."],
      upload: ["Выберите видео", "Добавьте один или несколько клипов. Подойдёт и горизонтальное видео."],
      cut: ["Уберите лишние паузы", "Включите нарезку, если хотите сократить тишину между фразами."],
      style: ["Выберите оформление", "Опишите монтаж в чате с ИИ или выберите субтитры, эффекты и музыку вручную."],
      videos: ["Ваши результаты", "Открывайте готовые ролики, скачивайте их и редактируйте монтаж."],
      profile: ["Баланс токенов", "Здесь видно, сколько токенов осталось. Пополнить баланс можно рядом."],
      tariffs: ["Тарифы", "Сравните пакеты. Пополнение — только по вашему желанию."],
      invite: ["Приглашайте друзей", "Поделитесь своей ссылкой, чтобы получать бонусы за покупки друзей."],
    },
    en: {
      badge: "Quick tour", next: "Next", back: "Back", skip: "Skip", done: "Done", replay: "App tour",
      showTour: "Take the guided tour",
      summary: [
        ["Add your video", "Tap “Upload video” and select one or more clips."],
        ["Choose a look", "Turn on “Cut pauses” if you like. Pick a style and tap “Create reel”."],
        ["Save your reel", "Open “Results” to make final edits and download your reel."],
      ],
      studio: ["Your studio", "Upload a video and ClipLy will help edit it for Reels."],
      upload: ["Choose a video", "Add one or more clips. Landscape videos work too."],
      cut: ["Remove extra pauses", "Turn on pause cutting to shorten silence between phrases."],
      style: ["Choose a look", "Describe your edit in AI chat or choose captions, effects and music manually."],
      videos: ["Your results", "Open, download and edit your finished reels here."],
      profile: ["Token balance", "See how many tokens you have left. Top up next to your balance."],
      tariffs: ["Pricing", "Compare packs. Top up only when you are ready."],
      invite: ["Invite friends", "Share your link to earn rewards from friends' purchases."],
    },
  };
  const steps = [
    { id: "studio", screen: "studio", selector: '.hero[data-nav="edit"] .hero__cta' },
    { id: "upload", screen: "edit", step: 1, selector: "#drop-empty-title" },
    { id: "cut", screen: "edit", step: 1, selector: "#cut-seg" },
    { id: "style", screen: "edit", step: 2, selector: "#design-flow:not([hidden]), #mode-seg:not([hidden])" },
    { id: "videos", screen: "videos", selector: "#jobs-filter" },
    { id: "profile", screen: "profile", selector: ".profile-token-balance" },
    { id: "tariffs", screen: "tariffs", selector: "#packages [aria-checked='true'] .package__price" },
    { id: "invite", screen: "invite", selector: "#invite-link" },
  ];
  let active = null, moving = false, frame = 0;
  let completedInPage = false;
  const layer = () => $("#guide");
  const card = () => $("#guide-card");
  const words = () => copy[currentLang()] || copy.en;
  const key = () => `cliply-guide-v1:${state.boot.user.id}`;
  function seen() {
    try { return completedInPage || !!localStorage.getItem(key()); }
    catch (_) { return completedInPage; }
  }
  function remember(status) {
    completedInPage = true;
    try {
      // Skipping a replay must not downgrade an already completed tour.
      if (localStorage.getItem(key()) !== "completed") localStorage.setItem(key(), status);
    } catch (_) { /* storage disabled */ }
  }
  function visibleRect(target) {
    if (!target || !target.getClientRects().length || getComputedStyle(target).visibility !== "visible") return null;
    const r = target.getBoundingClientRect();
    const topbar = $(".topbar").getBoundingClientRect();
    const tabbar = $(".tabbar");
    const bottom = tabbar.getClientRects().length ? Math.min(innerHeight, tabbar.getBoundingClientRect().top - 6) : innerHeight;
    const left = Math.max(6, r.left), top = Math.max(topbar.bottom + 5, r.top);
    const right = Math.min(innerWidth - 6, r.right), end = Math.min(bottom, r.bottom);
    if (right-left < 12 || end-top < 12) return null;
    return { left, top, right, bottom: end, width: right-left, height: end-top };
  }
  const clamp = (n, lo, hi) => Math.min(Math.max(n, lo), Math.max(lo, hi));
  function place() {
    if (!active) return false;
    const target = $(active.steps[active.index].selector);
    if (!$("#sheet").hidden || !$("#blocker").hidden) { finish("skipped", false, false); return false; }
    const r = visibleRect(target);
    if (!r) { layer().hidden = true; return false; }
    layer().hidden = false;
    const panel = card(), ring = $("#guide-ring");
    panel.style.width = `${Math.min(306, innerWidth-24)}px`;
    const w = panel.offsetWidth, h = panel.offsetHeight;
    const topbarBottom = $(".topbar").getBoundingClientRect().bottom;
    const tb = $(".tabbar"), bottom = tb.getClientRects().length ? Math.min(innerHeight, tb.getBoundingClientRect().top-10) : innerHeight-12;
    const top = Math.max(12, topbarBottom+8);
    const gap = 17, centerX = (r.left+r.right)/2, centerY = (r.top+r.bottom)/2;
    const x = clamp(centerX-w/2, 12, innerWidth-w-12);
    const y = clamp(centerY-h/2, top, bottom-h);
    const candidates = [
      { side: "top", x, y: r.bottom+gap, fits: r.bottom+gap+h <= bottom },
      { side: "bottom", x, y: r.top-h-gap, fits: r.top-h-gap >= top },
      { side: "left", x: r.right+gap, y, fits: r.right+gap+w <= innerWidth-12 && y+h<=bottom },
      { side: "right", x: r.left-w-gap, y, fits: r.left-w-gap >= 12 && y+h<=bottom },
    ];
    // Never place a card on its own target or over the bottom navigation.
    const pos = candidates.find(p => p.fits);
    if (!pos) { layer().hidden = true; return false; }
    ring.style.cssText = `left:${r.left-3}px;top:${r.top-3}px;width:${r.width+6}px;height:${r.height+6}px`;
    panel.style.left = `${pos.x}px`; panel.style.top = `${pos.y}px`;
    panel.dataset.arrow = pos.side;
    panel.style.setProperty("--guide-arrow", `${["top","bottom"].includes(pos.side) ? clamp(centerX-pos.x, 18, w-18) : clamp(centerY-pos.y, 18, h-18)}px`);
    return true;
  }
  function repaint() {
    if (!active || frame) return;
    frame = requestAnimationFrame(() => {
      frame = 0;
      if (active && !place()) finish("skipped", false, false);
    });
  }
  function render(direction = 1) {
    if (!active) return;
    // Unavailable targets (e.g. referral disabled, no visible packages or
    // short WebView) are skipped safely, not hallucinated as clickable controls.
    while (active && active.index >= 0 && active.index < active.steps.length) {
      const item = active.steps[active.index], t = words();
      if (item.screen !== "edit" && state.screen === "edit" && !ready() && state.step === 2) setStep(1);
      moving = true;
      try {
        if (state.screen !== item.screen) go(item.screen, { push: false });
        if (item.step && state.step !== item.step) setStep(item.step);
      } finally { moving = false; }
      if (!active) return;
      const target = $(item.selector);
      if (target && target.getClientRects().length) {
        $("#guide-step").textContent = `${t.badge} · ${active.index+1}/${active.steps.length}`;
        $("#guide-title").textContent = t[item.id][0];
        $("#guide-description").textContent = item.id === "style" && state.boot.wish_enabled === false
          ? tr("design.hint") : t[item.id][1];
        $("#guide-skip").textContent = t.skip; $("#guide-back").textContent = t.back;
        $("#guide-back").hidden = active.index === 0;
        $("#guide-next").textContent = active.index === active.steps.length-1 ? t.done : t.next;
        try { target.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" }); }
        catch (_) { target.scrollIntoView(); }
        if (place()) {
          layer().dataset.guideStep = item.id;
          $("#guide-next").focus({preventScroll:true});
          return;
        }
      }
      active.index += direction;
    }
    finish(direction > 0 ? "completed" : "skipped");
  }
  function finish(status, restore = true, focus = true) {
    if (!active) return;
    const { origin, originalStep, history, trigger } = active;
    active = null;
    layer().hidden = true;
    delete layer().dataset.guideStep;
    remember(status);
    if (restore) {
      moving = true;
      try {
        if (state.step !== originalStep) setStep(originalStep);
        if (state.screen !== origin) go(origin, { push: false });
        state.history = history;
        syncBackButton();
      } finally { moving = false; }
      if (focus) {
        const to = trigger || $('.hero[data-nav="edit"]');
        to.focus({ preventScroll: true });
        if (trigger) to.scrollIntoView({ block: "nearest", inline: "nearest" });
      }
    }
  }
  function interrupt() {
    if (active && !moving) finish("skipped", false, false);
  }
  function quickGuide(trigger) {
    const { summary, showTour } = words();
    const steps = el("ol", { class: "quick-steps", role: "list" }, summary.map(([title, detail]) =>
      el("li", {}, [el("b", { text: title }), el("p", { text: detail })])
    ));
    const replay = el("button", {
      type: "button", class: "quick-replay", text: showTour,
      onclick: () => { closeSheet(); start(trigger); },
    });
    // Touch taps need not focus buttons in every WebView.
    trigger.focus({ preventScroll: true });
    openSheet(tr("studio.guide"), [steps, replay]);
  }
  function start(trigger = null) {
    if (active || !state.boot?.user?.id || !$("#sheet").hidden || state.busy) return;
    const items = steps.filter(s => s.id !== "invite" || !!state.boot.referral);
    active = { steps: items, index: 0, trigger, origin: state.screen, originalStep: state.step, history: [...state.history] };
    render();
  }
  function init(query) {
    $("#guide-replay-label").textContent = words().replay;
    $("#guide-replay").addEventListener("click", ev => start(ev.currentTarget));
    $("#studio-guide").addEventListener("click", ev => quickGuide(ev.currentTarget));
    $("#guide-next").addEventListener("click", () => { if (active) { active.index++; render(); } });
    $("#guide-back").addEventListener("click", () => { if (active && active.index > 0) { active.index--; render(-1); } });
    $("#guide-skip").addEventListener("click", () => finish("skipped"));
    // The guide is non-modal: ordinary links, inputs and buttons immediately
    // resume the real workflow, including direct upload and checkout.
    document.addEventListener("click", ev => {
      if (active && !layer().contains(ev.target) && ev.target.closest("button,a,input,label,[role=button]")) interrupt();
    }, true);
    document.addEventListener("keydown", ev => {
      if (ev.key === "Escape" && active) { ev.preventDefault(); ev.stopImmediatePropagation(); finish("skipped"); }
    }, true);
    addEventListener("scroll", repaint, { passive: true, capture: true });
    addEventListener("resize", repaint, { passive: true });
    window.visualViewport?.addEventListener("resize", repaint, { passive: true });
    if (document.fonts) document.fonts.ready.then(repaint);
    // New users on the default Studio screen only. Existing customers, task
    // deep links and unlock/checkout flows must not be interrupted.
    const user = state.boot.user;
    if (!query.has("screen") && !query.has("unlock_job") && !state.trialTarget &&
        state.screen === "studio" && !user.videos_done && !user.clean_export_unlocked && !user.is_admin && !seen()) start();
  }
  return { init, interrupt, finish, active: () => !!active, relabel: () => {
    $("#guide-replay-label").textContent = words().replay;
    if (active) render();
  }};
})();

main();
