/* Phone page for the QR upload: take a photo of each booklet page, it is sent at once.
 * Photos are re-encoded on the phone (max 2400 px, JPEG 0.85), which also drops EXIF and GPS
 * data. Nothing is kept on the phone or on the server after the session ends. */
"use strict";

const P = {
  id: location.pathname.split("/").filter(Boolean).pop(),
  token: new URLSearchParams(location.search).get("t") || "",
  msgs: {},
  shots: [],          // {name, url, status: sending|sent|error, blob, error}
  done: false,
  fatal: "",
};

function t(key) { return P.msgs[key] || key; }

function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v === null || v === undefined) continue;
    if (k === "class") el.className = v;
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

function api(path, opts) {
  return fetch(`/api/upload-sessions/${encodeURIComponent(P.id)}${path}?t=${encodeURIComponent(P.token)}`, { method: "POST", ...opts });
}

function errorText(status) {
  if (status === 403) return t("phone.err_link");
  if (status === 410) return t("phone.err_expired");
  if (status === 409) return t("phone.err_too_many");
  if (status === 413 || status === 415) return t("phone.err_file");
  return t("phone.err_network");
}

function setStatus(text) { document.getElementById("phone-status").textContent = text; }

async function boot() {
  const lang = (navigator.language || "de").slice(0, 2);
  try {
    const meta = await (await fetch(`/api/meta?lang=${["de", "fr", "it", "en"].includes(lang) ? lang : "de"}`)).json();
    P.msgs = meta.messages || {};
    document.documentElement.lang = meta.lang || "de";
    document.getElementById("phone-app-name").textContent = t("ui.app_name");
  } catch (e) {
    setStatus("Keine Verbindung, bitte erneut versuchen. / Pas de connexion, veuillez réessayer.");
    return;
  }
  try {
    const res = await api("/connect");
    if (!res.ok) { P.fatal = errorText(res.status); }
  } catch (e) {
    P.fatal = t("phone.err_network");
  }
  render();
}

// Scale to at most 2400 px on the long edge and re-encode as JPEG (drops EXIF/GPS).
async function prepare(file) {
  try {
    const img = await createImageBitmap(file, { imageOrientation: "from-image" });
    const scale = Math.min(1, 2400 / Math.max(img.width, img.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(img.width * scale);
    canvas.height = Math.round(img.height * scale);
    canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((res) => canvas.toBlob(res, "image/jpeg", 0.85));
    if (blob) return blob;
  } catch (e) { /* older iOS: send the original */ }
  return file;
}

async function send(shot) {
  shot.status = "sending"; shot.error = ""; render();
  try {
    if (!shot.blob) shot.blob = await prepare(shot.file);
    const fd = new FormData();
    fd.append("file", shot.blob, "page.jpg");
    const res = await api("/images", { body: fd });
    if (!res.ok) { shot.status = "error"; shot.error = errorText(res.status); if (res.status === 410 || res.status === 403) P.fatal = shot.error; }
    else shot.status = "sent";
  } catch (e) {
    shot.status = "error"; shot.error = t("phone.err_network");
  }
  render();
}

function addShots(files) {
  for (const f of files) {
    const shot = { file: f, url: URL.createObjectURL(f), status: "sending" };
    P.shots.push(shot);
    send(shot);
  }
}

async function finish() {
  try {
    const res = await api("/done");
    if (!res.ok) { P.fatal = errorText(res.status); render(); return; }
  } catch (e) { setStatus(t("phone.err_network")); return; }
  P.done = true;
  P.shots.forEach((s) => URL.revokeObjectURL(s.url));
  P.shots = [];
  render();
}

function render() {
  const app = document.getElementById("phone-app");
  if (P.fatal) { setStatus(P.fatal); app.replaceChildren(); return; }
  if (P.done) { setStatus(t("phone.done_screen")); app.replaceChildren(); return; }
  setStatus(t("phone.title"));
  const input = h("input", { type: "file", id: "shot", accept: "image/*", capture: "environment", class: "visually-hidden",
    onchange: (e) => { addShots([...e.target.files]); e.target.value = ""; } });
  const label = h("label", { for: "shot", class: "btn btn--primary phone__shoot" }, P.shots.length ? t("phone.shoot_next") : t("phone.shoot"));
  const sending = P.shots.some((s) => s.status === "sending");
  app.replaceChildren(...[
    h("p", { class: "hint" }, t("phone.hint")),
    input, label,
    P.shots.length ? h("ul", { class: "page-status phone__list" }, P.shots.map((s, i) => h("li", {},
      h("a", { href: s.url, target: "_blank", rel: "noopener" }, h("img", { src: s.url, alt: `${t("phone.page")} ${i + 1}`, class: "thumb" })),
      h("span", {}, `${t("phone.page")} ${i + 1} – `, t(`phone.state_${s.status}`), s.error ? ` (${s.error})` : ""),
      s.status === "error" ? h("button", { type: "button", class: "btn btn--link", onclick: () => send(s) }, t("phone.retry")) : null))) : null,
    P.shots.length ? h("button", { type: "button", class: "btn btn--secondary phone__done", disabled: sending, onclick: finish }, t("phone.done")) : null,
    h("p", { class: "small muted" }, t("ui.photos_privacy")),
  ].filter(Boolean));
}

boot();
