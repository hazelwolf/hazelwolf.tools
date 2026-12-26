// Studio front end. Plain JS, no build step. Talks to the Rust side through Tauri's invoke and the "job" event.
"use strict";

const T = window.__TAURI__;
const invoke = (cmd, args) => T.core.invoke(cmd, args);
const log = (level, ...parts) => invoke("ui_log", { level, message: parts.map(String).join(" ") }).catch(() => {});
window.addEventListener("error", (e) => log("error", e.message, e.filename + ":" + e.lineno));
window.addEventListener("unhandledrejection", (e) => log("error", "unhandled:", e.reason));
const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else if (k === "html") n.innerHTML = v;
    else if (v !== undefined && v !== null && v !== false) n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined) n.append(kid.nodeType ? kid : String(kid));
  return n;
};

const UNSORTED = "Unsorted";
const ASPECTS = [["1:1", 1, 1], ["4:3", 4, 3], ["3:4", 3, 4], ["3:2", 3, 2], ["2:3", 2, 3], ["16:9", 16, 9], ["9:16", 9, 16], ["21:9", 21, 9]];
const RESOLUTIONS = [["0.5 MP", 0.5], ["1 MP", 1], ["1.5 MP", 1.5], ["2 MP", 2]];
const HIDDEN = new Set(["prompt", "size.batch_size"]);
const PRIMARY_INPUTS = ["steps", "cfg", "sampler_name", "scheduler"];

const state = {
  view: { kind: "all" }, // all | favorites | project(name)
  projects: [],
  generations: [], // current view
  allCount: 0,
  favCount: 0,
  workflows: [],
  wf: null, // current workflow summary
  values: {}, // param name -> value for the current workflow
  seedLocked: false,
  count: 1,
  resolution: 1,
  target: UNSORTED,
  jobs: new Map(), // job_id -> {state, seconds, position, error, workflow, params, prompt_id, project}
  early: new Map(), // job_id -> latest event that arrived before generate() returned its ticket
  selected: new Set(),
  lastClicked: null, // id of the last clicked tile, the anchor for shift-click ranges
  lightbox: null, // last position in visible(); fallback when the open image is gone
  lightboxId: null, // id of the open image
  search: "",
};

// ---------------------------------------------------------------- persistence
const store = {
  get(key, fallback) {
    try { const v = localStorage.getItem("studio." + key); return v === null ? fallback : JSON.parse(v); } catch { return fallback; }
  },
  set(key, value) { try { localStorage.setItem("studio." + key, JSON.stringify(value)); } catch { /* ignore */ } },
};

// ---------------------------------------------------------------- toast
let toastTimer = null;
function toast(text, { action, onAction, error = false, ms = 4000 } = {}) {
  const t = $("toast");
  $("toast-text").textContent = text;
  const btn = $("toast-action");
  btn.classList.toggle("hidden", !action);
  btn.textContent = action || "";
  btn.onclick = () => { t.classList.add("hidden"); onAction && onAction(); };
  t.classList.toggle("error", error);
  t.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.add("hidden"), ms);
}
const fail = (e) => toast(String(e), { error: true, ms: 7000 });

// ---------------------------------------------------------------- helpers
const imgUrl = (g) => T.core.convertFileSrc(g.url_path, "studio");
const prettyName = (name) => name.replace(/(\d)_(\d)/g, "$1.$2").replace(/_/g, " ").replace(/\b(\w)/g, (m) => m.toUpperCase()).replace(/Nvfp4/i, "NVFP4");
const catalogWorkflows = () => (state.catalog ? state.catalog.sections.flatMap((sec) => sec.workflows) : []);
const taskOf = (id) => catalogWorkflows().find((w) => w.id === id);
const modelInfo = (file) => {
  for (const w of catalogWorkflows()) { const m = w.models.find((x) => x.file === file); if (m) return m; }
  return null;
};
const modelName = (file) => (modelInfo(file) || {}).name || prettyName(file);
// The menu workflow an image belongs to: saved with it, or found from the model file for older images.
const taskForGen = (g) => g.task || (catalogWorkflows().find((w) => w.models.some((m) => m.file === g.workflow)) || {}).id || "";
const paramByName = (name) => state.wf && state.wf.params.find((p) => p.name === name);
const paramsByInput = (input) => (state.wf ? state.wf.params.filter((p) => p.input === input) : []);
const isSeed = (p) => p.input === "seed" || p.input === "noise_seed";

function specOf(p) {
  // object_info input spec -> {choices, min, max, step, tooltip}
  const s = p.spec;
  if (!Array.isArray(s)) return {};
  const [type, opts = {}] = s;
  const out = { min: opts.min, max: opts.max, step: opts.step, tooltip: opts.tooltip };
  if (Array.isArray(type)) out.choices = type;
  else if (type === "COMBO" && Array.isArray(opts.options)) out.choices = opts.options;
  return out;
}

function ratioOf(label) {
  const m = /^(\d+(?:\.\d+)?)\s*:\s*(\d+(?:\.\d+)?)/.exec(label);
  return m ? [Number(m[1]), Number(m[2])] : null;
}

function dimsFor(rw, rh, mp, multiple = 16) {
  const px = mp * 1024 * 1024;
  const w = Math.sqrt((px * rw) / rh);
  const round = (v) => Math.max(multiple, Math.round(v / multiple) * multiple);
  return [round(w), round((w * rh) / rw)];
}

