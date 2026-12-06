/* PointVaccin – pharmacist screens. Plain JS, no build step.
 * Nothing is stored: state lives in this page only and is gone when the tab closes.
 * All decisions come from the backend (/api/evaluate); this file only collects answers
 * and shows results. Text from booklets is shown with textContent, never as HTML. */
"use strict";

const FIRST = ["pregnant", "immunodeficient", "autoimmune", "contraindication", "post_exposure", "fever"];
const CHOOSE_PHOTOS_TEXT = {
  de: "Dateien auswählen",
  en: "Choose files",
  fr: "Choisir des fichiers",
  it: "Scegli file",
};
const RESULT_UI_TEXT = {
  de: { moreInformation: "Weitere Informationen", calculationTime: "Berechnet in {ms} ms" },
  en: { moreInformation: "More information", calculationTime: "Calculated in {ms} ms" },
  fr: { moreInformation: "Plus d’informations", calculationTime: "Calculé en {ms} ms" },
  it: { moreInformation: "Più informazioni", calculationTime: "Calcolato in {ms} ms" },
};
const FUTURE_DOSES_TEXT = {
  de: {
    title: "Voraussichtliche Daten für weitere Impfungen",
    note: "Die Daten gehen davon aus, dass frühere Dosen wie geplant gegeben werden. Lassen Sie sich den passenden Zeitpunkt in Ihrer Apotheke bestätigen, bevor Sie einen Termin vereinbaren.",
  },
  en: {
    title: "Estimated dates for future doses",
    note: "These dates assume that any earlier doses are given as planned. Confirm the timing with your pharmacist before booking.",
  },
  fr: {
    title: "Dates estimées des prochaines doses",
    note: "Ces dates supposent que les doses prévues avant seront administrées comme prévu. Demandez à votre pharmacien de confirmer la date avant de prendre rendez-vous.",
  },
  it: {
    title: "Date previste per le prossime dosi",
    note: "Queste date presuppongono che le dosi precedenti vengano somministrate come previsto. Chieda al farmacista di confermare la data prima di fissare un appuntamento.",
  },
};
const S = {
  meta: null,
  lang: "en",
  ref: "",
  pharmacyCanton: "ZH",
  // Sender of the A4 handout (Settings panel); kept in memory only, defaults as in pdf-design/.
  handout: {
    pharmacy: { name: "Musterapotheke Zürich", address: "Musterstrasse 1, 8000 Zürich", phone: "044 000 00 00", web: "musterapotheke.ch" },
    advisor: { name: "M. Keller", role: "eidg. dipl. Apothekerin" },
  },
  // Pharmacist briefing: the note field under the results, and the assistant's note (printed, never stored).
  briefing: { open: false, note: "" },
  step: "visit",              // visit | review | assess
  visit: { dob: "", canton: "", booklet: "", demoId: "B1", requested: [], facts: {} },
  pages: [],                  // {name, url, status: queued|reading|done|error, error, doses}
  doses: [],                  // reviewed booklet entries (engine Dose objects)
  editing: null,              // dose id being edited
  errors: [],
  evaluation: null,
  evalSeq: 0,
  explainerLang: null,
  // Follow-up questions of this visit, in the order the server first showed them. The server
  // returns only unanswered ones; keeping them here lets answered rows stay in place.
  fu: { seen: [], collapsed: false, hidden: [], widths: {}, openLists: new Set() },
  openCalc: new Set(),        // vaccines whose calculation panel is open
};

// ------------------------------------------------------------------ helpers

function t(key, params) {
  const m = (S.meta && S.meta.messages) || {};
  let s = m[key];
  if (s === undefined) return key;
  if (params) s = s.replace(/\{(\w+)\}/g, (_, k) => (params[k] === undefined || params[k] === null ? "" : String(params[k])));
  return s;
}

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v === null || v === undefined) continue;
    if (k === "class") el.className = v;
    else if (k === "text") el.textContent = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

function fmtDate(iso) {
  if (!iso) return "";
  const [y, m, d] = iso.split("-");
  return `${d}.${m}.${y}`;
}

function doseDateText(date) {
  if (!date) return "";
  if (date.kind === "exact") return fmtDate(date.date);
  if (date.kind === "partial") return date.month ? `${String(date.month).padStart(2, "0")}.${date.year}` : String(date.year);
  if (date.kind === "candidates") return date.dates.map(fmtDate).join(" / ");
  return t("ui.date_unknown");
}

function parseDateInput(text) {
  const s = (text || "").trim();
  let m;
  if ((m = s.match(/^(\d{1,2})\.(\d{1,2})\.(\d{4})$/))) {
    const d = new Date(Date.UTC(+m[3], +m[2] - 1, +m[1]));
    if (d.getUTCMonth() !== +m[2] - 1) return null;
    return { kind: "exact", date: `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}` };
  }
  if ((m = s.match(/^(\d{1,2})\.(\d{4})$/)) && +m[1] >= 1 && +m[1] <= 12) return { kind: "partial", year: +m[2], month: +m[1] };
  if ((m = s.match(/^(\d{4})$/))) return { kind: "partial", year: +m[1], month: null };
  if (s === "?" ) return { kind: "unknown" };
  return null;
}

function ageOn(dob, ref) {
  if (!dob || !ref) return null;
  const [by, bm, bd] = dob.split("-").map(Number);
  const [ry, rm, rd] = ref.split("-").map(Number);
  let a = ry - by;
  if (rm < bm || (rm === bm && rd < bd)) a -= 1;
  return a;
}

async function api(path, body) {
  const opts = body instanceof FormData ? { method: "POST", body } :
    body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : {};
  const res = await fetch(path, opts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { const e = new Error(data.detail || res.statusText); e.status = res.status; e.data = data; throw e; }
  return data;
}

// ------------------------------------------------------------------ date field (shared)
// Text input with a TT.MM.JJJJ mask plus a small calendar popover. Typing never
// re-renders the page: the value is committed on blur, Enter, 8 digits or a calendar pick.

const SVG_NS = "http://www.w3.org/2000/svg";
function calendarIcon() {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("width", "24"); svg.setAttribute("height", "24");
  svg.setAttribute("aria-hidden", "true"); svg.setAttribute("focusable", "false");
  for (const [tag, a] of [["rect", { x: 3, y: 5, width: 18, height: 16, rx: 2 }], ["path", { d: "M3 10h18M8 3v4M16 3v4" }]]) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(a)) el.setAttribute(k, v);
    el.setAttribute("fill", "none"); el.setAttribute("stroke", "currentColor"); el.setAttribute("stroke-width", "2");
    svg.append(el);
  }
  return svg;
}

// Pasted ISO dates (1992-03-14) become 14.03.1992; "/" and "-" become ".".
function isoPaste(raw) {
  const m = raw.trim().match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/);
  return m ? `${m[3].padStart(2, "0")}.${m[2].padStart(2, "0")}.${m[1]}` : null;
}

function maskDate(raw, deleting) {
  const iso = isoPaste(raw);
  if (iso) return iso;
  const parts = raw.split(/[./\-\s]/);
  let digits = "";
  parts.forEach((p, i) => {
    let ds = p.replace(/\D/g, "");
    if (i < parts.length - 1 && digits.length < 4 && ds.length === 1) ds = "0" + ds; // "1." -> "01."
    digits += ds;
  });
  digits = digits.slice(0, 8);
  let out = digits.slice(0, 2);
  if (digits.length > 2) out += "." + digits.slice(2, 4);
  if (digits.length > 4) out += "." + digits.slice(4);
  if (!deleting && (digits.length === 2 || digits.length === 4) && /[./\-]$/.test(raw)) out += ".";
  return out;
}

function normaliseSeparators(raw) {
  return isoPaste(raw) || raw.replace(/[/\-]/g, ".");
}

// Caret position in `out` after the same number of digits as before the caret in `raw`.
function caretAfter(raw, out, sel) {
  const n = raw.slice(0, sel).replace(/\D/g, "").length;
  if (!n) return 0;
  let seen = 0;
  for (let i = 0; i < out.length; i++) if (/\d/.test(out[i]) && ++seen === n) return i + 1;
  return out.length;
}

function dateField({ id, value, onCommit, onDraft, max, partial = false, autocomplete, defaultYear, describedBy }) {
  const input = h("input", { type: "text", id, class: "input input--date", value: value || "",
    inputmode: partial ? "text" : "numeric", autocomplete: autocomplete || "off", spellcheck: "false",
    placeholder: partial ? "" : t("ui.date_placeholder"), "aria-describedby": describedBy || false });
  let last = (value || "").trim();
  const commit = () => {
    const txt = input.value.trim();
    if (txt === last) return;
    last = txt;
    if (onCommit) onCommit(txt);
  };
  input.addEventListener("input", (e) => {
    const raw = input.value;
    const out = partial ? normaliseSeparators(raw) : maskDate(raw, (e.inputType || "").startsWith("delete"));
    if (out !== raw) {
      const pos = partial ? Math.min(input.selectionStart, out.length) : caretAfter(raw, out, input.selectionStart);
      input.value = out;
      input.setSelectionRange(pos, pos);
    }
    if (onDraft) onDraft(input.value);
    if (!partial && input.value.replace(/\D/g, "").length === 8) commit();
  });
  input.addEventListener("blur", commit);
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); commit(); } });
  const wrap = h("div", { class: "date-field" }, input);
  const btn = h("button", { type: "button", class: "btn btn--link date-field__btn", "aria-label": t("ui.open_calendar"),
    "aria-haspopup": "dialog", "aria-expanded": "false",
    onclick: () => openDatePop(wrap, input, btn, { max, defaultYear,
      pick: (text) => { input.value = text; if (onDraft) onDraft(text); commit(); } }) }, calendarIcon());
  wrap.append(btn);
  return wrap;
}

let datePop = null;

function closeDatePop(focusButton) {
  if (!datePop) return;
  const p = datePop;
  datePop = null;
  p.el.remove();
  p.btn.setAttribute("aria-expanded", "false");
  document.removeEventListener("mousedown", p.outside, true);
  if (focusButton) p.btn.focus();
}

function isoOf(y, m, d) { return `${y}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`; }

