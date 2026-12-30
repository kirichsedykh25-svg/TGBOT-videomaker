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

from src.core.photo_request import PHOTO_ORDER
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
        assert src.format == "JPEG" and parts["image[]"] == source.read_bytes()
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


@pytest.mark.parametrize("mode,roles", [
    ("avatar", ["subject"]), ("avatar", ["subject", "style"]),
    ("cover", []), ("cover", ["subject"]), ("cover", ["style"]), ("cover", ["subject", "style"]),
])
async def test_studio_sends_one_original_and_ordered_references(worker, monkeypatch, mode, roles):
    from datetime import UTC, datetime

    job, ctx = worker
    tasks.settings.storage_retention_days = 7
    day = datetime.now(UTC).strftime("%Y/%m/%d")
    inputs = {f"edit-media/{day}/7/{i:032x}.jpg": picture("JPEG", (80 + i, 60))
              for i, _ in enumerate(roles)}
    tasks.storage.download.side_effect = lambda key, path: path.write_bytes(inputs[key])
    scene = "Огни ночного города" if mode == "cover" else ""
    size = (864, 1536) if mode == "cover" else (1024, 1024)
    spec = order(mode=mode, prompt=scene, background="opaque", size=f"{size[0]}x{size[1]}")
    spec.update({role + "_key": key for role, key in zip(roles, inputs)})
    job.options["photo"] = spec
    original = picture(size=size)
    calls = transport(monkeypatch, image_reply(original))
    seen = []
    tasks.storage.upload.side_effect = lambda path, *a, **kw: seen.append(path.read_bytes())
    assert (await tasks.process_job(ctx, job.id))["kind"] == "photo"
    assert seen == [original]
    request, = calls
    if roles:
        assert request.url.path.endswith("/edits")
        msg = BytesParser(policy=default).parsebytes(
            f'Content-Type: {request.headers["content-type"]}\r\n\r\n'.encode() + request.content
        )
        pairs = [(p.get_param("name", header="content-disposition"), p.get_payload(decode=True))
                 for p in msg.iter_parts()]
        assert [value for name, value in pairs if name == "image[]"] == list(inputs.values())
        fields = {name: value.decode() for name, value in pairs if name != "image[]"}
        assert "mask" not in fields and b"edit-media/" not in request.content
    else:
        assert request.url.path.endswith("/generations")
        fields = json.loads(request.content)
    assert str(fields["n"]) == "1" and fields["quality"] == "high"
    assert fields["background"] == "opaque" and fields["output_format"] == "png"
    prompt = fields["prompt"].lower()
    for index, role in enumerate(roles, 1):
        assert f"image {index}: {role}" in prompt
    assert "no text" in prompt and "watermark" in prompt
    if mode == "avatar":
        assert all(word in prompt for word in ("circular", "skin tone", "camera", "hair"))
        if "style" not in roles:
            assert "green rim light" in prompt and "dark" in prompt
    else:
        assert scene.lower() in prompt and "headline" in prompt
    tasks.repo.mark_running.return_value = False
    assert (await tasks.process_job({**ctx, "job_try": 2}, job.id))["skipped"] == "not_queued"
    assert len(calls) == 1


@pytest.mark.parametrize("shape,alpha", [
    ("square", [255, 255, 255]), ("rounded", [0, 255, 255]),
    ("circle", [0, 0, 255]), ("hexagon", [0, 0, 0]),
])
async def test_avatar_download_has_selected_silhouette(tmp_path, monkeypatch, shape, alpha):
    source = tmp_path / "input.jpg"
    source.write_bytes(picture("JPEG", (100, 200)))
    spec = PHOTO_ORDER.validate_python({
        "mode": "avatar", "subject_key": "private", "shape": shape,
    }).job_spec()
    master = picture()
    calls = transport(monkeypatch, image_reply(master))
    data = await photo.make_photo(
        spec, None, api_key="test", model="test", references={"subject": source},
    )
    request, = calls
    if shape == "square":
        assert data == master and b"circular" not in request.content
    with Image.open(io.BytesIO(data)) as result:
        assert result.format == "PNG" and result.size == (1024, 1024)
        rgba = result.convert("RGBA")
        assert rgba.getpixel((512, 512)) == (23, 35, 48, 255)
        assert [rgba.getpixel(xy)[3] for xy in [(0, 0), (100, 100), (230, 100)]] == alpha
        if shape != "square":
            assert any(rgba.getchannel("A").histogram()[1:-1])  # antialiased edges