// ---------------------------------------------------------------- data loading
async function loadProjects() {
  state.projects = await invoke("list_projects");
  if (!state.projects.some((p) => p.name === state.target)) state.target = UNSORTED;
  renderProjects();
  renderTargets();
}

async function loadGenerations() {
  const all = await invoke("list_generations", { project: null });
  state.allCount = all.length;
  state.favCount = all.filter((g) => g.favorite).length;
  const v = state.view;
  state.generations =
    v.kind === "all" ? all
    : v.kind === "favorites" ? all.filter((g) => g.favorite)
    : v.kind === "workflow" ? all.filter((g) => taskForGen(g) === v.id)
    : all.filter((g) => g.project === v.name);
  for (const id of [...state.selected]) if (!state.generations.some((g) => g.id === id)) state.selected.delete(id);
  $("count-all").textContent = state.allCount || "";
  $("count-fav").textContent = state.favCount || "";
  renderGallery();
}

async function refresh() {
  await loadProjects();
  await loadGenerations();
}

async function loadWorkflows() {
  try {
    [state.catalog, state.workflows] = await Promise.all([invoke("get_catalog"), invoke("list_workflows")]);
  } catch (e) {
    fail(e);
    state.catalog = { sections: [] };
    state.workflows = [];
  }
  $("section-name").textContent = (state.catalog.sections[0] || {}).name || "Creative";
  const ready = catalogWorkflows().filter((w) => w.available);
  const saved = taskOf(store.get("task", ""));
  const pick = saved && saved.available ? saved : ready[0];
  if (pick) selectTask(pick.id);
  renderMenu();
}

// ---------------------------------------------------------------- sidebar
function setView(view) {
  state.view = view;
  state.selected.clear();
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", view.kind === b.dataset.view));
  if (view.kind === "workflow" && view.id !== state.task) selectTask(view.id);
  const title = view.kind === "all" ? "All generations" : view.kind === "favorites" ? "Favorites" : view.kind === "workflow" ? (taskOf(view.id) || {}).name : view.name;
  $("view-title").textContent = title;
  if (view.kind === "project" && view.name !== state.target) {
    state.target = view.name;
    renderTargets();
  }
  renderProjects();
  renderMenu();
  loadGenerations().catch(fail);
}

let openMenu = null;
function closeMenu() { if (openMenu) { openMenu.remove(); openMenu = null; } }

function projectMenu(p, x, y) {
  closeMenu();
  const items = [el("button", { onclick: () => { closeMenu(); invoke("open_folder", { project: p.name }).catch(fail); } }, "Open folder")];
  if (p.name !== UNSORTED) {
    items.push(el("button", { onclick: () => { closeMenu(); renameProject(p); } }, "Rename"));
    items.push(el("button", { class: "danger", onclick: () => { closeMenu(); deleteProject(p); } }, p.count ? "Delete (must be empty)" : "Delete"));
  }
  openMenu = el("div", { class: "project-menu", style: `left:${x}px;top:${y}px` }, items);
  document.body.append(openMenu);
}

function renameProject(p) {
  const row = document.querySelector(`.project[data-name="${CSS.escape(p.name)}"]`);
  if (!row) return;
  const input = el("input", { value: p.name, maxlength: 80, style: "width:100%" });
  row.replaceWith(input);
  input.focus();
  input.select();
  let done = false;
  const finish = async (commit) => {
    if (done) return;
    done = true;
    const to = input.value.trim();
    if (commit && to && to !== p.name) {
      try {
        await invoke("rename_project", { from: p.name, to });
        if (state.view.kind === "project" && state.view.name === p.name) state.view = { kind: "project", name: to };
        if (state.target === p.name) state.target = to;
        $("view-title").textContent = state.view.name || $("view-title").textContent;
      } catch (e) { fail(e); }
    }
    refresh().catch(fail);
  };
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") finish(true); if (e.key === "Escape") finish(false); });
  input.addEventListener("blur", () => finish(true));
}

async function deleteProject(p) {
  try {
    await invoke("delete_project", { name: p.name });
    if (state.view.kind === "project" && state.view.name === p.name) setView({ kind: "all" });
    toast(`Deleted project “${p.name}”`);
    await refresh();
  } catch (e) { fail(e); }
}

function renderProjects() {
  const box = $("projects");
  box.replaceChildren();
  for (const p of state.projects) {
    const active = state.view.kind === "project" && state.view.name === p.name;
    const row = el(
      "button",
      { class: "project" + (active ? " active" : ""), "data-name": p.name, title: p.name, onclick: () => setView({ kind: "project", name: p.name }) },
      el("span", { class: "folder" }, p.name === UNSORTED ? "◌" : "▣"),
      el("span", { class: "name" }, p.name),
      el("span", { class: "count" }, p.count || ""),
      el("span", {
        class: "menu icon-btn", title: "Project actions",
        onclick: (e) => { e.stopPropagation(); const r = e.currentTarget.getBoundingClientRect(); projectMenu(p, r.left, r.bottom + 4); },
      }, "⋯"),
    );
    row.addEventListener("contextmenu", (e) => { e.preventDefault(); projectMenu(p, e.clientX, e.clientY); });
    row.addEventListener("dragover", (e) => { e.preventDefault(); row.classList.add("drop"); });
    row.addEventListener("dragleave", () => row.classList.remove("drop"));
    row.addEventListener("drop", (e) => {
      e.preventDefault();
      row.classList.remove("drop");
      const ids = JSON.parse(e.dataTransfer.getData("text/plain") || "[]");
      if (ids.length) moveTo(ids, p.name);
    });
    box.append(row);
  }
}

