// Real Mini App in Chromium with fake Telegram/API and a controlled media clock.
// CLIPLY_CONVERSION_BOOT is the synthetic bootstrap fixture from test_webapp_server.py.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const assert = require('node:assert/strict');
const root = path.join(__dirname, '../src/webapp/static');
const boot = JSON.parse(fs.readFileSync(process.env.CLIPLY_CONVERSION_BOOT, 'utf8'));
const duration = 47;
const job = {id: 'stub', status: 'done', title: 'Synthetic', video_url: '/media/stub.mp4', editable: true};
let scenes = Array.from({length: 30}, (_, i) => ({
  i, start: i * duration / 30, end: i * duration / 30 + 1.12,
  text: 'word', words: [{idx: i, text: 'word', em: false}], position: 'auto', size: 'm',
  movable: true, hidden: false, photo_keys: [], media: null,
}));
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
      if (pathname === '/api/bootstrap') return json(boot);
      if (pathname === '/api/jobs') return json({jobs: [job], balance: boot.user.balance});
      if (pathname === '/api/jobs/stub/scenes') return json({job, scenes, layouts: [], music: null, grade: true, strip: null,
        duration, preset: boot.presets[0].name, accent: boot.accents[0].key, cost: 0});
      if (pathname.startsWith('/api/')) return json({});
      return r.fulfill({status: 404, body: ''});
    });
    const open = async () => {
      await page.goto('https://fixture.invalid/?screen=editor&job=stub');
      await page.locator('#ed-knob').waitFor({state: 'visible', timeout: 5000});
      // A seekable clock keeps the pointer test independent of headless media codecs.
      await page.evaluate(() => {
        const video = document.querySelector('#ed-video');
        let t = 0;
        Object.defineProperty(video, 'currentTime', {configurable: true, get: () => t, set: value => {t = value;}});
        video.fastSeek = value => {video.currentTime = value;};
      });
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
    await open();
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
    assert.deepEqual(errors, []);
    console.log('PASS: 30 scenes and 0 scenes, visible rail and knob, dark/light, pointer seek + scene count, trim panel, zero JavaScript errors. Mock media clock; no network.');
  } finally { await browser.close(); }
})().catch(err => {console.error(err); process.exitCode = 1;});
