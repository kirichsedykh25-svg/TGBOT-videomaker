"""Offline boundary tests for the paid OpenAI Images call and its queue lifecycle."""
from __future__ import annotations

import asyncio
import base64
import io
import json
from email.parser import BytesParser
from email.policy import default
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from PIL import Image

from src.db.models import JobStatus
from src.pipeline import photo
from src.pipeline.job import JobError
from src.worker import tasks


def picture(fmt="PNG", size=(1024, 1024)):
    data = io.BytesIO()
    Image.new("RGB", size, "#172330").save(data, fmt)
    return data.getvalue()


def order(**changes):
    return dict({
        "mode": "generate", "size": "1024x1024", "prompt": "Город над водой",
        "quality": "high", "output_format": "png", "background": "auto",
    }, **changes)


def transport(monkeypatch, response):
    requests = []

    def handler(request):
        requests.append(request)
        if isinstance(response, Exception):
            raise response
        return response

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client(
        transport=httpx.MockTransport(handler), **kw,
    ))
    return requests


def image_reply(data):
    return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(data).decode()}]})


async def generate(spec, source=None, key="test-key"):
    return await photo.make_photo(spec, source, api_key=key, model="test-model")


async def test_generation_only_sends_validated_parameters(monkeypatch):
    out = picture("WEBP", (1536, 864))
    calls = transport(monkeypatch, image_reply(out))
    spec = order(output_format="webp", background="transparent", size="1536x864")
    assert await generate({**spec, "n": 9, "model": "evil", "url": "https://invalid"}) == out
    request, = calls
    assert str(request.url) == "https://api.openai.com/v1/images/generations"
    assert request.headers["Authorization"] == "Bearer test-key"
    assert json.loads(request.content) == {
        "model": "test-model", "n": 1, **{k: v for k, v in spec.items() if k != "mode"},
    }


@pytest.mark.parametrize("masked", [True, False])
async def test_edits_send_oriented_pixels_and_optional_alpha_mask(tmp_path, monkeypatch, masked):
    source = tmp_path / "private.jpg"
    source.write_bytes(picture("JPEG", (200, 100)))
    out = picture("JPEG")
    calls = transport(monkeypatch, image_reply(out))
    strokes = [
        {"width": .1, "points": [[.25, .25], [.75, .25]]},
        {"width": .1, "points": [[.75, .75]]},
        {"width": .001, "points": [[1, 1]]},
    ] if masked else []
    spec = order(mode="edit", strokes=strokes, output_format="jpeg", photo_key="not-sent")
    assert await generate(spec, source) == out
    request, = calls
    assert str(request.url) == "https://api.openai.com/v1/images/edits"
    msg = BytesParser(policy=default).parsebytes(
        f'Content-Type: {request.headers["content-type"]}\r\n\r\n'.encode() + request.content
    )
    parts = {p.get_param("name", header="content-disposition"): p.get_payload(decode=True)
             for p in msg.iter_parts()}
    assert "photo_key" not in parts and "strokes" not in parts
    assert parts["n"] == b"1" and parts["model"] == b"test-model"
    assert parts["prompt"].decode() == spec["prompt"]
    assert parts["output_format"] == b"jpeg"
    src = Image.open(io.BytesIO(parts["image[]"]))
    assert src.size == (200, 100)
    if not masked:
        assert "mask" not in parts
        return
    mask = Image.open(io.BytesIO(parts["mask"]))
    assert mask.size == src.size and mask.format == src.format == "PNG"
    alpha = mask.getchannel("A")
    for point in [(50, 25), (46, 25), (100, 25), (150, 75), (199, 99)]:
        assert alpha.getpixel(point) == 0
    for point in [(0, 0), (40, 25), (100, 32), (149, 83)]:
        assert alpha.getpixel(point) == 255