function renderTargets() {
  const opts = (sel, selected, first) => {
    sel.replaceChildren(...(first ? [el("option", { value: "" }, first)] : []), ...state.projects.map((p) => el("option", { value: p.name, selected: p.name === selected }, p.name)));
  };
  opts($("target-project"), state.target);
  opts($("sel-move"), "", "Move to…");
  $("open-folder").classList.toggle("hidden", state.view.kind !== "project");
  updateComposerInfo();
}

// ---------------------------------------------------------------- gallery
function visible() {
  const q = state.search.trim().toLowerCase();
  return q ? state.generations.filter((g) => g.prompt.toLowerCase().includes(q) || g.workflow.includes(q)) : state.generations;
}

function pendingTiles() {
  const v = state.view;
  const out = [];
  for (const [id, job] of state.jobs) {
    if (v.kind === "favorites") continue;
    if (v.kind === "project" && v.name !== job.project) continue;
    if (v.kind === "workflow" && v.id !== job.task) continue;
    out.push([id, job]);
  }
  return out.reverse();
}

function pendingTile(id, job) {
  const [rw, rh] = job.aspect || [1, 1];
  const failed = job.state === "failed";
  const label = failed ? "Failed" : job.state === "queued" ? (job.position ? `Queued · #${job.position}` : "Queued") : job.state === "running" ? "Generating" : "Submitting";
  const body = el(
    "div", { class: "pending-body" },
    failed ? null : el("div", { class: "spinner" }),
    el("div", { class: "state" }, label),
    failed ? el("div", { class: "err" }, job.error || "unknown error") : el("div", {}, `${modelName(job.workflow)} · ${Math.round(job.seconds || 0)} s`),
    failed
      ? el("div", {},
          el("button", { class: "ghost", onclick: () => retry(id) }, "Retry"), " ",
          el("button", { class: "ghost", onclick: () => { state.jobs.delete(id); renderGallery(); } }, "Dismiss"))
      : job.prompt_id ? el("button", { class: "ghost", onclick: () => invoke("cancel_job", { promptId: job.prompt_id }).catch(fail) }, "Cancel") : null,
  );
  return el("div", { class: "tile pending" + (failed ? " failed" : ""), "data-job": id, style: `aspect-ratio:${rw}/${rh}` }, body);
}

function renderGallery() {
  const gal = $("gallery");
  const items = visible();
  const pend = pendingTiles();
  gal.replaceChildren(...pend.map(([id, job]) => pendingTile(id, job)), ...items.map((g, i) => tile(g, i)));
  $("empty").classList.toggle("hidden", items.length + pend.length > 0);
  $("view-sub").textContent = items.length ? `${items.length} image${items.length === 1 ? "" : "s"}` : "";
  gal.classList.toggle("selecting", state.selected.size > 0);
  renderSelectionBar();
}

function tile(g, index) {
  const selected = state.selected.has(g.id);
  const t = el(
    "div",
    { class: "tile" + (selected ? " selected" : ""), draggable: "true", "data-id": g.id, style: g.width && g.height ? `aspect-ratio:${g.width}/${g.height}` : "" },
    el("img", { src: imgUrl(g), loading: "lazy", alt: g.prompt, draggable: "false" }),
    el("div", { class: "overlay" }),
    el("div", { class: "check" }, selected ? "✓" : ""),
    el("button", { class: "fav" + (g.favorite ? " on" : ""), title: "Favorite", onclick: (e) => { e.stopPropagation(); toggleFavorite(g); } }, g.favorite ? "★" : "☆"),
    el("div", { class: "caption" }, el("span", { class: "wf" }, modelName(g.workflow)), " · ", g.prompt),
  );
  t.querySelector(".check").addEventListener("click", (e) => { e.stopPropagation(); toggleSelect(g.id, index, e.shiftKey); });
  t.addEventListener("click", (e) => {
    if (e.shiftKey || e.ctrlKey || e.metaKey || state.selected.size) toggleSelect(g.id, index, e.shiftKey);
    else openLightbox(index);
  });
  t.addEventListener("dragstart", (e) => {
    const ids = state.selected.has(g.id) ? [...state.selected] : [g.id];
    e.dataTransfer.setData("text/plain", JSON.stringify(ids));
    e.dataTransfer.effectAllowed = "move";
  });
  return t;
}

// The anchor is an id, found again in the current list: a search or refresh since the last click changes positions.
// If the anchor is no longer shown, a shift-click selects just the clicked tile.
function toggleSelect(id, index, range) {
  const items = visible();
  const anchor = range ? items.findIndex((g) => g.id === state.lastClicked) : -1;
  if (anchor >= 0) {
    const [a, b] = [Math.min(anchor, index), Math.min(Math.max(anchor, index), items.length - 1)];
    for (let i = a; i <= b; i++) state.selected.add(items[i].id);
  } else if (state.selected.has(id)) state.selected.delete(id);
  else state.selected.add(id);
  state.lastClicked = id;
  renderGallery();
}