@pytest.mark.parametrize("mode,roles,size", [
    ("infographic", ["subject", "style"], (1024, 1536)),
    ("banner", ["subject"], (1536, 864)),
    ("replace", ["template", "subject"], (1536, 768)),
])
async def test_design_edits_use_correct_base_and_allow_text(worker, monkeypatch, mode, roles, size):
    from datetime import UTC, datetime

    job, ctx = worker
    tasks.settings.storage_retention_days = 7
    day = datetime.now(UTC).strftime("%Y/%m/%d")
    keys = {role + "_key": f"edit-media/{day}/7/{i:032x}.jpg" for i, role in enumerate(roles)}
    images = {key: picture("JPEG", (200, 100) if role == "template_key" else (100, 150))
              for role, key in keys.items()}
    tasks.storage.download.side_effect = lambda key, path: path.write_bytes(images[key])
    brief = "Человек справа" if mode == "replace" else "Скидка 10%"
    job.options["photo"] = PHOTO_ORDER.validate_python({
        "mode": mode, "prompt": brief, **keys,
    }).job_spec()
    calls = transport(monkeypatch, image_reply(picture(size=size)))
    assert (await tasks.process_job(ctx, job.id))["kind"] == "photo"
    request, = calls
    assert request.url.path.endswith("/edits") and b"edit-media/" not in request.content
    msg = BytesParser(policy=default).parsebytes(
        f'Content-Type: {request.headers["content-type"]}\r\n\r\n'.encode() + request.content
    )
    parts = {p.get_filename() or p.get_param("name", header="content-disposition"):
             p.get_payload(decode=True) for p in msg.iter_parts()}
    assert [name for name in parts if name.endswith(".jpg")] == [r + ".jpg" for r in roles]
    assert [parts[r + ".jpg"] for r in roles] == list(images.values())
    assert parts["size"].decode() == f"{size[0]}x{size[1]}" and parts["n"] == b"1"
    prompt = parts["prompt"].decode()
    assert brief in prompt and "No text" not in prompt
    if mode == "replace":
        assert "Image 1: template" in prompt and "Image 2: subject" in prompt
        assert "text and numbers" in prompt and "Replace only" in prompt
    else:
        assert mode in prompt and "Image 1: subject" in prompt


@pytest.mark.parametrize("bad", ["foreign", "stale", "missing", "large", "not_jpeg", "no_subject"])
async def test_avatar_refunds_without_paid_fallback_on_bad_input(worker, monkeypatch, bad, caplog):
    from datetime import UTC, datetime

    job, ctx = worker
    tasks.settings.storage_retention_days = 7
    day = datetime.now(UTC).strftime("%Y/%m/%d")
    subject = f"edit-media/{day}/7/" + "a" * 32 + ".jpg"
    style = subject.replace("a" * 32, "b" * 32)
    if bad == "foreign":
        style = style.replace("/7/", "/8/")
    if bad == "stale":
        style = style.replace(day, "2000/01/01")
    spec = order(mode="avatar", prompt="", style_key=style)
    if bad != "no_subject":
        spec["subject_key"] = subject
    job.options["photo"] = spec

    def download(key, path):
        if key == style and bad == "missing":
            raise FileNotFoundError(key)
        if key == style and bad == "large":
            return path.write_bytes(picture("JPEG", (1601, 400)))
        path.write_bytes(picture("PNG" if key == style and bad == "not_jpeg" else "JPEG"))

    tasks.storage.download.side_effect = download
    calls = transport(monkeypatch, httpx.Response(500))
    with pytest.raises(JobError) as exc:
        await tasks.process_job(ctx, job.id)
    assert exc.value.code == "photo_input" and not calls
    assert tasks.repo.fail_if_still.await_args.kwargs["refund"]
    assert "edit-media/" not in caplog.text