function openDatePop(wrap, input, btn, { max, defaultYear, pick }) {
  if (datePop && datePop.wrap === wrap) { closeDatePop(true); return; }
  closeDatePop(false);
  const maxIso = max || S.ref;
  const maxYear = +maxIso.slice(0, 4);
  const cur = parseDateInput(input.value);
  const selected = cur && cur.kind === "exact" ? cur.date : null;
  let focusIso = selected || isoOf(defaultYear || 1980, cur && cur.kind === "partial" && cur.month ? cur.month : 1, 1);
  if (cur && cur.kind === "partial" && !selected) focusIso = isoOf(cur.year, cur.month || 1, 1);
  if (focusIso > maxIso) focusIso = maxIso;

  const locale = { de: "de-CH", fr: "fr-CH", it: "it-CH", en: "en-GB" }[S.lang] || "en-GB";
  const monthName = new Intl.DateTimeFormat(locale, { month: "long", timeZone: "UTC" });
  const dayName = new Intl.DateTimeFormat(locale, { weekday: "short", timeZone: "UTC" });
  const fullName = new Intl.DateTimeFormat(locale, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

  const monthSel = h("select", { class: "select select--small", "aria-label": t("ui.month") },
    Array.from({ length: 12 }, (_, i) => h("option", { value: i + 1 }, monthName.format(new Date(Date.UTC(2000, i, 1))))));
  const yearSel = h("select", { class: "select select--small", "aria-label": t("ui.year") },
    Array.from({ length: maxYear - 1899 }, (_, i) => h("option", { value: maxYear - i }, String(maxYear - i))));
  const grid = h("div", { class: "datepop__grid", role: "grid" });
  const el = h("div", { class: "datepop", role: "dialog", "aria-label": t("ui.calendar") },
    h("div", { class: "datepop__head" }, monthSel, yearSel), grid);

  const draw = (focus) => {
    focusIso = focus;
    const [y, m] = focus.split("-").map(Number);
    monthSel.value = String(m); yearSel.value = String(y);
    const first = new Date(Date.UTC(y, m - 1, 1));
    const lead = (first.getUTCDay() + 6) % 7; // Monday first
    const days = new Date(Date.UTC(y, m, 0)).getUTCDate();
    const cells = [];
    for (let i = 0; i < 7; i++) cells.push(h("span", { class: "datepop__dow", "aria-hidden": "true" }, dayName.format(new Date(Date.UTC(2024, 0, 1 + i)))));
    for (let i = 0; i < lead; i++) cells.push(h("span", {}));
    for (let d = 1; d <= days; d++) {
      const iso = isoOf(y, m, d);
      cells.push(h("button", { type: "button", class: "datepop__day" + (iso === selected ? " is-selected" : ""),
        "data-iso": iso, tabindex: iso === focus ? "0" : "-1", disabled: iso > maxIso,
        "aria-label": fullName.format(new Date(iso + "T00:00:00Z")), "aria-pressed": iso === selected ? "true" : "false",
        onclick: () => { closeDatePop(false); pick(fmtDate(iso)); input.focus(); } }, String(d)));
    }
    grid.replaceChildren(...cells);
  };
  const move = (delta) => {
    const d = new Date(focusIso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + delta);
    let iso = d.toISOString().slice(0, 10);
    if (iso > maxIso) iso = maxIso;
    if (iso < "1900-01-01") iso = "1900-01-01";
    draw(iso);
    const b = grid.querySelector(`[data-iso="${iso}"]`);
    if (b) b.focus();
  };
  const fromSelects = () => {
    const y = +yearSel.value, m = +monthSel.value;
    const day = Math.min(+focusIso.slice(8, 10), new Date(Date.UTC(y, m, 0)).getUTCDate());
    let iso = isoOf(y, m, day);
    if (iso > maxIso) iso = maxIso;
    draw(iso);
  };
  monthSel.addEventListener("change", fromSelects);
  yearSel.addEventListener("change", fromSelects);
  grid.addEventListener("keydown", (e) => {
    const delta = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 }[e.key];
    if (delta) { e.preventDefault(); move(delta); }
  });
  el.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.preventDefault(); closeDatePop(true); } });
  el.addEventListener("focusout", (e) => {
    if (e.relatedTarget && !el.contains(e.relatedTarget) && e.relatedTarget !== btn) closeDatePop(false);
  });
  const outside = (e) => { if (!el.contains(e.target) && !btn.contains(e.target)) closeDatePop(false); };
  document.addEventListener("mousedown", outside, true);
  datePop = { el, btn, wrap, outside };
  draw(focusIso);
  wrap.append(el);
  btn.setAttribute("aria-expanded", "true");
  const target = grid.querySelector(`[data-iso="${focusIso}"]`) || monthSel;
  target.focus();
}

function applyStaticText() {
  document.documentElement.lang = S.lang;
  document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = t(el.dataset.t); });
  // The paper questionnaire opens in the page language from Settings; it prints from its own button.
  document.getElementById("intake-print").href = `/intake-form.html?lang=${S.lang}&ui=${S.lang}`;
  document.title = (S.errors.length ? t("ui.error_prefix") + " " : "") + t("ui.app_name");
}

// ------------------------------------------------------------------ boot

async function boot() {
  const saved = new URLSearchParams(location.search).get("lang");
  S.lang = ["de", "fr", "en", "it"].includes(saved) ? saved : (navigator.language || "en").slice(0, 2);
  if (!["de", "fr", "en", "it"].includes(S.lang)) S.lang = "en";
  await loadMeta();
  S.ref = S.meta.today;
  S.visit.canton = S.pharmacyCanton;
  const langSel = document.getElementById("lang");
  langSel.value = S.lang;
  langSel.addEventListener("change", async () => { S.lang = langSel.value; await loadMeta(); render(); if (S.step === "assess" || S.step === "review") evaluateNow(); });
  const cantonSel = document.getElementById("pharmacy-canton");
  for (const c of S.meta.cantons) cantonSel.append(h("option", { value: c.id }, `${c.id} – ${c.name}`));
  cantonSel.value = S.pharmacyCanton;
  cantonSel.addEventListener("change", () => { S.pharmacyCanton = cantonSel.value; if (S.step === "visit") { S.visit.canton = cantonSel.value; render(); } });
  const refInput = document.getElementById("ref-date");
  refInput.value = S.ref;
  refInput.addEventListener("change", () => { if (refInput.value) { S.ref = refInput.value; render(); if (S.step !== "visit") evaluateNow(); } });
  for (const input of document.querySelectorAll("[data-handout]")) {
    const [group, field] = input.dataset.handout.split(".");
    input.value = S.handout[group][field];
    input.addEventListener("input", () => { S.handout[group][field] = input.value.trim(); });
  }
  const toggle = document.getElementById("settings-toggle");
  toggle.addEventListener("click", () => {
    const panel = document.getElementById("settings");
    panel.hidden = !panel.hidden;
    toggle.setAttribute("aria-expanded", String(!panel.hidden));
  });
  render();
}

async function loadMeta() {
  S.meta = await api(`/api/meta?lang=${S.lang}`);
  applyStaticText();
}

// ------------------------------------------------------------------ render

function render() {
  const active = document.activeElement;
  const focusId = active && active.id;
  const sel = active && active.tagName === "INPUT" && active.type === "text" ? [active.selectionStart, active.selectionEnd] : null;
  closeDatePop(false);
  applyStaticText();
  renderErrors();
  const app = document.getElementById("app");
  const resultsScroll = app.querySelector(".results-wrap")?.scrollLeft || 0;
  // A redraw on the same step never moves the page (Marek, 06.12.2026: on "Questions and
  // results" every click jumped to the top). Only a step change, folding the answered
  // questions (bringFollowupsIntoView) and opening the explainer scroll on purpose.
  const pageY = S.renderedStep === S.step ? window.scrollY : null;
  app.replaceChildren(renderSteps(), S.step === "visit" ? renderVisit() : S.step === "review" ? renderReview() : renderAssess());
  S.renderedStep = S.step;
  if (S.step === "assess") {
    lockFollowupWidths();
    const results = app.querySelector(".results-wrap");
    if (results) results.scrollLeft = resultsScroll;
  }
  if (focusId) {
    const el = document.getElementById(focusId);
    if (el) { el.focus({ preventScroll: true }); if (sel && el.setSelectionRange) el.setSelectionRange(sel[0], sel[1]); }
  }
  if (pageY !== null && window.scrollY !== pageY) window.scrollTo({ top: pageY, behavior: "instant" });
}

function renderSteps() {
  const steps = [["visit", t("ui.step_visit")], ["review", t("ui.step_review")], ["assess", t("ui.step_assess")]];
  return h("ol", { class: "steps", "aria-label": t("ui.steps") },
    steps.map(([id, label], i) => h("li", { class: "steps__item" + (S.step === id ? " is-current" : ""), "aria-current": S.step === id ? "step" : false },
      h("span", { class: "steps__num" }, String(i + 1)), label)));
}

function renderErrors() {
  const box = document.getElementById("error-summary");
  if (!S.errors.length) { box.hidden = true; box.replaceChildren(); return; }
  box.hidden = false;
  box.replaceChildren(
    h("h2", { class: "error-summary__title" }, t("ui.error_title")),
    h("ul", {}, S.errors.map((e) => h("li", {}, h("a", { href: `#${e.field}`, onclick: (ev) => { ev.preventDefault(); const el = document.getElementById(e.field); if (el) el.focus(); } }, e.text)))),
  );
}

function errorFor(field) {
  const e = S.errors.find((x) => x.field === field);
  return e ? h("p", { class: "error-message", id: `${field}-error` }, h("span", { class: "visually-hidden" }, t("ui.error_prefix") + " "), e.text) : null;
}

// A radio or checkbox whose whole row is the click target (input inside its label).
function choice(type, attrs, label) {
  return h("label", { class: type === "radio" ? "radio" : "checkbox", for: attrs.id },
    h("input", { type, ...attrs }), h("span", { class: "choice__label" }, label));
}

function triFieldset(id, legend, value, onChange, opts = {}) {
  const name = `tri-${id}`;
  const err = errorFor(`f-${id}`);
  const opt = (v, label) => {
    const rid = v === "yes" ? `f-${id}` : `f-${id}-${v}`;
    return choice("radio", { id: rid, name, value: v, checked: value === v, onchange: () => onChange(v) }, label);
  };
  return h("fieldset", { class: "fieldset" + (err ? " has-error" : ""), "aria-describedby": err ? `f-${id}-error` : false },
    h("legend", { class: "fieldset__legend" }, legend),
    opts.hint ? h("p", { class: "hint" }, opts.hint) : null,
    opts.extra || null,
    err,
    h("div", { class: "radios radios--inline" },
      opt("yes", t("tri.yes")), opt("no", t("tri.no")),
      h("span", { class: "radios__divider" }, t("ui.or")),
      opt("unknown", t("tri.unknown"))));
}

// ---------------- step 1: visit