function renderSelectionBar() {
  const n = state.selected.size;
  $("selection-bar").classList.toggle("hidden", n === 0);
  $("sel-count").textContent = `${n} selected`;
}

async function moveTo(ids, project) {
  try {
    const moved = await invoke("move_generations", { ids, project });
    state.selected.clear();
    toast(moved ? `Moved ${moved} image${moved === 1 ? "" : "s"} to “${project}”` : `Already in “${project}”`);
    await refresh();
  } catch (e) { fail(e); }
}

async function trash(ids) {
  try {
    const from = new Map(state.generations.filter((g) => ids.includes(g.id)).map((g) => [g.id, g.project]));
    await invoke("trash_generations", { ids });
    state.selected.clear();
    await refresh();
    toast(`Deleted ${ids.length} image${ids.length === 1 ? "" : "s"}`, {
      action: "Undo", ms: 6000,
      onAction: async () => {
        try {
          const groups = new Map();
          for (const [id, p] of from) groups.set(p, [...(groups.get(p) || []), id]);
          for (const [p, list] of groups) await invoke("restore_generations", { ids: list, project: p });
          await refresh();
        } catch (e) { fail(e); }
      },
    });
  } catch (e) { fail(e); }
}

async function toggleFavorite(g) {
  try {
    const updated = await invoke("set_favorite", { id: g.id, favorite: !g.favorite });
    Object.assign(g, updated);
    await loadGenerations();
    if (state.lightbox !== null) renderLightbox();
  } catch (e) { fail(e); }
}

