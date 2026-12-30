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
    client, log, _ = studio
    buf = io.BytesIO()
    Image.new("RGB", (100, 200), "blue").save(buf, format="WEBP")
    upload = await client.post("/api/edit-media", data=buf.getvalue(), headers=auth())
    data = await upload.json()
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
