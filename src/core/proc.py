"""Запуск внешних процессов (ffmpeg, ffprobe, node). Одна точка, один способ."""

from __future__ import annotations

import asyncio
import logging
import shlex
import subprocess
import threading
from collections import deque
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)


class ProcError(RuntimeError):
    def __init__(self, cmd: list[str], code: int, stderr: str) -> None:
        self.cmd = cmd
        self.code = code
        self.stderr = stderr
        tail = "\n".join(stderr.strip().splitlines()[-25:])
        super().__init__(f"{Path(cmd[0]).name} завершился с кодом {code}\n{tail}")


def run(cmd: list[str], *, stdin: str | None = None, timeout: float | None = None) -> str:
    """Синхронный запуск. Возвращает stdout, кидает ProcError на ненулевой код."""
    log.debug("run: %s", shlex.join(cmd))
    p = subprocess.run(
        cmd,
        input=stdin,
        capture_output=True,
        text=True,
        timeout=timeout,
        encoding="utf-8",
        errors="replace",
    )
    if p.returncode != 0:
        raise ProcError(cmd, p.returncode, p.stderr or "")
    return p.stdout


async def arun(cmd: list[str], *, stdin: str | None = None, timeout: float | None = None) -> str:
    """Асинхронный запуск — воркер не должен блокировать loop на ffmpeg."""
    log.debug("arun: %s", shlex.join(cmd))
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE if stdin is not None else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await asyncio.wait_for(
            proc.communicate(stdin.encode() if stdin is not None else None), timeout=timeout
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        raise
    if proc.returncode != 0:
        raise ProcError(cmd, proc.returncode or -1, err.decode("utf-8", "replace"))
    return out.decode("utf-8", "replace")


@contextmanager
def deadline(
    proc: subprocess.Popen[Any], seconds: float, *, kill: Callable[[Any], None] | None = None,
) -> Iterator[None]:
    """Крайний срок процессу, чей вывод читают потоком.

    `run()` отмеряет срок сам, но его нельзя применить там, где вывод читается
    по частям и нужен по ходу дела (кадры для замера яркости). А `read` на
    зависшем процессе не возвращается никогда — то есть задача встаёт насмерть,
    и `job_timeout` воркера её не спасёт: arq отмеряет его через
    `asyncio.wait_for`, а тот не умеет прерывать чужой процесс.

    Будильник убивает процесс, `read` отдаёт пустоту, и читающий цикл кончается
    сам — для вызывающего это «данных меньше, чем ожидалось», случай, который он
    и так обрабатывает.

    `kill(proc)` — чем снимать вместо `proc.kill()`: Node с Chromium снимается
    группой процессов, иначе браузер остался бы сиротой.
    """
    alarm = threading.Timer(seconds, kill or (lambda p: p.kill()), args=(proc,))
    alarm.start()
    try:
        yield
    finally:
        alarm.cancel()


def capture(cmd: list[str], *, timeout: float | None = None) -> tuple[int, str, str]:
    """Как run(), но отдаёт (код, stdout, stderr) и не кидает.

    Нужно для фильтров ffmpeg, которые печатают результат замера в stderr
    (loudnorm print_format=json, silencedetect).
    """
    log.debug("capture: %s", shlex.join(cmd))
    p = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace"
    )
    return p.returncode, p.stdout or "", p.stderr or ""


def _ffmpeg_cmd(args: list[str]) -> list[str]:
    """Общая часть вызова ffmpeg, включая потолок по потокам.

    Без `-threads` ffmpeg берёт все ядра. На тонком ноутбуке (15-ваттный
    Ryzen U) это разом поднимает потребление до предела, и машина с изношенной
    батареей просто выключается — проверено дважды, оба раза журнал обрывается
    на полуслове, без штатного завершения. Ограничение стоит нескольких
    процентов скорости и снимает пик.
    """
    from src.core.config import settings

    base = ["ffmpeg", "-hide_banner", "-nostdin", "-y"]
    if settings.ffmpeg_threads > 0:
        base += ["-threads", str(settings.ffmpeg_threads)]
    return [*base, *args]