function renderVisit() {
  const v = S.visit;
  const age = ageOn(v.dob, S.ref);
  const form = h("form", { class: "form", novalidate: true, onsubmit: (e) => { e.preventDefault(); submitVisit(); } });

  form.append(h("h1", { class: "h1" }, t("ui.visit_title")),
    h("p", { class: "lead" }, t("ui.visit_lead")));

  // 1 booklet, asked first so it can be read while the rest is answered: one box,
  // QR code for the phone on the left, file drop zone on the right.
  // No upload at all means "no booklet" (the results then show the national warning).
  const bookletBox = h("fieldset", { class: "fieldset" },
    h("legend", { class: "fieldset__legend" }, t("ui.q_booklet")),
    h("p", { class: "hint" }, t("ui.q_booklet_hint")),
    h("div", { class: "booklet-box" }, qrNode(), dropZone()),
    h("div", { id: "page-status" }, renderPageStatus()),
    S.meta.reader_available ? null : h("p", { class: "callout callout--warning" }, t("ui.reader_off")),
    h("p", { class: "small muted" }, t("ui.photos_privacy")),
    h("button", { type: "button", class: "btn btn--link", "aria-expanded": String(!!v.showDemo), "aria-controls": "demo-box",
      onclick: () => { v.showDemo = !v.showDemo; render(); } }, t("ui.demo_open")));
  if (v.showDemo) {
    bookletBox.append(h("div", { class: "conditional", id: "demo-box" },
      h("label", { for: "demo-id", class: "label" }, t("ui.demo_label")),
      h("p", { class: "hint" }, t("ui.demo_hint")),
      h("select", { id: "demo-id", class: "select", onchange: (e) => { v.demoId = e.target.value; } },
        S.meta.demo_cases.map((d) => h("option", { value: d.id, selected: d.id === v.demoId }, d.label))),
      " ",
      h("button", { type: "button", class: "btn btn--secondary", onclick: loadDemo }, t("ui.demo_load")),
      v.demo && S.doses.length ? h("p", { class: "muted" }, t("ui.demo_loaded", { n: S.doses.length })) : null));
  }
  form.append(bookletBox);
  ensureUploadSession();

  // 2 date of birth: typed text is kept in v.dobText, the ISO date in v.dob
  const dobMsg = dobErrorText();
  form.append(h("div", { class: "field" + (dobMsg ? " has-error" : ""), id: "dob-field" },
    h("label", { for: "dob", class: "label" }, t("ui.q_dob")),
    h("p", { class: "error-message", id: "dob-error", hidden: !dobMsg }, h("span", { class: "visually-hidden" }, t("ui.error_prefix") + " "), dobMsg || ""),
    dateField({ id: "dob", value: v.dobText !== undefined ? v.dobText : fmtDate(v.dob), max: S.ref, autocomplete: "bday",
      describedBy: "dob-error", onDraft: (txt) => { v.dobText = txt; }, onCommit: commitDob }),
    h("div", { id: "dob-extra" }, dobExtras())));

  // 3 canton
  const cantonSel = h("select", { id: "canton", class: "select", onchange: (e) => { v.canton = e.target.value; } },
    S.meta.cantons.map((c) => h("option", { value: c.id, selected: c.id === v.canton }, `${c.id} – ${c.name}`)));
  form.append(h("div", { class: "field" }, h("label", { for: "canton", class: "label" }, t("ui.q_canton")), cantonSel));

  // 4 requested
  form.append(h("fieldset", { class: "fieldset" },
    h("legend", { class: "fieldset__legend" }, t("ui.q_requested")),
    h("p", { class: "hint" }, t("ui.q_requested_hint")),
    h("div", { class: "checkboxes" }, S.meta.vaccines.map((vid) => choice("checkbox", { id: `req-${vid}`, checked: v.requested.includes(vid),
      onchange: (e) => { v.requested = e.target.checked ? [...v.requested, vid] : v.requested.filter((x) => x !== vid); } },
    t(`vaccine.${vid}`))))));

  // 5-10 health questions
  form.append(h("h2", { class: "h2" }, t("ui.health_title")));
  for (const f of FIRST) {
    form.append(triFieldset(f, t(`q.${f}`), v.facts[f], (val) => { v.facts[f] = val; S.errors = S.errors.filter((e) => e.field !== `f-${f}`); renderErrors(); },
      { hint: S.meta.messages[`q.${f}.hint`] ? t(`q.${f}.hint`) : null }));
  }
  form.append(h("div", { class: "actions" }, h("button", { type: "submit", class: "btn btn--primary", id: "visit-continue",
    disabled: isUnderMinAge() }, t("ui.continue"))));
  return form;
}

function dobErrorText() {
  if (S.visit.dobError) return S.visit.dobError;
  const e = S.errors.find((x) => x.field === "dob");
  return e ? e.text : "";
}

// Under 11 the visit stops here (team feedback, Notes.md): no results, no explainer, no PDF.
// 11 to 15 continue as before, and the engine sends every vaccine to the doctor.
const MIN_AGE = 11;

function isUnderMinAge() {
  const age = ageOn(S.visit.dob, S.ref);
  return age !== null && age >= 0 && age < MIN_AGE;
}

function dobExtras() {
  const age = ageOn(S.visit.dob, S.ref);
  if (age === null || age < 0) return [];
  const callout = age < MIN_AGE
    ? h("div", { class: "callout callout--error", role: "alert" }, h("strong", {}, t("ui.under_11_title")), " ", t("ui.under_11_text"))
    : age < 16 ? h("div", { class: "callout callout--warning" }, h("strong", {}, t("ui.under_16_title")), " ", t("ui.under_16_text")) : null;
  return [h("p", { class: "muted" }, t("ui.age_on", { age, date: fmtDate(S.ref) })), callout].filter(Boolean);
}

// Commit the typed birth date: validate, then update only the age line, the
// under-16 callout and the error in place (no full render while the field is in use).
function commitDob(text) {
  const v = S.visit;
  v.dobText = text;
  v.dobError = "";
  if (!text) v.dob = "";
  else {
    const p = parseDateInput(text);
    if (!p || p.kind !== "exact") { v.dob = ""; v.dobError = t("ui.err_dob_format"); }
    else if (p.date > S.ref) { v.dob = ""; v.dobError = t("ui.err_dob_future"); }
    else v.dob = p.date;
  }
  if (v.dob) S.errors = S.errors.filter((e) => e.field !== "dob");
  updateDobField();
  renderErrors();
  startReads();
}

function updateDobField() {
  const field = document.getElementById("dob-field");
  if (!field) return;
  const msg = dobErrorText();
  field.classList.toggle("has-error", !!msg);
  const err = document.getElementById("dob-error");
  err.hidden = !msg;
  err.replaceChildren(h("span", { class: "visually-hidden" }, t("ui.error_prefix") + " "), msg);
  document.getElementById("dob-extra").replaceChildren(...dobExtras());
  const next = document.getElementById("visit-continue");
  if (next) next.disabled = isUnderMinAge();
}

function renderPageStatus() {
  if (!S.pages.length) return null;
  return h("ul", { class: "page-status" }, S.pages.map((p) => h("li", {},
    h("a", { href: p.url, target: "_blank", rel: "noopener" }, h("img", { src: p.url, alt: t("ui.page_image", { name: p.name }), class: "thumb" })),
    h("span", {}, p.name, " – ", t(`ui.page_${p.status}`), p.error ? ` (${p.error})` : ""))));
}

function validateVisit() {
  const v = S.visit;
  const errs = [];
  if (!v.dob) errs.push({ field: "dob", text: v.dobError || t("ui.err_dob") });
  else if (v.dob > S.ref) errs.push({ field: "dob", text: t("ui.err_dob_future") });
  else if (isUnderMinAge()) errs.push({ field: "dob", text: t("ui.err_under_11") });
  for (const f of FIRST) if (!v.facts[f]) errs.push({ field: `f-${f}`, text: t("ui.err_question", { question: t(`q.${f}`) }) });
  return errs;
}

function submitVisit() {
  S.errors = validateVisit();
  if (S.errors.length) { render(); document.getElementById("error-summary").focus(); return; }
  // No photo and no demo booklet = no booklet (history "no-booklet").
  S.visit.booklet = S.pages.length || S.doses.length ? "photos" : "none";
  S.step = S.visit.booklet === "none" ? "assess" : "review";
  if (!S.visit.demo) S.doses = pageDoses();
  finishUpload();
  render();
  window.scrollTo(0, 0);
  evaluateNow();
}

// ---------------- booklet photos

