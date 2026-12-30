// Real Mini App, fresh documents in one browser profile; no Telegram or billing.
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs"), path = require("node:path");
const root = path.resolve(__dirname, "../src/webapp/static");
const boot = JSON.parse(fs.readFileSync(process.env.CLIPLY_CONVERSION_BOOT));
const base = "https://fixture.invalid/";
const file = name => ({name, mimeType:"video/mp4", buffer:Buffer.from("abcdefgh")});

(async () => {
  const browser = await chromium.launch({executablePath:process.env.CHROME_BIN, args:["--no-sandbox"]});
  try {
    const context = await browser.newContext({viewport:{width:390, height:844}});
    const uploads = new Map(), sent = [], finishes = [], errors = [];
    let owner = 42, pause = true;
    await context.addInitScript(() => {
      const noop = () => {};
      window.Telegram = {WebApp:{initData:"stub", ready:noop, expand:noop, onEvent:noop,
        BackButton:{onClick:noop, show:noop, hide:noop}}};
    });
    await context.route("**/*", async route => {
      const req = route.request(), url = new URL(req.url()), p = url.pathname;
      if (url.origin !== base.slice(0,-1)) return route.abort();
      const json = (body,status=200) => route.fulfill({json:body,status});
      if (p === "/") return route.fulfill({path:path.join(root,"index.html")});
      if (p.startsWith("/static/")) {
        const f = path.resolve(root,p.slice(8));
        return f.startsWith(root+path.sep) && fs.existsSync(f) ? route.fulfill({path:f}) : route.abort();
      }
      if (p === "/api/bootstrap") return json({...boot,user:{...boot.user,id:owner,balance:100,videos_done:2}});
      if (p === "/api/jobs") return json({jobs:[],balance:100});
      if (p === "/api/uploads") {
        const id = String(uploads.size+1).padStart(32,"0");
        const size = req.postDataJSON().size;
        const info = {upload_id:id,size,received:0,chunk_bytes:size > 8 ? 8 * 1024**2 : 4,ahead_parts:0};
        uploads.set(id,info);
        return json(info);
      }
      if (p.startsWith("/api/uploads/")) {
        const info = uploads.get(p.split("/")[3]);
        if (p.endsWith("/finish")) {
          finishes.push(req.postDataJSON());
          return json({job:{id:"queued",status:"queued",progress:0}});
        }
        if (req.method() === "GET") return info ? json(info) : json({},404);
        if (req.method() === "PUT") {
          const offset = Number(url.searchParams.get("offset"));
          if (info.size > 8) {
            if (pause && offset) return route.abort();
            const part = req.postDataBuffer();
            sent.push([offset,part.length]);
            info.received = offset + part.length;
            return json(info);
          }
          if (pause && offset === 4) return route.abort();
          sent.push([offset,req.postDataBuffer().toString()]);
          info.received = offset + req.postDataBuffer().length;
          return json(info);
        }
      }
      return json({});
    });
    async function open(screen="edit") {
      const page = await context.newPage();
      page.setDefaultTimeout(12000);
      page.on("pageerror", e => errors.push(e.message));
      await page.goto(base+(screen ? "?screen="+screen : ""));
      await page.waitForSelector('[data-screen]:not([hidden])');
      return page;
    }
    let page = await open();
    await page.locator("#file-input").setInputFiles(file("talk.mp4"));
    await page.locator("#cut-seg button").last().click();
    await page.click("#next");
    await page.click("#tab-manual");
    await page.click("#palette-toggle");
    await page.click('#accent-chips [data-value="turquoise"]');
    assert.deepEqual(sent,[[0,"abcd"]]);
    await page.close();
    owner = 43;
    page = await open();
    assert.equal(await page.locator(".clip").count(),0);
    await page.close();
    owner = 42;
    pause = false;
    page = await open("");
    await page.waitForSelector('[data-screen="edit"]:visible [data-step="2"]:visible');
    await page.waitForSelector("#clips-list .is-done",{state:"attached"});
    assert.equal(await page.locator(".clip b").textContent(),"talk.mp4");
    assert.deepEqual(sent,[[0,"abcd"],[4,"efgh"]]);
    assert.equal(uploads.size,1);
    await page.close();
    page = await open();
    await page.click("#cta");
    await page.waitForSelector('[data-screen="videos"]:visible');
    assert.equal(finishes.length,1);
    assert.equal(finishes[0].options.cut,true);
    assert.equal(finishes[0].options.accent,"turquoise");
    assert.equal(sent.length,2);
    await page.close();
    page = await open();
    assert.equal(await page.locator(".clip").count(),0);
    await page.locator("#file-input").setInputFiles([file("a.mp4"),file("b.mp4")]);
    await page.waitForSelector("#clips-list .clip:nth-child(2) .is-done");
    await page.close();
    page = await open();
    assert.deepEqual(await page.locator(".clip b").allTextContents(),["a.mp4","b.mp4"]);
    await page.locator(".clip__remove").first().click();
    await page.locator(".clip__remove").click();
    await page.close();
    page = await open();
    assert.equal(await page.locator(".clip").count(),0);
    await page.locator("#file-input").setInputFiles(file("expired.mp4"));
    await page.waitForSelector("#clips-list .is-done");
    await page.close();
    const expired = [...uploads.keys()].at(-1);
    uploads.set(expired, null);
    const previous = sent.length;
    page = await open();
    await page.waitForSelector("#clips-list .is-done");
    assert.deepEqual(sent.slice(previous),[[0,"abcd"],[4,"efgh"]]);
    await page.locator(".clip__remove").click();
    if (process.env.CLIPLY_LARGE_FIXTURE) {
      // On-disk file from a real file input, not a JS-created Blob.
      pause = true;
      await page.locator("#file-input").setInputFiles(process.env.CLIPLY_LARGE_FIXTURE);
      await page.waitForFunction(() => uploads.get(state.file)?.received > 0);
      await page.evaluate(async () => {
        const db = await new Promise(resolve => {
          const req = indexedDB.open("cliply-video-drafts");
          req.onsuccess = () => resolve(req.result);
        });
        await new Promise(resolve => {
          const tx = db.transaction("files");
          tx.objectStore("files").count();
          tx.oncomplete = resolve;
        });
        db.close();
      });
      const first = sent.length - 1;
      const count = uploads.size;
      await page.close();
      pause = false;
      page = await open();
      await page.waitForSelector("#clips-list .is-done",{timeout:120000});
      let bytes = 0;
      for (const [offset,size] of sent.slice(first)) {
        assert.equal(offset,bytes);
        bytes += size;
      }
      assert.equal(bytes,fs.statSync(process.env.CLIPLY_LARGE_FIXTURE).size);
      assert.equal(uploads.size,count);
      console.log("PASS: on-disk file, resume after first chunk, total bytes:",bytes);
      await page.locator(".clip__remove").click();
    }
    await page.close();
    // Locked-down WebViews may allow a manifest but deny IndexedDB.
    await context.addInitScript(() => Object.defineProperty(window, "indexedDB", {value:undefined}));
    page = await open();
    await page.locator('input[name="layout"][value="split"]').check();
    await page.locator("#file-input").setInputFiles(file("bottom.mp4"));
    await page.locator("#top-input").setInputFiles(file("top.mp4"));
    await page.waitForFunction(() => wantedFiles().every(f => uploads.get(f)?.done));
    const sentBefore = sent.length;
    await page.close();
    page = await open();
    assert.equal(await page.locator("#top-title").textContent(),"top.mp4");
    await page.click("#next");
    await page.click("#cta");
    await page.waitForSelector('[data-screen="videos"]:visible');
    assert.equal(sent.length,sentBefore);
    assert.equal(finishes[1].top_upload_id,[...uploads.keys()].at(-1));
    assert.deepEqual(errors,[]);
    console.log("PASS: partial + complete reopen, isolation, settings, finish, order, removal, expired session, split without IndexedDB");
  } finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
