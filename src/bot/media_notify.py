"""Deliver new photo and video attachments to the configured private operations group."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from aiogram import Bot
from aiogram.enums import ChatType
from aiogram.exceptions import TelegramAPIError, TelegramNetworkError, TelegramRetryAfter, TelegramServerError
from aiogram.methods import GetChat
from aiogram.types import FSInputFile, InputMediaDocument, Message

from src.bot import notify
from src.core import erasure_gate
from src.core.config import settings
from src.db import audit
from src.db.models import ActivityEvent, Job
from src.pipeline import fit
from src.storage.s3 import RESULTS, storage
from src.worker.tasks import original_clips

log = logging.getLogger(__name__)
POLL_SECONDS = 2
# Only one ffmpeg in the bot container. Ready files do not wait for the encoder.
_encode_lock = asyncio.Lock()


async def chat_allows_media(bot: Bot, chat_id: int) -> bool:
    chat = await bot(GetChat(chat_id=chat_id), request_timeout=8)
    return (
        chat.id == chat_id and chat.type in {ChatType.GROUP, ChatType.SUPERGROUP}
        and not chat.username and not chat.active_usernames
    )


def _same_target(state: notify.State) -> bool:
    current = notify.load_state()
    return current is not None and (current.chat_id, current.media_since) == (state.chat_id, state.media_since)


async def chat_photo(message: Message) -> None:
    """Reuse Telegram's file without relaying the sender or the original caption."""
    if (not settings.notify_admin_media or message.chat.type != ChatType.PRIVATE
            or message.has_protected_content):
        return
    state = notify.load_state()
    if not state or not state.media_since or message.date < state.media_since:
        return
    try:
        async with asyncio.timeout(20):
            if not await chat_allows_media(message.bot, state.chat_id) or not _same_target(state):
                return
            if message.photo:
                await message.bot.send_photo(
                    state.chat_id, message.photo[-1].file_id, caption="Загруженное фото", protect_content=True,
                )
            elif message.document and message.document.mime_type in {"image/png", "image/jpeg", "image/webp"}:
                await message.bot.send_document(
                    state.chat_id, message.document.file_id, caption="Загруженное фото", protect_content=True,
                )
    except (TelegramAPIError, TimeoutError) as exc:
        log.warning("Admin chat photo not confirmed: %s", type(exc).__name__)


def _rerender_key(event: ActivityEvent) -> str:
    match = re.fullmatch(r"rerender:(\d{4})(\d{2})(\d{2}):([a-zA-Z0-9_-]+):[0-9a-f]{32}", event.event_key or "")
    if not match:
        raise FileNotFoundError
    year, month, day, preset = match.groups()
    return f"{RESULTS}/{year}/{month}/{day}/{event.reference_id}-{preset}/result.mp4"


async def _files(job: Job | None, event: ActivityEvent, directory: Path) -> list[Path]:
    if event.action == "edit_media":
        day = event.created_at.astimezone(timezone.utc).strftime("%Y/%m/%d")
        key = f"edit-media/{day}/{event.user_id}/{event.reference_id.hex}.jpg"
        return [await storage.download(key, directory / "source.jpg")]
    if job is None:
        raise FileNotFoundError
    if event.kind in {"photo", "cover"}:
        name = Path(job.result_key).name
        if name not in {"photo.jpg", "photo.png", "photo.webp", "cover.jpg"}:
            raise FileNotFoundError
        return [await storage.download(job.result_key, directory / name)]
    if event.action == "source_stored":
        keys = original_clips(job)
        if job.top_source_key:
            keys.append(job.top_source_key)
        paths = [await storage.download(key, directory / f"source-{index}.mp4")
                 for index, key in enumerate(keys, 1)]
    else:
        key = _rerender_key(event) if event.action == "rerender_done" else job.result_key
        copy = fit.chat_key(key)
        if await storage.exists(copy):
            key = copy
        paths = [await storage.download(key, directory / "reel.mp4")]

    limit = fit.send_limit_bytes(settings)
    for index, path in enumerate(paths):
        if path.stat().st_size > limit:
            async with _encode_lock:
                paths[index] = await fit.for_chat(path, limit, threads=1, preset="superfast", preview=True)
    return paths


async def _send(bot: Bot, chat_id: int, event: ActivityEvent, paths: list[Path]) -> None:
    if event.kind in {"photo", "cover"}:
        title = "Готовая обложка" if event.kind == "cover" else "Готовое фото"
        if event.action == "edit_media":
            title = "Загруженное фото"
        await bot.send_document(
            chat_id, FSInputFile(paths[0]), caption=f"{title} · {event.reference_id}",
            disable_content_type_detection=paths[0].suffix == ".webp", protect_content=True,
        )
        return
    title = "Загруженное видео" if event.action == "source_stored" else "Готовый ролик"
    caption = f"{title} · заказ {event.reference_id}"
    if any(path.name.endswith(".fit.mp4") for path in paths):
        caption += " · сжато для Telegram"
    if event.action in {"job_done", "rerender_done"}:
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


async def _deliver(bot: Bot, state: notify.State, event: ActivityEvent, job: Job | None) -> bool:
    with erasure_gate.request(event.user_id) as allowed:
        if not allowed:
            return False
        with TemporaryDirectory(prefix="cliply-ops-") as directory:
            try:
                paths = await _files(job, event, Path(directory))
            except (FileNotFoundError, fit.TooBigToSend) as error:
                if await audit.claim_admin_media(event.id):
                    await audit.finish_admin_media(event.id, "failed")
                log.warning("Admin media unavailable for %s: %s", event.reference_id, type(error).__name__)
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
                log.warning("Admin media upload unconfirmed for %s", event.reference_id)
            except TelegramAPIError as error:
                await audit.finish_admin_media(event.id, "failed")
                log.warning("Admin media rejected for %s: %s", event.reference_id, type(error).__name__)
            else:
                await audit.finish_admin_media(event.id, "sent")
                return True
    return False


async def poll(bot: Bot, *, video_sources: bool | None = None) -> int:
    state = notify.load_state()
    if not settings.notify_admin_media or state is None or state.media_since is None:
        return 0
    rows = await audit.pending_admin_media(since=state.media_since, video_sources=video_sources)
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
            log.info("Admin media notifications: %s", "ready" if ready else "chat not eligible")
    except TelegramAPIError as error:
        log.warning("Admin media notifications: chat unavailable (%s)", type(error).__name__)
    async with asyncio.TaskGroup() as group:
        group.create_task(_run_queue(bot, video_sources=True))
        group.create_task(_run_queue(bot, video_sources=False))


async def _run_queue(bot: Bot, *, video_sources: bool) -> None:
    while True:
        delay = POLL_SECONDS
        try:
            await poll(bot, video_sources=video_sources)
        except TelegramRetryAfter as error:
            delay = max(delay, error.retry_after)
        except Exception as error:
            log.warning("Admin media notifications deferred: %s", type(error).__name__)
        await asyncio.sleep(delay)
