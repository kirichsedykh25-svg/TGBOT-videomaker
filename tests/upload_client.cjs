// Реальный планировщик Mini App, управляемая сеть без Telegram и таймеров.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { test } = require("node:test");

const app = fs.readFileSync(path.join(__dirname, "../src/webapp/static/app.js"), "utf8");
const source = app.slice(app.indexOf("function waitInBackground("), app.indexOf("function wantedFiles("));
const MiB = 1024 ** 2;
const tick = () => new Promise(setImmediate);

function start(size, { ahead = 8, protocol = "h2", received = 0 } = {}) {
  const requests = [], progress = [], delays = [], job = { fingerprint: null };
  let starts = 0;
  class Request {
    upload = {};
    open(method, url) {
      assert.equal(method, "PUT");
      const { searchParams } = new URL(url, "https://fixture.invalid");
      this.offset = Number(searchParams.get("offset"));
      assert.equal(searchParams.get("ahead"), "1");
    }
    setRequestHeader() {}
    send(blob) { this.size = blob.size; requests.push(this); }
    reply(status, received) {
      this.upload.onprogress({ loaded: this.size });
      this.status = status;
      this.responseText = JSON.stringify({ received });
      this.onload();
      this.onloadend();
    }
    abort() { this.aborted = true; this.onabort(); this.onloadend(); }
  }
  const context = vm.createContext({
    XMLHttpRequest: Request, initData: "test", tr: key => key, document: { hidden: false },
    performance: { getEntriesByType: () => [{ nextHopProtocol: protocol }] },
    api: async () => ({ upload_id: String(++starts), chunk_bytes: 8 * MiB, ahead_parts: ahead, received }),
    setTimeout: (fn, ms) => { if (ms < 60000) delays.push(fn); else job.idle = fn; },
    clearTimeout() {},
  });
  const { uploadOne, abortChunks, CANCELLED } = vm.runInContext(source + "\n({uploadOne, abortChunks, CANCELLED})", context);
  const file = { size, slice: (at, end) => ({ size: Math.min(size, end) - at }) };
  const result = uploadOne(file, n => progress.push(n), job);
  return { requests, progress, delays, result, job, cancel() { job.cancelled = true; abortChunks(job); }, CANCELLED };
}

test("короткий файл идёт равными частями, повторный файл не передаётся", async () => {
  const size = 12 * MiB + 1;
  for (const [protocol, count] of [["h2", 6], ["http/1.1", 5]]) {
    const { requests, progress, result } = start(size, { protocol });
    await tick();
    assert.equal(requests.length, count);
    let end = 0;
    for (const req of requests) {
      assert.equal(req.offset, end);
      assert.ok(req.size <= Math.ceil(size / count));
      end += req.size;
      req.reply(200, end);
    }
    assert.equal(end, size);
    assert.equal(await result, "1");
    assert.equal(progress.at(-1), size);
  }
  const reused = start(size, { received: size });
  assert.equal(await reused.result, "1");
  assert.equal(reused.requests.length, 0);
});

test("сбой первой части: соседние не отменяются, окно не переполняется", async () => {
  const size = 80 * MiB;
  const { requests, result, delays, progress } = start(size, { ahead: 3, protocol: "http/1.1" });
  await tick();
  requests[0].reply(503, 0);
  await tick();
  assert.ok(requests.slice(1).every(req => !req.aborted));
  for (const req of requests.slice(1)) req.reply(200, 0);
  await tick();
  assert.equal(requests.length, 4);
  assert.equal(delays.length, 1);
  delays.shift()();
  await tick();
  assert.equal(requests[4].offset, 0);
  requests[4].reply(200, 4 * requests[0].size);
  let end = 4 * requests[0].size;
  for (let i = 5; end < size; i++) {
    await tick();
    assert.equal(requests[i].offset, end);
    end += requests[i].size;
    requests[i].reply(200, end);
  }
  assert.equal(await result, "1");
  assert.equal(end, size);
  assert.equal(progress.at(-1), size);
  assert.ok(progress.every((n, i) => n <= size && (!i || n >= progress[i - 1])));
});

test("зависшая часть повторяется, отмена останавливает все запросы", async () => {
  const run = start(10 * MiB);
  await tick();
  run.job.idle();
  await tick();
  assert.equal(run.requests.filter(req => req.aborted).length, 1);
  run.delays.shift()();
  await tick();
  assert.equal(run.requests.length, 7);
  run.cancel();
  await assert.rejects(run.result, e => e === run.CANCELLED);
  assert.ok(run.requests.every(req => req.aborted));
  assert.equal(run.job.xhrs.size, 0);
});

test("подтверждение всего файла не ждёт потерянного ответа соседней части", async () => {
  const size = 2 * MiB;
  const run = start(size);
  await tick();
  run.requests[0].reply(499, 0);
  await tick();
  run.requests[1].reply(200, size);
  assert.equal(await run.result, "1");
  assert.equal(run.progress.at(-1), size);
  run.delays.shift()();
  await tick();
  assert.equal(run.requests.length, 2);
});

test("409 продолжает с серверного смещения, 404 открывает новый приём", async () => {
  const run = start(MiB);
  await tick();
  run.requests[0].reply(409, 100);
  await tick();
  assert.equal(run.requests[1].offset, 100);
  run.requests[1].reply(404, 0);
  await tick();
  assert.equal(run.requests[2].offset, 0);
  run.requests[2].reply(200, MiB);
  assert.equal(await run.result, "2");
});
