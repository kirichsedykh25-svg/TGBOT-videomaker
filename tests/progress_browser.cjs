// Same offline bootstrap fixture as conversion_browser.cjs. No real jobs or Telegram.
const { chromium } = require("playwright");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const path = require("node:path");
const root = path.resolve(__dirname, "../src/webapp/static");
const boot = JSON.parse(fs.readFileSync(process.env.CLIPLY_CONVERSION_BOOT, "utf8"));
const created_at = new Date().toISOString();
const job = { id: "1", status: "running", created_at, stage: "Рендер видео",
  progress: 0.75, stage_progress: 0.5, step: 8, steps: 10, elapsed_seconds: 72 };
let jobs = [job, { id: "2", created_at, status: "queued", elapsed_seconds: 3601 }];

(async () => {
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN, args: ["--no-sandbox"] });
  try {
    const page = await browser.newPage({ viewport: { width: 360, height: 760 } });
    const errors = [];
    page.on("pageerror", e => errors.push(e.message));
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.origin !== "https://fixture.invalid") return route.abort();
      const p = url.pathname;
      if (p === "/") return route.fulfill({ path: path.join(root, "index.html") });
      if (p === "/api/bootstrap") return route.fulfill({ json: boot });
      if (p === "/api/jobs") return route.fulfill({ json: { jobs, balance: 42 } });
      if (p.startsWith("/static/")) {
        const file = path.resolve(root, p.slice(8));
        if (file.startsWith(root + path.sep) && fs.existsSync(file)) return route.fulfill({ path: file });
      }
      return route.abort();
    });
    await page.clock.install();
    await page.goto("https://fixture.invalid/?screen=videos#tgWebAppData=fixture");
    const row = page.locator(".job-row--running");
    await row.waitFor({ timeout: 5000 });
    assert.match(await row.innerText(), /Этап 8 из 10/);
    assert.match(await row.innerText(), /Рендер видео · 50%/);
    assert.equal(await row.getByRole("progressbar").getAttribute("aria-valuenow"), "75");
    assert.equal(await row.getByRole("timer").textContent(), "01:12");
    assert.equal(await page.locator(".job-row--queued [role=timer]").textContent(), "1:00:01");
    await page.clock.fastForward(1100);
    assert.equal(await row.getByRole("timer").textContent(), "01:13");
    if (process.env.PROGRESS_SCREENSHOT) await page.screenshot({ path: process.env.PROGRESS_SCREENSHOT });
    jobs = [
      { ...job, progress: 0.751, stage_progress: 0.51, elapsed_seconds: 75 },
      { ...job, id: "2", stage: "Читаю файл", progress: 0.1, stage_progress: null, step: 2, elapsed_seconds: 2 },
    ];
    await page.evaluate(() => loadJobs());
    assert.equal(await page.locator('[data-job-clock="2"]').textContent(), "00:02");
    assert.equal(await page.locator(".job-row--queued").count(), 0);
    jobs = jobs.slice(0, 1);
    await page.evaluate(() => loadJobs());
    assert.match(await row.innerText(), /Рендер видео · 51%/);
    assert.equal(await row.getByRole("timer").textContent(), "01:15");
    // A long ASR step advances between polls without changing the measured fraction.
    const asr = { ...job, stage: "Распознаю речь", step: 3, steps: 14, stage_progress: null,
      progress: 2 / 14, progress_motion: { start: 2 / 14, end: 3 / 14 - 0.001, age: 0, scale: 45 } };
    jobs = [asr];
    await page.evaluate(() => loadJobs());
    const bar = row.getByRole("progressbar");
    const percent = async () => Number(await bar.getAttribute("aria-valuenow"));
    const start = await percent();
    await page.clock.fastForward(2000);
    const moved = await percent();
    assert.ok(start >= 14.2 && start < 14.5 && moved > start);
    assert.match(await row.innerText(), /Всего ≈14,\d%/);
    // A delayed poll with an older timestamp cannot move the bar backwards.
    await page.evaluate(() => loadJobs());
    assert.ok(await percent() >= moved);
    jobs = [{ ...asr, progress_motion: { ...asr.progress_motion, age: 3600 } }];
    await page.evaluate(() => loadJobs());
    assert.ok(await percent() > 20 && await percent() < 300 / 14);
    let releaseThumb;
    const pendingThumb = new Promise(resolve => { releaseThumb = resolve; });
    await page.route("**/media/1.jpg*", async route => {
      await pendingThumb;
      await route.fulfill({ path: path.join(root, "img/studio/film.webp") });
    });
    jobs = [{ ...job, progress: 1, status: "done", elapsed_seconds: 89,
      video_url: "/media/1.mp4", thumb_url: "/media/1.jpg?t=first" }];
    await page.evaluate(() => loadJobs());
    await page.clock.fastForward(5000);
    assert.equal(await page.locator("#jobs [role=timer], #jobs [role=progressbar]").count(), 0);
    assert.match(await page.locator("#jobs").innerText(), /за 01:29/);
    assert.equal(await page.evaluate(() => jobTick), null);
    // A slow preview must not flash the film icon, even on a second tap.
    const results = page.locator('.tabbar [data-nav="videos"]');
    const thumb = page.locator("#jobs .thumb");
    await results.click();
    assert.equal(await thumb.locator("svg").count(), 0);
    releaseThumb();
    const preview = await page.waitForSelector("#jobs .thumb.has-image img", { timeout: 3000 });
    jobs[0].thumb_url = "/media/1.jpg?t=renewed";
    await results.click();
    await page.locator('.tabbar [data-nav="studio"]').click();
    await results.click();
    assert(await preview.evaluate(img => img === document.querySelector("#jobs .thumb img") && img.naturalWidth > 0));
    // A failed thumbnail still gets a fallback.
    jobs = [{ ...jobs[0], id: "missing", thumb_url: "/media/missing.jpg" }];
    await page.evaluate(() => loadJobs());
    await thumb.locator('use[href="#i-film"]').waitFor({ state: "attached", timeout: 3000 });
    boot.user.lang = "en";
    jobs = [{ ...job, elapsed_seconds: 3650, stage: "Rendering video" }];
    await page.reload();
    await row.waitFor({ timeout: 5000 });
    assert.match(await row.innerText(), /Step 8 of 10/);
    assert.match(await row.innerText(), /Overall 75%/);
    assert.equal(await row.getByRole("timer").textContent(), "1:00:50");
    assert.deepEqual(errors, []);
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