@pytest.fixture
def render_job(worker):
    from datetime import UTC, datetime
    from uuid import uuid4

    job, ctx = worker
    tasks.settings.storage_retention_days = 7
    master_id = str(uuid4())
    master = SimpleNamespace(
        id=master_id, kind="photo", status=JobStatus.DONE, user_id=job.user_id,
        finished_at=datetime.now(UTC), files_purged_at=None,
        result_key=tasks.storage.key_for("results", master_id, "photo.png"),
    )
    job.kind = "cover"
    job.options = {"cover": {"source": "ai", "photo_job_id": master_id,
                             "text": "Новый выпуск", "style": "neon", "format": "portrait"}}
    tasks.repo.get_job.side_effect = lambda ident: {master_id: master, job.id: job}[str(ident)]
    return job, ctx, master


@pytest.mark.parametrize("shape,dimensions", [
    ("portrait", (1080, 1920)), ("square", (1080, 1080)), ("landscape", (1280, 720)),
])
async def test_reuse_renders_the_headline_as_jpeg_without_a_reel(render_job, monkeypatch, shape, dimensions):
    from src.pipeline import cover

    job, ctx, master = render_job
    job.options["cover"]["format"] = shape
    fetch = AsyncMock(side_effect=AssertionError)
    monkeypatch.setattr(tasks, "fetch_source", fetch)
    monkeypatch.setattr(photo, "make_photo", fetch)
    original = picture()
    tasks.storage.download.side_effect = lambda key, path: path.write_bytes(original)
    seen = []
    tasks.storage.upload.side_effect = lambda path, *a, **kw: seen.append(path.read_bytes())
    result = await tasks.process_job(ctx, job.id)
    assert result["kind"] == "cover" and result["result_key"].endswith("/uuid/cover.jpg")
    fetch.assert_not_awaited()
    assert tasks.storage.download.await_args.args[0] == master.result_key
    assert len(seen) == 1 and dimensions == cover.FORMATS[shape]
    with Image.open(io.BytesIO(seen[0])) as rendered:
        assert rendered.format == "JPEG" and rendered.size == dimensions
        # A monochrome dark master must acquire the bright caption.
        assert max(b for _, b in rendered.getextrema()) > 220
    tasks.storage.delete.assert_not_awaited()


@pytest.mark.parametrize("bad", ["foreign", "expired", "purged", "video", "missing", "upload"])
async def test_render_rechecks_the_photo_and_only_refunds_its_own_job(render_job, bad, caplog, tmp_path):
    from datetime import timedelta

    job, ctx, master = render_job
    if bad == "foreign":
        master.user_id += 1
    elif bad == "expired":
        master.finished_at -= timedelta(days=30)
    elif bad == "purged":
        master.files_purged_at = master.finished_at
    elif bad == "video":
        master.kind = "video"
    elif bad == "missing":
        tasks.storage.download.side_effect = FileNotFoundError(master.result_key)
    else:
        tasks.storage.download.side_effect = lambda key, path: path.write_bytes(picture())
        tasks.storage.upload.side_effect = OSError(master.result_key)
    with pytest.raises(JobError) as failure:
        await tasks.process_job(ctx, job.id)
    assert failure.value.code == "cover_failed"
    tasks.repo.fail_if_still.assert_awaited_once_with(
        job.id, "cover_failed", code="cover_failed", expect=JobStatus.RUNNING, refund=True,
    )
    if bad not in ("missing", "upload"):
        tasks.storage.download.assert_not_awaited()
    assert master.result_key not in caplog.text and not (tmp_path / job.id).exists()
    tasks.storage.delete.assert_not_awaited()