async function downscale(file) {
  const img = await createImageBitmap(file);
  const scale = Math.min(1, 2000 / Math.max(img.width, img.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(img.width * scale);
  canvas.height = Math.round(img.height * scale);
  canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
  return new Promise((res) => canvas.toBlob(res, "image/jpeg", 0.85));
}

function addPhotos(files) {
  if (S.visit.demo) { S.visit.demo = false; S.pages = []; S.doses = []; }  // real photos replace a loaded demo booklet
  for (const f of files) S.pages.push({ name: f.name, url: URL.createObjectURL(f), file: f, status: "queued", doses: [] });
  refreshPages();
  startReads();
}

function pageDoses() {
  return S.pages.flatMap((p) => p.doses || []).concat(S.doses.filter((d) => d.manual));
}

// Update the page list in place on the visit step (keeps the QR box and the
// field being typed in untouched); elsewhere a normal render.
function refreshPages() {
  const box = S.step === "visit" && document.getElementById("page-status");
  if (box) box.replaceChildren(...[renderPageStatus()].filter(Boolean));
  else render();
}

function dropZone() {
  const zone = h("label", { class: "dropzone", for: "photos" },
    h("span", { class: "label" }, t("ui.drop_label")),
    h("span", { class: "hint", id: "photos-hint" }, t("ui.drop_hint")),
    h("input", { type: "file", id: "photos", class: "visually-hidden", accept: "image/*", multiple: true,
      "aria-labelledby": "photos-picker", "aria-describedby": "photos-hint",
      onchange: (e) => { addPhotos([...e.target.files]); e.target.value = ""; } }),
    h("span", { class: "btn btn--secondary dropzone__picker", id: "photos-picker" },
      CHOOSE_PHOTOS_TEXT[S.lang] || CHOOSE_PHOTOS_TEXT.en));
  zone.addEventListener("dragover", (e) => { e.preventDefault(); zone.classList.add("is-over"); });
  zone.addEventListener("dragleave", () => zone.classList.remove("is-over"));
  zone.addEventListener("drop", (e) => {
    e.preventDefault(); zone.classList.remove("is-over");
    const files = [...e.dataTransfer.files].filter((f) => f.type.startsWith("image/"));
    if (files.length) addPhotos(files);
  });
  return zone;
}

// ---------------- phone upload via QR code (see backend/navigator/upload.py)
// S.upload = { id, token, url, svg, state: loading|ready|error|finished|expired, connected,
//              fetched: Set of image indexes, pending: [promises], es, poll, node }

function qrNode() {
  if (!S.upload) S.upload = { state: "loading", fetched: new Set(), pending: [] };
  if (!S.upload.node) S.upload.node = h("div", { class: "qr-box" });
  updateQr();
  return S.upload.node;
}

function updateQr() {
  const u = S.upload;
  if (!u || !u.node) return;
  const parts = [h("p", { class: "label" }, t("ui.qr_label"))];
  if (u.state === "ready" && u.svg) {
    parts.push(u.svg.cloneNode(true), h("p", { class: "small muted qr-box__url" }, u.url.replace(/\?t=.*$/, "")));
    if (/^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)) parts.push(h("p", { class: "small warn-text" }, t("ui.qr_localhost")));
  } else if (u.state === "loading") parts.push(h("p", { class: "muted" }, t("ui.qr_loading")));
  else if (u.state === "error") parts.push(h("p", { class: "muted" }, t("ui.qr_unavailable")));
  if (u.connected && u.state !== "finished") parts.push(h("p", { class: "small", role: "status" }, h("strong", {}, t("ui.phone_connected"))));
  if (u.state === "finished") parts.push(h("p", { class: "small", role: "status" }, t("ui.phone_finished", { n: u.fetched.size - (u.lost || 0) })));
  if (u.state === "expired" || u.state === "finished" || u.state === "error") {
    parts.push(h("button", { type: "button", class: "btn btn--link", onclick: () => newUploadSession() }, t("ui.qr_new")));
  }
  u.node.replaceChildren(...parts);
}

function ensureUploadSession() {
  if (S.upload && (S.upload.id || S.upload.creating || ["error", "finished", "expired"].includes(S.upload.state))) return;
  newUploadSession();
}

async function newUploadSession() {
  closeUpload(false);
  const node = S.upload && S.upload.node;
  S.upload = { state: "loading", fetched: new Set(), pending: [], node, creating: true };
  updateQr();
  const u = S.upload;
  try {
    const res = await api("/api/upload-sessions", {});
    if (S.upload !== u) { deleteSession(res.id, res.token); return; }
    Object.assign(u, { id: res.id, token: res.token, url: res.upload_url, state: res.qr_svg ? "ready" : "error", creating: false });
    if (res.qr_svg) {
      const doc = new DOMParser().parseFromString(res.qr_svg, "image/svg+xml");
      const svg = document.importNode(doc.documentElement, true);
      svg.setAttribute("class", "qr-box__code");
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", t("ui.qr_label"));
      u.svg = svg;
    }
  } catch (e) {
    Object.assign(u, { state: "error", creating: false });
  }
  updateQr();
  if (u.id) listenUpload(u);
}

function uploadPath(u, path = "") {
  return `/api/upload-sessions/${encodeURIComponent(u.id)}${path}?t=${encodeURIComponent(u.token)}`;
}

function listenUpload(u) {
  if (!window.EventSource) { pollUpload(u); return; }
  const es = new EventSource(uploadPath(u, "/events"));
  u.es = es;
  es.addEventListener("phone_connected", () => { u.connected = true; updateQr(); });
  es.addEventListener("image", (e) => fetchUploadImage(u, JSON.parse(e.data).n));
  es.addEventListener("done", () => finishUpload());
  es.addEventListener("expired", () => uploadExpired(u));
  // Proxies that block Server-Sent Events: fall back to polling the status every 1.5 s.
  const fallback = () => { if (S.upload === u && u.es === es && !u.poll) { es.close(); u.es = null; pollUpload(u); } };
  es.onerror = fallback;
  // Proxies that hold the stream back without an error (e.g. a Cloudflare quick tunnel):
  // the server sends "hello" first; if it has not arrived after 4 s, poll instead.
  es.addEventListener("hello", () => { u.sseOk = true; });
  setTimeout(() => { if (!u.sseOk) fallback(); }, 4000);
}

function pollUpload(u) {
  u.poll = setInterval(async () => {
    if (S.upload !== u) { clearInterval(u.poll); return; }
    let st;
    try {
      const res = await fetch(uploadPath(u));
      if (res.status === 410 || res.status === 403) { uploadExpired(u); return; }
      st = await res.json();
    } catch (e) { return; }
    if (st.connected && !u.connected) { u.connected = true; updateQr(); }
    for (let n = 0; n < st.count; n++) fetchUploadImage(u, n);
    if (st.done) finishUpload();
  }, 1500);
}

// A phone photo takes exactly the same path as a file chosen on the desktop.
function fetchUploadImage(u, n) {
  if (u.fetched.has(n)) return;
  u.fetched.add(n);
  const p = (async () => {
    try {
      const res = await fetch(uploadPath(u, `/images/${n}`));
      // 410: the server already handed this photo over (read once) and dropped it; a retry cannot help.
      if (res.status === 410) { u.lost = (u.lost || 0) + 1; return; }
      if (!res.ok) { u.fetched.delete(n); return; }
      const blob = await res.blob();
      const type = blob.type || "image/jpeg";
      addPhotos([new File([blob], `phone-${n + 1}.${type === "image/png" ? "png" : "jpg"}`, { type })]);
    } catch (e) { u.fetched.delete(n); }
  })();
  u.pending.push(p);
}

function uploadExpired(u) {
  if (S.upload !== u) return;
  closeUpload(false);
  if (!u.fetched.size) { newUploadSession(); return; }   // nothing received yet: swap the QR silently
  u.state = "expired"; u.id = null;
  updateQr();
}

// Photos handed over (phone pressed "done", or the pharmacist continued): delete the session.
async function finishUpload() {
  const u = S.upload;
  if (!u || !u.id) return;
  const { id, token } = u;
  closeUpload(false);
  await Promise.allSettled(u.pending);
  deleteSession(id, token);
  if (S.upload !== u) return;
  // Nothing came from the phone: drop the used session; a fresh one is made when the box shows again.
  if (!u.fetched.size) S.upload = { state: "loading", fetched: new Set(), pending: [], node: u.node };
  else { u.id = null; u.state = "finished"; }
  updateQr();
}

function closeUpload(forget) {
  const u = S.upload;
  if (!u) return;
  if (u.es) { u.es.close(); u.es = null; }
  if (u.poll) { clearInterval(u.poll); u.poll = null; }
  if (forget) { if (u.id) deleteSession(u.id, u.token); S.upload = null; }
}

function deleteSession(id, token) {
  fetch(`/api/upload-sessions/${encodeURIComponent(id)}?t=${encodeURIComponent(token)}`, { method: "DELETE", keepalive: true }).catch(() => {});
}

window.addEventListener("pagehide", () => closeUpload(true));

function startReads() {
  if (!S.visit.dob) return;
  S.pages.forEach((p, i) => { if (p.status === "queued" && p.file) readPage(p, i); });
}

async function readPage(p, i) {
  p.status = "reading"; refreshPages();
  try {
    const blob = await downscale(p.file);
    const fd = new FormData();
    fd.append("image", blob, "page.jpg");
    fd.append("dob", S.visit.dob);
    fd.append("reference_date", S.ref);
    fd.append("page", `p${i + 1}`);
    const res = await api("/api/read-booklet", fd);
    p.doses = res.doses; p.status = "done";
  } catch (e) {
    p.status = "error"; p.error = e.status === 503 ? t("ui.reader_unavailable") : e.message;
  }
  if (S.step !== "visit" && !S.visit.demo) { S.doses = pageDoses(); evaluateNow(); }
  refreshPages();
}

async function loadDemo() {
  const d = await api(`/api/demo/${S.visit.demoId}?reference_date=${S.ref}`);
  S.visit.dob = d.dob; S.visit.dobText = fmtDate(d.dob); S.visit.dobError = ""; S.visit.canton = d.canton;
  S.pages = d.pages.map((p, i) => ({ name: `${d.id} · ${i + 1}`, url: p.image, status: "done", doses: [] }));
  S.doses = d.doses;
  S.visit.demo = true;
  S.errors = S.errors.filter((e) => !["dob", "demo-id", "booklet-photos"].includes(e.field));
  render();
}

// ---------------- step 2: booklet review

const ENGINE = () => S.meta.vaccines;

function renderReview() {
  const wrap = h("div", { class: "review" },
    h("h1", { class: "h1" }, t("ui.review_title")),
    h("p", { class: "lead" }, t("ui.review_lead")));
  if (S.pages.length) {
    wrap.append(h("div", { class: "pages" }, S.pages.map((p) => h("a", { href: p.url, target: "_blank", rel: "noopener", class: "pages__item" },
      h("img", { src: p.url, alt: t("ui.page_image", { name: p.name }), class: "pages__img" }),
      h("span", { class: "muted" }, p.name, p.status !== "done" ? ` – ${t(`ui.page_${p.status}`)}` : "")))));
  }
  // Values the reader was not highly sure of are left empty: the pharmacist enters them by hand.
  const manual = S.doses.filter(needsEntry).length;
  if (manual) wrap.append(h("div", { class: "callout callout--warning" }, h("span", { class: "visually-hidden" }, t("ui.important") + ": "), t("ui.review_manual", { n: manual })));
  const uncertain = S.doses.filter((d) => isUncertain(d) && !needsEntry(d)).length;
  if (uncertain) wrap.append(h("div", { class: "callout callout--warning" }, h("span", { class: "visually-hidden" }, t("ui.important") + ": "), t("ui.review_uncertain", { n: uncertain })));

  const byVac = new Map();
  for (const d of S.doses) { const k = d.vaccine; if (!byVac.has(k)) byVac.set(k, []); byVac.get(k).push(d); }
  const order = [...ENGINE(), ...[...byVac.keys()].filter((k) => !ENGINE().includes(k))];
  // The booklet step only shows what was read: no status and no recommendation here. Those
  // come after the follow-up questions (Marek, 05.12.2026). Entries in date order.
  for (const vac of order) {
    const list = byVac.get(vac);
    if (!list && !ENGINE().includes(vac)) continue;
    if (list) list.sort((a, b) => doseSortKey(a).localeCompare(doseSortKey(b)));
    wrap.append(h("section", { class: "summary-group" },
      h("h2", { class: "h3 summary-group__title" }, t(`vaccine.${vac}`)),
      list ? h("dl", { class: "summary-list" }, list.map(renderDoseRow)) : h("p", { class: "muted" }, t("ui.no_entries"))));
  }
  wrap.append(h("div", { class: "actions" },
    h("button", { type: "button", class: "btn btn--secondary", onclick: addManual }, t("ui.add_entry")),
    h("button", { type: "button", class: "btn btn--link", onclick: () => { S.step = "visit"; render(); } }, t("ui.back")),
    h("button", { type: "button", class: "btn btn--primary", onclick: () => { S.step = "assess"; S.editing = null; render(); window.scrollTo(0, 0); evaluateNow(); } }, t("ui.confirm_list"))));
  return wrap;
}

// One status style everywhere: bold text with a left rule, in the palette only. Red marks what
// needs action today; dark marks what needs a person to decide; grey is the rest. The text always
// carries the meaning, the colour only helps scanning.
const VERDICT_TONE = {
  "give-here": "red",
  doctor: "dark", postpone: "dark", "dont-know": "dark", pending: "dark",
  "not-yet": "neutral", "nothing-due": "neutral",
};

function statusMark(tone, text) {
  return h("span", { class: `status status--${tone}` }, text);
}

function isUncertain(d) {
  const set = new Set(S.meta.uncertain_flags);
  return (d.flags || []).some((f) => set.has(f));
}

const MANUAL_FLAGS = ["date-check-manually", "dose-check-manually"];

function needsEntry(d) {
  return (d.flags || []).some((f) => MANUAL_FLAGS.includes(f));
}

// Sort key for the review list: the date as written (exact, month, year, first candidate);
// entries without a date last.
function doseSortKey(d) {
  const k = d.date.kind;
  if (k === "exact") return d.date.date;
  if (k === "partial") return `${d.date.year}-${String(d.date.month || 0).padStart(2, "0")}`;
  if (k === "candidates" && d.date.dates.length) return d.date.dates[0];
  return "9999";
}

// "Dose 2 of 3" or "Booster": from the booklet itself, or from the dates and the documented
// schedule (backend/navigator/booklet/series.py). Display only; the engine counts doses itself.
function seriesOf(d) {
  return S.evaluation && (S.evaluation.series || []).find((x) => x.id === d.id);
}

// The dose shown for an entry: from the booklet, from the edit form, or counted from the dates.
function shownDose(d) {
  const l = seriesOf(d);
  return { l, n: l ? l.n : d.dose_no, of: l ? l.of : d.dose_of, booster: l ? l.booster : d.booster };
}

function doseLabel(d) {
  const { l, n, of, booster } = shownDose(d);
  if (!n && !booster) return null;
  const text = booster ? t("ui.booster") : of ? t("ui.dose_of", { n, of }) : t("ui.dose_no", { n });
  const fromDates = l && l.source === "dates";
  return h("span", { class: "dose-label" }, " · ", h("strong", {}, text),
    fromDates ? h("span", { class: "small muted" }, ` (${t("ui.dose_from_dates")})`) : null,
    l && l.late ? h("span", { class: "small muted" }, ` · ${t("ui.dose_late")}`) : null);
}

function renderDoseRow(d) {
  const uncertain = isUncertain(d);
  if (S.editing === d.id) return renderDoseEdit(d);
  const flags = (d.flags || []).map((f) => t(`flag.${f}`));
  const dateMissing = (d.flags || []).includes("date-check-manually");
  return h("div", { class: "summary-list__row" + (uncertain ? " is-uncertain" : "") },
    h("dt", { class: "summary-list__key" }, dateMissing ? h("span", { class: "flag-text" }, h("strong", {}, t("ui.date_enter"))) : doseDateText(d.date)),
    h("dd", { class: "summary-list__value" },
      h("span", { class: "as-read" }, d.product_as_read || t(`vaccine.${d.vaccine}`)),
      doseLabel(d),
      d.provenance !== "documented" ? h("span", { class: "small muted" }, ` · ${t(`provenance_short.${d.provenance}`)}`) : null,
      flags.length ? h("p", { class: uncertain ? "flag-text" : "muted" }, uncertain ? h("strong", {}, t("ui.check") + ": ") : null, flags.join(" · ")) : null,
      dateMissing && d.date_as_read ? h("p", { class: "small muted" }, t("ui.read_unsure", { text: d.date_as_read })) : null,
      d.confirmed ? h("p", { class: "small confirmed-text" }, t("ui.confirmed")) : null),
    h("dd", { class: "summary-list__actions" },
      canConfirm(d) ? h("button", { type: "button", class: "btn btn--secondary btn--small", onclick: () => confirmDose(d) },
        t("ui.confirm_entry"), h("span", { class: "visually-hidden" }, ` ${d.product_as_read || ""} ${doseDateText(d.date)}`)) : null,
      h("button", { type: "button", class: "btn btn--link", onclick: () => { S.editing = d.id; render(); } },
        t(needsEntry(d) ? "ui.enter" : "ui.change"), h("span", { class: "visually-hidden" }, ` ${d.product_as_read || ""} ${doseDateText(d.date)}`))));
}

// "Confirm" = the pharmacist compared the row with the booklet and it was read right: same as
// opening "Change" and saving without changes (flags cleared), in one click. Not offered when
// something is missing (a date or dose to enter, several possible dates, an unknown product):
// that needs "Change" / "Enter".
function canConfirm(d) {
  return isUncertain(d) && !needsEntry(d) && d.vaccine !== "unknown" && !["candidates", "unknown"].includes(d.date.kind);
}

function confirmDose(d) {
  d.flags = [];
  d.confirmed = true;
  render();
  evaluateNow();
}

function renderDoseEdit(d) {
  // Free text here (MM.JJJJ, JJJJ and "?" are valid too), same field and calendar as the birth date.
  const dateBox = dateField({ id: `edit-date-${d.id}`, value: d.date.kind === "candidates" || d.date.kind === "unknown" ? "" : doseDateText(d.date),
    partial: true, max: S.ref, describedBy: `edit-date-${d.id}-hint`,
    defaultYear: d.date.kind === "candidates" ? +d.date.dates[0].slice(0, 4) : +S.ref.slice(0, 4) });
  const dateIn = dateBox.querySelector("input");
  const vacSel = h("select", { id: `edit-vac-${d.id}`, class: "select" },
    [...ENGINE(), "mmr", "hepb", "hepa", "hepab", "hpv", "varicella", "yellow-fever", "typhoid", "rabies", "cholera", "unknown"]
      .map((v) => h("option", { value: v, selected: v === d.vaccine }, t(`vaccine.${v}`))));
  const provSel = h("select", { id: `edit-prov-${d.id}`, class: "select" },
    ["documented", "patient-reported", "transcribed"].map((p) => h("option", { value: p, selected: p === d.provenance }, t(`provenance.${p}`))));
  // The dose fields show what the row shows, also a number counted from the dates (Marek, 06.12.2026).
  const shown = shownDose(d);
  const doseIn = h("input", { type: "number", id: `edit-dose-${d.id}`, class: "input", min: 1, max: 9, inputmode: "numeric",
    value: shown.booster ? "" : (shown.n ?? ""), "aria-describedby": `edit-dose-${d.id}-hint` });
  const boosterBox = choice("checkbox", { id: `edit-booster-${d.id}`, checked: !!shown.booster }, t("ui.edit_booster"));
  const err = h("p", { class: "error-message", hidden: true });
  const candidates = d.date.kind === "candidates" ? h("p", { class: "hint" }, t("ui.edit_candidates", { dates: doseDateText(d.date) })) : null;
  return h("div", { class: "summary-list__row is-editing" },
    h("div", { class: "edit-grid" },
      h("div", { class: "field" }, h("label", { for: dateIn.id, class: "label" }, t("ui.edit_date")), h("p", { class: "hint", id: `edit-date-${d.id}-hint` }, t("ui.edit_date_hint")), candidates, err, dateBox),
      h("div", { class: "field" }, h("label", { for: vacSel.id, class: "label" }, t("ui.edit_vaccine")), vacSel),
      h("div", { class: "field" }, h("label", { for: provSel.id, class: "label" }, t("ui.edit_provenance")), provSel),
      h("div", { class: "field" }, h("label", { for: doseIn.id, class: "label" }, t("ui.edit_dose_no")),
        h("p", { class: "hint", id: `edit-dose-${d.id}-hint` }, t("ui.edit_dose_no_hint")), doseIn, boosterBox),
      h("p", { class: "muted" }, t("ui.as_read"), ": ", d.product_as_read || "–",
        (d.flags || []).includes("date-check-manually") && d.date_as_read ? ` · ${t("ui.read_unsure", { text: d.date_as_read })}` : "")),
    h("div", { class: "actions" },
      h("button", { type: "button", class: "btn btn--primary", onclick: () => {
        const date = dateIn.value.trim() === "" && d.date.kind === "candidates" ? d.date : parseDateInput(dateIn.value);
        if (!date) { err.hidden = false; err.textContent = t("ui.err_date_format"); dateIn.focus(); return; }
        const vaccine = vacSel.value;
        const changedVac = vaccine !== d.vaccine;
        const doseNo = parseInt(doseIn.value, 10) >= 1 ? parseInt(doseIn.value, 10) : null;
        const booster = boosterBox.querySelector("input").checked;
        // Left as counted from the dates: stays counted, so it follows a corrected date.
        // Changed: it becomes the entry's own number (or booster), as if written in the booklet.
        const counted = shown.l && shown.l.source === "dates";
        const unchanged = booster === !!shown.booster && (booster || doseNo === (shown.n ?? null));
        const dose = counted && unchanged ? { dose_no: d.dose_no, dose_of: d.dose_of, booster: d.booster }
          : { dose_no: booster ? null : doseNo, dose_of: booster || !doseNo ? null : (d.dose_of || shown.of || null), booster };
        Object.assign(d, { date, vaccine, provenance: provSel.value, ...dose,
          flags: date.kind === "candidates" ? d.flags : [] });
        if (changedVac) Object.assign(d, defaultsFor(vaccine));
        S.editing = null; render(); evaluateNow();
      } }, t("ui.save")),
      h("button", { type: "button", class: "btn btn--link", onclick: () => { S.doses = S.doses.filter((x) => x !== d); S.editing = null; render(); evaluateNow(); } }, t("ui.remove")),
      h("button", { type: "button", class: "btn btn--link", onclick: () => { if (d.manual && !d.date.kind) S.doses = S.doses.filter((x) => x !== d); S.editing = null; render(); } }, t("ui.cancel"))));
}

function defaultsFor(vaccine) {
  const antigens = { dtp: ["d", "T"], mening: ["MenACWY"], zoster: ["VZV"], pneumo: [] }[vaccine] || [vaccine];
  return { antigens, valency: null, product_kind: vaccine === "zoster" ? "unknown" : null };
}

function addManual() {
  const id = `m${Date.now()}`;
  S.doses.push({ id, vaccine: "dtp", ...defaultsFor("dtp"), date: { kind: "unknown" }, provenance: "documented", product_as_read: null, flags: [], manual: true });
  S.editing = id;
  render();
}

// ---------------- step 3: follow-ups and results

function buildCase() {
  const v = S.visit;
  const facts = { ...v.facts };
  const history = v.booklet === "none" ? "no-booklet" : S.doses.map(({ manual, confirmed, ...d }) => d);
  return { dob: v.dob, canton: v.canton, reference_date: S.ref, history, facts, requested: v.requested };
}

let evalTimer = null;
function evaluateNow() {
  clearTimeout(evalTimer);
  evalTimer = setTimeout(async () => {
    const seq = ++S.evalSeq;
    try {
      const ev = await api("/api/evaluate", { case: buildCase(), lang: S.lang });
      if (seq !== S.evalSeq) return;
      S.evaluation = ev;
      S.evalError = null;
      trackQuestions(ev);
    } catch (e) {
      S.evalError = e.message;
    }
    render();
    if (!document.getElementById("explainer").hidden) openExplainer(S.explainerLang, { scroll: false });
  }, 60);
}

function setFact(id, val) { S.visit.facts[id] = val; evaluateNow(); }

function renderAssess() {
  const ev = S.evaluation;
  const wrap = h("div", { class: "assess" });
  const age = ageOn(S.visit.dob, S.ref);
  wrap.append(h("h1", { class: "h1" }, t("ui.assess_title")),
    h("p", { class: "lead" }, t("ui.assess_lead", { age, canton: S.visit.canton, date: fmtDate(S.ref) })));
  if (S.evalError) wrap.append(h("div", { class: "callout callout--error" }, t("ui.eval_error"), " ", S.evalError));
  if (!ev) { wrap.append(h("p", { class: "muted" }, t("ui.loading"))); return wrap; }

  for (const w of ev.general_warnings.slice(0, 2)) wrap.append(warningCallout(w.text));

  // follow-up questions: every question shown in this visit stays in its row
  if (S.fu.seen.length) {
    wrap.append(renderFollowups(ev));
  } else {
    wrap.append(h("p", { class: "callout callout--info" }, t("ui.no_followups")));
  }

  // A fixed colgroup keeps results aligned as answers and verdicts change.
  const columns = ["due_q", "today", "vaccine", "where", "insurance", "why"];
  const table = h("table", { class: "table results" },
    h("caption", { class: "visually-hidden" }, t("ui.results_caption")),
    h("colgroup", {}, columns.map((col) => h("col", { class: `results__col--${col}` }))),
    h("thead", {}, h("tr", {},
      columns.map((col) => h("th", { scope: "col" }, t(`ui.col_${col}`))))));
  const body = h("tbody", {});
  for (const r of ev.results) {
    // Dev check: an open ("dont-know") result must always name what decides it.
    console.assert(r.verdict !== "dont-know" || (r.open && r.open.length > 0), `dont-know without a deciding fact: ${r.vaccine}`);
    renderResultRows(r).forEach((row) => body.append(row));
  }
  table.append(body);
  wrap.append(h("h2", { class: "h2" }, t("ui.results_title")), h("div", { class: "table-wrap results-wrap" }, table));

  if (ev.bonus.length) {
    wrap.append(h("section", { class: "bonus" }, h("h2", { class: "h3" }, t("ui.bonus_title")), h("p", { class: "hint" }, t("ui.bonus_hint")),
      h("ul", {}, ev.bonus.map((b) => h("li", {}, `${b.name}: ${doseDateText(b.date)}`, b.live ? h("span", { class: "small muted" }, ` · ${t("ui.live_vaccine")}`) : null)))));
  }
  wrap.append(h("div", { class: "actions" },
    h("button", { type: "button", class: "btn btn--primary", onclick: () => openExplainer(S.explainerLang || S.lang) }, t("ui.open_explainer")),
    h("button", { type: "button", class: "btn btn--secondary", "aria-expanded": String(S.briefing.open), "aria-controls": "briefing-form",
      onclick: () => toggleBriefingForm(!S.briefing.open) }, t("ui.briefing")),
    S.visit.booklet !== "none" ? h("button", { type: "button", class: "btn btn--secondary", onclick: () => { S.step = "review"; render(); } }, t("ui.back_to_booklet")) : null,
    h("button", { type: "button", class: "btn btn--link", onclick: () => { S.step = "visit"; render(); } }, t("ui.change_answers")),
    h("button", { type: "button", class: "btn btn--link", onclick: newVisit }, t("ui.new_visit"))));
  if (S.briefing.open) wrap.append(briefingForm());
  const { calculationTime } = RESULT_UI_TEXT[S.lang] || RESULT_UI_TEXT.en;
  wrap.append(h("p", { class: "muted small" }, calculationTime.replace("{ms}", ev.server_ms)));
  return wrap;
}

function warningCallout(text) {
  return h("div", { class: "callout callout--warning" }, h("span", { class: "visually-hidden" }, t("ui.important") + ": "), text);
}

// Keep questions in their original order. A question that becomes relevant again
// leaves the manually hidden set and stays visible when it is answered again.
function trackQuestions(ev) {
  const seen = S.fu.seen;
  for (const q of ev.questions) {
    const i = seen.findIndex((x) => x.id === q.id);
    if (i >= 0) seen[i] = q; else seen.push(q);
  }
  const open = new Set(ev.questions.map((q) => q.id));
  S.fu.hidden = S.fu.hidden.filter((id) => !open.has(id));
}

// open: the server still asks it; answered: the pharmacist answered it; moot: no longer
// needed because of another answer (kept in place, greyed, so nothing below moves).
function questionState(q, open) {
  if (open.has(q.id)) return "open";
  if (q.kind === "entry") {
    const d = S.doses.find((x) => x.id === q.dose_id);
    const chosen = d && d.date.kind === "exact" && q.options.includes(d.date.date);
    return chosen || S.visit.facts[q.id] === "unknown" ? "answered" : "moot";
  }
  return S.visit.facts[q.id] ? "answered" : "moot";
}

function renderFollowups(ev) {
  const open = new Set(ev.questions.map((q) => q.id));
  const state = new Map(S.fu.seen.map((q) => [q.id, questionState(q, open)]));
  const done = S.fu.seen.filter((q) => state.get(q.id) !== "open").length;
  const allDone = done === S.fu.seen.length;
  const folded = S.fu.collapsed;
  const isHidden = (q) => folded && S.fu.hidden.includes(q.id);
  // The bar is there from the start (disabled until something is answered), so its
  // appearance never pushes the rows down.
  const bar = h("button", { type: "button", class: "fu-bar", "aria-expanded": String(!folded), "aria-controls": "fu-body",
    disabled: !done,
    onclick: () => {
      S.fu.collapsed = !S.fu.collapsed;
      // Folding hides the rows answered so far; rows answered later stay until the next fold.
      S.fu.hidden = S.fu.collapsed ? S.fu.seen.filter((q) => state.get(q.id) !== "open").map((q) => q.id) : [];
      render();
      if (S.fu.collapsed) bringFollowupsIntoView();
    } },
  h("span", { class: "fu-bar__arrow", "aria-hidden": "true" }, folded ? "▸" : "▾"),
  " ", t(allDone ? "ui.fu_all_answered" : "ui.fu_answered", { n: done }));
  const rowFor = (q) => {
    const row = q.kind === "entry" ? renderEntryQuestion(q) : renderFactQuestion(q);
    const st = state.get(q.id);
    if (st !== "open") row.classList.add("fu-row--done");
    if (st === "moot") {
      row.classList.add("fu-row--moot");
      row.querySelector(".fu-table__affects").textContent = t("ui.fu_not_needed");
    }
    if (isHidden(q)) row.hidden = true;
    const listRow = row.listRow;   // the official list, in a full-width row under the question
    if (listRow && row.hidden) listRow.hidden = true;
    return listRow ? [row, listRow] : [row];
  };
  // Questions in the order they were first shown; a change of kind starts a new table, so a
  // new question always lands at the very bottom.
  const tables = [];
  for (const q of S.fu.seen) {
    const kind = q.kind === "entry" ? "entries" : "facts";
    if (!tables.length || tables[tables.length - 1].kind !== kind) tables.push({ kind, rows: [] });
    tables[tables.length - 1].rows.push(...rowFor(q));
  }
  const body = h("div", { id: "fu-body", hidden: S.fu.seen.every(isHidden) },
    h("p", { class: "hint" }, t("ui.followups_hint")),
    tables.map((x) => questionTable(x.kind, t(x.kind === "entries" ? "ui.fu_entry_stem" : "ui.fu_stem"), x.rows)));
  return h("section", { class: "followups", "aria-labelledby": "fu-title" },
    h("h2", { class: "h2", id: "fu-title" }, t("ui.followups_title")), bar, body);
}

// Folding removes the answered rows, so the page shrinks and the pharmacist is left far
// below the section. Bring the folded bar back to the top of the screen; only when it is
// above the viewport, so a fold that is already in view never jumps.
function bringFollowupsIntoView() {
  const sec = document.querySelector(".followups");
  if (sec && sec.getBoundingClientRect().top < 0) sec.scrollIntoView({ behavior: "smooth", block: "start" });
}

// Column widths are measured once on the first render (so they fit the screen), then locked
// with table-layout: fixed, so answering never re-flows the table. A resize measures again.
function lockFollowupWidths() {
  for (const table of document.querySelectorAll(".fu-table:not(.is-locked)")) {
    const row = [...table.tBodies[0].rows].find((r) => !r.hidden && r.cells.length === 4);
    if (!row) continue;
    const widths = [...row.cells].map((c) => c.getBoundingClientRect().width);
    if (widths.some((w) => w <= 0)) continue;
    S.fu.widths[table.dataset.kind] = widths;
    applyWidths(table, widths);
  }
}

function applyWidths(table, widths) {
  table.insertBefore(h("colgroup", {}, widths.map((w) => h("col", { style: `width:${Math.round(w)}px` }))), table.tHead);
  table.classList.add("is-locked");
}

let resizeTimer = null;
window.addEventListener("resize", () => {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { S.fu.widths = {}; if (S.step === "assess") render(); }, 200);
});

