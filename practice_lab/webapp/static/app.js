// Practice Lab local app - vanilla JS enhancements only. Every form works
// without JavaScript; these are conveniences layered on top.

// ---- clipboard copy buttons -----------------------------------------------
document.addEventListener("click", async (ev) => {
  const btn = ev.target.closest("[data-copy]");
  if (!btn) return;
  ev.preventDefault();
  try {
    await navigator.clipboard.writeText(btn.getAttribute("data-copy"));
    const original = btn.textContent;
    btn.textContent = "Copied";
    setTimeout(() => (btn.textContent = original), 1200);
  } catch {
    btn.textContent = "Copy failed - select the text manually";
  }
});

// ---- confirmation for destructive-looking actions -------------------------
document.addEventListener("submit", (ev) => {
  const form = ev.target.closest("form[data-confirm]");
  if (form && !window.confirm(form.getAttribute("data-confirm"))) {
    ev.preventDefault();
    return;
  }
  // ---- double-submit guard (server has idempotency; this is extra) ----
  const single = ev.target.closest("form[data-single-submit]");
  if (single) {
    const btns = single.querySelectorAll("button[type=submit]");
    setTimeout(() => btns.forEach((b) => (b.disabled = true)), 0);
  }
});

// ---- attachments: drag & drop + selected-file list ------------------------
const fileInput = document.getElementById("attachments");
if (fileInput) {
  const label = fileInput.closest("label");
  const list = document.getElementById("file-list");
  const show = () => {
    if (list) list.textContent = [...fileInput.files].map((f) => f.name).join(", ");
  };
  fileInput.addEventListener("change", show);
  ["dragover", "dragenter"].forEach((t) =>
    label.addEventListener(t, (e) => { e.preventDefault(); label.style.outline = "2px dashed #64748b"; }));
  ["dragleave", "drop"].forEach(() =>
    label.addEventListener("drop", () => (label.style.outline = "")));
  label.addEventListener("drop", (e) => {
    e.preventDefault();
    label.style.outline = "";
    fileInput.files = e.dataTransfer.files;
    show();
  });
}

// ---- live elapsed time on the session page --------------------------------
const elapsedEl = document.getElementById("elapsed");
if (elapsedEl && elapsedEl.dataset.started) {
  const started = new Date(elapsedEl.dataset.started);
  const tick = () => {
    const mins = Math.max(1, Math.round((Date.now() - started.getTime()) / 60000));
    elapsedEl.textContent = mins + "m";
  };
  tick();
  setInterval(tick, 15000);
}

// ---- finish form: draft persistence + confidence suggestion ---------------
const finishForm = document.getElementById("finish-form");
if (finishForm) {
  const key = finishForm.dataset.draftKey;
  const fields = ["mistake", "lesson", "notes"];
  try {
    const draft = JSON.parse(localStorage.getItem(key) || "{}");
    fields.forEach((f) => {
      const el = document.getElementById(f);
      if (el && draft[f]) el.value = draft[f];
    });
  } catch {}
  finishForm.addEventListener("input", () => {
    const draft = {};
    fields.forEach((f) => {
      const el = document.getElementById(f);
      if (el && el.value) draft[f] = el.value;
    });
    try { localStorage.setItem(key, JSON.stringify(draft)); } catch {}
  });
  // Suggest confidence from the chosen rating (overridable), and encourage a
  // mistake sentence for again/hard.
  finishForm.addEventListener("change", (ev) => {
    const radio = ev.target.closest('input[name="rating"]');
    if (!radio) return;
    const conf = document.getElementById("confidence");
    if (conf && !conf.dataset.userSet) conf.value = radio.dataset.confidence;
    const encourage = document.getElementById("encourage");
    const section = document.getElementById("mistakes-section");
    if (encourage && section) {
      const rough = radio.value === "again" || radio.value === "hard";
      encourage.hidden = !rough;
      if (rough) section.open = true;
    }
  });
  const conf = document.getElementById("confidence");
  if (conf) conf.addEventListener("change", () => (conf.dataset.userSet = "1"));
}

// ---- keyboard shortcuts (never while typing) ------------------------------
document.addEventListener("keydown", (ev) => {
  const t = ev.target;
  if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" ||
            t.tagName === "SELECT" || t.isContentEditable)) return;
  if (ev.ctrlKey || ev.metaKey || ev.altKey) return;
  if (ev.key === "/") {
    const box = document.getElementById("search-box");
    if (box) { ev.preventDefault(); box.focus(); }
  } else if (ev.key === "n") {
    const add = document.getElementById("nav-add");
    if (add) window.location.href = add.getAttribute("href");
  } else if (ev.key === "p") {
    const form = document.getElementById("practice-now-form");
    if (form) form.submit();
  }
});