async def test_competing_renders_and_worker_replay_refund_only_the_failed_step(db, tmp_path, monkeypatch):
    from src.core.config import Settings
    from src.db import repo
    from src.storage.s3 import LocalStorage

    cfg = Settings(_env_file=None, work_dir=tmp_path, storage_dir=tmp_path / "files",
                   openai_api_key="test-key")
    monkeypatch.setattr(tasks, "settings", cfg)
    monkeypatch.setattr(tasks, "storage", LocalStorage(cfg))
    await repo.upsert_user(42)
    await repo.credit_payment(42, charge_id="two-steps", stars=1, tokens=10, payload="tokens:10")
    kwargs = {
        "source_file_id": None, "source_key": None, "source_size": None, "preset": "glass",
        "charge": True, "cost": 5, "queue_limit": 10, "single_active": True,
    }
    master = await repo.create_job(42, kind="photo", options={"photo": order(
        mode="cover", background="opaque",
    )}, **kwargs)
    calls = transport(monkeypatch, image_reply(picture()))
    ctx = {"redis": AsyncMock()}
    original = await tasks.process_job(ctx, str(master.id))
    assert (await repo.get_user(42)).balance == 5
    assert (await tasks.process_job({**ctx, "job_try": 2}, str(master.id)))["skipped"] == "not_queued"

    async def render():
        return await repo.create_job(42, kind="cover", options={"cover": {
            "source": "ai", "photo_job_id": str(master.id), "style": "neon",
            "text": "Headline", "format": "square",
        }}, **kwargs)

    results = await asyncio.gather(render(), render(), return_exceptions=True)
    assert sum(isinstance(item, repo.ActiveJob) for item in results) == 1
    cover = next(item for item in results if not isinstance(item, Exception))
    assert (await repo.get_user(42)).balance == 0
    with monkeypatch.context() as patch:
        patch.setattr(tasks.storage, "upload", AsyncMock(side_effect=OSError("offline")))
        with pytest.raises(JobError, match="cover_failed"):
            await tasks.process_job(ctx, str(cover.id))
    assert (await tasks.process_job({**ctx, "job_try": 2}, str(cover.id)))["skipped"] == "not_queued"
    assert (await repo.get_user(42)).balance == 5
    assert (await repo.get_job(master.id)).status == JobStatus.DONE
    assert tasks.storage._path(original["result_key"]).read_bytes() == picture()
    retry = await render()
    assert (await tasks.process_job(ctx, str(retry.id)))["kind"] == "cover"
    assert (await repo.get_user(42)).balance == 0 and len(calls) == 1


async def test_studio_rejects_transparent_or_multiple_originals(monkeypatch):
    scene = order(mode="cover", background="opaque")
    buf = io.BytesIO()
    Image.new("RGBA", (1024, 1024), (42, 70, 98, 0)).save(buf, "PNG")
    extra = image_reply(picture()).json()["data"] * 2
    for response in (image_reply(buf.getvalue()), httpx.Response(200, json={"data": extra})):
        with monkeypatch.context() as patch:
            calls = transport(patch, response)
            with pytest.raises(photo.PhotoError, match="photo_failed"):
                await generate(scene)
            assert len(calls) == 1


async def test_abandoned_ai_render_uses_the_same_atomic_refund(render_job, monkeypatch):
    job, ctx, _ = render_job
    job.status = JobStatus.RUNNING
    ctx["redis"].exists.return_value = False
    monkeypatch.setattr(tasks.repo, "jobs_to_reap", AsyncMock(return_value=[job]))
    monkeypatch.setattr(tasks.repo, "refund_job", AsyncMock())
    assert (await tasks.reap_stuck_jobs(ctx))["running"] == 1
    tasks.repo.fail_if_still.assert_awaited_once_with(
        job.id, "cover_failed", code="cover_failed", expect=job.status, refund=True,
    )
    tasks.repo.refund_job.assert_not_awaited()


