// Actual Mini App entrypoint with synthetic boot data and an intercepted fake
// provider; every browser request is fulfilled or aborted locally.
const {chromium}=require("playwright"),fs=require("fs"),path=require("path"),assert=require("node:assert/strict");
const root=path.join(__dirname,"../src/webapp/static");
const boot=JSON.parse(fs.readFileSync(process.env.CLIPLY_CONVERSION_BOOT,"utf8"));
const id="11111111-1111-4111-8111-111111111111", link="https://payment.wata.pro/pay-form/mock";
let submitted, reel;
let owner=42,lang="ru",created=0,invoice=0,uploads=0,finishes=0,mode="live",conflict=false,opened=[],isAdmin=false;
function status() {
 const now=new Date(),expires=new Date(+now+(["live","declined"].includes(mode)?3600000:-1000));
 return {tokens:46,server_now:now.toISOString(),expires_at:expires.toISOString(),
   status:mode==="paid"?"paid":mode==="final"?"expired":mode==="declined"?"declined":"pending",
   final:mode==="paid"||mode==="final",credited:mode==="paid",link_open:["live","declined"].includes(mode)};
}
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN,headless:true,args:["--no-sandbox"]});
 try {
  const context=await browser.newContext({viewport:{width:390,height:844},locale:"ru-RU"});
  const page=await context.newPage(),errors=[];
  page.on("pageerror",e=>errors.push(e.message));
  await page.exposeFunction("fixtureOpen",u=>{opened.push(u)});
  await page.addInitScript(()=>{
    const no=()=>{};
    if (location.hash.includes("tgWebAppData=") || location.search.includes("outside")) return;
    if (location.hash.includes("tgWebAppPlatform=tdesktop")) {
      window.Telegram={WebApp:{platform:"tdesktop",initData:"",ready:no,expand:no,sendData:data=>{window.sent=data}}};
      return;
    }
    window.Telegram={WebApp:{initData:"synthetic",initDataUnsafe:{user:{language_code:"ru"}},
      ready:no,expand:no,disableVerticalSwipes:no,enableClosingConfirmation:no,disableClosingConfirmation:no,
      setHeaderColor:no,setBackgroundColor:no,setBottomBarColor:no,onEvent:no,BackButton:{onClick:no,show:no,hide:no},
      HapticFeedback:{impactOccurred:no,notificationOccurred:no,selectionChanged:no},colorScheme:"light",
      isVersionAtLeast:()=>true,openLink:u=>{window.lastOpened=u;window.fixtureOpen(u)},openInvoice:(_,callback)=>{window.invoiceResult=callback},showPopup:details=>{window.payPopup=details}}};
  });
  await page.route("**/*",async r=>{
    const u=new URL(r.request().url()),p=u.pathname,m=r.request().method();
    if(u.origin!=="https://fixture.invalid")return r.abort();
    const json=(body,status=200)=>r.fulfill({status,contentType:"application/json",body:JSON.stringify(body)});
    if(p==="/")return r.fulfill({path:path.join(root,"index.html"),contentType:"text/html"});
    if(p.startsWith("/static/")){
      const f=path.resolve(root,p.slice(8)); if(!f.startsWith(root+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile())return r.fulfill({status:404,body:""});
      const contentType=f.endsWith(".js")?"text/javascript":f.endsWith(".css")?"text/css":f.endsWith(".svg")?"image/svg+xml":undefined;
      return r.fulfill({path:f,...(contentType?{contentType}:{})});
    }
    if(p==="/api/bootstrap" && r.request().headers().authorization === "tma invalid") return json({error:"unauthorized"},401);
    const unlocked=isAdmin || mode==="paid"&&(owner===42||owner===44);
    const balance=isAdmin?1000:23;
    if(p==="/api/bootstrap")return json({...boot,user:{...boot.user,id:owner,balance,videos_done:0,lang,is_admin:isAdmin,clean_export_unlocked:unlocked}});
    if(p==="/api/jobs")return json({jobs:reel&&owner!==43?[reel.video_url?{...reel,watermarked:!unlocked,video_url:"/media/fixture.mp4?t=stub&v="+(unlocked?"clean":"trial")}:reel]:[],balance,clean_export_unlocked:unlocked});
    if(p==="/media/fixture.mp4")return r.fulfill({path:process.env.CLIPLY_CONVERSION_VIDEO,contentType:"video/mp4"});
    if(p==="/api/wata/orders"&&m==="POST"){
      assert.equal(r.request().postDataJSON().tokens,46);
      created++;
      if(conflict)return json({error:"Уже открыта оплата",code:"pay.starter_pending"},409);
      return json({order_id:id,url:link,tokens:46,...status()});
    }
    if(p==="/api/wata/orders/"+id)return owner===42?json(status()):json({error:"Not found"},404);
    if(p==="/api/invoice"){
      assert.equal(r.request().postDataJSON().tokens,46);
      invoice++;
      if(conflict)return json({code:"pay.starter_pending",error:"Уже открыта оплата"},409);
      return json({link:"https://t.me/$fixture-invoice"});
    }
    if(p==="/api/uploads"&&m==="POST"){uploads++;return json({upload_id:"synthetic-upload",chunk_bytes:1048576,received:r.request().postDataJSON().size});}
    if(p==="/api/uploads/synthetic-upload/finish"&&m==="POST"){
      finishes++;
      submitted=r.request().postDataJSON();
      reel={id:"stub",status:"queued",progress:0};
      return json({job:reel});
    }
    if(p.startsWith("/api/"))return json({});
    return r.fulfill({status:404,body:""});
  });
  // Reply keyboards do not receive initData; never treat them as signed launches.
  const requests=[];
  page.on("request", r=>{
    if(new URL(r.url()).pathname==="/api/bootstrap") requests.push(r.headers().authorization);
  });
  await page.goto("https://fixture.invalid/?outside");
  assert(await page.locator("#blocker").isVisible());
  assert(await page.locator("#blocker button").isHidden());
  await page.goto("https://fixture.invalid/#tgWebAppPlatform=tdesktop");
  assert(await page.locator("#blocker button").isVisible());
  assert.equal(await page.evaluate(()=>window.sent), undefined);
  await page.locator("#blocker button").click();
  assert.equal(await page.evaluate(()=>window.sent), "cliply:edit");
  assert.deepEqual(requests, []);
  // If the SDK is unavailable, preserve the exact signed query, decoded once.
  const raw="user=%7B%22first_name%22%3A%22A%2BB%22%7D&hash=test";
  await page.goto("https://fixture.invalid/?screen=edit#tgWebAppData="+encodeURIComponent(raw));
  await page.locator("#dropzone:visible").waitFor();
  assert.deepEqual(requests, ["tma "+raw]);
  await page.goto("https://fixture.invalid/?screen=edit&expired=1#tgWebAppData=invalid");
  await page.locator("#blocker:visible").waitFor();
  assert(await page.locator("#dropzone").isHidden());
  assert.deepEqual(requests, ["tma "+raw, "tma invalid"]);
  await page.goto("https://fixture.invalid/?screen=edit");
  await page.locator('[data-screen="edit"]:not([hidden]) #dropzone').waitFor();
  const cutChoice=page.locator('#cut-seg [aria-checked="true"]');
  assert.equal(await cutChoice.textContent(),"Без нарезки");
  await page.getByRole("radio",{name:"Вырезать паузы"}).click();
  await page.getByRole("radio",{name:/Два видео.*Одно над другим/}).check();
  assert(await page.locator("#top-dropzone").isVisible());
  assert.match(await page.locator("#split-hint").innerText(),/одновременно/);
  assert.equal(await page.locator("#file-input").evaluate(input=>input.multiple),false);
  assert.equal(await cutChoice.textContent(),"Вырезать паузы");
  await page.getByRole("radio",{name:/На весь экран/}).check();
  assert(await page.locator("#top-dropzone").isHidden());
  assert(await page.locator("#split-hint").isHidden());
  assert.equal(await page.locator("#file-input").evaluate(input=>input.multiple),true);
  await page.locator('.tabbar [data-nav="videos"]').click();
  await page.getByRole("radio",{name:"Обложки"}).click();
  await page.locator('.tabbar [data-nav="studio"]').click();
  await page.locator('.hero[data-nav="edit"]').click();
  await page.locator("#file-input").setInputFiles(process.env.CLIPLY_CONVERSION_VIDEO);
  await page.locator("#next:not(.is-idle)").waitFor();
  await page.getByRole("radio",{name:/Два видео/}).check();
  assert(await page.locator("#dropzone .dropzone__empty").isHidden());
  assert(await page.locator("#dropzone .dropzone__file").isVisible());
  assert.equal(await page.locator("#next-sub").innerText(),"Добавьте верхнее видео");
  await page.getByRole("radio",{name:/На весь экран/}).check();
  await page.locator("#next").click();
  await page.locator('[data-step="2"]:not([hidden])').waitFor();
  assert.equal(await page.locator(".design__foot button").count(),1);
  assert.match(await page.locator("#trial-edit-notice").textContent(), /водяным знаком/);
  // The grid must work at phone widths, without dragging the page or losing
  // the selected cell when the colour drawer is opened far down the list.
  await page.locator('#looks-list [data-value="cinema"]').click();
  await page.locator("#tab-manual").click();
  assert.equal(await page.locator('#preset-tabs [aria-pressed="true"]').getAttribute("data-value"), "widescreen");
  const last = page.locator("#preset-tabs button").last();
  await last.scrollIntoViewIfNeeded();
  const before = await last.boundingBox();
  await last.click();
  assert.deepEqual(await last.boundingBox(), before);
  await page.locator("#palette-toggle").click();
  const color = page.locator('#accent-chips [data-value="turquoise"]');
  assert(await color.evaluate(el => el.getBoundingClientRect().top >= document.querySelector(".caption-bar").getBoundingClientRect().bottom));
  await color.click();
  await page.locator("#palette-toggle").click();
  assert.equal(await last.getAttribute("aria-pressed"), "true");
  await page.locator("#caption-toggle input").uncheck();
  assert(await last.isHidden());
  await page.locator("#caption-toggle input").check();
  await page.locator("#tab-sound").click();
  await page.locator('[data-music-mode="off"]').click();
  await page.locator("#tab-effects").click();
  await page.locator("#preview-expand").click();
  assert(await page.locator("#mode-seg").isHidden());
  await page.locator("#back").click();
  for (const [width, height] of [[320,568],[390,744],[1280,800]]) {
    await page.setViewportSize({width, height});
    await page.locator("#tab-manual").click();
    await page.waitForFunction(() => document.documentElement.style.getPropertyValue("--view-h") === innerHeight + "px");
    assert(await page.evaluate(() => {
      const area = document.querySelector("#design-scroll");
      const cta = document.querySelector("#cta").getBoundingClientRect();
      return area.scrollWidth <= area.clientWidth && window.scrollY === 0
        && area.getBoundingClientRect().bottom <= cta.top && cta.bottom <= innerHeight;
    }));
  }
  await page.setViewportSize({width:390,height:844});
  await page.locator("#cta").click();
  await page.locator('[data-screen="videos"] .job-row--queued').waitFor();
  assert.equal(await page.getByRole("radio",{name:"Ролики"}).getAttribute("aria-checked"),"true");
  assert(await page.locator('[data-screen="edit"]').isHidden());
  assert.equal(await page.locator("#preview-source video").count(), 0);
  assert.equal(await page.locator("html.is-design").count(), 0);
  assert.equal(uploads,1);assert.equal(finishes,1);
  assert.equal(submitted.preset,boot.presets.at(-1).name);
  assert.equal(submitted.options.accent,"turquoise");
  assert.equal(submitted.options.look,"cinema");
  assert.equal(submitted.options.music,false);
  assert.equal(submitted.options.cut,true);
  assert.equal(await cutChoice.textContent(),"Без нарезки");
  reel={...reel,status:"done",progress:1};
  await page.locator('[data-screen="videos"] .job-row--done').waitFor();
  await page.goto("https://fixture.invalid/?screen=balance");
  await page.locator("#pay:visible").waitFor();
  await page.locator("#pay").click();
  await page.waitForFunction(url=>window.lastOpened === url,link);
  assert.deepEqual(opened,[link]);
  assert.equal(created,1);
  assert(await page.locator("#pay").isVisible());
  assert.equal(await page.locator("#wata-resume").count(),0);
  assert.equal(await page.evaluate(()=>sessionStorage.getItem("cliply-wata-order:42")),null);

  // An ID left by an old app version never restores or opens a checkout.
  await page.evaluate(()=>sessionStorage.setItem("cliply-wata-order:42","11111111-1111-4111-8111-111111111111"));
  await page.reload();
  await page.locator("#pay:visible").waitFor();
  assert.equal(await page.evaluate(()=>window.lastOpened),undefined);
  await page.getByRole("radio",{name:/Telegram Stars/}).click();
  assert(await page.locator("#pay").isVisible());
  assert.equal(invoice,0);
  await page.locator("#pay-methods").getByRole("radio",{name:/СБП/}).click();
  conflict=true;
  await page.locator("#pay").click();
  await page.waitForFunction(()=>window.payPopup?.message === "Уже открыта оплата");
  assert.equal(created,2);
  assert.deepEqual(opened,[link]);

  // A reel from a Telegram message, first payment (not merely a client callback),
  // and reopening the exact reel with a clean media URL.
  conflict=false; owner=44; lang="en"; mode="live";
  reel={id:"stub",title:"Fixture reel",kind:"video",status:"done",video_url:"stub"};
  await page.setViewportSize({width:320,height:568});
  await page.goto("https://fixture.invalid/?screen=videos&unlock_job=stub");
  await page.getByRole("dialog",{name:"Your reel is ready"}).waitFor();
  assert.match(await page.locator("#sheet-body").innerText(), /46 tokens for 2 videos/);
  assert(await page.getByRole("button",{name:"Download with watermark"}).isVisible());
  assert.equal(await page.evaluate(()=>document.activeElement.getAttribute("aria-label")),"Close");
  await page.keyboard.press("Shift+Tab");
  assert.equal(await page.evaluate(()=>document.activeElement.textContent),"Download with watermark");
  await page.getByRole("button",{name:/Unlock original for/}).click();
  await page.locator("#pay:not([hidden])").waitFor();
  assert(await page.locator('[data-screen="tariffs"]').evaluate(el => {
    const y = (selector) => el.querySelector(selector).getBoundingClientRect().top;
    return y(".balance-box") < y("#packages") && y("#packages") < y("#pay-methods")
      && y("#pay-methods") < y("#pay");
  }));
  const regularPrice=page.getByRole('radio',{name:/240 tokens/}).locator('.package__price');
  assert.match(await regularPrice.locator("b").innerText(), /^1\s290 ₽$/);
  assert.match(await regularPrice.locator(".muted").innerText(), /^879 ⭐$/);
  assert.equal(await regularPrice.locator(".package__stars").evaluate(e=>getComputedStyle(e).fontSize), "11px");
  assert.equal(await regularPrice.locator("b").evaluate(e=>getComputedStyle(e).fontSize), "16px");
  assert.match(await page.locator('#packages [aria-checked="true"] .package__price b').innerText(), /^390 ₽$/);
  const method=page.getByRole("radiogroup",{name:"Payment method"});
  await method.getByRole("radio",{name:/Telegram Stars/}).click();
  assert.match(await method.locator('[aria-checked="true"]').innerText(), /Stars/);
  assert.match(await page.locator('#packages [aria-checked="true"] .package__price b').innerText(),/^390 ₽$/);
  assert.match(await page.locator('#packages [aria-checked="true"] .package__price .muted').innerText(),/^266 ⭐$/);
  assert.match(await page.locator("#pay-title").innerText(),/266 ⭐/);
  await page.locator("#pay").click();
  await page.waitForFunction(()=>typeof window.invoiceResult === "function");
  await page.evaluate(()=>window.invoiceResult("cancelled"));
  assert(await page.locator("#pay").isVisible());
  await page.evaluate(()=>{window.invoiceResult=null});
  await page.locator("#pay").click();
  await page.waitForFunction(()=>typeof window.invoiceResult === "function");
  await page.evaluate(()=>window.invoiceResult("failed"));
  await page.waitForFunction(()=>window.payPopup?.title === tr("pay.failed"));
  await page.evaluate(()=>{window.invoiceResult=null});
  await page.locator("#pay").click();
  await page.waitForFunction(()=>typeof window.invoiceResult === "function");
  await page.evaluate(()=>{ void window.invoiceResult("paid"); });
  await page.waitForFunction(()=>document.querySelector("#toast").textContent === tr("pay.crediting"));
  assert(await page.locator('[data-screen="tariffs"]').isVisible());
  mode="paid";
  await page.getByRole("button",{name:"Download original"}).waitFor();
  assert.match(await page.locator("#sheet video").getAttribute("src"), /v=clean/);
  assert(!/\bnull\b/.test(await page.locator("#sheet-body").innerText()));
  assert.equal(invoice,3);

  // Open an old trial message after payment. It should go to the clean reel,
  // not the offer or the source video. A missing/purged reel must not sell it.
  await page.goto("https://fixture.invalid/?screen=videos&unlock_job=stub");
  await page.getByRole("button",{name:"Download original"}).click();
  assert.match(opened.at(-1), /v=clean&dl=1/);
  reel={...reel,purged:true};
  await page.goto("https://fixture.invalid/?screen=videos&unlock_job=stub");
  await page.locator(".job-row--done").waitFor();
  assert(await page.getByRole("dialog").isHidden());

  // Russian checkout: the browser launch alone doesn't unlock anything;
  // confirmation for the same order opens the exact clean reel.
  owner=42; lang="ru"; mode="live"; reel={...reel,purged:false};
  await page.evaluate(() => sessionStorage.removeItem("cliply-wata-order:42"));
  await page.setViewportSize({width:390,height:844});
  await page.goto("https://fixture.invalid/?screen=videos&unlock_job=stub");
  await page.getByRole("button",{name:/Открыть оригинал за 390 ₽/}).click();
  const buyInBrowser=page.getByRole("button",{name:/Оплатить 390 ₽/});
  await buyInBrowser.click();
  await page.waitForFunction(url=>window.lastOpened === url,link);
  assert(await page.locator('[data-screen="tariffs"]').isVisible());
  assert.equal(created,3);
  mode="paid";
  await page.evaluate(()=>document.dispatchEvent(new Event("visibilitychange")));
  await page.getByRole("button",{name:"Скачать оригинал"}).waitFor();
  assert.match(await page.locator("#sheet video").getAttribute("src"), /v=clean/);

  // Administrator: exactly the same token vocabulary, balance and top-up link.
  isAdmin=true; owner=45;
  await page.goto("https://fixture.invalid/?screen=tariffs");
  await page.locator("#pay:visible").waitFor();
  assert.match(await page.locator(".balance-box__value").innerText(), /1\s000\s+токенов/);
  assert.match(await page.locator("#balance-note").innerText(), /Монтаж: 23 токена/);
  await page.locator('.tabbar [data-nav="profile"]').click();
  assert(await page.getByRole("button", {name:"Пополнить баланс"}).isVisible());
  assert(!/ADMIN_IDS|монтаж без списаний/.test(await page.locator('[data-screen="profile"]').innerText()));
  assert.match(await page.locator(".profile-token-balance").innerText(), /1\s000\s+токенов/);
  // Pricing is discoverable independently of the live token count on all screen sizes.
  for (const width of [320, 390, 1366]) for (const language of ["ru", "en"]) {
    lang = language;
    await page.setViewportSize({width, height: 844});
    await page.goto("https://fixture.invalid/?screen=home");
    await page.locator('[data-screen="studio"]:visible').waitFor();
    const wallet = page.locator(".topbar-wallet");
    const tariff = wallet.locator(".tariff-pill");
    await tariff.waitFor();
    assert.equal(await tariff.textContent(), language === "ru" ? "Тарифы" : "Pricing");
    assert.equal((await wallet.locator("[data-balance-count]").textContent()).replace(/[\s,]/g, ""), "1000");
    assert(await wallet.evaluate(w => {
      const r = w.getBoundingClientRect(), left = w.querySelector(".token-balance").getBoundingClientRect();
      const right = w.querySelector(".tariff-pill").getBoundingClientRect(), bar = w.closest(".topbar").getBoundingClientRect();
      return r.left >= bar.left && r.right <= bar.right + 1 && left.right <= right.left;
    }));
    await tariff.click();
    await page.locator('[data-screen="tariffs"]:visible').waitFor();
  }
  // Start at the actual editor, open pricing and submit to both mocked providers.
  isAdmin=false; owner=100; mode="live"; reel=null;
  for (const width of [320,390]) for (const language of ["ru","en"]) {
    // Each case starts a fresh edit; the previous account left a draft at checkout.
    owner++;
    lang=language;
    await page.setViewportSize({width,height:width===320?568:844});
    await page.goto("https://fixture.invalid/?screen=edit");
    await page.locator("#file-input").setInputFiles(process.env.CLIPLY_CONVERSION_VIDEO);
    await page.locator("#next:not(.is-idle)").click();
    const notice=page.locator("#trial-edit-notice");
    await notice.waitFor();
    const videos=lang==="ru"?"2 ролика":"2 videos";
    assert((await notice.innerText()).includes(videos));
    await page.locator(".topbar-wallet .tariff-pill").click();
    const card=page.locator('#packages [aria-checked="true"]');
    await card.waitFor();
    const copy=await card.innerText();
    assert(copy.includes(videos) && copy.includes(lang==="ru"?"Только первая покупка":"First purchase only"));
    assert.match(copy,/46\s+(токенов|tokens)/);
    assert.equal(await card.locator(".package__price b").innerText(),"390 ₽");
    assert.equal(await card.locator(".package__stars").innerText(),"266 ⭐");
    assert(await card.evaluate(el=>el.scrollWidth<=el.clientWidth &&
      el.querySelector(".package__main").getBoundingClientRect().right<=el.querySelector(".package__price").getBoundingClientRect().left));
    assert.match(await page.locator("#pay-title").innerText(),/390 ₽/);
    await page.locator("#pay").click();
    await page.waitForFunction(url=>window.lastOpened===url,link);
    await page.locator("#pay-methods").getByRole("radio",{name:/Telegram Stars/}).click();
    assert.match(await page.locator("#pay-title").innerText(),/266 ⭐/);
    await page.locator("#pay").click();
    await page.waitForFunction(()=>typeof window.invoiceResult==="function");
    await page.evaluate(()=>window.invoiceResult("cancelled"));
    console.log("PASS starter",lang,width,"46 tokens / 2 videos / 390 RUB / 266 XTR");
  }
  assert.deepEqual(errors,[]);
  console.log("PASS: upload, starter RU/EN 320/390px SBP + Stars, fresh WATA checkout without resume, Stars cancellation/failure/confirmation, clean reel in RU and EN; no real network");
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
