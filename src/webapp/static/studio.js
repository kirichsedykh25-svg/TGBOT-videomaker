"use strict";

// Only the file selected with + is uploaded immediately. The prompt, example
// and mask are submitted together, once, on explicit confirmation.
const studio = (() => {
  const ratios = [
    ["auto", ""], ["1024x1024", "1:1"], ["1024x1536", "2:3"], ["1536x1024", "3:2"],
    ["864x1536", "9:16"], ["1536x864", "16:9"],
  ];
  const imagePath = name => "/static/img/studio/" + name + ".webp";
  let mode = "gallery", category = "all", example = null, size = "auto";
  let selecting = false, submitting = false, readingPhoto = false;
  let motionMode = "text", camera = "still";
  const source = { photo: null, motion: null };
  const strokes = [];
  let avatarRefs;
  let avatarMode = "avatar", avatarShape = "rounded";
  const briefs = { replace: "", infographic: "", banner: "" };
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

  function renderGallery() {
    const feed = $("#photo-examples");
    const items = (state.boot.photo_examples || []).filter(item => category === "all" || item.group === category);
    feed.replaceChildren(...items.map(({ id, title }, i) => {
      const tile = choice(id, [
        el("img", { alt: "", src: imagePath(id), loading: i < 6 ? "eager" : "lazy", decoding: "async" }),
        el("b", { text: title }), icon("plus", 18, "add"), icon("check", 18, "checked"),
      ]);
      tile.setAttribute("aria-label", tr("photo.sample") + ": " + title);
      return tile;
    }));
    markChoice(feed, example?.id);
  }

  function renderOptions() {
    $("#photo-filters").replaceChildren(...["all", "people", "nature", "city", "objects"].map(key =>
      choice(key, tr("photo.filter." + key))));
    markChoice($("#photo-filters"), category);
    $("#photo-ratios").replaceChildren(...ratios.map(([value, ratio]) =>
      el("option", { value, text: ratio || tr("photo.auto") })));
    $("#photo-ratios").value = size;
    if (example) example = state.boot.photo_examples?.find(item => item.id === example.id);
    renderGallery();
  }

  function renderMode() {
    const edit = !!source.photo;
    markChoice($("#photo-modes"), mode);
    $("#photo-modes").hidden = mode === "avatar";
    $("#avatar-panel").hidden = mode !== "avatar";
    $("#photo-workspace").hidden = mode === "avatar";
    if (mode === "avatar") { renderAvatar(); return; }
    $("#photo-ideas").hidden = mode !== "gallery" || selecting;
    $("#photo-library").hidden = mode !== "mine" || selecting;
    $("#photo-preview").hidden = !edit;
    $("#photo-editor").hidden = $("#photo-mask").hidden = !selecting;
    $("#photo-select").setAttribute("aria-expanded", String(selecting));
    $("#photo-tip").hidden = true;
    $("#photo-example").hidden = !example;
    if (example) {
      $("#photo-example img").src = imagePath(example.id);
      $("#photo-example span").textContent = example.title;
      $("#photo-example").title = tr("photo.sample") + ": " + example.title;
    }
    markChoice($("#photo-examples"), example?.id);
    $("#photo-pick").title = tr(edit ? "photo.replace" : "photo.pick");
    $("#photo-pick").setAttribute("aria-label", $("#photo-pick").title);
    $("#photo-prompt").placeholder = tr(example ? "photo.details" : edit ? "photo.edit_placeholder" : "photo.placeholder");
    updateMaskTools();
    updateCta();
  }

  function composedPrompt() {
    return $("#photo-prompt").value.trim() || (example ? tr(source.photo ? "photo.transfer" : "photo.similar") : "");
  }

  function updateCta() {
    const config = state.boot.photo;
    const cost = config?.cost || 0;
    const short = config?.enabled && cost > state.boot.user.balance;
    const teamNotice = state.boot.admin_media_notice ? tr("photo.team") : "";
    if (mode === "avatar") {
      const prompt = $("#avatar-prompt");
      const action = avatarMode === "avatar" ? "avatar.go" : "avatar." + avatarMode + ".go";
      $("#avatar-go").disabled = !config?.enabled || submitting || !avatarRefs.ready() ||
        (prompt.required && !prompt.value.trim());
      $("#avatar-go").textContent = orderLabel(short ? "cta.topup" : action, submitting);
      $("#avatar-notice").textContent = config?.enabled
        ? [tr("ref.notice"), teamNotice].filter(Boolean).join(". ") : tr("ref.offline");
      return;
    }
    const length = Array.from(composedPrompt()).length;
    $("#photo-count").hidden = length < 3600;
    $("#photo-count").textContent = length + "/4000";
    $("#photo-clear").hidden = !$("#photo-prompt").value;
    const fileError = !!$("#photo-file-error").textContent;
    $("#photo-dismiss").hidden = !fileError || !!source.photo?.failed;
    $("#photo-dismiss").textContent = tr(source.photo ? "photo.keep" : "photo.skip");
    const notice = $("#photo-notice");
    notice.textContent = !config?.enabled ? tr("photo.offline") : length > 4000 ? tr("photo.too_long") : teamNotice;
    notice.hidden = !notice.textContent;
    $("#photo-go").disabled = !config?.enabled || submitting || readingPhoto || fileError || !!drawing ||
      (!short && (!length || length > 4000 || (source.photo && !source.photo.key)));
    const action = source.photo ? "photo.change" : "photo.create";
    $("#photo-action").textContent = tr(submitting ? "photo.busy" : short ? "cta.topup" : action);
    $("#photo-price").textContent = config?.enabled && !submitting ? cost ? tokensText(cost) : tr("ref.free") : "";
  }

  function transfer(message, percent, failed = false) {
    $("#photo-transfer").hidden = !message;
    $("#photo-status").textContent = message;
    $("#photo-retry").hidden = !failed;
    const bar = $("#photo-progress");
    bar.hidden = failed;
    if (percent == null) bar.removeAttribute("value");
    else bar.value = percent;
  }

  function uploadFile(picture, onProgress) {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      picture.xhr = xhr;
      xhr.open("POST", "/api/edit-media");
      xhr.setRequestHeader("Authorization", "tma " + (initData || ""));
      xhr.responseType = "json";
      xhr.timeout = 90000;
      xhr.upload.onprogress = e => {
        if (!e.lengthComputable || !e.total) return;
        const n = Math.floor(e.loaded / e.total * 100);
        if (n === 100) onProgress(tr("photo.saving"));
        else onProgress(tr("photo.uploading", { n }), n);
      };
      xhr.onerror = xhr.ontimeout = xhr.onabort = () => reject({ status: 0 });
      xhr.onload = () => {
        if (xhr.status === 200 && xhr.response?.key) resolve(xhr.response.key);
        else reject({ status: xhr.status, data: xhr.response });
      };
      xhr.send(picture.file);
    });
  }

  async function uploadSource(picture) {
    picture.failed = false;
    $("#photo-file-error").textContent = "";
    transfer(tr("photo.uploading", { n: 0 }));
    updateCta();
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const key = await uploadFile(picture, (message, n) => {
          if (picture === source.photo && !readingPhoto) transfer(message, n);
        });
        if (picture !== source.photo) return;
        picture.key = key;
        transfer(tr("photo.uploaded"), 100);
        break;
      } catch (e) {
        if (picture !== source.photo) return;
        if (!attempt && [0, 408, 499, 500, 502, 503, 504].includes(e.status)) {
          transfer(tr("photo.retrying"));
          await new Promise(done => setTimeout(done, 650));
          if (picture !== source.photo) return;
          continue;
        }
        picture.failed = true;
        transfer(e.data?.error || tr("photo.upload_failed"), null, true);
      } finally {
        picture.xhr = null;
      }
    }
    updateCta();
  }

  async function submit() {
    const avatar = mode === "avatar";
    if (submitting || $(avatar ? "#avatar-go" : "#photo-go").disabled) return;
    if (state.boot.photo.cost > state.boot.user.balance) { go("tariffs"); return; }
    const picture = avatar ? null : source.photo;
    const body = avatar ? { mode: avatarMode } : { mode: picture ? "edit" : "generate", prompt: composedPrompt(), size,
      quality: "auto", output_format: "png", background: "auto" };
    if (avatar) {
      const brief = $("#avatar-prompt").value.trim();
      if (avatarMode === "avatar") body.shape = avatarShape;
      else if (brief) body.prompt = brief;
    }
    if (!avatar && example) body.reference = example.id;
    if (picture && strokes.length) body.strokes = strokes;
    submitting = true;
    const error = $(avatar ? "#avatar-error" : "#photo-error");
    error.textContent = "";
    const controls = $(avatar ? "#avatar-panel" : "#photo-workspace");
    controls.inert = true;
    $("#photo-modes").inert = true;
    updateCta();
    try {
      if (avatar) await avatarRefs.upload(body);
      if (picture) body.photo_key = picture.key;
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
      if (e.status === 410 && picture) {
        picture.key = null;
        void uploadSource(picture);
      }
      const message = e.data?.error || tr("photo.failed");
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
    const roles = prefix === "avatar" ? ["subject", "template", "style"] : ["subject", "style"];
    const fields = roles.map(role => {
      const id = prefix + "-" + role;
      const required = prefix === "scene" || role !== "style";
      const label = role === "style" && prefix === "avatar" ? "ref.style" : prefix + "." + role;
      const hint = role === "subject" ? prefix + ".hint" : label === "ref.style" ? "ref.hint" : label + "_hint";
      const preview = el("img", { id: id + "-preview", alt: "", hidden: true });
      const input = el("input", { type: "file", id: id + "-input", hidden: true, accept: "image/jpeg,image/png,image/webp" });
      const add = icon("plus", 23);
      const pick = el("button", { type: "button", class: "ref-pick", "aria-describedby": id + "-hint", onclick: () => input.click() }, [
        el("span", { class: "ref-image" }, [add, preview]),
        el("span", {}, [el("b", { "data-i18n": label }), el("small", { id: id + "-hint", "data-i18n": hint })]),
      ]);
      const remove = el("button", { type: "button", id: id + "-remove", class: "ref-remove", hidden: true }, icon("close", 18));
      const error = el("p", { class: "lab-warning", role: "alert" });
      const meter = el("progress", { max: 100, hidden: true, "aria-labelledby": id + "-hint" });
      const field = el("div", { class: "ref-field" }, [input, pick, remove, meter, error]);
      ($("#" + id + "-slot") || container).append(field);
      let revision = 0, reading = false, file = null;
      function relabel() {
        if (prefix === "avatar") {
          if (role === "template") field.hidden = avatarMode !== "replace";
          if (role === "style") field.hidden = avatarMode === "replace";
        }
        pick.setAttribute("aria-label", tr(file ? "photo.replace" : "photo.pick") + ": " + tr(label));
        remove.setAttribute("aria-label", tr("photo.remove") + ": " + tr(label));
        pick.querySelector("small").textContent = tr(file ? "photo.replace" : hint);
        pick.querySelector("b").textContent = tr(label);
      }
      function set(next, url) {
        if (preview.src) URL.revokeObjectURL(preview.src);
        if (url) preview.src = url;
        else preview.removeAttribute("src");
        if (prefix === "avatar") {
          if (role === "subject") $(".avatar-after").src = url || imagePath("avatar");
          if (role === "template") $(".avatar-before").src = url || imagePath("portrait");
          $("#avatar-error").textContent = "";
        }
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
      async function upload(body) {
        if (field.hidden || !file) return;
        const status = pick.querySelector("small");
        meter.hidden = false;
        meter.removeAttribute("value");
        status.textContent = tr("photo.uploading", { n: 0 });
        try {
          // Materialize file-backed data before XHR (some WebViews invalidate
          // the file handle when the native picker is dismissed).
          const blob = new Blob([await file.arrayBuffer()], { type: file.type });
          body[role + "_key"] = await uploadFile({ file: blob }, (message, n) => {
            status.textContent = message;
            if (n == null) meter.removeAttribute("value");
            else meter.value = n;
          });
        } finally {
          meter.hidden = true;
          relabel();
        }
      }
      return {
        relabel, ready: () => field.hidden || (!reading && (!required || (!!file && !error.textContent))), upload,
        show: roles => { field.hidden = !roles.includes(role); },
        replace(picture) { revision++; set(picture.file, picture.url); },
      };
    });
    return {
      ready: () => fields.every(field => field.ready()),
      relabel: () => fields.forEach(field => field.relabel()),
      show: roles => fields.forEach(field => field.show(roles)),
      setSubject: picture => fields[0].replace(picture),
      async upload(body) {
        for (const field of fields) await field.upload(body);
      },
    };
  }

  function setSource(kind, picture) {
    if (source[kind]) {
      source[kind].xhr?.abort();
      URL.revokeObjectURL(source[kind].url);
    }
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
      $("#photo-thumb").src = image.src = picture.url;
      const k = Math.min(1, 1400 / Math.max(picture.width, picture.height));
      const mask = $("#photo-mask");
      mask.width = Math.max(1, Math.round(picture.width * k));
      mask.height = Math.max(1, Math.round(picture.height * k));
      void uploadSource(picture);
    } else {
      image.removeAttribute("src");
      $("#photo-thumb").removeAttribute("src");
      transfer("");
    }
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
        if (kind === "photo") { readingPhoto = true; transfer(tr("photo.reading")); updateCta(); }
        try {
          const picture = await readPicture(file);
          if (request === revision) setSource(kind, picture);
          else URL.revokeObjectURL(picture.url);
        } catch (e) {
          if (request === revision) {
            $("#" + kind + "-file-error").textContent = e.message;
            if (kind === "photo") {
              readingPhoto = false;
              if (source.photo?.failed) transfer(tr("photo.upload_failed"), null, true);
              else if (source.photo?.key) transfer(tr("photo.uploaded"), 100);
              else transfer(source.photo ? tr("photo.saving") : "");
              updateCta();
            }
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
    $("#photo-retry").addEventListener("click", () => {
      if (source.photo?.failed && !readingPhoto) void uploadSource(source.photo);
    });
  }

  function updateMaskTools() {
    $("#photo-select span").textContent = tr(strokes.length ? "photo.brush" : "photo.mine");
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
    $("#photo-empty").hidden = !!results.length;
    $("#photo-recent").replaceChildren(...results.map(job =>
      el("button", { type: "button", "aria-label": jobTitle(job) + " · " + jobSub(job),
        onclick: () => openPlayer(job) }, jobThumb(job))));
  }

  async function editResult(job, button, asAvatar = false) {
    if (submitting || button.disabled) return;
    button.disabled = true;
    try {
      const current = state.jobs.find(j => j.id === job.id);
      if (!current || !playable(current)) throw new Error();
      const response = await fetch(current.image_url, { mode: "same-origin" });
      if (!response.ok) throw new Error();
      const picture = await readPicture(await response.blob());
      if (!button.isConnected) { URL.revokeObjectURL(picture.url); return; }
      if (asAvatar) {
        avatarRefs.setSubject(picture);
        openAvatar({ mode: "infographic" });
        return;
      }
      mode = "gallery";
      example = null;
      $("#photo-prompt").value = "";
      resizePrompt();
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

  function renderAvatar() {
    const portrait = avatarMode === "avatar";
    const panel = $("#avatar-panel");
    panel.dataset.mode = avatarMode;
    panel.dataset.shape = avatarShape;
    markChoice($("#avatar-modes"), avatarMode);
    markChoice($("#avatar-shapes"), avatarShape);
    const key = portrait ? "avatar" : "avatar." + avatarMode;
    $("#avatar-title").textContent = tr(portrait ? "avatar.title" : avatarTitles[avatarMode]);
    $("#avatar-description").textContent = tr(portrait && avatarShape === "square" ? "avatar.full" : key + ".look");
    const sizes = { avatar: "1024 × 1024", infographic: "1024 × 1536", banner: "1536 × 864", replace: tr("avatar.replace.size") };
    $("#avatar-size").textContent = sizes[avatarMode] + " · PNG";
    $("#avatar-crop").hidden = !portrait;
    $("#avatar-brief").hidden = portrait;
    const prompt = $("#avatar-prompt");
    prompt.required = avatarMode === "infographic" || avatarMode === "banner";
    if (!portrait) {
      $("#avatar-brief label").textContent = tr(key + ".prompt");
      prompt.placeholder = tr(key + ".example");
      prompt.value = briefs[avatarMode];
    }
    avatarRefs.relabel();
    updateCta();
  }

  function openAvatar(draft = {}) {
    if (submitting) return;
    mode = "avatar";
    avatarMode = draft.mode || avatarMode;
    if (draft.shape) avatarShape = draft.shape;
    if (avatarMode !== "avatar" && draft.prompt != null) briefs[avatarMode] = draft.prompt;
    $("#avatar-error").textContent = "";
    haptic();
    go("photo");
  }

  function resizePrompt() {
    const field = $("#photo-prompt");
    field.style.height = "auto";
    field.style.height = field.scrollHeight + "px";
  }

  function syncHeight() {
    const viewport = window.visualViewport;
    if (!viewport || viewport.scale !== 1) return;
    $("#photo-workspace").parentElement.style.setProperty("--photo-height", viewport.height + "px");
  }

  function init() {
    window.visualViewport?.addEventListener("resize", syncHeight, { passive: true });
    avatarRefs = initReferences("avatar", updateCta);
    $("#avatar-entry").addEventListener("click", () => openAvatar());
    select("#avatar-modes", value => {
      avatarMode = value;
      $("#avatar-error").textContent = "";
      renderAvatar();
    });
    select("#avatar-shapes", value => {
      avatarShape = value;
      renderAvatar();
    });
    $("#avatar-prompt").addEventListener("input", event => {
      briefs[avatarMode] = event.target.value;
      $("#avatar-error").textContent = "";
      updateCta();
    });
    $('.hero[data-nav="photo"]').addEventListener("click", () => {
      if (!submitting && mode === "avatar") mode = "gallery";
    });
    $("#avatar-go").addEventListener("click", submit);
    select("#photo-modes", value => {
      mode = value;
      selecting = false;
      $("#photo-error").textContent = "";
      renderMode();
      resizePrompt();
    });
    select("#photo-filters", value => {
      category = value;
      renderGallery();
      $("#photo-feed").scrollTop = 0;
    });
    function chooseExample(value) {
      example = example?.id === value ? null : state.boot.photo_examples.find(item => item.id === value);
      $("#photo-error").textContent = "";
      renderMode();
    }
    select("#photo-examples", chooseExample);
    $("#photo-unlink").addEventListener("click", () => chooseExample(null));
    $("#photo-ratios").addEventListener("change", e => { size = e.target.value; });
    function toggleEditor() {
      selecting = !selecting;
      renderMode();
      $("#photo-feed").scrollTop = 0;
    }
    $("#photo-select").addEventListener("click", toggleEditor);
    $("#photo-done").addEventListener("click", toggleEditor);
    $("#photo-prompt").addEventListener("input", () => {
      resizePrompt();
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
    syncHeight();
    renderOptions();
    renderMode();
    renderRecent();
    resizePrompt();
  }

  return { init, render, updateCta, renderRecent, editResult, openAvatar, initReferences, orderLabel };
})();
