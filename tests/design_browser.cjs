// Real Mini App and bundled fonts; synthetic uploads, Telegram and wish responses.
// Export CLIPLY_CONVERSION_BOOT using test_bootstrap_lists_sbp_then_stars.
const { chromium } = require("playwright");
const fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict");
const boot = JSON.parse(fs.readFileSync(process.env.CLIPLY_CONVERSION_BOOT, "utf8"));
const root = path.resolve(__dirname, "../src/webapp/static");
const fonts = path.resolve(__dirname, "../assets/fonts");
const file = { name: "talk.mp4", mimeType: "video/mp4", buffer: Buffer.from("demo") };

async function exercise(browser, width, height, lang) {
  const page = await browser.newPage({ viewport: {width, height}, reducedMotion: "reduce", locale: lang });
  page.setDefaultTimeout(12000);
  const errors = [], messages = [], jobs = [];
  let enabled = true, restricted = false, release, upload = 0;
  page.on("pageerror", err => errors.push(err.message));
  await page.addInitScript(({lang}) => {
    const noop = () => {};
    window.Telegram = {WebApp: {initData: "stub", colorScheme: lang === "ru" ? "dark" : "light",
      ready: noop, expand: noop, onEvent: noop, setHeaderColor: noop, setBackgroundColor: noop,
      BackButton: {onClick: noop, show: noop, hide: noop}}};
  }, {lang});
  await page.route("**/*", async route => {
    const req = route.request(), url = new URL(req.url()), p = url.pathname;
    if (url.origin !== "https://fixture.invalid") return route.abort();
    const json = (body, status = 200) => route.fulfill({status, json: body});
    if (p === "/") return route.fulfill({path: path.join(root, "index.html")});
    if (p.startsWith("/static/") || p.startsWith("/fonts/")) {
      const dir = p.startsWith("/fonts/") ? fonts : root;
      const f = path.resolve(dir, p.replace(/^\/(static|fonts)\//, ""));
      if (!f.startsWith(dir + path.sep) || !fs.existsSync(f)) return route.abort();
      return route.fulfill({path: f});
    }
    if (p === "/api/bootstrap") return json({...boot, wish_enabled: enabled,
      switches: restricted ? ["captions","camera","grade","progress","broll"] : boot.switches,
      music_upload: !restricted, user: {...boot.user, lang, balance: 100, videos_done: 2}});
    if (p === "/api/jobs") return json({jobs: [], balance: 100});
    if (p === "/api/uploads") return json({upload_id: String(++upload), received: req.postDataJSON().size, chunk_bytes: 1e6});
    if (p.endsWith("/finish")) {
      jobs.push(req.postDataJSON());
      return json({job: {id: "stub", status: "queued", progress: 0}});
    }
    if (p === "/api/wish") {
      const body = req.postDataJSON();
      messages.push(body);
      if (body.text === "error") return json({error: "Retry!"}, 502);
      if (body.text === "slow") await new Promise(resolve => { release = resolve; });
      const demo = body.text === "Крупные субтитры и без музыки" || body.text === "И выдели слова жёлтым";
      const summary = body.text === "И выдели слова жёлтым" ? "цвет выделения: жёлтый" : "крупные субтитры, без музыки";
      if (demo) return json({summary: [summary], unsupported: [], wish: "", preset: "glass",
        accent: body.text === "И выдели слова жёлтым" ? "amber" : "theme",
        options: {...body.options, music: false, captions: true}});
      return json({summary: ["<b>style</b>"], unsupported: ["voice"], wish: "show the price",
        preset: boot.presets.at(-1).name, accent: "amber",
        options: {...body.options, camera: false, captions: true, progress: true}});
    }
    return json({});
  });
  const proof = async name => {
    if (process.env.CLIPLY_DESIGN_PROOF_DIR)
      await page.screenshot({path: path.join(process.env.CLIPLY_DESIGN_PROOF_DIR, name + "-" + width + ".png")});
  };
  const open = async () => {
    await page.goto("https://fixture.invalid/?screen=edit");
    await page.locator("#file-input").setInputFiles(file);
    await page.locator("#cut-seg button").last().click();
    await page.click("#next:not(.is-idle)");
  };
  const send = async text => {
    await page.fill("#wish-text", text);
    await page.click("#wish-go");
    if (text !== "slow") await page.waitForSelector("#wish-text:not([readonly])");
  };
  const fit = () => page.evaluate(() => {
    const cta = document.querySelector("#cta").getBoundingClientRect();
    const area = document.querySelector("#design-scroll");
    return !scrollY && cta.bottom <= innerHeight + 1 && area.scrollWidth <= area.clientWidth &&
      area.getBoundingClientRect().bottom <= cta.top && area.clientHeight > 80;
  });
  await open();
  assert(await page.isVisible("#mode-seg"));
  assert(await page.isHidden("#panel-ai"));
  await proof("templates");
  await page.click("#tab-manual");
  await page.locator("#preset-tabs button").first().click();
  await page.evaluate(() => document.fonts.ready);
  await proof("styles");
  await page.click("#palette-toggle");
  await page.click('#accent-chips [data-value="turquoise"]');
  await page.click("#palette-toggle");
  await page.evaluate(() => document.fonts.ready);
  await proof("manual");
  assert(await fit());
  await page.click("#flow-ai");
  assert(await page.isHidden("#mode-seg"));
  assert(await page.isDisabled("#wish-go"));
  assert(await page.isDisabled("#cta"));
  await proof("chat");
  await send("first");
  assert.deepEqual(messages[0].history, []);
  assert.equal(messages[0].conversation, true);
  assert.equal(messages[0].layout, "single");
  assert.equal(messages[0].options.cut, true);
  await send("error");
  assert.equal(await page.inputValue("#wish-text"), "error");
  assert.match(await page.innerText("#panel-ai"), /Retry!/);
  await send("second");
  assert.deepEqual(messages[2].history, ["first"]);
  assert.equal(messages[2].options.wish, "show the price");
  assert.equal(messages[2].options.accent, "amber");
  assert.match(await page.innerText("#wish-result"), /<b>style<\/b>/);
  assert.match(await page.innerText("#wish-result"), /voice/);
  assert.equal(await page.locator("#wish-result .wish-user").count(), 2);
  assert(await fit());
  await proof("replies");
  assert.equal(jobs.length, 0);
  await send("slow");
  assert(await page.isDisabled("#cta"));
  await page.click("#flow-manual");
  assert(await page.isHidden("#wish-text"));
  assert(await page.isEnabled("#cta"));
  release();
  await page.waitForLoadState("networkidle");
  assert.equal(await page.locator("#preset-tabs [aria-pressed=true]").getAttribute("data-value"), boot.presets[0].name);
  await page.click("#tab-effects");
  await page.click('[data-mix="none"]');
  assert.equal(await page.locator("#panel-effects input:checked:visible").count(), 0);
  await page.click("#mix-reset");
  assert.equal(await page.isChecked('[data-option="camera"]'), boot.defaults.camera);
  await page.click('[data-mix="motion"]');
  assert(await page.isChecked('[data-option="camera"]'));
  assert(!(await page.isChecked('[data-option="progress"]')));
  await proof("effects");
  await page.click("#cta");
  await page.waitForSelector('[data-screen="videos"]:visible');
  assert.equal(jobs[0].options.wish, "");
  assert.equal(jobs[0].options.accent, "turquoise");
  assert.equal(jobs[0].options.cut, true);
  assert.equal(jobs[0].options.camera, true);
  assert.equal(jobs[0].options.progress, false);
  assert.equal(messages.length, 4);
  await page.evaluate(() => go("edit"));
  await page.locator("#file-input").setInputFiles(file);
  await page.click("#next:not(.is-idle)");
  await page.click("#flow-ai");
  assert.equal(await page.locator("#wish-result .wish-user").count(), 0);
  for (const s of ["a", "b", "c", "d", "e"]) await send(s);
  assert.deepEqual(messages.at(-1).history, ["b","c","d"]);
  await page.click("#wish-reset");
  assert.equal(await page.locator("#wish-result .wish-user").count(), 0);
  if (lang === "ru") {
    await send("Крупные субтитры и без музыки");
    await send("И выдели слова жёлтым");
    await proof("conversation");
    await page.click("#back");
    await page.click(".clip__remove");
    await page.locator("#file-input").setInputFiles(file);
    await page.click("#next:not(.is-idle)");
    assert.equal(await page.locator("#wish-result .wish-user").count(), 0);
  }
  await send("new");
  assert.deepEqual(messages.at(-1).history, []);
  assert.equal(messages.at(-1).options.wish, "");
  await page.click("#cta");
  await page.waitForSelector('[data-screen="videos"]:visible');
  assert.equal(jobs[1].options.wish, "show the price");
  assert.equal(jobs[1].options.accent, "amber");
  assert.equal(jobs[1].options.camera, false);

  restricted = true;
  await open();
  await page.click("#back");
  await page.locator('#layout-seg [value="split"]').check();
  await page.locator("#top-input").setInputFiles({...file, name: "top.mp4"});
  await page.click("#next:not(.is-idle)");
  await send("split");
  assert.equal(messages.at(-1).layout, "split");
  assert.equal(messages.at(-1).options.progress, false);
  await page.click("#flow-manual");
  await page.click("#tab-effects");
  assert.equal(await page.locator("#panel-effects .toggle-row:visible").count(), 2);
  await page.click('[data-mix="motion"]');
  await page.click("#cta");
  await page.waitForSelector('[data-screen="videos"]:visible');
  assert.equal(jobs[2].options.progress, false);
  assert.equal(jobs[2].options.broll, false);
  assert(jobs[2].top_upload_id);
  enabled = false;
  await page.evaluate(() => { localStorage.setItem("reelbot:layout", "single"); localStorage.setItem("reelbot:setup-mode", "ai"); });
  await open();
  assert(await page.isVisible("#mode-seg"));
  assert(await page.isHidden("#flow-ai"));
  assert(await page.isEnabled("#cta"));
  assert.deepEqual(errors, []);
  await page.close();
  console.log("PASS", width, lang, "separate drafts, refinements, errors, late replies, finish, reset, capabilities, split");
}
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME_BIN, headless: true, args: ["--no-sandbox"]});
  try {
    for (const args of [[320,568,"ru"], [390,844,"ru"], [1280,800,"en"]]) await exercise(browser, ...args);
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode = 1; });