@pytest.mark.parametrize(("response", "code"), [
    (httpx.ReadTimeout("internal"), "photo_timeout"),
    (httpx.ConnectError("internal"), "photo_unavailable"),
    (httpx.Response(400, json={"error": {"code": "moderation_blocked", "message": "internal"}}),
     "photo_moderation"),
    (httpx.Response(429), "photo_unavailable"),
    (httpx.Response(401), "photo_unavailable"),
    (httpx.Response(307, headers={"Location": "https://invalid"}), "photo_failed"),
    (httpx.Response(200, json={"data": [{"b64_json": "?"}]}), "photo_failed"),
    (httpx.Response(200, text="internal"), "photo_failed"),
    (image_reply(b"internal"), "photo_failed"),
    (image_reply(picture("JPEG")), "photo_failed"),
    (image_reply(picture(size=(1024, 1536))), "photo_failed"),
])
async def test_errors_are_safe_and_never_repeat_a_paid_request(monkeypatch, response, code):
    calls = transport(monkeypatch, response)
    with pytest.raises(photo.PhotoError) as exc:
        await generate(order())
    assert len(calls) == 1
    assert str(exc.value) == code


async def test_missing_key_or_source_never_calls_openai(monkeypatch):
    calls = transport(monkeypatch, httpx.Response(500))
    with pytest.raises(photo.PhotoError, match="photo_unavailable"):
        await generate(order(), key=" ")
    with pytest.raises(photo.PhotoError, match="photo_input"):
        await generate(order(mode="edit"))
    assert not calls


@pytest.fixture
def worker(tmp_path, monkeypatch):
    job = SimpleNamespace(
        id="uuid", kind="photo", status=JobStatus.QUEUED, user_id=7, options={"photo": order()},
    )
    monkeypatch.setattr(tasks, "settings", SimpleNamespace(
        photo_model="test-model", openai_api_key="test-key", work_dir=tmp_path, debug=True,
    ))
    monkeypatch.setattr(tasks.repo, "get_job", AsyncMock(return_value=job))
    for name in ["update_job", "mark_running", "finish_if_running", "fail_if_still",
                 "clean_export_unlocked", "bump_videos_done"]:
        monkeypatch.setattr(tasks.repo, name, AsyncMock(return_value=True))
    monkeypatch.setattr(tasks, "process_video", AsyncMock(side_effect=AssertionError))
    for name in ["download", "upload", "delete"]:
        monkeypatch.setattr(tasks.storage, name, AsyncMock())
    return job, {"redis": AsyncMock()}


@pytest.mark.parametrize("edited", [False, True])
async def test_worker_dispatches_photo_without_video_logic(worker, monkeypatch, tmp_path, edited):
    job, ctx = worker
    if edited:
        key = "edit-media/2026/12/29/7/" + "a" * 32 + ".jpg"
        job.options["photo"] = order(mode="edit", photo_key=key)
        tasks.storage.download.side_effect = lambda k, dst: dst.write_bytes(picture("JPEG"))
    data = picture()
    seen = []

    async def upload(path, key, *, content_type):
        seen.append((path.read_bytes(), key, content_type))

    tasks.storage.upload.side_effect = upload
    calls = transport(monkeypatch, image_reply(data))
    result = await tasks.process_job(ctx, job.id)
    assert result["kind"] == "photo" and result["result_key"].endswith("/uuid/photo.png")
    assert seen == [(data, result["result_key"], "image/png")]
    assert len(calls) == 1
    tasks.repo.finish_if_running.assert_awaited_once_with(
        job.id, result_key=result["result_key"], stage="done",
    )
    stages = [json.loads(c.args[1]) for c in ctx["redis"].set.await_args_list
              if c.args[0] == tasks.progress_key(job.id)]
    assert [s.get("stage_key") for s in stages] == (
        ["download", "photo_edit", "upload", None] if edited else ["photo_generate", "upload", None]
    )
    assert stages[-1]["stage"] == "done"
    tasks.repo.bump_videos_done.assert_not_awaited()
    tasks.repo.clean_export_unlocked.assert_not_awaited()
    tasks.process_video.assert_not_awaited()
    assert not (tmp_path / job.id).exists()


async def test_worker_rejects_foreign_source_before_download(worker, monkeypatch):
    job, ctx = worker
    calls = transport(monkeypatch, httpx.Response(500))
    job.options["photo"] = order(mode="edit", photo_key="edit-media/2026/12/29/8/" + "a" * 32 + ".jpg")
    with pytest.raises(JobError) as exc:
        await tasks.process_job(ctx, job.id)
    assert exc.value.code == "photo_input"
    tasks.storage.download.assert_not_awaited()
    assert not calls


