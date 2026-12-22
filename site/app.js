/* App shell: keeps flights on the phone (IndexedDB), opens the last one, and works with no internet. */
"use strict";
const el = id => document.getElementById(id);
const FORMAT = "flight-briefing/1", PARTS = ["FLIGHT", "GEO", "ESCAPE", "ESCAPE_APT", "EYCAT", "COMPANY"];

/* ---------- storage ---------- */
const db = new Promise((ok, no) => {
  const r = indexedDB.open("briefing", 1);
  r.onupgradeneeded = () => { r.result.createObjectStore("flights", {keyPath:"id"}); r.result.createObjectStore("kv"); };
  r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
});
// Resolves only once the data is committed to disk.
const tx = async (store, mode, fn) => { const d = await db; return new Promise((ok, no) => { const t = d.transaction(store, mode), q = fn(t.objectStore(store)); t.oncomplete = () => ok(q.result); t.onerror = t.onabort = () => no(t.error || q.error); }); };
const getKv = k => tx("kv", "readonly", s => s.get(k)), setKv = (k, v) => tx("kv", "readwrite", s => s.put(v, k));
const flights = () => tx("flights", "readonly", s => s.getAll());

/* ---------- flight files ---------- */
function check(d){
  if (!d || d.format !== FORMAT) throw new Error("This is not a flight file for this app.");
  const F = d.data && d.data.FLIGHT;
  if (!PARTS.every(k => d.data && d.data[k]) || !F || !/^\w{2,10}$/.test(F.flt) || !/^\d{4}-\d\d-\d\d$/.test(F.date) || !Array.isArray(F.routePts) || F.routePts.length < 2 || !Array.isArray(F.apts))
    throw new Error("This flight file is incomplete. Ask for a new one.");
  return F;
}
async function loadFile(f){
  if (f.size > 20e6) throw new Error("This file is too big to be a flight file.");
  if (/^%PDF/.test(await f.slice(0, 5).text())) throw new Error("This is the flight plan PDF. Load the .flight.json file made from it.");
  let d; try { d = JSON.parse(await f.text()); } catch(e) { throw new Error("This is not a flight file for this app."); }
  const F = check(d), id = `${F.flt}-${F.date}`;
  await tx("flights", "readwrite", s => s.put({id, flt:F.flt, date:F.date, dep:F.dep, dest:F.dest, std:F.std, ofp:F.ofp, made:d.made, data:d.data}));
  await setKv("active", id);
}

/* ---------- screens ---------- */
let shown = "";
const say = t => { el("msg").textContent = t; el("msg").hidden = !t; };
async function showHome(){
  document.body.className = "at-home" + (shown ? " has-flight" : ""); el("home").hidden = false; el("brief").hidden = true; scrollTo(0, 0);
  const L = (await flights()).sort((a, b) => (b.date + b.std).localeCompare(a.date + a.std));
  el("flights").replaceChildren(...L.map(f => {
    const li = document.createElement("li"), open = document.createElement("button"), del = document.createElement("button");
    const b = document.createElement("b"), s = document.createElement("span");
    b.textContent = `${f.flt} ${f.dep}–${f.dest}`; s.textContent = `${f.date.split("-").reverse().join(".")} · STD ${f.std}Z · OFP ${f.ofp}`;
    open.className = "open"; open.append(b, s); open.onclick = async () => { await setKv("active", f.id); location.reload(); };
    del.className = "del"; del.textContent = "Remove"; del.setAttribute("aria-label", `Remove ${f.flt} ${f.date}`);
    del.onclick = async () => {
      if (!del.classList.contains("sure")) { del.classList.add("sure"); del.textContent = "Tap again"; setTimeout(() => { del.classList.remove("sure"); del.textContent = "Remove"; }, 4000); return; }
      await tx("flights", "readwrite", s => s.delete(f.id));
      for (const k of Object.keys(localStorage)) if (k.includes(f.id)) localStorage.removeItem(k);
      if (await getKv("active") === f.id) await setKv("active", "");
      shown === f.id ? location.reload() : showHome();
    };
    li.append(open, del); return li;
  }));
}

function showBrief(){ document.body.className = "at-brief"; el("home").hidden = true; el("brief").hidden = false; }
async function openFlight(f){
  for (const k of PARTS) window[k] = f.data[k];
  window.AIDS = f.data.AIDS || {};
  shown = f.id; showBrief();
  // the take-off time entered by hand is kept, so closing the app does not lose it
  const key = "brief-to-" + f.id; let to = null; try { to = JSON.parse(localStorage.getItem(key)); } catch(e) {}
  if (to && to.d && to.t) { el("todate").value = to.d; el("totime").value = to.t; }
  const keep = () => { const d = el("todate").value, t = el("totime").value; if (d && t) localStorage.setItem(key, JSON.stringify({d, t})); };
  el("todate").addEventListener("input", keep); el("totime").addEventListener("input", keep);
  await new Promise((ok, no) => { const s = document.createElement("script"); s.src = "briefing.js"; s.onload = ok; s.onerror = () => no(new Error("The app files are missing. Open it once with internet.")); document.body.append(s); });
}
el("b-home").onclick = () => { say(""); if (el("home").hidden) showHome(); else if (shown) showBrief(); };
el("file").onchange = async e => {
  const f = e.target.files[0]; if (!f) return; say("");
  try { await loadFile(f); location.reload(); } catch(err) { say(err.message || "Could not save the flight on this iPhone."); }
  e.target.value = "";
};

/* ---------- start ---------- */
(async () => {
  const standalone = navigator.standalone || matchMedia("(display-mode: standalone)").matches;
  el("install").hidden = !!standalone;
  if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  try {
    const id = await getKv("active"), f = id && await tx("flights", "readonly", s => s.get(id));
    if (f) await openFlight(f); else await showHome();
  } catch(e) { shown = ""; say("Could not open the flight. " + (e.message || "")); await showHome().catch(() => {}); }
  if (!("serviceWorker" in navigator)) return;
  try {
    const had = !!navigator.serviceWorker.controller;
    const r = await navigator.serviceWorker.register("sw.js", {updateViaCache:"none"});
    await navigator.serviceWorker.ready;
    el("ready").textContent = "Ready to use without internet.";
    if (had) navigator.serviceWorker.addEventListener("controllerchange", () => { el("ready").textContent = "App updated. Close and reopen it to use the new version."; });
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && navigator.onLine) r.update().catch(() => {}); });
  } catch(e) { el("ready").textContent = navigator.onLine ? "Not saved for offline use yet. Close and reopen the app with internet." : ""; }
})();