def test_remote_retry_does_not_echo_sensitive_paths(monkeypatch, tmp_path, caplog):
    from src.core.config import Settings
    from src.storage import s3

    store = s3.RemoteStorage(Settings(_env_file=None, storage_dir=tmp_path), remote="test:")
    key = "edit-media/2026/12/30/7/" + "a" * 32 + ".jpg"
    monkeypatch.setattr(s3.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=12, stderr=key))
    monkeypatch.setattr(s3.time, "sleep", lambda *_: None)
    with pytest.raises(OSError) as error:
        store.exists_sync(key)
    assert key not in caplog.text + str(error.value)
    assert "12" in caplog.text and len(caplog.records) == store.TRIES


@pytest.mark.parametrize("edited", [False, True])
async def test_example_is_an_actual_image_after_any_masked_original(tmp_path, monkeypatch, edited):
    from src.core.photo_gallery import example_path

    spec = order(reference="film")
    source = None
    if edited:
        source = tmp_path / "my.jpg"
        source.write_bytes(picture("JPEG", (300, 450)))
        spec.update(mode="edit", strokes=[{"points": [[.5, .5]], "width": .1}])
    calls = transport(monkeypatch, image_reply(picture()))
    await generate(spec, source)
    request, = calls
    assert request.url.path == "/v1/images/edits"
    msg = BytesParser(policy=default).parsebytes(
        f'Content-Type: {request.headers["content-type"]}\r\n\r\n'.encode() + request.content
    )
    parts = [(p.get_param("name", header="content-disposition"), p.get_payload(decode=True))
             for p in msg.iter_parts()]
    images = [Image.open(io.BytesIO(data)) for name, data in parts if name == "image[]"]
    assert len(images) == 1 + int(edited)
    with Image.open(example_path("film")) as ref:
        assert images[-1].tobytes() == ref.convert("RGB").tobytes()
    fields = dict(parts)
    assert spec["prompt"].encode() in fields["prompt"]
    assert "reference" not in fields
    if edited:
        assert Image.open(io.BytesIO(fields["mask"])).size == images[0].size == (300, 450)
    else:
        assert "mask" not in fields


@pytest.mark.parametrize("size", [(900, 1600), (944, 878), (1254, 1254), (1672, 941)])
async def test_auto_accepts_decodable_unaligned_output_unchanged(size, monkeypatch):
    data = picture(size=size)
    calls = transport(monkeypatch, image_reply(data))
    assert await generate(order(size="auto")) == data
    assert len(calls) == 1


@pytest.mark.parametrize("size", [(32, 32), (4000, 1600), (3000, 3000)])
async def test_auto_still_rejects_invalid_output_bounds(size, monkeypatch):
    calls = transport(monkeypatch, image_reply(picture(size=size)))
    with pytest.raises(photo.PhotoError, match="photo_failed"):
        await generate(order(size="auto"))
    assert len(calls) == 1


async def test_generation_starts_before_remote_status_write_finishes(monkeypatch, tmp_path):
    started = asyncio.Event()
    published = []

    async def publish(title, fraction, key):
        if key == "photo_generate":
            await asyncio.wait_for(started.wait(), timeout=1)
        published.append(key)

    async def make_photo(*args, **kwargs):
        started.set()
        return picture()

    job = SimpleNamespace(id="id", options={"photo": order()})
    monkeypatch.setattr(photo, "make_photo", make_photo)
    monkeypatch.setattr(tasks.storage, "upload", AsyncMock())
    await tasks.build_photo(job, tmp_path, publish)
    assert published == ["photo_generate", "upload"]