@pytest.mark.parametrize("failure", ["timeout", "storage", "cancel"])
async def test_worker_refunds_atomically_without_leaking_data(worker, monkeypatch, caplog, failure):
    job, ctx = worker
    reply = image_reply(picture())
    code = "photo_failed"
    if failure == "timeout":
        reply, code = httpx.ReadTimeout("private"), "photo_timeout"
    elif failure == "storage":
        tasks.storage.upload.side_effect = OSError("private")
    else:
        tasks.storage.upload.side_effect = asyncio.CancelledError()
    calls = transport(monkeypatch, reply)
    with pytest.raises(asyncio.CancelledError if failure == "cancel" else JobError):
        await tasks.process_job(ctx, job.id)
    assert len(calls) == 1
    failure_call, = tasks.repo.fail_if_still.await_args_list
    assert failure_call.kwargs == {"expect": JobStatus.RUNNING, "refund": True, "code": code}
    assert json.loads([c.args[1] for c in ctx["redis"].set.await_args_list
                      if c.args[0] == tasks.progress_key(job.id)][-1])["error_code"] == code
    for value in ["private", "test-key", job.options["photo"]["prompt"]]:
        assert value not in caplog.text + str(failure_call)
    tasks.repo.finish_if_running.assert_not_awaited()


async def test_reaped_photo_is_discarded_and_arq_wont_repeat_it(worker, monkeypatch):
    job, ctx = worker
    tasks.repo.finish_if_running.return_value = False
    calls = transport(monkeypatch, image_reply(picture()))
    assert (await tasks.process_job(ctx, job.id))["skipped"] == "reaped"
    tasks.storage.delete.assert_awaited_once_with(tasks.storage.upload.await_args.args[1])
    tasks.repo.mark_running.return_value = False
    assert (await tasks.process_job({**ctx, "job_try": 2}, job.id))["skipped"] == "not_queued"
    assert tasks.repo.mark_running.await_args.kwargs == {"resume": False}
    assert len(calls) == 1


@pytest.mark.parametrize("status", [JobStatus.RUNNING, JobStatus.QUEUED])
async def test_abandoned_photo_refund_is_guarded_by_the_original_status(worker, monkeypatch, status):
    job, ctx = worker
    job.status = status
    ctx["redis"].exists.return_value = False
    monkeypatch.setattr(tasks.repo, "jobs_to_reap", AsyncMock(return_value=[job]))
    assert sum((await tasks.reap_stuck_jobs(ctx)).values()) == 1
    tasks.repo.fail_if_still.assert_awaited_once_with(
        job.id, "photo_failed", code="photo_failed", expect=status, refund=True,
    )
    assert json.loads(ctx["redis"].set.await_args.args[1])["error_code"] == "photo_failed"


async def test_purge_does_not_derive_video_keys_for_photos(worker, monkeypatch, caplog):
    job, _ = worker
    job.source_key = None
    job.result_key = "results/id/photo.webp"
    tasks.settings.storage_retention_days = 1
    monkeypatch.setattr(tasks.repo, "jobs_with_expired_files", AsyncMock(return_value=[job]))
    monkeypatch.setattr(tasks.repo, "mark_files_purged", AsyncMock())
    monkeypatch.setattr(tasks.storage, "delete_older_than", AsyncMock(return_value=0))
    tasks.storage.delete.side_effect = OSError(job.result_key)
    await tasks.purge_expired_files({})
    tasks.storage.delete.assert_awaited_once_with(job.result_key)
    tasks.repo.mark_files_purged.assert_awaited_once_with(job.id)
    assert job.result_key not in caplog.text


async def test_outage_only_retries_upload_without_showing_key(worker, monkeypatch, caplog):
    job, ctx = worker
    monkeypatch.setattr(tasks, "LINK_PATIENCE", 30)
    monkeypatch.setattr(tasks, "LINK_RETRY_EVERY", 0)
    tasks.storage.upload.side_effect = [OSError("private-key"), None]
    calls = transport(monkeypatch, image_reply(picture()))
    result = await tasks.process_job(ctx, job.id)
    assert result["kind"] == "photo" and len(calls) == 1
    assert tasks.storage.upload.await_count == 2
    assert "private-key" not in caplog.text
