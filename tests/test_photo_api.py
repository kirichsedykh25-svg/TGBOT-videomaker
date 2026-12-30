"""Photo studio: a request must be ours, valid and billable before entering ARQ."""
from __future__ import annotations

import asyncio
import io
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from src.core.config import Settings
from src.db import audit, repo
from src.db.models import JobStatus
from src.storage.s3 import LocalStorage
from src.webapp import server
from src.worker import tasks
from tests.test_editor_api import auth, stand  # noqa: F401

ORDER = {
    "mode": "generate", "prompt": "Рыжий кот на льду", "size": "864x1536",
    "quality": "medium", "output_format": "webp", "background": "transparent",
}
KEY = "edit-media/2026/12/29/42/" + "a" * 32 + ".jpg"
STROKE = {"width": 0.1, "points": [[0, 1], [0.51, 0.3]]}


@pytest.fixture
async def studio(stand, monkeypatch, tmp_path):  # noqa: F811
    client, log = stand
    cfg = client.app[server.CFG_KEY]
    cfg.openai_api_key = "test-photo-key"
    log.audit = AsyncMock()
    monkeypatch.setattr(audit, "record", log.audit)
    monkeypatch.setattr(repo, "get_user", repo.upsert_user)
    monkeypatch.setattr(server, "storage", LocalStorage(Settings(_env_file=None, storage_dir=tmp_path / "files")))
    return client, log, cfg


async def test_photo_request_uses_server_price_and_only_exposes_public_settings(studio):
    client, log, cfg = studio
    assert cfg.photo_model == "gpt-image-2.5-flare"
    assert cfg.tokens_per_photo == 5
    cfg.tokens_per_photo = 7
    response = await client.get("/api/bootstrap", headers=auth())
    assert (await response.json())["photo"] == {"enabled": True, "cost": 7}
    assert cfg.openai_api_key not in await response.text()
    assert (await client.post("/api/photos", json=ORDER)).status == 401
    r = await client.post("/api/photos", json={**ORDER, "prompt": f'  {ORDER["prompt"]}\n'}, headers=auth())
    assert r.status == 200, await r.text()
    assert len(log.created) == len(log.queued) == len(log.said) == len(log.watched) == 1
    made = log.created[0]
    assert made["source_key"] is None and made.get("root_id") is None and made["source_file_id"] is None
    assert made["chat_id"] == 42 and made["kind"] == "photo" and made["preset"] == cfg.default_preset
    assert made["options"] == {"photo": ORDER} and made["cost"] == 7 and made["charge"]
    assert made["queue_limit"] == cfg.queue_max_size and made["single_active"] is True
    view = (await r.json())["job"]
    assert view["photo"] == ORDER and view["kind"] == "photo"
    assert not any(view[k] for k in ("editable", "image_url", "video_url", "thumb_url"))
    assert view["id"] == log.watched[0]
    assert log.audit.await_args.kwargs["action"] == "photo_create"
    assert ORDER["prompt"] not in str(log.audit.await_args)


@pytest.mark.parametrize("free,cost", [(True, 5), (False, 0)])
async def test_free_mode_and_zero_price_never_charge(studio, free, cost):
    client, log, cfg = studio
    cfg.free_videos, cfg.tokens_per_photo = free, cost
    assert (await (await client.get("/api/bootstrap", headers=auth())).json())["photo"]["cost"] == 0
    assert (await client.post("/api/photos", json=ORDER, headers=auth())).status == 200
    assert log.created[0]["charge"] is False and log.created[0]["cost"] == 0


@pytest.mark.parametrize("name", ["openai_api_key", "photo_model"])
async def test_missing_configuration_is_visible_and_blocks_orders(studio, name):
    client, log, cfg = studio
    setattr(cfg, name, " ")
    assert (await (await client.get("/api/bootstrap", headers=auth())).json())["photo"]["enabled"] is False
    response = await client.post("/api/photos", json=ORDER, headers=auth())
    assert response.status == 503 and (await response.json())["error"]
    assert not log.created


@pytest.mark.parametrize("change", [
    {"prompt": "   "}, {"prompt": "x"*4001}, {"prompt": "invalid\0"}, {"prompt": True},
    {"mode": "video"}, {"mode": "edit"}, {"size": "1025x1024"}, {"quality": "hd"},
    {"background": "black"}, {"output_format": "jpg"}, {"output_format": "jpeg"},
    {"model": "override"}, {"cost": 0}, {"n": 3}, {"photo_key": KEY}, {"strokes": []},
    {"mode": "edit", "photo_key": "https://example.org/a.png"},
    {"mode": "edit", "photo_key": KEY.replace("/42/", "/77/")},
])
async def test_invalid_requests_rejected_before_storage_or_billing(studio, monkeypatch, change):
    client, log, _ = studio
    exists = AsyncMock(return_value=True)
    monkeypatch.setattr(server.storage, "exists", exists)
    r = await client.post("/api/photos", json={**ORDER, **change}, headers=auth())
    assert r.status == 400 and (await r.json())["error"]
    exists.assert_not_awaited()
    assert not log.created and not log.queued