async def test_provider_failure_has_safe_diagnostics(monkeypatch, caplog):
    response = httpx.Response(400, headers={"x-request-id": "req_ab1234"}, json={
        "error": {"code": "invalid_value", "message": "private-text", "param": "size"},
    })
    calls = transport(monkeypatch, response)
    with pytest.raises(photo.PhotoError):
        await generate(order(prompt="private-prompt"))
    assert len(calls) == 1
    assert "status=400" in caplog.text and "invalid_value" in caplog.text and "req_ab1234" in caplog.text
    assert "private-text" not in caplog.text and "private-prompt" not in caplog.text
    assert "test-key" not in caplog.text


@pytest.mark.parametrize("size", [(900, 1600), (736, 1600), (944, 878), (1600, 900), (1024, 1024)])
async def test_auto_uses_the_source_aspect_even_with_example(tmp_path, monkeypatch, size):
    source = tmp_path / "source.jpg"
    source.write_bytes(picture("JPEG", size))
    calls = transport(monkeypatch, image_reply(picture(size=size)))
    await generate(order(mode="edit", size="auto", quality="auto", reference="night"), source)
    request, = calls
    msg = BytesParser(policy=default).parsebytes(
        f'Content-Type: {request.headers["content-type"]}\r\n\r\n'.encode() + request.content
    )
    fields = {p.get_param("name", header="content-disposition"): p.get_payload(decode=True)
              for p in msg.iter_parts()}
    w, h = map(int, fields["size"].split(b"x"))
    assert 655_360 <= w * h <= 1_600_000 and w % 16 == h % 16 == 0
    assert w / h == pytest.approx(size[0] / size[1], rel=.02)
    assert fields["quality"] == b"medium"


async def test_auto_without_a_source_has_predictable_workload(monkeypatch):
    calls = transport(monkeypatch, image_reply(picture()))
    await generate(order(size="auto", quality="auto"))
    fields = json.loads(calls[0].content)
    assert fields["size"] == "1024x1024" and fields["quality"] == "medium"
    assert fields["output_format"] == "png"


async def test_bad_progress_write_cannot_lose_paid_result(worker, monkeypatch, caplog):
    job, ctx = worker
    tasks.repo.update_job.side_effect = RuntimeError("private backend details")
    calls = transport(monkeypatch, image_reply(picture()))
    result = await tasks.process_job(ctx, job.id)
    assert result["kind"] == "photo" and len(calls) == 1
    tasks.repo.finish_if_running.assert_awaited_once()
    tasks.repo.fail_if_still.assert_not_awaited()
    assert "private backend details" not in caplog.text


@pytest.mark.parametrize("failure", ["unavailable", "foreign", "expired", "bad_output"])
async def test_generated_cover_never_falls_back_or_repeats_a_charge(
    render_job, monkeypatch, caplog, failure,
):
    from datetime import timedelta

    job, ctx, master = render_job
    job.options["cover"].update(source="generate", prompt="Private scene")
    if failure == "foreign":
        master.user_id += 1
    if failure == "expired":
        master.finished_at -= timedelta(days=30)
    tasks.storage.download.side_effect = lambda key, path: path.write_bytes(picture())
    reply = image_reply(picture()) if failure == "bad_output" else httpx.Response(503)
    calls = transport(monkeypatch, reply)
    with pytest.raises(JobError, match="cover_failed"):
        await tasks.process_job(ctx, job.id)
    tasks.repo.fail_if_still.assert_awaited_once_with(
        job.id, "cover_failed", code="cover_failed", expect=JobStatus.RUNNING, refund=True,
    )
    tasks.repo.mark_running.return_value = False
    assert (await tasks.process_job({**ctx, "job_try": 2}, job.id))["skipped"] == "not_queued"
    assert not tasks.repo.mark_running.await_args.kwargs["resume"]
    assert len(calls) == (0 if failure in ("foreign", "expired") else 1)
    tasks.storage.upload.assert_not_awaited()
    assert master.result_key not in caplog.text and "Private scene" not in caplog.text
