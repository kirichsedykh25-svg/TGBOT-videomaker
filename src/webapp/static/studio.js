"use strict";

// Studio drafts live only in this WebView. Upload a source only on explicit
// photo submission; the motion draft never uses the API.
const studio = (() => {
  const ratios = [
    ["auto", ""], ["1024x1024", "1:1"], ["1024x1536", "2:3"], ["1536x1024", "3:2"],
    ["864x1536", "9:16"], ["1536x864", "16:9"],
  ];
  const presets = ["portrait", "film", "outdoor", "warm", "fashion", "product"];
  const imagePath = name => "/static/img/studio/" + name + ".webp";
  let promptText = "";
  let mode = "preset", preset = presets[0], size = "auto", submitting = false;
  let selecting = false, progress = "";
  let motionMode = "text", camera = "still";
  const source = { photo: null, motion: null };
  let readingPhoto = false;
  const strokes = [];
  let avatarRefs;
  let drawing = null;

  function choice(value, contents) {
    return el("button", { type: "button", "data-value": value }, contents);
  }

  function select(group, onSelect) {
    const node = $(group);
    node.addEventListener("click", event => {
      const button = event.target.closest("button[data-value]");
      if (!button) return;
      haptic();
      markChoice(node, button.dataset.value);
      onSelect(button.dataset.value);
    });
  }

  function renderOptions() {
    $("#photo-examples").replaceChildren(...presets.map(name =>
      choice(name, [el("img", { alt: "", src: imagePath(name) }),
        el("b", { text: tr("photo." + name) }), icon("check", 20, "lab-check")])));
    markChoice($("#photo-examples"), preset);
    $("#photo-ratios").replaceChildren(...ratios.map(([value, ratio]) => {
      let shape = icon("expand", 17);
      if (ratio) {
        shape = el("span");
        const [w, h] = ratio.split(":").map(Number);
        shape.style.width = (17 * w / Math.max(w, h)) + "px";
        shape.style.height = (17 * h / Math.max(w, h)) + "px";
      }
      const button = choice(value, [el("i", {}, shape), ratio || tr("photo.auto")]);
      if (ratio) button.title = value.replace("x", " × ");
      return button;
    }));
    markChoice($("#photo-ratios"), size);
  }

  function renderMode() {
    const edit = !!source.photo;
    const custom = mode === "prompt";
    const maskActive = edit && custom && selecting;
    markChoice($("#photo-modes"), mode);
    $("#avatar-panel").hidden = mode !== "avatar";
    $('[data-screen="photo"] .lab-grid').hidden = mode === "avatar";
    if (mode === "avatar") { updateCta(); return; }
    $("#photo-ideas").hidden = custom;
    $("#photo-compose").hidden = !custom;
    $("#photo-presets-title").textContent = tr(edit ? "photo.looks" : "photo.ideas");
    $("#photo-pick").hidden = edit;
    $("#photo-preview").hidden = !edit;
    $("#photo-select").hidden = !custom;
    $("#photo-select").setAttribute("aria-expanded", String(maskActive));
    $("#photo-select span").textContent = tr(maskActive ? "photo.whole" : "photo.select");
    $("#photo-mask").hidden = $("#photo-tools").hidden = !maskActive;
    $("#photo-tip").hidden = true;
    $("#photo-prompt-label").textContent = tr(edit ? "photo.change" : "photo.prompt");
    $("#photo-prompt").placeholder = tr(edit ? "photo.edit_placeholder" : "photo.placeholder");
    $("#photo-prompt").value = promptText;
    updateMaskTools();
    updateCta();
  }

  function composedPrompt() {
    if (mode === "prompt") return promptText.trim();
    const subject = tr(source.photo ? "photo.preserve" : "photo.idea." + preset);
    return subject + " " + tr("photo.style." + preset);
  }

  function updateCta() {
    const config = state.boot.photo;
    const cost = config?.cost || 0;
    const short = config?.enabled && cost > state.boot.user.balance;
    if (mode === "avatar") {
      $("#avatar-go").disabled = !config?.enabled || submitting || !avatarRefs.ready();
      $("#avatar-go").textContent = orderLabel(short ? "cta.topup" : "avatar.go", submitting);
      $("#avatar-notice").textContent = tr(config?.enabled ? "ref.notice" : "ref.offline");
      return;
    }
    const length = Array.from(composedPrompt()).length;
    const over = length > 4000;
    $("#photo-count").textContent = length + " / 4000";
    $("#photo-clear").hidden = !$("#photo-prompt").value;
    $("#photo-reading").hidden = !readingPhoto;
    const fileError = !!$("#photo-file-error").textContent;
    $("#photo-dismiss").hidden = !fileError;
    $("#photo-dismiss").textContent = tr(source.photo ? "photo.keep" : "photo.skip");
    $("#photo-notice").textContent = tr(!config?.enabled ? "photo.offline" : over ? "photo.too_long" : "photo.notice");
    $("#photo-go").disabled = !config?.enabled || submitting || readingPhoto || fileError || !!drawing ||
      (!short && (!length || over));
    const action = source.photo ? (mode === "preset" ? "photo.remake" : "photo.apply") : "photo.go";
    $("#photo-action").textContent = submitting ? progress : tr(short ? "cta.topup" : action);
    $("#photo-price").textContent = config?.enabled && !submitting ? tokensText(cost) : "";
  }

  function showProgress(message) {
    progress = message;
    $("#photo-action").textContent = message;
  }

  // Only retry the unbilled upload. A lost /api/photos response may already mean
  // a job was created, so that request must never be automatically replayed.
  function uploadFile(file) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/edit-media");
      xhr.setRequestHeader("Authorization", "tma " + (initData || ""));
      xhr.responseType = "json";
      xhr.timeout = 90000;
      xhr.upload.onprogress = e => {
        if (!e.lengthComputable) return;
        showProgress(e.loaded === e.total ? tr("photo.saving")
          : tr("photo.uploading", { n: Math.floor(e.loaded / e.total * 100) }));
      };
      xhr.onerror = xhr.ontimeout = xhr.onabort = () => reject({ status: 0 });
      xhr.onload = () => {
        if (xhr.status === 200 && xhr.response?.key) resolve(xhr.response.key);
        else reject({ status: xhr.status, data: xhr.response });
      };
      xhr.send(file);
    });
  }

  async function uploadSource(picture) {
    if (picture.key) return picture.key;
    try {
      picture.key = await uploadFile(picture.file);
    } catch (e) {
      if (![0, 408, 499, 500, 502, 503, 504].includes(e.status)) throw e;
      showProgress(tr("photo.retrying"));
      await new Promise(done => setTimeout(done, 650));
      picture.key = await uploadFile(picture.file);
    }
    return picture.key;
  }

  async function submit() {
    const avatar = mode === "avatar";
    if (submitting || $(avatar ? "#avatar-go" : "#photo-go").disabled) return;
    if (state.boot.photo.cost > state.boot.user.balance) { go("tariffs"); return; }
    const picture = avatar ? null : source.photo;
    const body = avatar ? { mode } : { mode: picture ? "edit" : "generate", prompt: composedPrompt(), size,
      quality: "auto", output_format: "png", background: "auto" };
    if (picture && mode === "prompt" && selecting && strokes.length) body.strokes = strokes;
    submitting = true;
    progress = picture && !picture.key ? tr("photo.uploading", { n: 0 }) : tr("photo.busy");
    const error = $(avatar ? "#avatar-error" : "#photo-error");
    error.textContent = "";
    const controls = $(avatar ? "#avatar-inputs" : '[data-screen="photo"] .lab-grid');
    controls.inert = true;
    $("#photo-modes").inert = true;
    updateCta();
    try {
      if (avatar) await avatarRefs.upload(body);
      if (picture) body.photo_key = await uploadSource(picture);
      showProgress(tr("photo.busy"));
      const { job } = await api("/api/photos", { method: "POST", body });
      state.jobs = [job, ...state.jobs.filter(j => j.id !== job.id)];
      state.jobsLoaded = true;
      haptic("success");
      toast(tr("photo.queued"));
      if (state.screen === "photo") {
        state.jobsFilter = "photos";
        go("videos");
      } else loadJobs();
    } catch (e) {
      haptic("error");
      const failedUpload = picture && !body.photo_key;
      if (e.status === 410 && picture) picture.key = null;
      const message = e.data?.error || tr(failedUpload ? "photo.upload_failed" : "photo.failed");
      error.textContent = message;
      if (state.screen !== "photo") toast(message);
      if (e.status === 402 && state.screen === "photo") {
        go("tariffs");
        refreshBoot().catch(() => {});
      }
    } finally {
      submitting = false;
      controls.inert = $("#photo-modes").inert = false;
      updateCta();
    }
  }

  // Preview the same oriented pixels that are sent to the server. Camera files
  // can be much larger than the 8 MiB upload budget or have an empty MIME type.
  async function readPicture(file, thumbnail = false) {
    const type = file?.type?.toLowerCase();
    if (thumbnail && (file?.size > 8 * 1024 ** 2 || !["image/jpeg", "image/webp", "image/png"].includes(type)))
      throw new Error(tr("ref.bad_file"));
    if (!file?.size || file.size > 32 * 1024 ** 2 || (type && type !== "application/octet-stream" &&
        !/^image\/(jpe?g|webp|png|heic|heif|avif)$/.test(type))) throw new Error(tr("photo.bad_file"));
    const url = URL.createObjectURL(file);
    const image = new Image();
    try {
      image.src = url;
      await image.decode();
      const w = image.naturalWidth, h = image.naturalHeight;
      if (!w || !h || w * h > (thumbnail ? 40000000 : 100000000)) throw new Error();
      const k = Math.min(1, (thumbnail ? 240 : 1600) / Math.max(w, h));
      const canvas = document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(w * k));
      canvas.height = Math.max(1, Math.round(h * k));
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      ctx.drawImage(image, 0, 0, canvas.width, canvas.height);
      const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", .94));
      if (!blob || blob.size > 8 * 1024 ** 2) throw new Error();
      return { file: blob, url: URL.createObjectURL(blob), width: canvas.width, height: canvas.height };
    } catch (_) {
      throw new Error(tr("photo.bad_file"));
    } finally {
      URL.revokeObjectURL(url);
    }
  }

  function orderLabel(action, busy) {
    const cost = state.boot.photo?.cost;
    const price = cost ? tokensText(cost) : tr("ref.free");
    return busy ? tr("photo.busy") : tr(action) + " · " + price;
  }

  // A reference lives only in this editor. Keep the original file for upload;
  // the thumbnail has its own short-lived URL and never becomes an input.
  function initReferences(prefix, update) {
    const container = $("#" + prefix + "-inputs");
    const fields = ["subject", "style"].map(role => {
      const id = prefix + "-" + role;
      const required = prefix === "avatar" && role === "subject";
      const label = role === "style" ? "ref.style" : prefix + ".subject";
      const hint = role === "style" ? "ref.hint" : prefix + ".hint";
      const preview = el("img", { id: id + "-preview", alt: "", hidden: true });
      const input = el("input", { type: "file", id: id + "-input", hidden: true, accept: "image/jpeg,image/png,image/webp" });
      const add = icon("plus", 23);
      const pick = el("button", { type: "button", class: "ref-pick", "aria-describedby": id + "-hint", onclick: () => input.click() }, [
        el("span", { class: "ref-image" }, [add, preview]),
        el("span", {}, [el("b", { "data-i18n": label }), el("small", { id: id + "-hint", "data-i18n": hint })]),
      ]);
      const remove = el("button", { type: "button", id: id + "-remove", class: "ref-remove", hidden: true }, icon("close", 18));
      const error = el("p", { class: "lab-warning", role: "alert" });
      container.append(el("div", { class: "ref-field" }, [input, pick, remove, error]));
      let revision = 0, reading = false, file = null;
      function relabel() {
        pick.setAttribute("aria-label", tr(file ? "photo.replace" : "photo.pick") + ": " + tr(label));
        remove.setAttribute("aria-label", tr("photo.remove") + ": " + tr(label));
        pick.querySelector("small").textContent = tr(file ? "photo.replace" : hint);
        pick.querySelector("b").textContent = tr(label);
      }
      function set(next, url) {
        if (preview.src) URL.revokeObjectURL(preview.src);
        if (url) preview.src = url;
        else preview.removeAttribute("src");
        file = next;
        reading = false;
        remove.hidden = preview.hidden = !file;
        add.style.display = file ? "none" : "";
        error.textContent = "";
        relabel();
        update();
      }
      remove.addEventListener("click", () => { revision++; set(null); pick.focus(); });
      input.addEventListener("change", async () => {
        const next = input.files[0];
        if (!next) return;
        input.value = "";
        const request = ++revision;
        reading = true;
        update();
        try {
          const { url } = await readPicture(next, true);
          if (request === revision) set(next, url);
          else URL.revokeObjectURL(url);
        } catch (_) {
          if (request !== revision) return;
          error.textContent = tr("ref.bad_file");
          reading = false;
          update();
        }
      });
      return { role, relabel, ready: () => !reading && (!required || !!file), file: () => file };
    });
    return {
      ready: () => fields.every(field => field.ready()),
      relabel: () => fields.forEach(field => field.relabel()),
      async upload(body) {
        for (const field of fields) {
          if (!field.file()) continue;
          const { key } = await api("/api/edit-media", { method: "POST", raw: true, body: field.file() });
          if (!key) throw new Error();
          body[field.role + "_key"] = key;
        }
      },
    };
  }

  function setSource(kind, picture) {
    if (source[kind]) URL.revokeObjectURL(source[kind].url);
    source[kind] = picture;
    $("#" + kind + "-file-error").textContent = "";
    if (kind === "motion") { renderMotionFrame(); return; }
    readingPhoto = false;
    selecting = false;
    $("#photo-error").textContent = "";
    strokes.length = 0;
    drawing = null;
    $("#photo-tip").hidden = true;
    const image = $("#photo-image");
    if (picture) {
      image.src = picture.url;
      const k = Math.min(1, 1400 / Math.max(picture.width, picture.height));
      const mask = $("#photo-mask");
      mask.width = Math.max(1, Math.round(picture.width * k));
      mask.height = Math.max(1, Math.round(picture.height * k));
    } else image.removeAttribute("src");
    renderMode();
  }

  function initSources() {
    for (const kind of ["photo", "motion"]) {
      const input = $("#" + kind + "-input");
      let revision = 0;
      $("#" + kind + "-pick").addEventListener("click", () => input.click());
      $("#" + kind + "-remove").addEventListener("click", () => { revision++; setSource(kind, null); });
      input.addEventListener("change", async () => {
        const file = input.files[0];
        if (!file) return;
        const request = ++revision;
        $("#" + kind + "-file-error").textContent = "";
        if (kind === "photo") { readingPhoto = true; updateCta(); }
        try {
          const picture = await readPicture(file);
          if (request === revision) setSource(kind, picture);
          else URL.revokeObjectURL(picture.url);
        } catch (e) {
          if (request === revision) {
            $("#" + kind + "-file-error").textContent = e.message;
            if (kind === "photo") { readingPhoto = false; updateCta(); }
          }
        } finally {
          if (request === revision) input.value = "";
        }
      });
    }
    $("#photo-dismiss").addEventListener("click", () => {
      $("#photo-file-error").textContent = "";
      updateCta();
    });
    $("#photo-replace").addEventListener("click", () => $("#photo-input").click());
  }

  function updateMaskTools() {
    $("#photo-reset").disabled = $("#photo-undo").disabled = !strokes.length || !!drawing;
    $("#photo-hint").textContent = tr(strokes.length ? "photo.selected" : "photo.hint");
  }

  function initMask() {
    const mask = $("#photo-mask");
    const brush = $("#photo-brush");
    const ctx = mask.getContext("2d");
    const clamp = x => Math.max(0, Math.min(1, x));
    const countPoints = () => strokes.reduce((n, path) => n + path.points.length, 0);
    const tip = $("#photo-tip");
    let cursor = [.5, .5];
    function moveTip(x, y) {
      cursor = [x, y];
      tip.style.left = x * 100 + "%";
      tip.style.top = y * 100 + "%";
      tip.style.width = Number(brush.value) * Math.min(1, mask.height / mask.width) + "%";
      tip.hidden = false;
    }
    function draw(path, from = 0) {
      const { width, height } = mask;
      ctx.fillStyle = ctx.strokeStyle = "#56ffad";
      ctx.lineWidth = Math.max(1, path.width * Math.min(width, height));
      ctx.lineJoin = ctx.lineCap = "round";
      ctx.beginPath();
      if (path.points.length === 1) {
        const [x, y] = path.points[0];
        ctx.arc(x * width, y * height, ctx.lineWidth / 2, 0, 2 * Math.PI);
        ctx.fill();
      } else {
        for (let i = from; i < path.points.length; i++) {
          const [x, y] = path.points[i];
          ctx.lineTo(x * width, y * height);
        }
        ctx.stroke();
      }
    }
    function redraw() {
      ctx.clearRect(0, 0, mask.width, mask.height);
      for (const path of strokes) draw(path);
      updateMaskTools();
    }
    function sample(event) {
      const rect = mask.getBoundingClientRect();
      const x = clamp((event.clientX - rect.left) / rect.width);
      const y = clamp((event.clientY - rect.top) / rect.height);
      if (event.pointerType !== "touch") moveTip(x, y);
      if (drawing?.id !== event.pointerId) return;
      const points = drawing.path.points;
      const prev = points.at(-1);
      if (prev && Math.hypot((prev[0] - x) * rect.width, (prev[1] - y) * rect.height) < 1.5) return;
      if (drawing.remaining === 0) { $("#photo-hint").textContent = tr("photo.max_mask"); return; }
      drawing.remaining--;
      points.push([x, y]);
      draw(drawing.path, Math.max(0, points.length - 2));
    }
    mask.addEventListener("pointerdown", event => {
      if (drawing || event.button !== 0 || submitting) return;
      const remaining = 5000 - countPoints();
      if (strokes.length >= 100 || !remaining) { $("#photo-hint").textContent = tr("photo.max_mask"); return; }
      mask.setPointerCapture(event.pointerId);
      const path = { width: Number(brush.value) / 100, points: [] };
      strokes.push(path);
      drawing = { id: event.pointerId, path, remaining };
      updateMaskTools();
      updateCta();
      sample(event);
    });
    mask.addEventListener("pointermove", sample);
    mask.addEventListener("pointerleave", () => { tip.hidden = true; });
    mask.addEventListener("focus", () => { if (mask.matches(":focus-visible")) moveTip(.5, .5); });
    mask.addEventListener("blur", () => { tip.hidden = true; });
    mask.addEventListener("keydown", event => {
      if (drawing || submitting) return;
      const [x, y] = cursor;
      const step = Math.max(.005, Number(brush.value) / 200) * Math.min(mask.width, mask.height);
      const dx = step / mask.width, dy = step / mask.height;
      const moves = { ArrowLeft: [x - dx, y], ArrowRight: [x + dx, y], ArrowUp: [x, y - dy], ArrowDown: [x, y + dy] };
      if (Object.hasOwn(moves, event.key)) moveTip(...moves[event.key].map(clamp));
      else if (event.key === " " || event.key === "Enter") {
        if (strokes.length < 100 && countPoints() < 5000) {
          const path = { width: Number(brush.value) / 100, points: [cursor] };
          strokes.push(path);
          draw(path);
          updateMaskTools();
        } else $("#photo-hint").textContent = tr("photo.max_mask");
      } else return;
      event.preventDefault();
    });
    for (const type of ["pointerup", "pointercancel", "lostpointercapture"]) {
      mask.addEventListener(type, event => {
        if (drawing?.id !== event.pointerId) return;
        if (type === "pointerup") sample(event);
        drawing = null;
        updateMaskTools();
        updateCta();
      });
    }
    brush.addEventListener("input", () => { $("#photo-diameter").textContent = brush.value + "%"; });
    $("#photo-undo").addEventListener("click", () => { strokes.pop(); redraw(); });
    $("#photo-reset").addEventListener("click", () => { strokes.length = 0; redraw(); });
  }

  function renderRecent() {
    const results = state.jobs.filter(j => isPhoto(j) && playable(j)).slice(0, 5);
    $("#photo-library").hidden = !results.length;
    $("#photo-recent").replaceChildren(...results.map(job =>
      el("button", { type: "button", "aria-label": jobTitle(job) + " · " + jobSub(job),
        onclick: () => openPlayer(job) }, jobThumb(job))));
  }

  async function editResult(job, button) {
    if (submitting || button.disabled) return;
    button.disabled = true;
    try {
      const current = state.jobs.find(j => j.id === job.id);
      if (!current || !playable(current)) throw new Error();
      const response = await fetch(current.image_url, { mode: "same-origin" });
      if (!response.ok) throw new Error();
      const picture = await readPicture(await response.blob());
      if (!button.isConnected) { URL.revokeObjectURL(picture.url); return; }
      mode = "prompt";
      promptText = "";
      size = "auto";
      setSource("photo", picture);
      go("photo");
    } catch (_) {
      if (button.isConnected) toast(tr("photo.expired"));
    } finally { button.disabled = false; }
  }

  function renderMotionFrame() {
    const fromPhoto = motionMode === "image";
    const picture = fromPhoto && source.motion;
    const frame = $("#motion-frame");
    const [w, h] = $("#motion-ratio").value.split(":").map(Number);
    frame.style.setProperty("--frame-ratio", String(w / h));
    $("#motion-source").hidden = !fromPhoto;
    $("#motion-shot").src = picture ? picture.url : imagePath("outdoor");
    $("#motion-pick").textContent = tr(picture ? "photo.replace" : "photo.pick");
    $("#motion-remove").hidden = !picture;
    $("#motion-frame-label").textContent = tr(picture ? "motion.frame" : "motion.sample") +
      " · " + tr("motion.seconds", { n: $("#motion-duration").value });
  }

  function renderMotion() {
    markChoice($("#motion-modes"), motionMode);
    $("#motion-camera").replaceChildren(...["still", "in", "out", "pan"].map(value =>
      choice(value, [icon(value === "still" ? "photo" : value === "pan" ? "arrow" : value === "in" ? "zoom-in" : "expand", 18), tr("motion." + value)])));
    markChoice($("#motion-camera"), camera);
    const duration = $("#motion-duration");
    const selected = duration.value || "5";
    duration.replaceChildren(...["5", "10", "15"].map(n => el("option", { value: n, text: tr("motion.seconds", { n }) })));
    duration.value = selected;
    renderMotionFrame();
  }

  function initMotion() {
    select("#motion-modes", value => { motionMode = value; renderMotionFrame(); });
    select("#motion-camera", value => { camera = value; });
    $("#motion-ratio").addEventListener("change", renderMotionFrame);
    $("#motion-duration").addEventListener("change", renderMotionFrame);
  }

  function openAvatar() {
    if (submitting) return;
    mode = "avatar";
    haptic();
    go("photo");
  }

  function init() {
    avatarRefs = initReferences("avatar", updateCta);
    $("#avatar-entry").addEventListener("click", openAvatar);
    $('.hero[data-nav="photo"]').addEventListener("click", () => {
      if (!submitting && mode === "avatar") mode = "preset";
    });
    $("#avatar-go").addEventListener("click", submit);
    select("#photo-modes", value => {
      mode = value;
      $("#photo-error").textContent = "";
      renderMode();
    });
    select("#photo-examples", value => {
      preset = value;
      $("#photo-error").textContent = "";
      updateCta();
    });
    select("#photo-ratios", value => { size = value; });
    $("#photo-select").addEventListener("click", () => {
      selecting = !selecting;
      if (!selecting) $("#photo-reset").click();
      renderMode();
    });
    $("#photo-prompt").addEventListener("input", event => {
      promptText = event.target.value;
      $("#photo-error").textContent = "";
      updateCta();
    });
    $("#photo-clear").addEventListener("click", () => {
      $("#photo-prompt").value = "";
      $("#photo-prompt").dispatchEvent(new Event("input"));
      $("#photo-prompt").focus();
    });
    $("#photo-go").addEventListener("click", submit);
    $("#photo-all").addEventListener("click", () => { state.jobsFilter = "photos"; go("videos"); });
    initSources();
    initMask();
    initMotion();
  }

  function render(screen) {
    if (screen === "video-gen") { renderMotion(); return; }
    avatarRefs.relabel();
    renderOptions();
    renderMode();
    renderRecent();
  }

  return { init, render, updateCta, renderRecent, editResult, openAvatar, initReferences, orderLabel };
})();
