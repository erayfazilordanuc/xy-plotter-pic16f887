// Telefon sayfasının (xyplotter/remote/static/index.html) betiğini sahte bir DOM ile
// Node'da çalıştırır: bir resmi "seçer", processPhoto()'yu çağırır, sonucu JSON yazar.
// Kullanım: node photo_page_harness.js index.html resim.json ayarlar.json çıktı.json
//   resim.json : {W, H, rgba: [...]}  (W x H, 0-255)
//   ayarlar.json: {preset, mode, limit, size, ...input değerleri}
"use strict";
const fs = require("fs"), vm = require("vm");
const [, , htmlPath, imgPath, optPath, outPath] = process.argv;
const html = fs.readFileSync(htmlPath, "utf8");
const script = html.match(/<script>([\s\S]*)<\/script>/)[1];
const img = JSON.parse(fs.readFileSync(imgPath, "utf8"));
const opt = JSON.parse(fs.readFileSync(optPath, "utf8"));

// HTML'deki input'ların başlangıç değerleri
const inputs = {};
for (const m of html.matchAll(/<input([^>]*)>/g)) {
  const id = (m[1].match(/id="([^"]+)"/) || [])[1]; if (!id) continue;
  inputs[id] = {value: (m[1].match(/value="([^"]+)"/) || [])[1] || "", checked: / checked/.test(m[1])};
}
function ctx2d() {
  return {fillRect() {}, drawImage() {}, clearRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {},
    getImageData: () => ({data: Uint8ClampedArray.from(img.rgba)})};
}
const els = new Map();
function el(id) {
  if (!els.has(id)) {
    const init = inputs[id] || {};
    const cls = new Set();
    els.set(id, {id, value: init.value, checked: init.checked, textContent: "", disabled: false, style: {},
      dataset: {}, children: [], clientWidth: 300, width: 0, height: 0, min: "", max: "",
      classList: {toggle(c, on) { (on === undefined ? !cls.has(c) : on) ? cls.add(c) : cls.delete(c); },
        add(c) { cls.add(c); }, remove(c) { cls.delete(c); }, contains: c => cls.has(c)},
      addEventListener() {}, click() {}, getContext: ctx2d, setPointerCapture() {},
      getBoundingClientRect: () => ({left: 0, top: 0, width: 300, height: 300})});
  }
  return els.get(id);
}
const sandbox = {
  console, Math, JSON, Date, Map, Set, Array, Object, Number, String, Promise, Error, URLSearchParams,
  Float32Array, Float64Array, Uint8Array, Uint32Array, Int32Array, Uint8ClampedArray,
  location: {search: ""}, setTimeout: () => 0, clearTimeout() {}, setInterval: () => 0,
  fetch: () => Promise.reject(new Error("çevrimdışı")),
  getComputedStyle: () => ({getPropertyValue: () => "#000"}),
  document: {getElementById: el, createElement: () => ({getContext: ctx2d, width: 0, height: 0}), body: {}},
  window: {addEventListener() {}, devicePixelRatio: 1},
};
vm.createContext(sandbox);
vm.runInContext(script, sandbox);
const set = Object.entries(opt).filter(([k]) => !["preset", "mode", "limit"].includes(k));
vm.runInContext(`
  AREA = ${JSON.stringify(opt.area || {w: 210, h: 297})};
  bitmap = {width: ${img.W}, height: ${img.H}};
  ${opt.preset ? `{ const p = PRESETS[${JSON.stringify(opt.preset)}]; setMode(p.mode); sigma = p.sigma;
      for (const k of ["det", "sens", "gap", "dark", "min"]) $(k).value = p[k]; }` : ""}
  ${opt.mode ? `setMode(${JSON.stringify(opt.mode)});` : ""}
  limitMin = ${opt.limit ?? 10};
  ${set.map(([k, v]) => typeof v === "boolean" ? `$("${k}").checked = ${v};` : `$("${k}").value = "${v}";`).join("\n")}
  $("det").value = "${Math.max(img.W, img.H)}";   // resim zaten bu boyda verildi
  processPhoto();
`, sandbox);
const out = vm.runInContext(`({paths: photoPaths, est: lastEst, note: $("limit-note").textContent,
  info: $("info").textContent})`, sandbox);
fs.writeFileSync(outPath, JSON.stringify(out));