@pytest.mark.parametrize("strokes", [
    None, [{}], [STROKE] * 101, [{**STROKE, "width": 0}], [{**STROKE, "width": "0.1"}],
    [{**STROKE, "width": True}], [{**STROKE, "width": float("nan")}],
    [{**STROKE, "points": []}], [{**STROKE, "points": [[0]]}],
    [{**STROKE, "points": [[False, 0]]}], [{**STROKE, "points": [[1.01, 0]]}],
    [{**STROKE, "points": [[0, 0]] * 2501}] * 2,
])
async def test_wrong_mask_never_queued(studio, monkeypatch, strokes):
    client, log, _ = studio
    monkeypatch.setattr(server.storage, "exists", AsyncMock(return_value=True))
    body = {**ORDER, "mode": "edit", "photo_key": KEY, "strokes": strokes}
    r = await client.post("/api/photos", json=body, headers=auth())
    assert r.status == 400 and not log.created


async def test_missing_upload_and_bad_json_never_charged(studio):
    client, log, _ = studio
    for raw in (b"{}", b"[]", b"bad", b'{"mode":"generate"}'):
        r = await client.post("/api/photos", data=raw, headers=auth())
        assert r.status == 400 and (await r.json())["error"]
    r = await client.post("/api/photos", json={**ORDER, "mode": "edit", "photo_key": KEY}, headers=auth())
    assert r.status == 410 and not log.created


@pytest.mark.parametrize("extra", [{}, {"strokes": [STROKE]}])
async def test_uploaded_file_and_mask_are_private(studio, extra):
    client, log, cfg = studio
    cfg.notify_admin_media = bool(extra)
    buf = io.BytesIO()
    Image.new("RGB", (100, 200), "blue").save(buf, format="WEBP")
    upload = await client.post("/api/edit-media", data=buf.getvalue(), headers=auth())
    data = await upload.json()
    fields = log.audit.await_args.kwargs
    assert data["key"] not in str(fields)
    if cfg.notify_admin_media:
        assert fields["kind"] == "photo" and fields["action"] == "edit_media"
        assert data["key"] == f"edit-media/{fields['created_at']:%Y/%m/%d}/42/{fields['reference_id']}.jpg"
    else:
        assert "reference_id" not in fields
    assert data["aspect"] == 0.5 and data["thumb"].startswith("data:image/jpeg;base64,")
    body = {**ORDER, "mode": "edit", "photo_key": data["key"], **extra}
    r = await client.post("/api/photos", json=body, headers=auth())
    assert r.status == 200 and log.created[0]["options"]["photo"] == body
    assert (await r.json())["job"]["photo"] == {**ORDER, "mode": "edit"}
    assert data["key"] not in await r.text() and "strokes" not in await r.text()
    assert data["key"] not in str(log.audit.await_args)


@pytest.mark.parametrize("state,status", [("blocked", 403), ("active", 429), ("queue", 503), ("no_balance", 402)])
async def test_gates_reject_before_queue(studio, state, status):
    client, log, cfg = studio
    setattr(log, state, cfg.queue_max_size if state == "queue" else True)
    r = await client.post("/api/photos", json=ORDER, headers=auth())
    assert r.status == status and (await r.json())["error"]
    assert not log.created and not log.queued


async def test_queue_outage_refunds_an_unclaimed_photo(studio, monkeypatch):
    client, log, _ = studio
    fail = AsyncMock(return_value=True)
    monkeypatch.setattr(repo, "fail_if_still", fail)
    monkeypatch.setattr(tasks, "get_queue", AsyncMock(side_effect=ConnectionError()))
    r = await client.post("/api/photos", json=ORDER, headers=auth())
    assert r.status == 500 and (await r.json())["error"] and not log.said
    fail.assert_awaited_once()
    assert fail.await_args.kwargs == {"expect": JobStatus.QUEUED, "refund": True}


async def test_parallel_orders_charge_once_and_recover_without_video_source(db):
    await repo.upsert_user(42)
    await repo.credit_payment(42, charge_id="photo-order", stars=1, tokens=10, payload="tokens:10")
    async def order():
        return await repo.create_job(
            42, source_file_id=None, source_key=None, source_size=None, preset="glass",
            charge=True, cost=5, kind="photo", options={"photo": ORDER},
            queue_limit=10, single_active=True,
        )
    results = await asyncio.gather(order(), order(), return_exceptions=True)
    assert sum(isinstance(item, repo.ActiveJob) for item in results) == 1
    made = next(item for item in results if not isinstance(item, Exception))
    assert (await repo.get_user(42)).balance == 5
    assert await repo.ready_queued_job_ids(datetime.now(UTC) - timedelta(hours=1)) == [made.id]
    assert await repo.fail_if_still(made.id, "offline", expect=JobStatus.QUEUED, refund=True)
    assert (await repo.get_user(42)).balance == 10


