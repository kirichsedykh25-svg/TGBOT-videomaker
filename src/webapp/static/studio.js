"use strict";

// Studio drafts live only in this WebView. Upload a source only on explicit
// photo submission; the motion draft never uses the API.
const studio = (() => {
  const ratios = [
    ["auto", ""], ["1024x1024", "1:1"], ["1024x1536", "2:3"], ["1536x1024", "3:2"],
    ["864x1536", "9:16"], ["1536x864", "16:9"],
  ];
  const styles = ["plain", "analog", "film", "warm", "rose"];
  const examples = ["portrait", "product", "night"];
  const imagePath = name => "/static/img/studio/" + name + ".webp";
  const drafts = { generate: "", edit: "" };
  let mode = "generate", style = "plain", size = "auto", submitting = false;
  let motionMode = "text", camera = "still";
  const source = { photo: null, motion: null };
  let readingPhoto = false;
  const strokes = [];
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
    $("#photo-examples").replaceChildren(...examples.map(name =>
      choice(name, [el("img", { alt: "", src: imagePath(name) }),
        el("b", { text: tr("photo." + name) }), icon("arrow", 16)])));
    markChoice($("#photo-examples"), examples.find(name => tr("photo.idea." + name) === drafts.generate));
    $("#photo-styles").replaceChildren(...styles.map(name =>
      choice(name, [
        el("span", { class: "lab-swatch" }, [
          name === "plain" ? icon("spark", 22) : el("img", { alt: "", src: imagePath(name === "analog" ? "outdoor" : name) }),
          icon("check", 15, "lab-check"),
        ]), tr("photo." + name),
      ])));
    markChoice($("#photo-styles"), style);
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
    const edit = mode === "edit";
    markChoice($("#photo-modes"), mode);
    $("#photo-ideas").hidden = edit;
    $("#photo-source").hidden = !edit;
    $("#photo-pick").hidden = !!source.photo;
    $("#photo-preview").hidden = !source.photo;
    $("#photo-prompt-label").textContent = tr(edit ? "photo.change" : "photo.prompt");
    $("#photo-prompt").placeholder = tr(edit ? "photo.edit_placeholder" : "photo.placeholder");
    $("#photo-prompt").value = drafts[mode];
    updateMaskTools();
    updateCta();
  }

  function composedPrompt() {
    const text = drafts[mode].trim();
    return text && style !== "plain" ? text + "\n\n" + tr("photo.style." + style) : text;
  }

  function updateCta() {
    const config = state.boot.photo;
    const cost = config?.cost || 0;
    const short = config?.enabled && cost > state.boot.user.balance;
    const prompt = composedPrompt();
    const length = Array.from(prompt).length;
    const over = length > 4000;
    $("#photo-count").textContent = length + " / 4000";
    $("#photo-count").classList.toggle("is-over", over);
    $("#photo-clear").hidden = !drafts[mode];
    $("#photo-notice").textContent = tr(!config?.enabled ? "photo.offline" : over ? "photo.too_long" : "photo.notice");
    $("#photo-go").disabled = !config?.enabled || submitting || !!drawing || (!short &&
      (!prompt || over || (mode === "edit" && (!source.photo || readingPhoto))));
    $("#photo-action").textContent = tr(submitting ? "photo.busy" : short ? "cta.topup"
      : mode === "edit" ? "photo.apply" : "photo.go");
    $("#photo-price").textContent = config?.enabled ? tokensText(cost) : "";
  }

  function syncFormat() {
    const jpeg = $("#photo-format").value === "jpeg";
    const transparent = $("#photo-bg").value === "transparent";
    $('#photo-bg option[value="transparent"]').disabled = jpeg;
    $('#photo-format option[value="jpeg"]').disabled = transparent;
    $("#photo-alpha").hidden = !jpeg;
  }

  async function submit() {
    if (submitting || $("#photo-go").disabled) return;
    if (state.boot.photo.cost > state.boot.user.balance) { go("tariffs"); return; }
    const body = { mode, prompt: composedPrompt(), size, quality: $("#photo-quality").value,
      output_format: $("#photo-format").value, background: $("#photo-bg").value };
    submitting = true;
    $("#photo-error").textContent = "";
    const controls = $('[data-screen="photo"] .lab-grid');
    controls.inert = true;
    $("#photo-modes").inert = true;
    updateCta();
    try {
      if (mode === "edit") {
        if (strokes.length) body.strokes = strokes;
        const upload = await api("/api/edit-media", { method: "POST", raw: true, body: source.photo.file });
        body.photo_key = upload.key;
      }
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
      $("#photo-error").textContent = e.data?.error || tr("photo.failed");
      if (e.status === 402 && state.screen === "photo") {
        go("tariffs");
        refreshBoot().catch(() => {});
      }
    } finally {
      submitting = false;
      controls.inert = false;
      $("#photo-modes").inert = false;
      updateCta();
    }
  }

  // Use the full, oriented photo for the preview. Mask points are fractions of
  // that photo (not the surrounding stage), so resize and rotation stay aligned.
  async function readPicture(file) {
    if (!file?.size || file.size > 8 * 1024 ** 2 || !["image/jpeg", "image/webp", "image/png"].includes(file.type))
      throw new Error(tr("photo.bad_file"));
    const url = URL.createObjectURL(file);
    const image = new Image();
    try {
      image.src = url;
      await image.decode();
      const { naturalWidth: width, naturalHeight: height } = image;
      if (!width || !height || width * height > 40000000) throw new Error();
      return { file, url, width, height };
    } catch (_) {
      URL.revokeObjectURL(url);
      throw new Error(tr("photo.bad_file"));
    }
  }

  function setSource(kind, picture) {
    if (source[kind]) URL.revokeObjectURL(source[kind].url);
    source[kind] = picture;
    $("#" + kind + "-file-error").textContent = "";
    if (kind === "motion") { renderMotionFrame(); return; }
    readingPhoto = false;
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
        input.value = "";
        const request = ++revision;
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
        }
      });
    }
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
      mode = "edit";
      drafts.edit = "";
      style = "plain";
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

  function init() {
    select("#photo-modes", value => { mode = value; renderMode(); });
    select("#photo-examples", name => {
      drafts.generate = tr("photo.idea." + name);
      $("#photo-prompt").value = drafts.generate;
      updateCta();
    });
    select("#photo-styles", value => { style = value; updateCta(); });
    select("#photo-ratios", value => { size = value; });
    $("#photo-prompt").addEventListener("input", event => {
      drafts[mode] = event.target.value;
      $("#photo-error").textContent = "";
      markChoice($("#photo-examples"), "");
      updateCta();
    });
    $("#photo-clear").addEventListener("click", () => {
      $("#photo-prompt").value = "";
      $("#photo-prompt").dispatchEvent(new Event("input"));
      $("#photo-prompt").focus();
    });
    $("#photo-format").addEventListener("change", syncFormat);
    $("#photo-bg").addEventListener("change", syncFormat);
    $("#photo-go").addEventListener("click", submit);
    $("#photo-all").addEventListener("click", () => { state.jobsFilter = "photos"; go("videos"); });
    initSources();
    initMask();
    initMotion();
  }

  function render(screen) {
    if (screen === "video-gen") { renderMotion(); return; }
    renderOptions();
    renderMode();
    syncFormat();
    renderRecent();
  }

  return { init, render, updateCta, renderRecent, editResult };
})();
