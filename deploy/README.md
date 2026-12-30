# ClipLy: два узла продакшена

| Узел | Что запускается | Данные |
| --- | --- | --- |
| core, 185.93.68.222, 10.188.42.1 | Бот, Mini App, janitor, PostgreSQL 16, Redis 7 | БД, очередь с AOF, исходники, результаты, модели, кеши, загрузки и резервные копии |
| compute, 109.199.115.142, 10.188.42.2 | Один CPU worker; общий Nginx и проброс HTTPS | Образ, рабочий том scratch. Не архив видео и не копия моделей |

На обоих хостах используется **отдельный rootless Docker** пользователя reelbot,
не системный Docker других проектов. Домашний каталог — /srv/reelbot, UID 1003,
начало subuid/subgid 296608: пользователь контейнера 10001 соответствует 306608.
Сервисам нельзя менять эти номера без переназначения владельцев данных.

## Как идёт запрос

Домен cliply.studychinese.app и сертификат остаются на старом общем Nginx.
[Виртуальный хост](nginx/cliply.studychinese.app.conf) направляет запросы на
127.0.0.1:18080, [systemd-socket-proxyd](cluster/compute/cliply-web.service)
пересылает TCP внутри WireGuard к Mini App. На новом хосте публичный 443 занят
другим сервисом. **Старый сервер пока нельзя выключать**: кроме рендера через
него идёт веб-трафик. Telegram polling выполняет только core.

Для кусков видео `/api/uploads/<32 hex>` на Nginx 1.24 задан
`client_body_buffer_size 1m` при `proxy_request_buffering off`. Это расширяет
окно HTTP/2 для передачи тела запроса без ожидания всего файла на прокси.
При стандартном окне 64 КиБ и задержке 250 мс шесть параллельных PUT на
стенде передавали суммарно около 1,5 МиБ/с. Буфер выделяется на каждый
запрос, поэтому настройка ограничена этим маршрутом. Лимит тела остаётся
16 МиБ. Деплой приложения не обновляет общий Nginx: после установки конфига
на compute проверить `docker exec nginx-proxy nginx -t` и только при успехе
выполнить `docker exec nginx-proxy nginx -s reload`. Проверять через новое
HTTPS-соединение: открытые соединения могут ещё обслуживаться старыми процессами.

PostgreSQL, Redis и HTTP слушают исключительно частный IP на 15432, 16379
и 18080. Только compute получает NFSv4.2 с core (TCP 2049). На core
/srv/reelbot/shared содержит storage, models и work. Это не сетевой диск для
БД: pgdata и redisdata остаются локальными Docker volumes на core.
На compute в /shared смонтирован экспорт. Пропавшая сеть не означает пустое
хранилище: hard mount ждёт соединения; при отсутствии монтирования старт
блокируется. При обрыве дольше LINK_PATIENCE (180 с) возможен отказ задачи.
Один экземпляр воркера, один монтаж за раз; одновременно запускать второй
на том же scratch нельзя. FFmpeg пишет промежуточные видео на локальный диск,
а не через сеть. Рабочая папка удаляется после задачи, остатки аварийного
запуска — перед стартом. Кеши в work убирает janitor по сроку хранения.

## Выкладка и откат

[CI/CD](../.github/workflows/deploy.yml) публикует один образ по digest после
сборки; выкладка ждёт и тесты, и образ. [Проверка](check-split.sh) проверяет
состав узлов, адреса и тома. Команды [координатора](cluster.sh) исполняются
только из группы reelbot-production, без второго одновременного деплоя.
У обоих SSH-узлов проверяются [ключи](known_hosts). Ключ Actions —
REELBOT_DEPLOY_SSH_KEY; REELBOT_ADDITIONAL_ADMIN_IDS обновляет admin.env
только на core. Доступ к GHCR временный. На хостах [node.sh](node.sh)
проверяет роль, образ и конфиг, останавливает сначала worker (ждёт монтаж),
затем bot и janitor, сохраняет дамп базы, выполняет Alembic и
[права воркера](worker-grants.sql), запускает worker, janitor и bot и ждёт
их здоровья. При сбое и неизменной схеме поднимает предыдущие образы, **не**
откатывая данные. После смены схемы нужен исправляющий релиз. Обновления
самих PostgreSQL/Redis и системных служб — отдельная операция: CI их не
пересоздаёт. Обычный откат — revert в main после проверки совместимости.
Старые deploy.sh и import-legacy.sh не использовать на узлах кластера.