@pytest.mark.parametrize("fmt,ext", [("png", "png"), ("jpeg", "jpg"), ("webp", "webp")])
async def test_signed_photo_and_preview_never_use_video_entitlement_or_ffmpeg(
    studio, monkeypatch, fmt, ext,
):
    from src.core import erasure_gate, proc
    from tests.test_editor_api import JOB_ID

    client, log, cfg = studio
    cfg.admin_erasure_enabled = True
    job = log.jobs[JOB_ID]
    job.kind = "photo"
    job.options = {"photo": {**ORDER, "output_format": fmt, "background": "auto"}}
    job.result_key = server.storage.key_for("results", JOB_ID, f"photo.{ext}")
    job.finished_at = datetime.now(UTC)
    path = server.storage._path(job.result_key)
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = "RGB" if fmt == "jpeg" else "RGBA"
    Image.new(mode, (720, 480), "blue").save(path, format=fmt.upper())
    mock = AsyncMock(side_effect=AssertionError("photo is not a video"))
    monkeypatch.setattr(proc, "affmpeg", mock)
    monkeypatch.setattr(repo, "user_jobs", AsyncMock(return_value=[job]))
    response = await client.get("/api/jobs", headers=auth())
    view = (await response.json())["jobs"][0]
    assert view["expires_at"] and not view["purged"] and not view["editable"]
    assert view["video_url"] is None and "watermarked" not in view
    assert f".{ext}?t=" in view["image_url"]
    monkeypatch.setattr(repo, "clean_export_unlocked", mock)
    image_url = view["image_url"]
    thumb_url = view["thumb_url"]
    for url in (image_url, thumb_url):
        assert (await client.get(url.split("?")[0])).status == 403
        assert (await client.get(url + "a")).status == 403
        assert (await client.get(url + "ю")).status == 403
        with erasure_gate.deletion(42) as allowed:
            assert allowed and (await client.get(url)).status == 409
    r = await client.get(image_url + "&dl=1")
    assert r.status == 200 and r.content_type == f"image/{fmt}"
    assert "private" in r.headers["Cache-Control"] and f'.{ext}"' in r.headers["Content-Disposition"]
    assert await r.read() == path.read_bytes()
    thumb = await client.get(thumb_url)
    assert thumb.status == 200 and thumb.content_type == "image/jpeg"
    with Image.open(io.BytesIO(await thumb.read())) as preview:
        assert preview.size == (240, 160)
    token = image_url.split("?t=")[1]
    for route in (f"/media/{JOB_ID}.mp4", f"/media/{JOB_ID}.strip.jpg", f"/cover/{JOB_ID}.jpg"):
        assert (await client.get(route + "?t=" + token)).status == 404
    mock.assert_not_awaited()
    job.kind = "video"
    assert (await client.get(image_url)).status == 404
    job.kind = "photo"
    job.status = JobStatus.FAILED
    assert (await client.get(image_url)).status == (await client.get(thumb_url)).status == 404
    job.status = JobStatus.DONE
    job.files_purged_at = datetime.now(UTC)
    assert (await client.get(image_url)).status == (await client.get(thumb_url)).status == 404
    purged = server._job_view(job, live=None, secret=cfg.bot_token, lang="ru", cfg=cfg)
    assert purged["thumb_url"] is None and purged["image_url"] is None and purged["purged"]


async def test_upload_limit_has_its_own_error_even_when_chunk_size_is_smaller(studio):
    from aiohttp.test_utils import TestClient, TestServer

    parent, _, cfg = studio
    cfg.webapp_chunk_mb = 1
    app = server.create_app(parent.app[server.BOT_KEY], cfg)
    async with TestClient(TestServer(app)) as client:
        buf = io.BytesIO()
        Image.new("RGB", (128, 128)).save(buf, format="JPEG")
        body = buf.getvalue().ljust(server.EDIT_MEDIA_MAX_BYTES, b"\0")
        r = await client.post("/api/edit-media", data=body, headers=auth())
        assert r.status == 200
        r = await client.post("/api/edit-media", data=body+b"x", headers=auth())
        assert r.status == 413 and (await r.json())["error"]
        r = await client.post("/api/photos", data=body, headers=auth())
        assert r.status == 413 and (await r.json())["error"]


async def test_remote_master_cache_and_resend_both_expire_before_cleanup(studio, monkeypatch):
    from types import SimpleNamespace

    from src.bot.handlers import video
    from tests.test_editor_api import JOB_ID

    client, log, cfg = studio
    cfg.storage_retention_days = 1
    job = log.jobs[JOB_ID]
    job.kind, job.options = "photo", {"photo": ORDER}
    job.result_key = server.storage.key_for("results", JOB_ID, "photo.webp")
    job.finished_at = datetime.now(UTC)
    view = server._job_view(job, live=None, secret=cfg.bot_token, lang="ru", cfg=cfg)

    async def download(key, path):
        assert key == job.result_key
        Image.new("RGBA", (300, 300)).save(path, format="WEBP")
    fetch = AsyncMock(side_effect=download)
    send = AsyncMock()
    monkeypatch.setattr(server, "storage", SimpleNamespace(download=fetch))
    monkeypatch.setattr(video, "send_result", send)
    url = view["image_url"]
    assert (await client.get(url.replace(".webp?", ".png?"))).status == 404
    assert (await client.get(view["thumb_url"])).status == 200
    assert (await client.get(url)).status == 200
    fetch.assert_awaited_once()
    resend = f"/api/jobs/{JOB_ID}/send"
    assert (await client.post(resend, headers=auth(91))).status == 404
    assert (await client.post(resend, headers=auth())).status == 200
    job.finished_at -= timedelta(days=2)
    assert (await client.get(url)).status == 404
    assert (await client.get(view["thumb_url"])).status == 404
    assert (await client.post(resend, headers=auth())).status == 410
    send.assert_awaited_once()