// Follow-ups as one compact table: the question stem once, then one row per fact with a
// short label. The full question stays the accessible description of each row.
function questionTable(kind, stem, rows) {
  const table = h("table", { class: "fu-table", "data-kind": kind },
    h("caption", { class: "fu-table__stem" }, stem),
    h("thead", { class: "visually-hidden" }, h("tr", {},
      h("th", { scope: "col" }, t("ui.fu_col_question")), h("th", { scope: "col" }, t("ui.fu_col_answer")),
      h("th", { scope: "col" }, t("ui.fu_col_affects")), h("th", { scope: "col" }, t("ui.fu_col_list")))),
    h("tbody", {}, rows));
  if (S.fu.widths[kind]) applyWidths(table, S.fu.widths[kind]);
  return h("div", { class: "table-wrap" }, table);
}

function questionRow(id, label, fullText, hint, radios, affects, list) {
  return h("tr", {},
    h("th", { scope: "row", class: "fu-table__label" },
      h("span", { id: `${id}-label` }, label),
      h("span", { class: "visually-hidden", id: `${id}-desc` }, fullText),
      hint ? h("span", { class: "small muted fu-table__hint" }, hint) : null),
    h("td", {}, h("div", { class: "radios radios--inline", role: "radiogroup", "aria-labelledby": `${id}-label`, "aria-describedby": `${id}-desc` }, radios)),
    h("td", { class: "small muted fu-table__affects" }, affects),
    h("td", {}, list || ""));
}