Диагностика от reelbot (не печатайте полный compose config или env):

```bash
cd ~/reelbot-compose
export DOCKER_HOST=unix:///run/user/$(id -u)/docker.sock
export REELBOT_IMAGE="$(cat current/image)"
case "$(cat cluster-role)" in
  core) files=(-f current/compose.yml -f current/core.yml) ;;
  compute) files=(-f current/compute.yml) ;;
  *) exit 1 ;;
esac
docker compose --project-directory "$PWD" --env-file compose.env "${files[@]}" ps
docker system df
df -h / /srv/reelbot/shared
```

При сбое проверить wg show cliply latest-handshakes от root, findmnt -t nfs4
на compute, состояние cliply-web.socket и nfs-server на core. Не запускать
второй бот, старую БД или очередь «для проверки». Резервные копии PostgreSQL в
~/reelbot-compose/backups на том же VPS не заменяют внешнюю копию.

## Восстановление инфраструктуры

1. Создать пользователя и rootless Docker с linger и указанными выше UID.
   Установить wireguard-tools; на core — nfs-kernel-server, на compute —
   nfs-common. На этих узлах только NFSv4, rpcbind не нужен и отключён.
2. Интерфейс cliply: сгенерировать на каждом узле собственный закрытый ключ
   wg genkey (права 600), обменять только открытые. Address и AllowedIPs —
   свой и встречный адрес из таблицы с /32, MTU 1360. Core слушает UDP 51844,
   compute использует Endpoint 185.93.68.222:51844 и PersistentKeepalive 25.
   В конфиге PostUp = nft -f /etc/wireguard/cliply.nft и
   PostDown = nft delete table inet cliply. Правила брать из [core](cluster/core/)
   и [compute](cluster/compute/). Включить wg-quick@cliply.
3. На core положить cliply.conf в /etc/nfs.conf.d, cliply.exports в
   /etc/exports.d, mountd-override.conf в drop-in nfs-mountd.service.
   У nfs-server.service и user@1003.service должны быть Requires и After
   для wg-quick@cliply.service. Создать shared/{storage,models,work} с владельцем
   306608:306608 и восстановить содержимое, включая относительные ссылки HF.
   Включить nfs-server. Проверить адрес 2049 и что mountd не доступен извне.
4. На compute установить .mount, .automount, .socket, .service в
   /etc/systemd/system, read-ahead.conf в /etc/nfs.conf.d и docker-override.conf
   в ~/.config/systemd/user/docker.service.d/cliply.conf пользователя reelbot.
   Включить automount и mount, проверить доступ к shared/models/hub перед
   запуском Docker. Включить cliply-web.socket после освобождения 18080.
5. В ~/reelbot-compose хранить cluster-role (core либо compute), compose.env,
   releases/<выпуск>/image и манифесты, current и previous — ссылки на выпуски.
   Права секретов 600. На core в compose.env — POSTGRES_PASSWORD, REDIS_PASSWORD
   и WORKER_DB_PASSWORD (случайные hex); app.env и admin.env хранят настройки
   бота, включая WEBAPP_URL. На compute — только REDIS_PASSWORD,
   WORKER_DB_PASSWORD, лимиты REELBOT_WORKER_CPUS и REELBOT_WORKER_MEMORY,
   отдельный worker.env с настройками пайплайна без токенов бота и платежей.
   Создать PostgreSQL LOGIN cliply_worker без прав владельца и superuser;
   задать пароль из WORKER_DB_PASSWORD и применить worker-grants.sql.
6. При первичном переносе предварительно синхронизировать файлы, проверить
   восстановление дампа в отдельную БД. Дождаться пустой очереди, остановить
   старые worker, bot и janitor, остановить Redis. Повторить синхронизацию,
   перенести финальный pg_dump и остановленный AOF той же версии, проверить
   хеши файлов, содержимое таблиц, очередь и права. Запустить один worker,
   затем только один bot и janitor. После открытия записи на core возврат к
   старой копии без обратной синхронизации приведёт к потере задач и платежей.