@pytest.mark.parametrize("error,status", [(repo.QueueFull, 503), (repo.ActiveJob, 429)])
async def test_queue_gate_may_close_between_preflight_and_commit(studio, monkeypatch, error, status):
    client, log, _ = studio
    monkeypatch.setattr(repo, "create_job", AsyncMock(side_effect=error))
    response = await client.post("/api/photos", json=ORDER, headers=auth())
    assert response.status == status and (await response.json())["error"]
    assert not log.queued and not log.said


async def test_sql_diagnostics_do_not_disclose_photo_request(studio, monkeypatch, caplog):
    from sqlalchemy.exc import SQLAlchemyError

    client, log, _ = studio
    monkeypatch.setattr(repo, "create_job", AsyncMock(side_effect=SQLAlchemyError(ORDER["prompt"])))
    response = await client.post("/api/photos", json=ORDER, headers=auth())
    assert response.status == 503 and (await response.json())["error"]
    assert not log.queued and ORDER["prompt"] not in caplog.text + await response.text()


async def test_broken_photo_stream_does_not_become_an_internal_error(studio, monkeypatch):
    from aiohttp.streams import StreamReader

    client, log, _ = studio

    async def interrupted(*args):
        raise ConnectionResetError("interrupted")

    monkeypatch.setattr(StreamReader, "readany", interrupted)
    monkeypatch.setattr(StreamReader, "read", interrupted)
    r = await client.post("/api/edit-media", data=b"data", headers=auth())
    assert r.status == 499
    assert not log.queued


async def test_upload_storage_failure_is_retryable_and_not_billed(studio, monkeypatch):
    client, log, _ = studio
    write = server.storage.upload
    monkeypatch.setattr(server.storage, "upload", AsyncMock(side_effect=OSError("private path")))
    buf = io.BytesIO()
    Image.new("RGB", (450, 600)).save(buf, format="JPEG")
    r = await client.post("/api/edit-media", data=buf.getvalue(), headers=auth())
    assert r.status == 503 and (await r.json())["error"]
    assert "private path" not in await r.text()
    assert not log.queued and not log.created
    monkeypatch.setattr(server.storage, "upload", write)
    retry = await client.post("/api/edit-media", data=buf.getvalue(), headers=auth())
    assert retry.status == 200 and (await retry.json())["key"]


async def test_photo_enqueue_does_not_wait_for_telegram(studio, monkeypatch):
    client, log, _ = studio
    started, release = asyncio.Event(), asyncio.Event()

    async def slow_chat(*args, **kwargs):
        started.set()
        await release.wait()
        return type("Message", (), {"message_id": 7})()

    monkeypatch.setattr(client.app[server.BOT_KEY], "send_message", slow_chat)
    try:
        response = await asyncio.wait_for(client.post("/api/photos", json=ORDER, headers=auth()), 2)
        await asyncio.wait_for(started.wait(), 2)
        assert response.status == 200
        assert (await response.json())["job"]["status"] == "queued"
        assert len(log.queued) == 1
    finally:
        release.set()


@pytest.mark.parametrize("requested,actual", [("1024x1024", (1024, 1024)), ("auto", (900, 1600))])
async def test_camera_upload_reaches_worker_and_signed_download(studio, monkeypatch, tmp_path, requested, actual):
    from tests.test_photo_worker import image_reply, picture, transport

    client, log, cfg = studio
    original = io.BytesIO()
    Image.new("RGB", (1800, 3200), "#202030").save(original, "JPEG", exif=Image.Exif().tobytes())

    async def chunks():
        data = original.getvalue()
        for i in range(0, len(data), 4096):
            yield data[i:i+4096]

    uploaded = await client.post("/api/edit-media", data=chunks(), headers=auth())
    assert uploaded.status == 200
    body = dict(ORDER, mode="edit", photo_key=(await uploaded.json())["key"],
                output_format="png", size=requested, quality="auto", background="auto")
    accepted = await client.post("/api/photos", json=body, headers=auth())
    assert accepted.status == 200
    job = log.jobs[(await accepted.json())["job"]["id"]]
    assert len(log.queued) == 1
    monkeypatch.setattr(tasks, "storage", server.storage)
    monkeypatch.setattr(tasks, "settings", cfg)
    out = picture(size=actual)
    calls = transport(monkeypatch, image_reply(out))
    job.result_key = await tasks.build_photo(job, tmp_path, AsyncMock())
    assert len(calls) == 1 and calls[0].url.path == "/v1/images/edits"
    job.status = JobStatus.DONE
    job.finished_at = datetime.now(UTC)
    monkeypatch.setattr(repo, "user_jobs", AsyncMock(return_value=[job]))
    view = (await (await client.get("/api/jobs", headers=auth())).json())["jobs"][0]
    assert await (await client.get(view["image_url"])).read() == out
    assert (await client.get(view["thumb_url"])).content_type == "image/jpeg"


async def studio_upload(client, color):
    buf = io.BytesIO()
    Image.new("RGB", (100, 200), color).save(buf, "PNG")
    response = await client.post("/api/edit-media", data=buf.getvalue(), headers=auth())
    assert response.status == 200
    return (await response.json())["key"]