// ---------------------------------------------------------------- lightbox
// The lightbox follows an image id, not a position: a job finishing while it is open puts a new image at the front
// of the list, and a position would then point at a different image. The position is only a fallback for when the
// image itself has gone (deleted or moved out of this view), so the neighbour shows next.
function openLightbox(index) {
  state.lightbox = index;
  state.lightboxId = visible()[index]?.id ?? null;
  $("lightbox").classList.remove("hidden");
  renderLightbox();
}
function closeLightbox() { state.lightbox = null; state.lightboxId = null; $("lightbox").classList.add("hidden"); }
function lbIndex(items) {
  const i = items.findIndex((g) => g.id === state.lightboxId);
  return i >= 0 ? i : Math.min(state.lightbox, items.length - 1);
}
function lbStep(d) {
  const items = visible();
  if (!items.length) return closeLightbox();
  state.lightbox = (lbIndex(items) + d + items.length) % items.length;
  state.lightboxId = items[state.lightbox].id;
  renderLightbox();
}
function renderLightbox() {
  const items = visible();
  if (state.lightbox === null || !items.length) return closeLightbox();
  state.lightbox = lbIndex(items);
  const g = items[state.lightbox];
  state.lightboxId = g.id;
  $("lb-img").src = imgUrl(g);
  $("lb-prompt").textContent = g.prompt || "(no prompt)";
  $("lb-fav").textContent = g.favorite ? "★ Favorited" : "☆ Favorite";
  const sel = $("lb-move");
  sel.replaceChildren(...state.projects.map((p) => el("option", { value: p.name, selected: p.name === g.project }, p.name)));
  const seeds = Object.entries(g.params || {}).filter(([k]) => /(^|\.)(noise_)?seed$/.test(k)).map(([, v]) => v).join(", ");
  const rows = [
    ["Workflow", (taskOf(taskForGen(g)) || {}).name || "—"],
    ["Model", modelName(g.workflow)],
    ["Size", g.width ? `${g.width} × ${g.height}` : "?"],
    ["Seed", seeds || "—"],
    ["Time", g.seconds ? `${g.seconds} s` : "—"],
    ["Created", new Date(g.created).toLocaleString()],
    ["Project", g.project],
  ];
  for (const [k, v] of Object.entries(g.params || {})) {
    if (k === "prompt" || /(^|\.)(noise_)?seed$/.test(k)) continue;
    rows.push([k, typeof v === "string" && v.length > 80 ? v.slice(0, 80) + "…" : String(v)]);
  }
  $("lb-meta").replaceChildren(...rows.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
}
function lbCurrent() { return state.lightbox === null ? null : visible().find((g) => g.id === state.lightboxId) || null; }

// ---------------------------------------------------------------- workflows + options
// Sidebar "Creative" group: one item per workflow in the catalog. Planned or not-yet-installed ones are disabled.
function renderMenu() {
  const box = $("menu-workflows");
  if (!box || !state.catalog) return;
  box.replaceChildren(...catalogWorkflows().map((w) => {
    const why = w.status === "planned" ? "Coming soon" : w.models.map((m) => m.problem).filter(Boolean).join("; ");
    const active = state.view.kind === "workflow" && state.view.id === w.id;
    return el("button", {
      class: "nav-item wf-item" + (active ? " active" : "") + (state.task === w.id ? " current" : ""),
      disabled: !w.available,
      title: w.available ? w.description : `${w.description} ${why}`.trim(),
      onclick: () => setView({ kind: "workflow", id: w.id }),
    }, el("span", { class: "ico" }, w.icon || "•"), w.name, w.available ? null : el("span", { class: "pill" }, w.status === "planned" ? "soon" : "setup"));
  }));
}

// Pick a menu workflow: show its header, its tested models, and load the chosen model's options.
function selectTask(id, values, file) {
  const task = taskOf(id);
  if (!task) return;
  state.task = id;
  store.set("task", id);
  $("wf-icon").textContent = task.icon || "✦";
  $("wf-title").textContent = task.name;
  $("wf-desc").textContent = task.description || "";
  const usable = task.models.filter((m) => m.available);
  const stored = store.get("model." + id, "");
  const model = usable.find((m) => m.file === file) || usable.find((m) => m.file === stored) || usable.find((m) => m.default) || usable[0];
  renderMenu();
  if (model) selectWorkflow(model.file, values || store.get("values." + model.file, null));
}

function renderModelPicker() {
  const task = taskOf(state.task);
  const sel = $("model");
  if (!task) return sel.replaceChildren();
  sel.replaceChildren(...task.models.map((m) =>
    el("option", { value: m.file, disabled: !m.available, selected: state.wf && state.wf.name === m.file },
      m.name + (m.available ? "" : " (not set up)"))));
  const m = modelInfo(state.wf ? state.wf.name : "") || {};
  const badge = m.license ? el("span", { class: "badge" + (m.restricted ? " nc" : "") }, m.restricted ? `⚠ ${m.license}` : m.license) : null;
  $("model-note").replaceChildren(...[badge, m.note || ""].filter(Boolean));
}

function selectWorkflow(name, values) {
  const wf = state.workflows.find((w) => w.name === name);
  if (!wf) return;
  state.wf = wf;
  state.values = {};
  for (const p of wf.params) state.values[p.name] = p.default;
  if (values) for (const [k, v] of Object.entries(values)) if (k in state.values) state.values[k] = v;
  state.seedLocked = store.get("seedLocked." + name, false);
  store.set("workflow", name);
  const w = paramByName("size.width"), h = paramByName("size.height");
  if (w && h) state.resolution = closestResolution(Number(state.values[w.name]) * Number(state.values[h.name]));
  renderModelPicker();
  renderOptions();
}

function closestResolution(px) {
  const mp = px / (1024 * 1024);
  return RESOLUTIONS.reduce((best, [, r]) => (Math.abs(r - mp) < Math.abs(best - mp) ? r : best), 1);
}

function setValue(name, value) {
  state.values[name] = value;
  saveValues();
  updateComposerInfo();
}
function saveValues() {
  if (!state.wf) return;
  const keep = { ...state.values };
  for (const p of state.wf.params) if (isSeed(p) && !state.seedLocked) delete keep[p.name];
  store.set("values." + state.wf.name, keep);
}

function field(label, control, extra) {
  return el("div", { class: "field" }, el("div", { class: "label" }, el("span", {}, label), extra || null), control);
}

function aspectShape(rw, rh) {
  const s = 16 / Math.max(rw, rh);
  return el("span", { class: "shape", style: `width:${Math.round(rw * s)}px;height:${Math.round(rh * s)}px` });
}

function renderOptions() {
  const box = $("options");
  const adv = $("advanced");
  box.replaceChildren();
  adv.replaceChildren();
  const wf = state.wf;
  if (!wf) return;
  const used = new Set(HIDDEN);

  // Size: width + height on one node
  const w = paramByName("size.width"), h = paramByName("size.height");
  if (w && h) {
    used.add(w.name).add(h.name);
    const cur = Number(state.values[w.name]) / Number(state.values[h.name]);
    const chips = el("div", { class: "chips" }, ASPECTS.map(([label, rw, rh]) =>
      el("button", {
        class: "chip" + (Math.abs(cur - rw / rh) < 0.02 ? " active" : ""),
        onclick: () => { const [W, H] = dimsFor(rw, rh, state.resolution); setValue(w.name, W); setValue(h.name, H); renderOptions(); },
      }, aspectShape(rw, rh), label)));
    box.append(field("Aspect ratio", chips));
    const seg = el("div", { class: "seg" }, RESOLUTIONS.map(([label, mp]) =>
      el("button", {
        class: state.resolution === mp ? "active" : "",
        onclick: () => {
          state.resolution = mp;
          const W0 = Number(state.values[w.name]), H0 = Number(state.values[h.name]);
          const [W, H] = dimsFor(W0, H0, mp);
          setValue(w.name, W); setValue(h.name, H); renderOptions();
        },
      }, label)));
    box.append(field("Resolution", seg));
    const num = (p) => el("input", { type: "number", min: 64, max: 4096, step: 16, value: state.values[p.name], onchange: (e) => { setValue(p.name, Number(e.target.value)); renderOptions(); } });
    box.append(el("div", { class: "field row2" },
      el("label", {}, el("span", { class: "mini" }, "Width"), num(w)),
      el("label", {}, el("span", { class: "mini" }, "Height"), num(h))));
  }

  // Aspect-ratio combos (e.g. ResolutionSelector) as chips
  for (const p of paramsByInput("aspect_ratio")) {
    const { choices } = specOf(p);
    if (!choices) continue;
    used.add(p.name);
    const chips = el("div", { class: "chips" }, choices.map((c) => {
      const r = ratioOf(c) || [1, 1];
      return el("button", { class: "chip" + (state.values[p.name] === c ? " active" : ""), title: c, onclick: () => { setValue(p.name, c); renderOptions(); } }, aspectShape(r[0], r[1]), c.split(" ")[0]);
    }));
    box.append(field("Aspect ratio", chips));
  }
  for (const p of paramsByInput("megapixels")) {
    used.add(p.name);
    box.append(field("Megapixels", rangeControl(p, { min: 0.25, max: 4, step: 0.05 })));
  }

  // Batch count
  const counts = el("div", { class: "seg" }, [1, 2, 3, 4].map((n) =>
    el("button", { class: state.count === n ? "active" : "", onclick: () => { state.count = n; store.set("count", n); renderOptions(); } }, String(n))));
  box.append(field("Images", counts));

  // Seed(s)
  for (const p of wf.params.filter(isSeed)) {
    used.add(p.name);
    const input = el("input", {
      type: "text", inputmode: "numeric", value: state.seedLocked ? state.values[p.name] : "", placeholder: "Random",
      disabled: !state.seedLocked, onchange: (e) => setValue(p.name, e.target.value.replace(/\D/g, "")),
    });
    const lock = el("button", {
      class: state.seedLocked ? "on" : "", title: state.seedLocked ? "Seed is fixed (click for random)" : "Random seed (click to fix one)",
      onclick: () => {
        state.seedLocked = !state.seedLocked;
        store.set("seedLocked." + wf.name, state.seedLocked);
        if (state.seedLocked && !state.values[p.name]) state.values[p.name] = Math.floor(Math.random() * 2 ** 32);
        saveValues();
        renderOptions();
      },
    }, state.seedLocked ? "🔒" : "🎲");
    box.append(field(p.name === "sampler.seed" ? "Seed" : p.name, el("div", { class: "seed" }, input, lock)));
  }

  // Common sampler inputs
  for (const input of PRIMARY_INPUTS) {
    for (const p of paramsByInput(input)) {
      used.add(p.name);
      box.append(control(p, input === "cfg" ? "CFG" : prettyName(input)));
    }
  }
  const neg = paramByName("negative_prompt");
  if (neg) {
    used.add(neg.name);
    box.append(control(neg, "Negative prompt"));
  }

  for (const p of wf.params) if (!used.has(p.name)) adv.append(control(p, p.name));
  $("advanced-wrap").classList.toggle("hidden", !adv.children.length);
  updateComposerInfo();
  if (!paramByName("prompt")) toast(`“${wf.name}” has no @prompt node; the prompt box is ignored.`);
}

function rangeControl(p, fallback = {}) {
  const s = specOf(p);
  const int = p.type === "integer";
  const min = s.min ?? fallback.min ?? 0;
  let max = s.max ?? fallback.max ?? 100;
  if (max > 200 && !fallback.max) max = int ? Math.max(50, Number(p.default) * 4) : Math.max(20, Number(p.default) * 4);
  if (fallback.max) max = Math.min(max, fallback.max);
  const step = s.step ?? fallback.step ?? (int ? 1 : 0.1);
  const range = el("input", { type: "range", min, max, step, value: state.values[p.name] });
  const num = el("input", { type: "number", min: s.min, max: s.max, step, value: state.values[p.name] });
  range.addEventListener("input", () => { num.value = range.value; setValue(p.name, Number(range.value)); });
  num.addEventListener("change", () => { range.value = num.value; setValue(p.name, Number(num.value)); });
  return el("div", { class: "range" }, range, num);
}

function control(p, label) {
  const s = specOf(p);
  const v = state.values[p.name];
  let c;
  if (s.choices) {
    c = el("select", { onchange: (e) => setValue(p.name, e.target.value) }, s.choices.map((o) => el("option", { value: o, selected: o === v }, o)));
  } else if (p.type === "boolean") {
    const cb = el("input", { type: "checkbox", checked: !!v, onchange: (e) => setValue(p.name, e.target.checked) });
    c = el("label", { class: "toggle" }, cb, "Enabled");
  } else if (p.type === "integer" || p.type === "number") {
    c = rangeControl(p);
  } else if (p.type === "string" && (String(v).length > 40 || /prompt|text/.test(p.name))) {
    c = el("textarea", { rows: 3, onchange: (e) => setValue(p.name, e.target.value) }, String(v ?? ""));
  } else {
    c = el("input", { type: "text", value: v ?? "", placeholder: p.type === "file" ? "/path/to/file" : "", onchange: (e) => setValue(p.name, e.target.value) });
  }
  const f = field(label, c);
  if (s.tooltip || p.description) f.title = p.description || s.tooltip;
  return f;
}

function updateComposerInfo() {
  const wf = state.wf;
  $("gen-count").textContent = "×" + state.count;
  if (!wf) return ($("composer-info").textContent = "");
  const w = state.values["size.width"], h = state.values["size.height"];
  const ar = state.values[paramsByInput("aspect_ratio")[0]?.name];
  const steps = state.values[paramsByInput("steps")[0]?.name];
  const bits = [modelName(wf.name), w && h ? `${w}×${h}` : ar, steps ? `${steps} steps` : null, `→ ${state.target}`];
  $("composer-info").textContent = bits.filter(Boolean).join(" · ");
}

// ---------------------------------------------------------------- generation
function currentAspect(values) {
  const w = Number(values["size.width"]), h = Number(values["size.height"]);
  if (w && h) return [w, h];
  const ar = paramsByInput("aspect_ratio")[0];
  return (ar && ratioOf(String(values[ar.name]))) || [1, 1];
}

async function submit(workflow, params, count, project, task) {
  const aspect = currentAspect(params);
  try {
    const tickets = await invoke("generate", { req: { workflow, params, count, project, task: task || "" } });
    for (const t of tickets) {
      state.jobs.set(t.job_id, {
        state: t.error ? "failed" : "queued", error: t.error, seconds: 0, position: 0, started: Date.now(),
        workflow, params: t.params, prompt_id: t.prompt_id, project, aspect, task,
      });
    }
    renderGallery();
    // Jobs report as soon as they are submitted, but the tickets only come back once the whole batch is in, so an
    // early job may already have finished or failed. Apply what it reported now that its tile exists.
    for (const t of tickets) {
      const ev = state.early.get(t.job_id);
      if (ev) { state.early.delete(t.job_id); onJob({ payload: ev }); }
    }
  } catch (e) { fail(e); }
}

function generate() {
  const wf = state.wf;
  if (!wf) return toast("Pick a model first", { error: true });
  const prompt = $("prompt").value.trim();
  if (paramByName("prompt") && !prompt) { $("prompt").focus(); return toast("Write a prompt first"); }
  const params = {};
  for (const p of wf.params) {
    if (p.name === "size.batch_size") continue;
    if (isSeed(p) && !state.seedLocked) continue;
    if (p.type === "file" && !state.values[p.name]) continue;
    params[p.name] = state.values[p.name];
  }
  if (paramByName("prompt")) params.prompt = prompt;
  store.set("prompt", prompt);
  // Show the work in the folder it lands in.
  if (state.view.kind === "favorites" || (state.view.kind === "project" && state.view.name !== state.target)) setView({ kind: "project", name: state.target });
  submit(wf.name, params, state.count, state.target, state.task);
}

function retry(jobId) {
  const job = state.jobs.get(jobId);
  if (!job) return;
  state.jobs.delete(jobId);
  submit(job.workflow, job.params, 1, job.project, job.task);
}

function reuse(g) {
  const wf = state.workflows.find((w) => w.name === g.workflow);
  if (!wf) return toast(`The model “${g.workflow}” is gone`, { error: true });
  const values = { ...g.params };
  delete values.prompt;
  store.set("seedLocked." + wf.name, true);
  const task = taskForGen(g);
  if (task && taskOf(task)) selectTask(task, values, g.workflow);
  else selectWorkflow(wf.name, values);
  state.seedLocked = true;
  renderOptions();
  $("prompt").value = g.prompt || "";
  autoGrow();
  closeLightbox();
  $("prompt").focus();
  toast("Loaded workflow, model, options and prompt. The seed is fixed to this image's seed.");
}

function onJob({ payload: ev }) {
  const job = state.jobs.get(ev.job_id);
  if (!job) {
    state.early.set(ev.job_id, ev); // its ticket hasn't arrived yet; submit() applies the latest event
    return;
  }
  if (ev.state === "done") {
    state.jobs.delete(ev.job_id);
    refresh().catch(fail);
    return;
  }
  if (ev.state === "cancelled") {
    state.jobs.delete(ev.job_id);
    document.querySelector(`.tile.pending[data-job="${ev.job_id}"]`)?.remove();
    toast("Cancelled");
    return;
  }
  const changed = job.state !== ev.state || job.position !== ev.position;
  Object.assign(job, { state: ev.state, seconds: ev.seconds, position: ev.position, error: ev.error });
  if (ev.state === "failed" && ev.generations.length) refresh().catch(fail);
  if (changed) updatePending(ev.job_id);
}

// Redraw one placeholder tile in place, so running jobs never re-render the whole gallery.
function updatePending(id) {
  const job = state.jobs.get(id);
  const old = document.querySelector(`.tile.pending[data-job="${id}"]`);
  if (!job || !old) return;
  if (job.state !== "failed") job.seconds = (Date.now() - job.started) / 1000;
  old.replaceWith(pendingTile(id, job));
}

// ---------------------------------------------------------------- health
async function pollHealth() {
  const box = $("status");
  try {
    const h = await invoke("health");
    box.classList.toggle("ok", h.ok);
    box.classList.toggle("bad", !h.ok);
    if (h.ok) {
      const dev = String(h.device || "").replace(/^cuda:\d+\s*/, "").replace(/\s*:\s*cudaMallocAsync/, "");
      box.querySelector(".status-text").textContent = `ComfyUI ${h.version || ""} · ${(h.vram_free_mb / 1024).toFixed(1)} / ${(h.vram_total_mb / 1024).toFixed(1)} GB free`;
      box.title = dev;
      if (state.workflows.length && state.workflows.some((w) => w.params.some((p) => p.spec === null && p.class_type)) && !state.specsLoaded) {
        state.specsLoaded = true;
        const keep = state.wf && state.wf.name;
        state.workflows = await invoke("list_workflows");
        if (keep) selectWorkflow(keep, state.values);
      }
    } else {
      box.querySelector(".status-text").textContent = "ComfyUI offline — start creative/os/creative-workflows/run.sh";
      box.title = h.error;
    }
  } catch (e) {
    box.querySelector(".status-text").textContent = String(e);
  }
}

// ---------------------------------------------------------------- wiring
function autoGrow() {
  const t = $("prompt");
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, 180) + "px";
}

