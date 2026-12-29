// Real Mini App in Chromium with fake Telegram/API and a controlled media clock.
// CLIPLY_CONVERSION_BOOT is the synthetic bootstrap fixture from test_webapp_server.py.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const assert = require('node:assert/strict');
const root = path.join(__dirname, '../src/webapp/static');
const boot = JSON.parse(fs.readFileSync(process.env.CLIPLY_CONVERSION_BOOT, 'utf8'));
const duration = 47;
const job = {id: 'stub', status: 'done', title: 'Synthetic', video_url: '/media/stub.mp4', editable: true, kind: 'video', result_duration: duration};
let savedJobs = [job], savedProgress = new Map([[job.id, true]]), lang = 'ru', submitted = [];
const initialScenes = Array.from({length: 30}, (_, i) => ({
  i, start: i * duration / 30, end: i * duration / 30 + 1.12,
  text: 'word', words: [{idx: i, text: 'word', em: false}], position: 'auto', size: 'm',
  movable: true, hidden: false, photo_keys: [], media: null,
}));
let scenes = initialScenes;
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME_BIN, headless: true, args: ['--no-sandbox']});
  try {
    const page = await browser.newPage({viewport: {width: 390, height: 844}, locale: 'ru-RU'});
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.addInitScript(() => {
      const no = () => {};
      window.Telegram = {WebApp: {initData: 'synthetic', initDataUnsafe: {user: {language_code: 'ru'}}, ready: no, expand: no,
        disableVerticalSwipes: no, enableClosingConfirmation: no, disableClosingConfirmation: no, setHeaderColor: no,
        setBackgroundColor: no, setBottomBarColor: no, onEvent: no, BackButton: {onClick: no, show: no, hide: no},
        HapticFeedback: {impactOccurred: no, notificationOccurred: no, selectionChanged: no}, colorScheme: 'dark',
        isVersionAtLeast: () => true, openLink: no, openInvoice: no, showPopup: no}};
    });
    await page.route('**/*', async r => {
      const u = new URL(r.request().url()), pathname = u.pathname;
      if (u.origin !== 'https://fixture.invalid') return r.abort();
      const json = body => r.fulfill({contentType: 'application/json', body: JSON.stringify(body)});
      if (pathname === '/') return r.fulfill({path: path.join(root, 'index.html'), contentType: 'text/html'});
      if (pathname.startsWith('/static/')) {
        const f = path.resolve(root, pathname.slice(8));
        if (!f.startsWith(root + path.sep) || !fs.existsSync(f) || !fs.statSync(f).isFile()) return r.fulfill({status: 404, body: ''});
        const contentType = f.endsWith('.js') ? 'text/javascript' : f.endsWith('.css') ? 'text/css' : f.endsWith('.svg') ? 'image/svg+xml' : undefined;
        return r.fulfill({path: f, ...(contentType ? {contentType} : {})});
      }
      if (pathname === '/api/bootstrap') return json({...boot, user: {...boot.user, lang}});
      if (pathname === '/api/jobs') return json({jobs: savedJobs, balance: boot.user.balance});
      const match = pathname.match(/^\/api\/jobs\/([^/]+)\/(scenes|edit)$/);
      if (match) {
        const selected = savedJobs.find(j => j.id === match[1]);
        assert(selected, `Unexpected job ${match[1]}`);
        if (match[2] === 'scenes') return json({job: selected, scenes, layouts: [], music: null, grade: true, strip: null,
          duration, preset: boot.presets[0].name, accent: boot.accents[0].key, cost: 0, progress: savedProgress.get(selected.id), progress_available: true});
        const body = r.request().postDataJSON();
        submitted.push({job: selected.id, body});
        const version = {...job, id: 'version' + submitted.length, version: submitted.length + 1};
        savedProgress.set(version.id, body.progress);
        savedJobs = [version, ...savedJobs];
        return json({job: version});
      }
      if (pathname.startsWith('/api/')) return json({});
      return r.fulfill({status: 404, body: ''});
    });
    const clock = async () => {
      await page.locator('#ed-knob').waitFor({state: 'visible', timeout: 5000});
      // A seekable clock keeps the pointer test independent of headless media codecs.
      await page.evaluate(() => {
        const video = document.querySelector('#ed-video');
        let t = 0;
        Object.defineProperty(video, 'currentTime', {configurable: true, get: () => t, set: value => {t = value;}});
        video.fastSeek = value => {video.currentTime = value;};
      });
    };
    const open = async (id = 'stub') => {
      await page.goto('https://fixture.invalid/?screen=editor&job=' + id);
      await clock();
    };
    const visibleRail = async () => {
      const rail = await page.locator('#ed-line').evaluate(e => ({
        width: e.getBoundingClientRect().width, background: getComputedStyle(e, '::before').backgroundImage,
      }));
      assert(rail.width > 100);
      assert.notEqual(rail.background, 'none');
    };
    const seek = async ratio => {
      const box = await page.locator('#ed-line').boundingBox();
      await page.mouse.move(box.x + box.width * 0.1, box.y + box.height / 2);
      await page.mouse.down();
      await page.mouse.move(box.x + box.width * ratio, box.y + box.height / 2, {steps: 6});
      await page.mouse.up();
      const knob = await page.locator('#ed-knob').evaluate(e => parseFloat(e.style.left));
      assert(Math.abs(knob - ratio * 100) < 1);
      assert.equal(await page.locator('#ed-time').innerText(), `0:${Math.floor(ratio * duration)} / 0:47`);
    };
    // Hold the first scene response so even a fast local API covers loading.
    let releaseScenes;
    const pendingScenes = new Promise(resolve => { releaseScenes = resolve; });
    await page.route('**/api/jobs/stub/scenes', async route => {
      await pendingScenes;
      await route.fallback();
    }, {times: 1});
    await page.goto('https://fixture.invalid/?screen=editor&job=stub');
    await page.locator('#ed-cards .skeleton').waitFor({timeout: 5000});
    const controls = page.locator('#ed-trim, #ed-general, #ed-build');
    const disabled = () => controls.evaluateAll(buttons => buttons.map(button => button.disabled));
    const loading = await disabled();
    releaseScenes();
    await clock();
    assert.deepEqual(loading, [true, true, true]);
    assert.deepEqual(await disabled(), [false, false, false]);
    assert.equal(await page.locator('.ed-seg').count(), 30);
    await visibleRail();
    await seek(0.72);
    assert.equal(await page.locator('#ed-count').innerText(), '22 / 30');
    for (const [theme, rgb] of [['dark', 'rgb(244, 242, 248)'], ['light', 'rgb(22, 21, 27)']]) {
      await page.evaluate(theme => {document.documentElement.dataset.theme = theme;}, theme);
      assert.equal(await page.locator('#ed-knob').evaluate(e => getComputedStyle(e).backgroundColor), rgb);
      assert.equal(await page.locator('.ed-seg.is-active').evaluate(e => getComputedStyle(e).backgroundColor), rgb);
      await visibleRail();
    }
    scenes = [];
    await open();
    assert.equal(await page.locator('.ed-seg').count(), 0);
    await visibleRail();
    await seek(0.55);
    await page.locator('#ed-trim').click();
    assert(await page.locator('#ed-trim-panel').isVisible());
    assert(await page.locator('.ed-strip__frame').count() > 0);
    // A user scroll during playback must win over the player's own scroll.
    // Run the two inputs in one turn, as on a continuously updating video.
    const film = await page.evaluate(async () => {
      const video = document.querySelector('#ed-video');
      const strip = document.querySelector('#ed-strip');
      let paused = false;
      Object.defineProperty(video, 'paused', {configurable: true, get: () => paused});
      video.pause = () => { paused = true; };
      try {
        video.currentTime = 3;
        video.dispatchEvent(new Event('timeupdate'));
        const automatic = strip.scrollLeft;
        strip.dispatchEvent(new Event('scroll'));
        const autoPaused = paused;
        strip.scrollLeft = automatic * 2;
        strip.dispatchEvent(new Event('scroll'));
        await new Promise(resolve => requestAnimationFrame(resolve));
        return {autoPaused, paused, time: video.currentTime};
      } finally {
        delete video.paused;
        delete video.pause;
      }
    });
    assert.deepEqual(film, {autoPaused: false, paused: true, time: 6});
    // Open the existing completed reel, using the new explicit entry point.
    scenes = initialScenes;
    await page.setViewportSize({width: 320, height: 740});
    await page.goto('https://fixture.invalid/?screen=videos');
    await page.locator('.job-row__main').first().click();
    await page.getByRole('button', {name: 'Обрезать видео'}).click();
    await clock();
    assert(await page.locator('#ed-trim-panel').isVisible());
    assert(await page.locator('.ed-trim__range').evaluate(e => e.scrollWidth <= e.clientWidth + 1));
    // Capture the current position, then enter an exact range manually.
    await seek(0.25);
    await page.locator('#ed-trim-mark-start').click();
    assert(Math.abs(Number(await page.locator('#ed-trim-start').inputValue()) - 11.75) < 0.1);
    await page.locator('#ed-trim-start').fill('3,125');
    await page.locator('#ed-trim-end').fill('2.000');
    assert(await page.locator('#ed-trim-range-delete').isDisabled());
    await page.locator('#ed-trim-end').fill('7.625');
    assert(await page.locator('#ed-range-line').isVisible());
    assert(await page.locator('#ed-range-strip').isVisible());
    if (process.env.CLIPLY_EDITOR_PROOF_DIR) await page.locator('#ed-trim-panel').screenshot({path: path.join(process.env.CLIPLY_EDITOR_PROOF_DIR, 'trim-320.png')});
    await page.locator('#ed-trim-range-delete').click();
    assert.equal(await page.locator('.ed-cut').count(), 1);
    assert.match(await page.locator('#ed-trim-summary').innerText(), /4\.50/);
    // During playback the existing preview path skips the removed interval.
    const skipped = await page.evaluate(() => {
      const video = document.querySelector('#ed-video');
      Object.defineProperty(video, 'paused', {configurable: true, get: () => false});
      video.currentTime = 4;
      video.dispatchEvent(new Event('timeupdate'));
      const after = video.currentTime;
      delete video.paused;
      return after;
    });
    assert.equal(skipped, 7.625);
    await page.locator('#ed-undo').click();
    assert.equal(await page.locator('.ed-cut').count(), 0);
    await page.locator('#ed-redo').click();
    assert.equal(await page.locator('.ed-cut').count(), 1);
    await page.locator('#ed-trim-start').fill('6');
    await page.locator('#ed-trim-end').fill('9');
    await page.locator('#ed-trim-range-delete').click();
    assert.equal(await page.locator('.ed-cut').count(), 1); // overlap merged
    await page.locator('#ed-trim-start').fill('0');
    await page.locator('#ed-trim-end').fill('47');
    await page.locator('#ed-trim-range-delete').click();
    assert.equal(await page.locator('.ed-cut').count(), 1);
    assert.match(await page.locator('#ed-trim-summary').innerText(), /5\.88/);
    await page.setViewportSize({width: 390, height: 844});
    await page.locator('#ed-general').click();
    let toggle = page.getByRole('switch', {name: 'Полоса прогресса в видео'});
    assert(await toggle.isChecked());
    assert.equal(await toggle.evaluate(e => getComputedStyle(e.nextElementSibling).backgroundColor), 'rgb(52, 199, 89)');
    assert.equal(await toggle.evaluate(e => getComputedStyle(e.nextElementSibling, '::after').backgroundColor), 'rgb(255, 255, 255)');
    if (process.env.CLIPLY_EDITOR_PROOF_DIR) await page.locator('.ed-progress-toggle').screenshot({path: path.join(process.env.CLIPLY_EDITOR_PROOF_DIR, 'progress-switch-390.png')});
    await toggle.uncheck();
    assert(!await toggle.isChecked());
    await page.keyboard.press('Escape');
    await page.locator('#ed-undo').click();
    await page.locator('#ed-general').click();
    assert(await page.getByRole('switch', {name: 'Полоса прогресса в видео'}).isChecked());
    await page.keyboard.press('Escape');
    await page.locator('#ed-redo').click();
    await page.locator('#ed-general').click();
    assert(!await page.getByRole('switch', {name: 'Полоса прогресса в видео'}).isChecked());
    await page.keyboard.press('Escape');
    await page.locator('#ed-build').click();
    await page.waitForFunction(() => document.querySelector('[data-screen="videos"]').hidden === false);
    assert.equal(submitted.length, 1);
    assert.equal(submitted[0].job, 'stub');
    assert.deepEqual(submitted[0].body.edits.trim, [[3.125, 9]]);
    assert.equal(submitted[0].body.progress, false);
    assert.equal(savedProgress.get('stub'), true);
    // The newly built version reloads with the saved progress value; original stays unchanged.
    lang = 'en';
    await open('version1');
    await page.locator('#ed-general').click();
    toggle = page.getByRole('switch', {name: 'In-video progress bar'});
    assert(!await toggle.isChecked());
    await toggle.check();
    await page.keyboard.press('Escape');
    await page.locator('#ed-build').click();
    await page.waitForFunction(() => document.querySelector('[data-screen="videos"]').hidden === false);
    assert.equal(submitted.length, 2);
    assert.equal(submitted[1].job, 'version1');
    assert.equal(submitted[1].body.progress, true);
    assert.deepEqual(errors, []);
    console.log('PASS: 30/0 scenes, rail and knob, dark/light, pointer seek, direct trim, mark + milliseconds, invalid range, overlap merge, undo/redo, original preserved, one build payload, progress OFF/ON persists across reload, RU/EN, zero JS errors. Mock API and media clock; no live network.');
  } finally { await browser.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