function renderFactQuestion(q) {
  const id = `fu-${q.id}`;
  const name = `tri-${id}`;
  const value = S.visit.facts[q.id];
  const opt = (v, label) => choice("radio", { id: v === "yes" ? `f-${id}` : `f-${id}-${v}`, name, value: v, checked: value === v, onchange: () => setFact(q.id, v) }, label);
  // The official list opens in its own full-width row under the question: the last column is
  // narrow once the widths are locked, and a long list there would be cut off.
  const listId = `${id}-list`;
  const listOpen = S.fu.openLists.has(q.id);
  const listRow = q.list ? h("tr", { id: listId, class: "fu-list-row", hidden: !listOpen },
    h("td", { colspan: "4" }, h("div", { class: "fu-list" },
      h("p", { class: "muted small" }, t("ui.list_source", { source: q.list.source || "" })),
      // Official list, word for word: never translated, also not by the browser.
      h("ul", { class: "risk-list", lang: "de", translate: "no" }, q.list.items.map((x) => h("li", {}, x)))))) : null;
  const list = q.list ? h("button", { type: "button", class: "btn btn--link fu-list-toggle", "aria-expanded": String(listOpen), "aria-controls": listId,
    onclick: (e) => {
      listRow.hidden = !listRow.hidden;
      if (listRow.hidden) S.fu.openLists.delete(q.id); else S.fu.openLists.add(q.id);
      e.currentTarget.setAttribute("aria-expanded", String(!listRow.hidden));
      e.currentTarget.querySelector(".fu-list-toggle__arrow").textContent = listRow.hidden ? "▸" : "▾";
    } },
  h("span", { class: "fu-list-toggle__arrow", "aria-hidden": "true" }, listOpen ? "▾" : "▸"), " ", t("ui.show_list")) : null;
  const short = S.meta.messages[`q.${q.id}.short`] ? t(`q.${q.id}.short`) : q.text;
  const row = questionRow(id, short, q.text, q.hint || null,
    [opt("yes", t("tri.yes")), opt("no", t("tri.no")), opt("unknown", t("tri.unknown"))],
    t("ui.affects", { vaccines: q.vaccine_names.join(", ") }), list);
  row.listRow = listRow;
  return row;
}