@pytest.mark.parametrize("mode,shape,size,roles", [
    ("avatar", None, "1024x1024", ["subject"]),
    ("avatar", None, "1024x1024", ["subject", "style"]),
    ("cover", "portrait", "864x1536", []),
    ("cover", "landscape", "1536x864", ["subject"]),
    ("cover", "square", "1024x1024", ["style"]),
    ("cover", "portrait", "864x1536", ["subject", "style"]),
])
async def test_studio_orders_keep_private_references_and_use_server_settings(studio, mode, shape, size, roles):
    client, log, cfg = studio
    cfg.tokens_per_photo = 8
    refs = {role + "_key": await studio_upload(client, color)
            for role, color in zip(roles, ["blue", "yellow"])}
    body = {"mode": mode, **refs}
    if shape:
        body.update(format=shape, prompt="  In the mountains\n")
    response = await client.post("/api/photos", headers=auth(), json=body)
    assert response.status == 200, await response.text()
    view = (await response.json())["job"]
    public = {"mode": mode, "prompt": "In the mountains" if shape else "", "size": size,
              "quality": "high", "background": "opaque", "output_format": "png"}
    assert view["kind"] == "photo" and view["photo"] == public
    assert "edit-media/" not in await response.text() + str(log.audit.await_args)
    made, = log.created
    assert made["options"] == {"photo": {**public, **refs}}
    assert made["charge"] and made["cost"] == 8 and made["single_active"]
    assert len(log.queued) == 1


SCENE = {"mode": "cover", "format": "portrait", "prompt": "City"}


@pytest.mark.parametrize("mode,options,second,size", [
    ("avatar", {"shape": "hexagon"}, None, "1024x1024"),
    ("banner", {"prompt": "  Эфир в 18:00  "}, "style", "1536x864"),
    ("infographic", {"prompt": "Три шага"}, None, "1024x1536"),
    ("replace", {}, "template", "auto"),
    ("replace", {"prompt": " Человек справа "}, "template", "auto"),
])
async def test_portrait_design_orders(studio, mode, options, second, size):
    client, log, cfg = studio
    refs = {"subject_key": await studio_upload(client, "blue")}
    if second:
        refs[second + "_key"] = await studio_upload(client, "yellow")
    response = await client.post("/api/photos", headers=auth(), json={"mode": mode, **options, **refs})
    assert response.status == 200, await response.text()
    public = (await response.json())["job"]["photo"]
    assert public == {
        "mode": mode, **options, "prompt": options.get("prompt", "").strip(),
        "size": size, "quality": "high", "background": "opaque", "output_format": "png",
    }
    assert "edit-media/" not in await response.text() + str(log.audit.await_args)
    made, = log.created
    assert made["options"]["photo"] == {**public, **refs}
    assert made["charge"] and made["cost"] == cfg.tokens_per_photo and len(log.queued) == 1


@pytest.mark.parametrize("body", [
    {"mode": "avatar"}, {"mode": "avatar", "style_key": KEY},
    {"mode": "avatar", "subject_key": KEY, "prompt": "no"},
    {"mode": "avatar", "subject_key": KEY, "format": "square"},
    {"mode": "avatar", "subject_key": KEY, "style_key": None},
    {"mode": "avatar", "subject_key": KEY, "shape": "unknown"},
    {"mode": "avatar", "subject_key": KEY, "template_key": KEY},
    {"mode": "replace", "subject_key": KEY},
    {"mode": "replace", "template_key": KEY},
    {"mode": "replace", "subject_key": KEY, "template_key": KEY.replace("/42/", "/91/")},
    {"mode": "replace", "subject_key": KEY, "template_key": KEY, "style_key": KEY},
    {"mode": "replace", "subject_key": KEY, "template_key": KEY, "prompt": "x\0"},
    {"mode": "banner", "subject_key": KEY, "prompt": "  "},
    {"mode": "banner", "subject_key": KEY, "prompt": "Text", "size": "auto"},
    {"mode": "infographic", "prompt": "Text"},
    {"mode": "infographic", "subject_key": KEY, "prompt": "a" * 4001},
    {"mode": "cover", "prompt": "missing format"},
    *[{**SCENE, **extra} for extra in [
        {"prompt": " "}, {"prompt": "x" * 4001}, {"prompt": "x\0"}, {"prompt": False},
        {"format": "auto"}, {"size": "auto"}, {"quality": "low"}, {"model": "override"},
        {"n": 2}, {"strokes": []}, {"cost": 0}, {"photo_key": KEY}, {"subject_key": ""},
        {"subject_key": "https://invalid"}, {"style_key": "data:image/jpeg;base64,a"},
        {"subject_key": KEY, "style_key": KEY.replace("/42/", "/91/")},
    ]],
])
async def test_invalid_studio_variants_do_not_touch_storage_or_balance(studio, monkeypatch, body):
    client, log, _ = studio
    exists = AsyncMock()
    monkeypatch.setattr(server.storage, "exists", exists)
    r = await client.post("/api/photos", json=body, headers=auth())
    assert r.status == 400 and (await r.json())["error"]
    exists.assert_not_awaited()
    assert not log.created and not log.queued


