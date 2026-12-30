"""Часы, измеренный прогресс и граница готовности задачи."""

import asyncio
import itertools
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from src.bot.handlers.video import _progress_text
from src.core.config import Settings
from src.core.proc import ProcError, ffmpeg, thread_with_progress
from src.core.progress import display_progress, progress_motion
from src.db.models import JobStatus
from src.pipeline.job import video_steps
from src.webapp.server import _job_view


def test_steps_match_the_requested_work():
    assert video_steps(edited=True, clean=True, cut=False, audio=False) == [
        "probe", "prepare", "crop", "analysis", "plan", "render",
    ]
    assert video_steps(edited=False, clean=True, cut=True, audio=True) == [
        "probe", "asr", "clean", "direct", "cut", "crop", "design",
        "analysis", "audio", "plan", "render",
    ]


def test_job_clock_and_live_data_are_bound_to_the_current_state():
    now = datetime.now(UTC)
    job = SimpleNamespace(
        id="1", status=JobStatus.QUEUED, stage=None, progress=0, preset="glass", options={},
        created_at=now - timedelta(seconds=150), started_at=None, finished_at=None,
        source_duration=12, result_duration=None, delivered=False, files_purged_at=None,
        result_key=None,
    )
    cfg = Settings(_env_file=None)

    def view(live=None):
        return _job_view(job, live=live, cfg=cfg, secret="test", lang="en")

    assert view()["elapsed_seconds"] == pytest.approx(150, abs=2)
    job.status = JobStatus.RUNNING
    job.started_at = now - timedelta(seconds=40)
    job.stage, job.progress = "Читаю файл", 0.1
    sample = {"stage_key": "render", "stage_progress": 0.5, "progress": 0.75, "step": 8, "steps": 10}
    running = view(sample)
    assert running["stage"] == "Rendering video"
    assert (running["step"], running["steps"]) == (8, 10)
    assert running["stage_progress"] == 0.5 and running["progress"] == 0.75
    assert running["elapsed_seconds"] == pytest.approx(40, abs=2)
    moving = view({**sample, "progress_from": 0.75, "progress_at": now.timestamp()})
    assert moving["progress_motion"]["start"] == 0.75
    assert moving["progress_motion"]["end"] < 0.8
    assert view({"stage": "done", "progress": 1})["progress"] == 0.1
    assert view({"stage_key": "download", "progress": 0})["progress"] == 0
    job.status, job.finished_at, job.progress = JobStatus.DONE, now, 1
    finished = view(sample)
    assert finished["elapsed_seconds"] == 40
    assert finished["progress"] == 1 and finished["stage_progress"] is None
    assert finished["progress_motion"] is None


def test_chat_distinguishes_stage_from_overall_progress(monkeypatch):
    monkeypatch.setattr("src.bot.handlers.video.time.time", lambda: 4701)
    sample = {"stage_key": "render", "stage_progress": 0.5, "progress": 0.75,
                  "step": 8, "steps": 10, "started_at": 1000}
    text = _progress_text(sample, "ru")
    assert "75%" in text and "Рендер видео · 50%" in text
    assert "Этап 8 из 10 · Прошло 1:01:41" in text
    assert "Step 8 of 10 · Elapsed 1:01:41" in _progress_text(sample, "en")


async def test_thread_updates_are_drained_before_the_next_stage(tmp_path):
    seen = []

    def render(*, on_progress):
        for n in range(1, 101):
            on_progress(n / 100)
        return tmp_path

    async def write(value):
        await asyncio.sleep(0.005)
        seen.append(value)

    assert await thread_with_progress(render, on_progress=write) == tmp_path
    assert seen == sorted(seen) and seen[-1] == 1
    seen.append("upload")
    await asyncio.sleep(0.01)
    assert seen[-1] == "upload"


def test_ffmpeg_reports_real_output_time_and_only_finishes_on_success(tmp_path, monkeypatch):
    exe = tmp_path / "ffmpeg"
    exe.write_text(
        "#!/bin/sh\nprintf 'out_time_us=N/A\\nout_time_us=2500000\\nout_time_us=1000000\\n'"
        "\nprintf 'out_time_us=10000000\\n'\nexit ${CODE:-0}\n"
    )
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    seen = []
    monkeypatch.setenv("CODE", "1")
    with pytest.raises(ProcError):
        ffmpeg([], duration=10, timeout=5, on_progress=seen.append)
    assert seen == [0.25]
    seen.clear()
    monkeypatch.setenv("CODE", "0")
    ffmpeg([], duration=10, timeout=5, on_progress=seen.append)
    assert seen == [0.25, 1]


def test_long_stage_advances_without_inventing_the_next_stage(monkeypatch):
    data = {
        "step": 3, "steps": 14, "progress": 2 / 14, "progress_from": 2 / 14,
        "progress_at": 1000, "stage_key": "asr",
    }
    shares = [display_progress(data, 1000 + t) for t in (0, 3, 15, 45, 120, 300, 3600)]
    assert shares[0] == 2 / 14
    assert all(a < b for a, b in itertools.pairwise(shares))
    assert shares[-1] < 3 / 14
    assert data["progress"] == 2 / 14
    monkeypatch.setattr("src.bot.handlers.video.time.time", lambda: 1045)
    assert "≈17,8%" in _progress_text(data, "ru")
    assert "≈17.8%" in _progress_text(data, "en")


def test_measurements_get_priority_and_only_completion_can_show_100_percent():
    data = {
        "step": 14, "steps": 14, "progress": 0.95, "stage_progress": 0.3,
        "progress_from": 0.95, "progress_at": 1000,
    }
    assert display_progress(data, 1003) == 0.95
    assert 0.95 < display_progress(data, 1100) < 1
    assert display_progress(data, 1e9) <= 0.999
    # Пока поздние замеры догоняют оценку, индикатор не застывает.
    assert display_progress({**data, "progress_from": 0.96}, 1001) > 0.96
    assert progress_motion({"step": 3, "steps": 14}, 1050) is None
    assert display_progress({"stage": "done", "progress": 1}, 1100) == 1