function renderEntryQuestion(q) {
  const d = S.doses.find((x) => x.id === q.dose_id);
  const name = `entry-${q.dose_id}`;
  const opts = q.options.map((iso, i) => choice("radio", { id: `${name}-${i}`, name,
    checked: !!d && d.date.kind === "exact" && d.date.date === iso,
    onchange: () => { d.date = { kind: "exact", date: iso }; d.flags = []; evaluateNow(); } }, fmtDate(iso)));
  opts.push(choice("radio", { id: `${name}-u`, name, checked: S.visit.facts[q.id] === "unknown", onchange: () => setFact(q.id, "unknown") }, t("tri.unknown")));
  const asRead = t("ui.entry_as_read", { product: d ? d.product_as_read || "" : "", date: d ? doseDateText(d.date) : "" });
  return questionRow(name, t("ui.entry_label", { date: d ? doseDateText(d.date) : "" }), `${q.text} ${asRead}`, d && d.product_as_read ? d.product_as_read : null,
    opts, t("ui.affects", { vaccines: q.vaccine_names.join(", ") }), null);
}

// Two separate answers per vaccine: "Is a dose due?" (status + next dose) and
// "May we give it here today?" (verdict). A due dose with an open verdict is not a contradiction.
function renderResultRows(r) {
  const id = `res-${r.vaccine}`;
  const why = r.verdict === "doctor" && r.doctor_reasons.length ? r.doctor_reasons[0].text :
    r.verdict === "pending" ? t("ui.waiting_for", { questions: r.text.pending_on.join(", ") }) :
      r.verdict === "dont-know" && r.open.length ? `${r.open[0].label}: ${r.open[0].clarify}` :
        (r.reasons[0] ? r.reasons[0].text : "");
  const toggle = h("button", { type: "button", class: "btn btn--link row-toggle", "aria-expanded": "false", "aria-controls": `${id}-details`,
    onclick: (e) => { const det = document.getElementById(`${id}-details`); det.hidden = !det.hidden; e.currentTarget.setAttribute("aria-expanded", String(!det.hidden)); } },
    t("ui.details"), h("span", { class: "visually-hidden" }, ` ${r.text.vaccine}`));
  const main = h("tr", { class: `results__row verdict-${r.verdict}` },
    h("td", {}, h("div", {}, h("strong", {}, r.text.status)), dueCell(r)),
    h("td", {}, statusMark(VERDICT_TONE[r.verdict] || "neutral", r.text.verdict)),
    h("th", { scope: "row" }, r.text.vaccine,
      r.text.dose_kind && r.verdict !== "nothing-due" ? h("div", { class: "small muted" }, r.text.dose_kind) : null,
      r.requested ? h("div", { class: "small muted" }, t("ui.requested")) : null),
    h("td", {}, r.status === "not-recommended" ? h("span", { class: "muted" }, "–") : r.text.permission),
    h("td", {}, r.text.insurance),
    h("td", {}, h("div", {}, why), r.warnings.length ? h("div", { class: "small warn-text" }, t("ui.n_warnings", { n: r.warnings.length })) : null, toggle));
  const det = h("tr", { id: `${id}-details`, class: "results__details", hidden: true }, h("td", { colspan: "6" }, renderDetails(r)));
  const calc = hasWhy(r) ? h("tr", { id: `${id}-calc`, class: "results__calc", hidden: !S.openCalc.has(r.vaccine) },
    h("td", { colspan: "6" }, renderCalculation(r))) : null;
  return [main, calc, det].filter(Boolean);
}

// "Why is it due on this date?" comes from the engine only: its calculation steps, or else its
// reason sentences, each with the exact quotes it cites. Nothing is computed here.
function hasWhy(r) {
  return !!r.calculation || r.reasons.length > 0;
}

function dueCell(r) {
  const date = r.next_dose.kind === "now"
    ? h("div", { class: "small" }, h("strong", {}, r.text.next_dose))
    : h("div", { class: "small muted" }, r.text.next_dose);
  if (!hasWhy(r)) return date;
  const open = S.openCalc.has(r.vaccine);
  const { moreInformation } = RESULT_UI_TEXT[S.lang] || RESULT_UI_TEXT.en;
  const button = h("button", { type: "button", class: "btn btn--link calc-toggle", "aria-expanded": String(open), "aria-controls": `res-${r.vaccine}-calc`,
    onclick: (e) => {
      const row = document.getElementById(`res-${r.vaccine}-calc`);
      row.hidden = !row.hidden;
      if (row.hidden) S.openCalc.delete(r.vaccine); else S.openCalc.add(r.vaccine);
      e.currentTarget.setAttribute("aria-expanded", String(!row.hidden));
    } },
  moreInformation, h("span", { class: "visually-hidden" }, ` ${r.text.vaccine}`));
  return h("div", {}, date, button);
}

function sourcesFor(r, ids) {
  const set = new Set(ids);
  return r.sources.filter((c) => set.has(c.id));
}

function renderCalculation(r) {
  const box = h("div", { class: "calc-panel" });
  const c = r.calculation;
  if (c) {
    const label = S.meta.messages[`calc_rule.${c.rule}`] ? t(`calc_rule.${c.rule}`) : t("ui.calc_title");
    const cites = new Set(c.cite);
    const why = r.reasons.filter((x) => x.cite.some((id) => cites.has(id)));
    // Element.append(null) would print "null": drop the empty parts first.
    box.append(...[h("h3", { class: "h4" }, label),
      why.length ? h("p", { class: "calc-panel__why" }, why.map((x) => x.text).join(" ")) : null,
      h("ol", { class: "calc" }, c.text.map((s) => h("li", {}, s))),
      c.result ? h("p", { class: "calc-panel__result" }, t("ui.calc_result", { date: fmtDate(c.result) })) : null].filter(Boolean));
    const src = sourcesFor(r, c.cite);
    if (src.length) box.append(h("h4", { class: "calc-panel__src" }, t("ui.calc_sources")), h("ul", { class: "sources" }, src.map(renderSource)));
    return box;
  }
  box.append(h("h3", { class: "h4" }, t("ui.why_title")));
  box.append(h("ul", { class: "calc-panel__reasons" }, r.reasons.map((x) => h("li", {},
    h("p", { class: "calc-panel__why" }, x.text),
    sourcesFor(r, x.cite).length ? h("ul", { class: "sources" }, sourcesFor(r, x.cite).map(renderSource)) : null))));
  return box;
}

function sourceRef(c) {
  return `${c.doc}${c.page ? `, ${t("ui.page")} ${c.page}` : ""}`;
}

