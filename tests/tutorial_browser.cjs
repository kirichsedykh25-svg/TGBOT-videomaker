// Actual Mini App against wholly synthetic Telegram, account and API responses.
const {chromium}=require("playwright"),fs=require("fs"),path=require("path"),assert=require("node:assert/strict");
const root=path.join(__dirname,"../src/webapp/static");
const boot=JSON.parse(fs.readFileSync(process.env.CLIPLY_CONVERSION_BOOT,"utf8"));
const screens=["studio","upload","cut","style","videos","profile","tariffs","invite"];
const selectors=['.hero[data-nav="edit"] .hero__cta',"#drop-empty-title","#cut-seg","#design-flow:not([hidden]), #mode-seg:not([hidden])","#jobs-filter",".profile-token-balance","#packages [aria-checked='true'] .package__price","#invite-link"];
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN,headless:true,args:["--no-sandbox"]});
 try {
 for(const [width,height] of [[320,568],[390,844],[1366,800]]) for(const lang of ["ru","en"]) {
   const context=await browser.newContext({viewport:{width,height},reducedMotion:"reduce",locale:lang==="ru"?"ru-RU":"en-US"});
   const page=await context.newPage(),errors=[],writes=[];
   let owner=100, old=false, referral=true, packs=true;
   page.on("pageerror",e=>errors.push(e.message));
   await page.addInitScript(({theme})=>{
     const no=()=>{};
     window.Telegram={WebApp:{initData:"synthetic",initDataUnsafe:{user:{language_code:"ru"}},ready:no,expand:no,disableVerticalSwipes:no,
      enableClosingConfirmation:no,disableClosingConfirmation:no,setHeaderColor:no,setBackgroundColor:no,setBottomBarColor:no,onEvent:no,
      BackButton:{onClick:no,show:no,hide:no},colorScheme:theme,HapticFeedback:{impactOccurred:no,notificationOccurred:no,selectionChanged:no}}};
   },{theme:lang==="ru"?"dark":"light"});
   await page.route("**/*",async r=>{
     const u=new URL(r.request().url()),p=u.pathname,m=r.request().method();
     if(u.origin!=="https://fixture.invalid")return r.abort();
     const json=(body,status=200)=>r.fulfill({status,contentType:"application/json",body:JSON.stringify(body)});
     if(p==="/")return r.fulfill({path:path.join(root,"index.html"),contentType:"text/html"});
     if(p.startsWith("/static/")){
       const f=path.resolve(root,p.slice(8));
       if(!f.startsWith(root+path.sep)||!fs.existsSync(f)||!fs.statSync(f).isFile())return r.fulfill({status:404,body:""});
       const contentType=f.endsWith(".js")?"text/javascript":f.endsWith(".css")?"text/css":f.endsWith(".svg")?"image/svg+xml":undefined;
       return r.fulfill({path:f,...(contentType?{contentType}:{})});
     }
     if(m!=="GET")writes.push([m,p]);
     if(p==="/api/bootstrap")return json({...boot,referral:referral?boot.referral:null,packages:packs?boot.packages:[],user:{...boot.user,id:owner,lang,balance:23,videos_done:old?5:0}});
     if(p==="/api/jobs")return json({jobs:[],balance:23,clean_export_unlocked:false});
     if(p==="/api/referrals")return json({stats:{invited:0,paid:0,earned:0,invited_today:0,paid_today:0,earned_today:0},friends:[]});
     return json({});
   });
   const tour=page.locator("#guide"), next=page.locator("#guide-next"), skip=page.locator("#guide-skip");
   const studioGuide=page.locator("#studio-guide");
   const sheet=page.getByRole("dialog",{name:lang==="ru"?"Как пользоваться":"Quick guide"});
   const proof=async name=>{
     if(!process.env.CLIPLY_TUTORIAL_PROOF_DIR)return;
     fs.mkdirSync(process.env.CLIPLY_TUTORIAL_PROOF_DIR,{recursive:true});
     await page.screenshot({path:path.join(process.env.CLIPLY_TUTORIAL_PROOF_DIR,name+"-"+width+"-"+lang+".png")});
   };
   const focused=async id=>assert.equal(await page.evaluate(()=>document.activeElement?.id),id);
   const checkStudioButton=async()=>{
     if(width>=720)return;
     const button=page.locator('.tabbar [data-nav="studio"]');
     assert.equal(await button.innerText(),"");
     assert.equal(await button.getAttribute("aria-label"),lang==="ru"?"Студия":"Studio");
     const plus=await button.locator(".tabbar__orb").boundingBox();
     assert(plus.width>=52 && Math.abs(plus.x+plus.width/2-width/2)<1);
   };
   const fromStudio=async()=>{
     await studioGuide.click();
     await sheet.getByRole("button",{name:lang==="ru"?"Показать по шагам":"Take the guided tour"}).click();
     assert(await sheet.isHidden());
     await assertStep("studio");
   };
   const replay=async()=>{
     await page.locator((width<720?".tabbar":".side-nav")+' [data-nav="profile"]').click();
     await page.locator("#guide-replay").click();
     await tour.waitFor();
   };
   const assertStep=async(id)=>{
     await page.locator('#guide[data-guide-step="'+id+'"]:not([hidden])').waitFor({timeout:3000});
     const dims=await page.evaluate(selector=>{
       const target=document.querySelector(selector), t=target.getBoundingClientRect();
       const c=document.querySelector("#guide-card").getBoundingClientRect();
       const ring=document.querySelector("#guide-ring").getBoundingClientRect();
       const overlap=(a,b)=>a.left < b.right&&a.right > b.left&&a.top < b.bottom&&a.bottom > b.top;
       return { target:!!target.getClientRects().length,cardInViewport:c.left>=0&&c.top>=0&&c.right<=innerWidth+1&&c.bottom<=innerHeight+1,
         ringInViewport:ring.left>=0&&ring.top>=0&&ring.right<=innerWidth+1&&ring.bottom<=innerHeight+1,overlap:overlap(c,ring),focus:document.activeElement?.id };
     },selectors[screens.indexOf(id)]);
     assert(dims.target&&dims.cardInViewport&&dims.ringInViewport&&!dims.overlap,JSON.stringify({width,height,lang,id,dims}));
     assert.equal(dims.focus,"guide-next");
   };
   await page.goto("https://fixture.invalid/");
   await assertStep("studio");
   await checkStudioButton();
   assert.equal(await skip.innerText(),lang==="ru"?"Пропустить":"Skip");
   if(process.env.CLIPLY_TUTORIAL_PROOF_DIR && width===390&&lang==="ru") {
     fs.mkdirSync(process.env.CLIPLY_TUTORIAL_PROOF_DIR,{recursive:true});
     await page.screenshot({path:path.join(process.env.CLIPLY_TUTORIAL_PROOF_DIR,"studio-dark-390.png")});
   }
   await skip.click();
   assert(await tour.isHidden());
   assert.equal(await page.evaluate(()=>localStorage.getItem("cliply-guide-v1:100")),"skipped");
   await page.reload(); await page.locator(selectors[0]).waitFor();
   assert(await tour.isHidden());
   await replay();
   for(const [i,id] of screens.entries()){
     await assertStep(id);
     if(process.env.CLIPLY_TUTORIAL_PROOF_DIR && (id==="upload" || id==="style") && width<=390)
       await page.screenshot({path:path.join(process.env.CLIPLY_TUTORIAL_PROOF_DIR,id+"-"+width+"-"+lang+".png")});
     if(id==="upload"){
       await page.locator("#guide-back").click();
       await assertStep("studio");
       await next.click();await assertStep("upload");
     }
     await next.click();
   }
   await page.locator('[data-screen="profile"]:visible').waitFor();
   await focused("guide-replay");
   assert(await tour.isHidden());
   assert.equal(await page.evaluate(()=>localStorage.getItem("cliply-guide-v1:100")),"completed");
   await page.reload(); await page.locator(selectors[0]).waitFor(); assert(await tour.isHidden());
   // A normal return visit always offers help, without launching a tour.
   if(width<720)await page.evaluate(()=>document.documentElement.style.setProperty("--tg-safe-area-inset-bottom","24px"));
   await studioGuide.waitFor();
   assert(await studioGuide.evaluate(button=>{
     const r=button.getBoundingClientRect(),nav=document.querySelector(".tabbar");
     const end=nav.getClientRects().length?nav.getBoundingClientRect().top-20:innerHeight;
     return r.top>=0&&r.bottom<=end&&r.left>=0&&r.right<=innerWidth&&r.height>=44&&button.scrollWidth<=button.clientWidth;
   }),JSON.stringify({width,lang}));
   await proof("card");
   await studioGuide.focus();
   await page.keyboard.press("Enter");
   await sheet.waitFor();
   assert.equal(await sheet.getByRole("listitem").count(),3);
   assert((await sheet.innerText()).includes(lang==="ru"?"Результаты":"Results"));
   assert(await sheet.locator(".quick-replay").evaluate(el=>
     el.getBoundingClientRect().bottom<=innerHeight-(innerWidth<720?24:0)&&el.scrollWidth<=el.clientWidth));
   await proof("summary");
   await page.keyboard.press("Escape");
   assert(await sheet.isHidden());
   await focused("studio-guide");
   await fromStudio();
   await next.click();await assertStep("upload");
   await skip.click();
   await focused("studio-guide");
   assert.equal(await page.evaluate(()=>localStorage.getItem("cliply-guide-v1:100")),"completed");
   await fromStudio();
   for(const id of screens){await assertStep(id);await next.click();}
   assert(await tour.isHidden());
   await focused("studio-guide");
   await page.reload();await studioGuide.waitFor();assert(await tour.isHidden());
   await replay();await skip.click();await focused("guide-replay");
   // The visible logo returns from Profile to Studio without restarting the tour.
   await page.locator("button[data-brand]:visible").click();
   await studioGuide.waitFor();
   assert(await tour.isHidden());
   // A second account on the same origin sees its own initial tour.
   owner=101;
   await page.reload(); await assertStep("studio");
   // The actual highlighted upload button works, not a blocking modal.
   await page.locator(selectors[0]).click();
   await page.locator("#dropzone:visible").waitFor();
   assert(await tour.isHidden());
   assert.equal(await page.evaluate(()=>localStorage.getItem("cliply-guide-v1:101")),"skipped");
   // Direct entry never diverts into a tutorial, even for a brand new user.
   owner=102;await page.goto("https://fixture.invalid/?screen=edit");
   await page.locator("#dropzone:visible").waitFor(); assert(await tour.isHidden());
   await page.goto("https://fixture.invalid/?screen=tariffs");
   await page.locator("#packages .package:visible").first().waitFor(); assert(await tour.isHidden());
   assert.equal(await page.evaluate(()=>localStorage.getItem("cliply-guide-v1:102")),null);
   // Existing customers won't get an unsolicited tour after deployment.
   old=true;owner=103;await page.goto("https://fixture.invalid/");
   await page.locator(selectors[0]).waitFor();assert(await tour.isHidden());
   await studioGuide.click();await sheet.waitFor();
   await sheet.locator("[data-sheet-close]").click();await focused("studio-guide");
   assert.equal(await page.evaluate(()=>localStorage.getItem("cliply-guide-v1:103")),null);
   // Optional missing targets are skipped and Escape closes a replay.
   old=false;referral=false;packs=false;owner=104;
   await page.goto("https://fixture.invalid/");await assertStep("studio");await page.keyboard.press("Escape");assert(await tour.isHidden());
   await checkStudioButton();
   await replay();
   for(const id of screens.slice(0,-2)){await assertStep(id);await next.click();}
   assert(await tour.isHidden());
   assert.equal(await page.evaluate(()=>localStorage.getItem("cliply-guide-v1:104")),"completed");
   assert.deepEqual(writes,[]);assert.deepEqual(errors,[]);
   await context.close();
   console.log("PASS",width,height,lang,"studio help/sheet, safe area, studio + profile replay focus on skip/done, reload, account isolation, deep link, missing target, no mutations");
 }
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
