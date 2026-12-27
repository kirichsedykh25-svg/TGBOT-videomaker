"""Deliver new reel attachments to the configured private operations group."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Bot
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramRetryAfter, TelegramServerError
from aiogram.methods import GetChat
from aiogram.types import FSInputFile, InputMediaDocument

from src.bot import notify
from src.core import erasure_gate
from src.core.config import settings
from src.db import audit
from src.db.models import ActivityEvent, Job
from src.pipeline import fit
from src.storage.s3 import storage
from src.worker.tasks import part_key

log = logging.getLogger(__name__)
POLL_SECONDS = 2
MAX_AUTO_DELETE_SECONDS = 7 * 24 * 60 * 60


async def chat_allows_media(bot: Bot, chat_id: int) -> bool:
    chat = await bot(GetChat(chat_id=chat_id), request_timeout=8)
    ttl = chat.message_auto_delete_time
    return (
        chat.id == chat_id and chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
        and not chat.username and not chat.active_usernames
        and ttl is not None and 0 < ttl <= MAX_AUTO_DELETE_SECONDS
    )


def _same_target(state: notify.State) -> bool:
    current = notify.load_state()
    return current is not None and (current.chat_id, current.media_since) == (state.chat_id, state.media_since)


async def _files(job: Job, event: ActivityEvent, directory: Path) -> list[Path]:
    limit = fit.send_limit_bytes(settings)
    if event.action == "job_done":
        key = job.result_key
        copy = fit.chat_key(key)
        if await storage.exists(copy):
            key = copy
        paths = [await storage.download(key, directory / "reel.mp4")]
    else:
        keys = [("source.mp4", job.source_key)]
        keys += [(f"part-{index + 1}.mp4", part_key(job.id, index, source_key=job.source_key))
                 for index in range(1, (job.source_parts or 0) + 1)]
        if job.top_source_key:
            keys.append(("top.mp4", job.top_source_key))
        paths = [await storage.download(key, directory / filename) for filename, key in keys]
    return [await fit.for_chat(path, limit, threads=1) for path in paths]


async def _send(bot: Bot, chat_id: int, event: ActivityEvent, paths: list[Path]) -> None:
    title = "Готовый ролик" if event.action == "job_done" else "Загруженное видео"
    caption = f"{title} · заказ {event.reference_id}"
    if any(path.name.endswith(".fit.mp4") for path in paths):
        caption += " · сжато для Telegram"
    if event.action == "job_done":
        await bot.send_video(
            chat_id, FSInputFile(paths[0]), caption=caption, supports_streaming=True, protect_content=True,
        )
    elif len(paths) == 1:
        # Uploaded files may be MOV, WebM or another container; keep the source
        # bytes when they fit rather than relying on Telegram's video parser.
        await bot.send_document(chat_id, FSInputFile(paths[0]), caption=caption, protect_content=True)
    else:
        media = [InputMediaDocument(media=FSInputFile(path), caption=caption if index == 0 else None)
                 for index, path in enumerate(paths)]
        await bot.send_media_group(chat_id, media, protect_content=True)


async def _deliver(bot: Bot, state: notify.State, event: ActivityEvent, job: Job) -> bool:
    with erasure_gate.request(job.user_id) as allowed:
        if not allowed:
            return False
        with TemporaryDirectory(prefix="cliply-ops-") as directory:
            try:
                paths = await _files(job, event, Path(directory))
            except (FileNotFoundError, fit.TooBigToSend) as error:
                if await audit.claim_admin_media(event.id):
                    await audit.finish_admin_media(event.id, "failed")
                log.warning("Admin media unavailable for %s: %s", job.id, type(error).__name__)
                return False
            if not _same_target(state) or not await chat_allows_media(bot, state.chat_id):
                return False
            if not _same_target(state) or not await audit.claim_admin_media(event.id):
                return False
            if not _same_target(state):
                await audit.finish_admin_media(event.id, None)
                return False
            # Only requeue when Telegram confirms it did NOT accept the upload.
            # A timeout (or restart after claim) leaves delivery uncertain, so
            # it cannot upload a duplicate of someone's video.
            try:
                await _send(bot, state.chat_id, event, paths)
            except TelegramRetryAfter:
                await audit.finish_admin_media(event.id, None)
                raise
            except (TelegramNetworkError, TelegramServerError):
                await audit.finish_admin_media(event.id, "uncertain")
                log.warning("Admin media upload unconfirmed for %s", job.id)
            except TelegramAPIError as error:
                await audit.finish_admin_media(event.id, "failed")
                log.warning("Admin media rejected for %s: %s", job.id, type(error).__name__)
            else:
                await audit.finish_admin_media(event.id, "sent")
                return True
    return False


async def poll(bot: Bot) -> int:
    state = notify.load_state()
    if not settings.notify_admin_media or state is None or state.media_since is None:
        return 0
    rows = await audit.pending_admin_media(since=state.media_since)
    if not rows or not await chat_allows_media(bot, state.chat_id):
        return 0
    sent = 0
    for event, job in rows:
        if not _same_target(state):
            break
        if await _deliver(bot, state, event, job):
            sent += 1
            await asyncio.sleep(notify.PAUSE_S)
    return sent


async def run(bot: Bot) -> None:
    try:
        state = notify.load_state()
        if state is not None and state.media_since is not None:
            ready = await chat_allows_media(bot, state.chat_id)
            log.info("Admin video notifications: %s", "ready" if ready else "chat not eligible")
    except TelegramAPIError as error:
        log.warning("Admin video notifications: chat unavailable (%s)", type(error).__name__)
    while True:
        delay = POLL_SECONDS
        try:
            await poll(bot)
        except TelegramRetryAfter as error:
            delay = max(delay, error.retry_after)
        except Exception as error:
            log.warning("Admin media notifications deferred: %s", type(error).__name__)
        await asyncio.sleep(delay)