function renderDetails(r) {
  const box = h("div", { class: "details-box" });
  if (r.verdict === "dont-know") {
    // First line: what to clarify, with whom, and where the rule comes from.
    box.append(h("ul", { class: "open-list" }, r.open.map((o) => h("li", {},
      h("strong", {}, t("ui.clarify_item", { what: o.label })), " ", o.clarify,
      o.sources.length ? h("span", { class: "small muted" }, ` (${o.sources.map(sourceRef).join("; ")})`) : null))));
  }
  if (r.verdict === "doctor" && r.doctor_reasons.length) {
    box.append(h("div", { class: "care-card" }, h("h3", { class: "care-card__title" }, t("ui.doctor_card")),
      h("ul", {}, r.doctor_reasons.map((x) => h("li", {}, x.text)))));
  }
  if (r.reasons.length) box.append(h("h3", { class: "h4" }, t("ui.why")), h("ul", {}, r.reasons.map((x) => h("li", {}, x.text))));
  if (r.warnings.length) box.append(h("h3", { class: "h4" }, t("ui.warnings")), h("ul", { class: "warn-list" }, r.warnings.map((x) => h("li", {}, x.text))));
  box.append(h("p", { class: "small muted" }, t("ui.canton_row", { canton: S.visit.canton, value: r.text.canton_permission })));
  if (r.sources.length) {
    box.append(h("details", { class: "details" }, h("summary", {}, t("ui.sources", { n: r.sources.length })),
      h("ul", { class: "sources" }, r.sources.map(renderSource))));
  }
  return box;
}

// Official quotes and document titles stay in their original wording: never translated,
// also not by the browser's page translation (translate="no").
function renderSource(c) {
  return h("li", { class: "source" },
    h("blockquote", { class: "source__quote", lang: c.doc === "T01" ? "en" : "de", translate: "no" }, c.quote),
    h("p", { class: "small muted", translate: "no" },
      `${c.doc}${c.page ? `, ${t("ui.page")} ${c.page}` : ""}${c.section ? ` · ${c.section}` : ""} · ${c.source || ""}${c.source_date ? ` (${c.source_date})` : ""}`,
      c.verified === "manual" ? ` · ${t("ui.verified_manual")}` : "",
      c.source_url ? h("span", {}, " · ", h("a", { href: c.source_url, target: "_blank", rel: "noopener noreferrer" }, t("ui.open_source"))) : null));
}

function newVisit() {
  S.visit = { dob: "", canton: S.pharmacyCanton, booklet: "", demoId: "B1", requested: [], facts: {} };
  closeUpload(true);   // deletes any open phone session; a fresh QR code is made for the new visit
  S.pages.forEach((p) => p.file && URL.revokeObjectURL(p.url));
  S.pages = []; S.doses = []; S.evaluation = null; S.errors = []; S.step = "visit";
  S.fu = { seen: [], collapsed: false, hidden: [], widths: {}, openLists: new Set() };
  S.openCalc = new Set();
  S.briefing = { open: false, note: "" };
  closeExplainer();
  render();
  window.scrollTo(0, 0);
}

// ------------------------------------------------------------------ patient explainer (Part A)

async function openExplainer(lang, { scroll = true } = {}) {
  S.explainerLang = lang || S.lang;
  const panel = document.getElementById("explainer");
  panel.hidden = false;
  let ex;
  try { ex = await api("/api/explainer", { case: buildCase(), lang: S.explainerLang }); }
  catch (e) { panel.replaceChildren(h("p", { class: "callout callout--error" }, e.message)); return; }
  const futureDoses = FUTURE_DOSES_TEXT[ex.lang] || FUTURE_DOSES_TEXT.en;
  const langSel = h("select", { id: "ex-lang", class: "select select--small", onchange: (e) => openExplainer(e.target.value) },
    ["de", "fr", "en", "it"].map((l) => h("option", { value: l, selected: l === S.explainerLang }, l.toUpperCase())));
  panel.replaceChildren(h("div", { class: "explainer__inner container" },
    h("div", { class: "explainer__tools no-print" },
      h("label", { for: "ex-lang" }, t("ui.patient_language")), " ", langSel,
      // One print button: it prints the A4 handout, never this on-screen page.
      h("button", { type: "button", class: "btn btn--primary", onclick: () => openHandout() }, t("ui.handout")),
      h("button", { type: "button", class: "btn btn--link", onclick: closeExplainer }, t("ui.close"))),
    emailForm(),
    h("article", { class: "explainer__page", lang: ex.lang },
      h("h2", { class: "h1", id: "explainer-title" }, ex.title),
      h("p", { class: "lead" }, ex.intro),
      ex.under_16 ? h("p", { class: "callout callout--warning" }, ex.under_16) : null,
      ex.none ? h("p", {}, ex.none) : null,
      // Four rows per recommended vaccine, each with its source line.
      ex.items.map((i) => h("section", { class: "ex-group" }, h("h3", { class: "h3" }, i.name),
        h("dl", { class: "ex-rows" }, i.rows.flatMap((row) => [
          h("dt", {}, row.label),
          h("dd", {}, h("p", {}, row.text), h("p", { class: "small muted" }, row.source_line))])))),
      ex.reminders.length ? h("section", { class: "ex-group" }, h("h3", { class: "h3" }, futureDoses.title),
        h("p", {}, futureDoses.note),
        h("ul", { class: "ex-list" }, ex.reminders.map((i) => h("li", {}, `${i.name}: ${i.date}`)))) : null,
      h("p", { class: "small" }, ex.disclaimer),
      h("p", { class: "small muted" }, ex.footer))));
  document.body.classList.add("has-explainer");
  if (scroll) panel.scrollIntoView({ behavior: "smooth" });
}

// ------------------------------------------------------------------ A4 handout (pdf-design/ template)
// The server fills the fixed template; the new tab prints it, so "Save as PDF" gives the A4 file.
// The tab is opened synchronously on the click, otherwise pop-up blockers stop it.
async function openHandout() {
  const win = window.open("", "_blank");
  if (!win) { showHandoutNote(t("ui.handout_popup")); return; }
  let html;
  try {
    const res = await fetch("/api/handout", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ case: buildCase(), lang: S.explainerLang || S.lang, pharmacy: S.handout.pharmacy, advisor: S.handout.advisor }) });
    if (!res.ok) throw new Error(res.statusText);
    html = await res.text();
  } catch (e) { win.close(); showHandoutNote(e.message); return; }
  win.document.open();
  win.document.write(html);
  win.document.close();
  await win.document.fonts.ready;
  // Same check as render_pdf() in pdf-design/render.py: a page taller than A4 is a layout bug.
  const over = [...win.document.querySelectorAll(".page")].map((p, i) => {
    const body = p.querySelector(".page-body");
    return body && body.scrollHeight - body.clientHeight > 1 ? i + 1 : 0;
  }).filter(Boolean);
  showHandoutNote(over.length ? t("ui.handout_overflow", { pages: over.join(", ") }) : "");
  win.focus();
  win.print();
}

// Pharmacist briefing (pdf-design/templates/briefing.html.j2): a short printout from the assistant who
// ran the visit to the pharmacist who takes over, in the screen language (Marek, 06.12.2026).
// Same print path as the handout; the server builds it from the case and keeps nothing.
async function openBriefing(e) {
  const btn = e && e.currentTarget;
  const win = window.open("", "_blank");
  if (!win) { briefingNote(btn, t("ui.handout_popup")); return; }
  let html;
  try {
    const res = await fetch("/api/briefing", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ case: buildCase(), lang: S.lang, pharmacy: S.handout.pharmacy,
        confirmed: S.doses.filter((d) => d.confirmed).map((d) => d.id), manual: S.doses.filter((d) => d.manual).map((d) => d.id),
        note: S.briefing.note.trim() }) });
    if (!res.ok) throw new Error(res.statusText);
    html = await res.text();
  } catch (err) { win.close(); briefingNote(btn, t("ui.briefing_failed", { error: err.message })); return; }
  win.document.open();
  win.document.write(html);
  win.document.close();
  await win.document.fonts.ready;
  win.focus();
  win.print();
}

// The briefing button opens this field first, so the assistant can leave a note for the
// pharmacist; it is printed at the top of the briefing (Marek, 06.12.2026).
function toggleBriefingForm(open) {
  S.briefing.open = open;
  render();
  if (open) {
    const area = document.getElementById("briefing-note");
    area.scrollIntoView({ block: "nearest", behavior: "smooth" });
    area.focus({ preventScroll: true });
  }
}

function briefingForm() {
  const area = h("textarea", { id: "briefing-note", class: "input textarea", rows: 4, maxlength: 2000,
    "aria-describedby": "briefing-note-hint" });
  area.value = S.briefing.note;
  area.addEventListener("input", () => { S.briefing.note = area.value; });
  return h("div", { id: "briefing-form", class: "briefing-form" },
    h("label", { for: "briefing-note", class: "label" }, t("ui.briefing_note_label")),
    h("p", { class: "hint", id: "briefing-note-hint" }, t("ui.briefing_note_hint")),
    area,
    h("div", { class: "actions" },
      h("button", { type: "button", class: "btn btn--primary", onclick: openBriefing }, t("ui.briefing_print")),
      h("button", { type: "button", class: "btn btn--link", onclick: () => toggleBriefingForm(false) }, t("ui.cancel"))));
}

function briefingNote(btn, text) {
  const box = btn && btn.closest(".actions");
  if (box) box.after(h("p", { class: "callout callout--warning", role: "status" }, text));
}

function showHandoutNote(text) {
  const tools = document.querySelector(".explainer__tools");
  if (!tools) return;
  let note = document.getElementById("handout-note");
  if (!text) { if (note) note.remove(); return; }
  if (!note) { note = h("p", { id: "handout-note", class: "callout callout--warning", role: "status" }); tools.after(note); }
  note.textContent = text;
}

// "Send by e-mail" is a mock-up (Marek, 05.12.2026): the address never leaves this page and
// nothing is sent; the note says so. Real sending would need a mail service and storage.
function emailForm() {
  const input = h("input", { type: "email", id: "ex-email", class: "input", required: true, autocomplete: "off",
    placeholder: t("ui.email_placeholder") });
  const note = h("p", { class: "small muted", role: "status" });
  const form = h("form", { class: "explainer__email no-print", novalidate: true,
    onsubmit: (e) => {
      e.preventDefault();
      note.textContent = input.checkValidity() ? t("ui.email_mock", { email: input.value.trim() }) : t("ui.email_invalid");
    } },
  h("label", { for: "ex-email" }, t("ui.email_label")), " ", input, " ",
  h("button", { type: "submit", class: "btn btn--secondary" }, t("ui.email_send")), note);
  return form;
}

function closeExplainer() {
  const panel = document.getElementById("explainer");
  panel.hidden = true;
  panel.replaceChildren();
  document.body.classList.remove("has-explainer");
}

boot().catch((e) => {
  document.getElementById("app").replaceChildren(h("p", { class: "callout callout--error" }, "Could not start: " + e.message));
});
