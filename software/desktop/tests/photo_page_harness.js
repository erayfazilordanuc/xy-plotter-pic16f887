// Telefon sayfasının (xyplotter/remote/static/index.html) betiğini sahte bir DOM ile
// Node'da çalıştırır: bir resmi "seçer", processPhoto()'yu çağırır, sonucu JSON yazar.
// Kullanım: node photo_page_harness.js index.html resim.json ayarlar.json çıktı.json
//   resim.json : {W, H, rgba: [...]}  (W x H, 0-255)
//   ayarlar.json: {preset, mode, limit, size, lasso: [[x,y]...], erase: [[[x,y]...], r], ...input değerleri}
//                 lasso / erase resim pikseliyle: arka planı elle silme; auto: true = Otomatik yap
//                 after: sonra çalışacak JS ifadesi; değeri çıktıda "after"
"use strict";
const fs = require("fs"), vm = require("vm");
const [, , htmlPath, imgPath, optPath, outPath] = process.argv;
const html = fs.readFileSync(htmlPath, "utf8");
const script = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m => m[1]).join("\n");
const img = JSON.parse(fs.readFileSync(imgPath, "utf8"));
const opt = JSON.parse(fs.readFileSync(optPath, "utf8"));

// HTML'deki input'ların başlangıç değerleri
const inputs = {};
for (const m of html.matchAll(/<input([^>]*)>/g)) {
  const id = (m[1].match(/id="([^"]+)"/) || [])[1]; if (!id) continue;
  inputs[id] = {value: (m[1].match(/value="([^"]+)"/) || [])[1] || "", checked: / checked/.test(m[1])};
}
function ctx2d() {           // drawImage'ın kırptığı yeri hatırlar; getImageData oradan örnekler
  let crop = [0, 0, img.W, img.H];
  return {fillRect() {}, clearRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, closePath() {},
    setLineDash() {}, putImageData() {},
    createImageData: (w, h) => ({data: new Uint8ClampedArray(w * h * 4)}),
    drawImage(src, ...a) { if (a.length === 8) crop = a.slice(0, 4); },
    getImageData(x0, y0, w, h) {
      const [sx, sy, sw, sh] = crop, d = new Uint8ClampedArray(w * h * 4);
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const X = Math.min(img.W - 1, Math.floor(sx + (x + 0.5) / w * sw)), Y = Math.min(img.H - 1, Math.floor(sy + (y + 0.5) / h * sh));
        for (let c = 0; c < 4; c++) d[4 * (y * w + x) + c] = img.rgba[4 * (Y * img.W + X) + c];
      }
      return {data: d};
    }};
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
  document: {getElementById: el, createElement: () => ({getContext: ctx2d, width: 0, height: 0}), body: {},
             documentElement: {dataset: {}}, querySelectorAll: () => []},
  window: {addEventListener() {}, devicePixelRatio: 1},
};
vm.createContext(sandbox);
vm.runInContext(script, sandbox);
const set = Object.entries(opt).filter(([k]) => !["preset", "mode", "limit", "lasso", "erase", "auto", "bg", "after"].includes(k));
vm.runInContext(`
  AREA = ${JSON.stringify(opt.area || {w: 210, h: 297})};
  bitmap = {width: ${img.W}, height: ${img.H}};
  maskInit();
  { const k = MW / bitmap.width, s = q => q.map(([x, y]) => [x * k, y * k]);
    ${opt.lasso ? `maskLasso(s(${JSON.stringify(opt.lasso)}));` : ""}
    ${opt.erase ? `maskBrush(s(${JSON.stringify(opt.erase[0])}), ${opt.erase[1]} * k, 0);` : ""}
    maskChanged(); }
  ${opt.preset ? `applyPreset(${JSON.stringify(opt.preset)});` : ""}
  ${opt.mode ? `setMode(${JSON.stringify(opt.mode)});` : ""}
  limitMin = ${opt.limit ?? 10};
  ${set.map(([k, v]) => typeof v === "boolean" ? `$("${k}").checked = ${v};` : `$("${k}").value = "${v}";`).join("\n")}
  { const b = maskBox() || {sw: bitmap.width, sh: bitmap.height};   // resim (ya da kırpıntısı) 1:1 işlensin
    $("det").value = String(Math.max(b.sw, b.sh)); }
  histReset();                     // geri al: bu ayarlarla açılmış gibi
  ${opt.bg ? "autoMaskJob();" : ""}
  ${opt.auto ? "runAuto();" : "processPhoto();"}
`, sandbox);
const out = vm.runInContext(`({paths: photoPaths, est: lastEst, note: $("limit-note").textContent,
  info: $("info").textContent, mask: mask && Array.from(mask), MW, MH,
  set: {det: +$("det").value, sigma: +$("sigma").value, sens: +$("sens").value, min: +$("min").value}})`, sandbox);
if (opt.after) out.after = vm.runInContext(opt.after, sandbox);
fs.writeFileSync(outPath, JSON.stringify(out));