# Пресет x264 для ПРОМЕЖУТОЧНЫХ файлов (нарезка, кроп, «Два видео», 60 к/с):
# рендер их всё равно пережимает, поэтому сжатие тут не нужно, а время — да.
# Замер на сервере (ролик 52 с, 4K → 1080×1920): кодирование кропа на medium
# шло 3.5 мин из 20 на весь монтаж. При том же crf картинка та же, файл
# крупнее — он живёт в рабочей папке до конца задачи.
#
# Значение — настройка машины (`INTERMEDIATE_PRESET`, по умолчанию veryfast) и
# читается один раз при загрузке модуля: этапы берут константу в значения по
# умолчанию своих аргументов, а менять пресет посреди работы процесса незачем.
def _intermediate_preset() -> str:
    from src.core.config import settings

    return settings.intermediate_preset


INTERMEDIATE_PRESET = _intermediate_preset()

# Опорный кадр каждые 10 кадров в файле, который дальше читает браузер
# быстрой сборки (кадры «под слоем», `fastrender.browser_work`). Вкладки
# снимают кадры вразброс, и каждая перемотка декодирует видео от ближайшего
# опорного кадра; по умолчанию x264 ставит их раз в 250 кадров. Замер
# 03.12.2026 на сервере, 134 кадра «под слоем», 6 вкладок: 187 с -> 155 с.
# Файл крупнее, но он промежуточный.
STAGED_GOP = ["-g", "10"]


async def thread_with_progress(
    fn: Callable[..., Path], *args: Any,
    on_progress: Callable[[float], Awaitable[None] | None] | None, **kwargs: Any,
) -> Path:
    """Передаём только свежий замер и завершаем запись до смены стадии.

    Поток не ждёт сеть. Пятьдесят отдельных задач на запись могли обогнать
    друг друга и затереть уже опубликованный результат последним кадром.
    """
    if on_progress is None:
        return await asyncio.to_thread(fn, *args, **kwargs)

    loop = asyncio.get_running_loop()
    latest: float | None = None
    changed = asyncio.Event()

    def sample(done: float) -> None:
        nonlocal latest
        latest = done
        changed.set()

    def progress(done: float) -> None:
        loop.call_soon_threadsafe(sample, done)

    task = asyncio.create_task(asyncio.to_thread(
        fn, *args, on_progress=progress, **kwargs,
    ))
    task.add_done_callback(lambda _: changed.set())
    try:
        while True:
            await changed.wait()
            changed.clear()
            if latest is not None:
                done, latest = latest, None
                try:
                    res = on_progress(done)
                    if hasattr(res, "__await__"):
                        await res
                except Exception as exc:  # noqa: BLE001 — полоса не должна ронять обработку
                    log.warning("прогресс не записан: %s", exc)
            if task.done() and latest is None:
                return await task
    finally:
        task.cancel()


def ffmpeg(
    args: list[str], *, timeout: float | None = None, duration: float = 0,
    on_progress: Callable[[float], None] | None = None,
) -> str:
    if not on_progress or duration <= 0 or timeout is None:
        return run(_ffmpeg_cmd(args), timeout=timeout)

    # out_time_us — позиция на выходной шкале, а не прошедшее время.
    # Один поток для протокола и ошибок: заполнение stderr не подвесит кодер.
    cmd = _ffmpeg_cmd(["-nostats", "-progress", "pipe:1", *args])
    tail: deque[str] = deque(maxlen=100)
    last = 0.0
    with subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace",
    ) as proc, deadline(proc, timeout):
        assert proc.stdout is not None
        for line in proc.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and value.isdecimal():
                fraction = int(value) / (duration * 1_000_000)
                if last + 0.01 <= fraction < 1:
                    on_progress(fraction)
                    last = fraction
            else:
                tail.append(line)
        if proc.wait():
            raise ProcError(cmd, proc.returncode, "".join(tail))
    on_progress(1.0)
    return ""


async def affmpeg(args: list[str], *, timeout: float | None = None) -> str:
    return await arun(_ffmpeg_cmd(args), timeout=timeout)