@pytest.mark.parametrize("bad", ["missing", "corrupt", "large", "expired"])
@pytest.mark.parametrize("params,role", [(SCENE, "style_key"), ({"mode": "replace"}, "template_key")])
async def test_bad_second_reference_never_charged_or_logged(studio, bad, caplog, params, role):
    client, log, _ = studio
    key = await studio_upload(client, "blue")
    style = await studio_upload(client, "red")
    path = server.storage._path(style)
    if bad == "missing":
        path.unlink()
    elif bad == "corrupt":
        path.write_bytes(b"not an image")
    elif bad == "large":
        Image.new("RGB", (1601, 300)).save(path, "JPEG")
    else:
        style = "edit-media/2000/01/01/42/" + path.name
        old = server.storage._path(style)
        old.parent.mkdir(parents=True)
        path.rename(old)
    r = await client.post("/api/photos", json={**params, "subject_key": key, role: style}, headers=auth())
    assert r.status == 410 and not log.created and not log.queued
    assert "edit-media/" not in await r.text() + caplog.text


@pytest.fixture
def ai_cover(studio):
    from tests.test_editor_api import JOB_ID

    _, log, _ = studio
    job = log.jobs[JOB_ID]
    job.kind, job.finished_at = "photo", datetime.now(UTC)
    job.result_key = server.storage.key_for("results", JOB_ID, "photo.png")
    path = server.storage._path(job.result_key)
    path.parent.mkdir(parents=True)
    Image.new("RGB", (1024, 1024), "blue").save(path)
    return job, {"source": "generate", "photo_job_id": JOB_ID, "format": "square", "prompt": "",
                 "style": "neon", "text": "Новый выпуск"}


async def test_no_local_template_fallback_when_images_unavailable(studio, ai_cover):
    client, log, cfg = studio
    cfg.openai_api_key = ""
    assert not (await (await client.get("/api/bootstrap", headers=auth())).json())["cover"]["enabled"]
    r = await client.post("/api/covers", json=ai_cover[1], headers=auth())
    assert r.status == 503 and not log.created and not log.queued


@pytest.mark.parametrize("missing", [None, "style_key", "subject_key"])
async def test_generated_cover_checks_both_uploads_before_billing(studio, missing):
    client, log, cfg = studio
    cfg.tokens_per_photo, cfg.tokens_per_cover = 7, 3
    body = {
        "source": "generate", "format": "portrait", "style": "custom",
        "text": "Новый выпуск", "prompt": "Тёплый свет",
        "subject_key": await studio_upload(client, "blue"),
        "style_key": await studio_upload(client, "red"),
    }
    if missing:
        server.storage._path(body[missing]).unlink()
    r = await client.post("/api/covers", json=body, headers=auth())
    assert "edit-media/" not in await r.text() + str(log.audit.await_args)
    if missing:
        assert r.status == 410 and not log.created and not log.queued
    else:
        assert r.status == 200
        made, = log.created
        assert made["options"] == {"cover": body}
        assert made["cost"] == 3 and made["charge"] and len(log.queued) == 1


@pytest.mark.parametrize("free", [True, False])
async def test_cover_bills_once_for_a_saved_photo(studio, ai_cover, free):
    client, log, cfg = studio
    job, body = ai_cover
    cfg.tokens_per_cover, cfg.free_videos = 9, free
    r = await client.post("/api/covers", json=body, headers=auth())
    assert r.status == 200, await r.text()
    made, = log.created
    assert made["options"] == {"cover": body}
    assert made["kind"] == "cover" and made["root_id"] is None and made["single_active"]
    assert made["charge"] is not free and (free or made["cost"] == 9)
    view = (await r.json())["job"]
    assert view["kind"] == "cover" and view["cover"] == {"style": "neon", "text": "Новый выпуск"}
    assert job.result_key not in await r.text() + str(log.audit.await_args)
    assert len(log.queued) == len(log.watched) == len(log.said) == 1


@pytest.mark.parametrize("bad", [
    {"source": "graphic"}, {"source": "photo", "photo_key": KEY}, {"job_id": ""},
    {"photo_key": None}, {"photo_job_id": None}, {"photo_job_id": "https://example.org"},
    {"text": True}, {"text": "a\0"}, {"style": "unknown"}, {"price": 1}, {"format": "wide"},
])
async def test_mixed_or_invalid_ai_sources_never_charge(studio, ai_cover, bad):
    client, log, _ = studio
    _, body = ai_cover
    r = await client.post("/api/covers", json={**body, **bad}, headers=auth())
    assert r.status == 400 and not log.queued and not log.created


@pytest.mark.parametrize("bad", ["foreign", "expired", "purged", "missing", "video", "failed",
                                 "wrong_key", "invalid_image", "unavailable"])
async def test_reuse_requires_an_available_owned_photo(studio, ai_cover, bad):
    client, log, _ = studio
    job, body = ai_cover
    if bad == "foreign":
        job.user_id = 77
    elif bad == "expired":
        job.finished_at -= timedelta(days=30)
    elif bad == "purged":
        job.files_purged_at = datetime.now(UTC)
    elif bad == "missing":
        log.jobs.clear()
    elif bad == "video":
        job.kind = "video"
    elif bad == "failed":
        job.status = JobStatus.FAILED
    elif bad == "wrong_key":
        job.result_key = KEY
    elif bad == "invalid_image":
        server.storage._path(job.result_key).write_bytes(b"broken")
    else:
        server.storage._path(job.result_key).unlink()
    r = await client.post("/api/covers", json=body, headers=auth())
    assert r.status in (404, 410) and (await r.json())["error"]
    assert not log.created and not log.queued