function wire() {
  const collapsed = store.get("collapsed", {});
  document.querySelectorAll("[data-toggle]").forEach((b) => {
    const group = b.closest(".group");
    group.classList.toggle("collapsed", !!collapsed[b.dataset.toggle]);
    b.addEventListener("click", () => {
      group.classList.toggle("collapsed");
      collapsed[b.dataset.toggle] = group.classList.contains("collapsed");
      store.set("collapsed", collapsed);
    });
  });
  $("model").addEventListener("change", (e) => {
    store.set("model." + state.task, e.target.value);
    selectWorkflow(e.target.value, store.get("values." + e.target.value, null));
  });
  document.querySelectorAll(".nav-item").forEach((b) => b.addEventListener("click", () => setView({ kind: b.dataset.view })));
  $("composer").addEventListener("submit", (e) => { e.preventDefault(); generate(); });
  $("prompt").addEventListener("input", autoGrow);
  $("prompt").addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); generate(); } });
  $("prompt").value = store.get("prompt", "");
  autoGrow();
  $("search").addEventListener("input", (e) => { state.search = e.target.value; renderGallery(); });
  $("target-project").addEventListener("change", (e) => { state.target = e.target.value; updateComposerInfo(); });
  $("open-folder").addEventListener("click", () => invoke("open_folder", { project: state.view.name || null }).catch(fail));

  $("new-project").addEventListener("click", () => {
    $("new-project-form").classList.toggle("hidden");
    $("new-project-name").focus();
  });
  $("new-project-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("new-project-name").value.trim();
    if (!name) return;
    try {
      const p = await invoke("create_project", { name });
      $("new-project-name").value = "";
      $("new-project-form").classList.add("hidden");
      await loadProjects();
      setView({ kind: "project", name: p.name });
      toast(`Created project “${p.name}”. New images go here.`);
    } catch (err) { fail(err); }
  });
  $("new-project-name").addEventListener("keydown", (e) => { if (e.key === "Escape") $("new-project-form").classList.add("hidden"); });

  $("sel-move").addEventListener("change", (e) => { if (e.target.value) moveTo([...state.selected], e.target.value); e.target.value = ""; });
  $("sel-fav").addEventListener("click", async () => {
    try {
      for (const id of state.selected) await invoke("set_favorite", { id, favorite: true });
      state.selected.clear();
      await loadGenerations();
    } catch (e) { fail(e); }
  });
  $("sel-delete").addEventListener("click", () => trash([...state.selected]));
  $("sel-clear").addEventListener("click", () => { state.selected.clear(); renderGallery(); });

  $("lb-close").addEventListener("click", closeLightbox);
  $("lb-prev").addEventListener("click", () => lbStep(-1));
  $("lb-next").addEventListener("click", () => lbStep(1));
  $("lb-reuse").addEventListener("click", () => { const g = lbCurrent(); if (g) reuse(g); });
  $("lb-copy").addEventListener("click", () => { const g = lbCurrent(); if (g) navigator.clipboard.writeText(g.prompt).then(() => toast("Prompt copied"), fail); });
  $("lb-path").addEventListener("click", () => { const g = lbCurrent(); if (g) navigator.clipboard.writeText(g.path).then(() => toast("Path copied"), fail); });
  $("lb-fav").addEventListener("click", () => { const g = lbCurrent(); if (g) toggleFavorite(g); });
  $("lb-delete").addEventListener("click", async () => { const g = lbCurrent(); if (g) { await trash([g.id]); renderLightbox(); } });
  $("lb-move").addEventListener("change", async (e) => {
    const g = lbCurrent();
    if (!g) return;
    await moveTo([g.id], e.target.value);
    renderLightbox();
  });
  $("lightbox").addEventListener("click", (e) => { if (e.target.classList.contains("lb-stage")) closeLightbox(); });

  document.addEventListener("click", (e) => { if (openMenu && !openMenu.contains(e.target)) closeMenu(); });
  document.addEventListener("keydown", (e) => {
    const typing = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName);
    if (e.key === "Escape") {
      closeMenu();
      if (state.lightbox !== null) closeLightbox();
      else if (state.selected.size) { state.selected.clear(); renderGallery(); }
    }
    if (state.lightbox !== null && !typing) {
      if (e.key === "ArrowLeft") lbStep(-1);
      if (e.key === "ArrowRight") lbStep(1);
      if (e.key === "f") { const g = lbCurrent(); if (g) toggleFavorite(g); }
    }
  });
}

async function main() {
  state.count = store.get("count", 1);
  wire();
  T.event.listen("job", onJob);
  setView({ kind: "all" });
  await refresh().catch(fail);
  state.target = store.get("target", UNSORTED);
  if (!state.projects.some((p) => p.name === state.target)) state.target = UNSORTED;
  renderTargets();
  await loadWorkflows();
  pollHealth();
  setInterval(pollHealth, 5000);
  setInterval(() => {
    for (const [id, job] of state.jobs) if (job.state !== "failed") updatePending(id);
  }, 1000);
  window.addEventListener("beforeunload", () => store.set("target", state.target));
  $("target-project").addEventListener("change", () => store.set("target", state.target));
}

main();