async def test_reuse_shortfall_race_and_queue_failure_do_not_refund_the_photo(studio, ai_cover, monkeypatch):
    client, log, _ = studio
    job, body = ai_cover
    log.no_balance = True
    r = await client.post("/api/covers", json=body, headers=auth())
    assert r.status == 402 and (await r.json())["balance"] == log.balance and not log.queued
    log.no_balance = False
    with monkeypatch.context() as patch:
        patch.setattr(repo, "create_job", AsyncMock(side_effect=repo.ActiveJob))
        assert (await client.post("/api/covers", json=body, headers=auth())).status == 429
    fail = AsyncMock(return_value=True)
    monkeypatch.setattr(repo, "fail_if_still", fail)
    monkeypatch.setattr(tasks, "get_queue", AsyncMock(side_effect=ConnectionError()))
    assert (await client.post("/api/covers", json=body, headers=auth())).status == 500
    fail.assert_awaited_once()
    assert fail.await_args.args[0] != job.id and fail.await_args.kwargs["refund"]
    assert server.storage._path(job.result_key).is_file()


@pytest.mark.parametrize("mode", ["avatar", "cover"])
async def test_new_orders_honor_top_up_and_free_mode(studio, mode):
    client, log, cfg = studio
    body = ({"mode": "avatar", "subject_key": await studio_upload(client, "blue")}
            if mode == "avatar" else {**SCENE, "prompt": "  " + "x" * 4000 + "  "})
    log.no_balance, log.balance = True, 3
    response = await client.post("/api/photos", json=body, headers=auth())
    assert response.status == 402 and (await response.json())["balance"] == 3
    assert not log.created and not log.queued
    cfg.free_videos, log.no_balance = True, False
    assert (await client.post("/api/photos", json=body, headers=auth())).status == 200
    made, = log.created
    assert not made["charge"] and made["cost"] == 0


async def test_remote_preflight_cleans_up_and_redacts_read_errors(studio, monkeypatch, caplog):
    from types import SimpleNamespace

    client, log, _ = studio
    key = await studio_upload(client, "blue")
    normalized = server.storage._path(key).read_bytes()
    downloaded = []

    async def download(handle, path):
        assert handle == key
        downloaded.append(path)
        path.write_bytes(normalized)
        raise OSError(handle)

    remote = SimpleNamespace(exists=AsyncMock(return_value=True), download=download)
    monkeypatch.setattr(server, "storage", remote)
    response = await client.post("/api/photos", json={**SCENE, "style_key": key}, headers=auth())
    assert response.status == 503 and key not in await response.text() + caplog.text
    assert not log.created and not log.queued and not downloaded[0].exists()


async def test_upload_storage_error_is_localized_and_never_logs_a_handle(studio, monkeypatch, caplog):
    client, log, _ = studio
    scratch = []

    async def fail_copy(path, key, **kw):
        scratch.append(path.parent)
        raise OSError(28, "No space left on device", str(server.storage._path(key)))

    monkeypatch.setattr(server.storage, "upload", fail_copy)
    buf = io.BytesIO()
    Image.new("RGB", (32, 32)).save(buf, "JPEG")
    response = await client.post("/api/edit-media", data=buf.getvalue(), headers=auth())
    assert "edit-media/" not in caplog.text + await response.text()
    assert response.status == 503 and (await response.json())["error"] == server.t("api.media_store_failed", "ru")
    assert not log.created and scratch and not scratch[0].exists()


@pytest.mark.parametrize("kind,filename", [("cover", "cover.jpg"), ("photo", "photo.png")])
async def test_signed_result_missing_then_restored_is_private(studio, ai_cover, caplog, kind, filename):
    client, _, cfg = studio
    job, body = ai_cover
    job.kind, job.options = kind, {kind: body if kind == "cover" else ORDER}
    job.result_key = server.storage.key_for("results", str(job.id), filename)
    path = server.storage._path(job.result_key)
    path.unlink(missing_ok=True)
    url = server._job_view(job, live=None, secret=cfg.bot_token, lang="ru", cfg=cfg)["image_url"]
    for lang in ("en", "ru"):
        response = await client.get(url, headers={"Accept-Language": lang})
        assert job.result_key not in await response.text() + caplog.text
        assert response.status == 404 and (await response.json())["error"] == server.t(f"api.{kind}_missing", lang)
    Image.new("RGB", (1024, 1024), "green").save(path)
    response = await client.get(url)
    assert response.status == 200 and await response.read() == path.read_bytes()
    assert not list((cfg.work_dir / "media-cache").glob("*.part"))


async def test_interrupted_cover_download_removes_private_partial(studio, ai_cover, monkeypatch, caplog):
    from boto3.exceptions import RetriesExceededError

    client, _, cfg = studio
    job, body = ai_cover
    job.kind, job.options = "cover", {"cover": body}
    job.result_key = server.storage.key_for("results", str(job.id), "cover.jpg")
    url = server._job_view(job, live=None, secret=cfg.bot_token, lang="en", cfg=cfg)["image_url"]

    async def interrupted(key, path):
        path.write_bytes(b"partial")
        raise RetriesExceededError(OSError(key))

    monkeypatch.setattr(server.storage, "download", interrupted)
    response = await client.get(url)
    assert response.status == 404 and job.result_key not in await response.text() + caplog.text
    assert not list((cfg.work_dir / "media-cache").iterdir())


async def test_builtin_examples_are_local_and_reach_the_job(studio):
    from src.core.photo_gallery import EXAMPLES, example_path

    client, log, _ = studio
    gallery = (await (await client.get("/api/bootstrap", headers=auth())).json())["photo_examples"]
    assert len(gallery) >= 20
    assert {item["id"] for item in gallery} == set(EXAMPLES)
    for item in gallery:
        with Image.open(example_path(item["id"]), formats=["WEBP"]) as image:
            image.verify()
    for value in ("../avatar", "https://example.org/test", "unknown", None, ["film"]):
        r = await client.post("/api/photos", json=dict(ORDER, reference=value), headers=auth())
        assert r.status == 400
    assert not log.queued and not log.created
    order = dict(ORDER, reference="film")
    r = await client.post("/api/photos", json=order, headers=auth())
    assert r.status == 200
    assert (await r.json())["job"]["photo"] == order
    assert log.created[0]["options"]["photo"] == order


@pytest.mark.parametrize("source,shape,size,output", [
    ("brief", "portrait", (864, 1536), (1080, 1920)),
    ("upload", "square", (1024, 1024), (1080, 1080)),
    ("video", "portrait", (864, 1536), (1080, 1920)),
    ("saved", "landscape", (1536, 864), (1280, 720)),
])
async def test_one_generation_to_finished_cover(
    studio, monkeypatch, tmp_path, source, shape, size, output,
):
    import json
    from email.parser import BytesParser
    from email.policy import default

    from src.pipeline import cover
    from tests.test_editor_api import JOB_ID
    from tests.test_photo_worker import image_reply, picture, transport

    client, log, cfg = studio
    cfg.tokens_per_photo, cfg.tokens_per_cover = 7, 4
    text = "" if source == "saved" else "Выше облаков"
    body = {"source": "generate", "format": shape, "text": text, "prompt": "Горы на закате"}
    if source == "video":
        body["job_id"] = JOB_ID
        frame = tmp_path / "frame.jpg"
        frame.write_bytes(picture("JPEG", (128, 256)))
        monkeypatch.setattr(tasks, "fetch_source", AsyncMock(return_value=tmp_path / "video.mp4"))
        monkeypatch.setattr(cover, "pick_frame", lambda path: cover.read_image(frame))
    elif source == "upload":
        body.update(subject_key=await studio_upload(client, "red"), style="custom",
                    style_key=await studio_upload(client, "blue"))
    elif source == "saved":
        body["photo_job_id"] = JOB_ID
        master = log.jobs[JOB_ID]
        master.kind, master.finished_at = "photo", datetime.now(UTC)
        master.result_key = server.storage.key_for("results", JOB_ID, "photo.png")
        path = server.storage._path(master.result_key)
        path.parent.mkdir(parents=True)
        path.write_bytes(picture())

    accepted = await client.post("/api/covers", json=body, headers=auth())
    assert accepted.status == 200, await accepted.text()
    job = log.jobs[(await accepted.json())["job"]["id"]]
    made, = log.created
    assert made["cost"] == 4 and made["charge"] and made["kind"] == "cover"
    assert len(log.queued) == 1
    monkeypatch.setattr(tasks, "settings", cfg)
    monkeypatch.setattr(tasks, "storage", server.storage)
    monkeypatch.setattr(cover, "make_cover", lambda *a, **kw: pytest.fail("legacy template"))
    calls = transport(monkeypatch, image_reply(picture(size=size)))
    job.result_key = await tasks.build_cover(job, tmp_path, AsyncMock())
    request, = calls
    assert b"edit-media/" not in request.content and JOB_ID.encode() not in request.content
    if source == "brief":
        assert request.url.path.endswith("/generations")
        fields = json.loads(request.content)
    else:
        assert request.url.path.endswith("/edits")
        msg = BytesParser(policy=default).parsebytes(
            f'Content-Type: {request.headers["content-type"]}\r\n\r\n'.encode() + request.content
        )
        files = [p for p in msg.iter_parts() if p.get_filename()]
        assert [p.get_filename() for p in files] == (
            ["subject.jpg", "style.jpg"] if source == "upload" else ["subject.jpg"]
        )
        assert all(p.get_content_type() == "image/jpeg" for p in files)
        fields = {p.get_param("name", header="content-disposition"): p.get_payload(decode=True).decode()
                  for p in msg.iter_parts() if not p.get_filename()}
    assert str(fields["n"]) == "1" and fields["quality"] == "high"
    assert fields["size"] == f"{size[0]}x{size[1]}"
    assert "Горы на закате" in fields["prompt"]
    assert (text or "text-free") in fields["prompt"]
    if source == "video":
        assert "9:16 Reels" in fields["prompt"] and "Image 1: subject" in fields["prompt"]
        tasks.fetch_source.assert_awaited_once()
    job.status = JobStatus.DONE
    view = server._job_view(job, live=None, secret=cfg.bot_token, lang="ru", cfg=cfg)
    result = await client.get(view["image_url"] + "&dl=1")
    assert result.status == 200 and result.content_type == "image/jpeg"
    with Image.open(io.BytesIO(await result.read())) as image:
        assert image.size == output and image.format == "JPEG"
        # The synthetic response is solid. No second type or grading pass is allowed.
        assert all(low == high for low, high in image.getextrema())
