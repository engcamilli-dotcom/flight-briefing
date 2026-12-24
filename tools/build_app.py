#!/usr/bin/env python3
"""Turn the briefing page template into the app's pages: site/index.html, site/briefing.js, site/briefing.css.

Usage: python3 tools/build_app.py path/to/briefing_template.html

The template is the approved briefing page; it is not in this repository. Every change made to it is a
(find, replace) pair below, and each must match exactly once, so a template change that breaks one stops the build.
Flight and company data are taken out here: they travel in the flight file, never on the site.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
t = Path(sys.argv[1]).read_text()
RELAY = json.loads((ROOT / "tools" / "config.json").read_text())["relay"]  # address of the weather relay, or ""
if not re.fullmatch(r"(https?://[a-z0-9.:-]+)?", RELAY):
    sys.exit("bad relay address in tools/config.json")


def sub(s, old, new):
    n = s.count(old)
    if n != 1:
        sys.exit(f"expected 1 match, found {n}: {old[:90]!r}")
    return s.replace(old, new)


def cut(s, start, end, new):
    """Replace from start up to (not including) end."""
    if s.count(start) != 1:
        sys.exit(f"expected 1 match, found {s.count(start)}: {start[:90]!r}")
    i = s.index(start)
    j = s.index(end, i)
    return s[:i] + new + s[j:]


css = re.search(r"<style>\n(.*?)</style>", t, re.S).group(1)
body = re.search(r"<body>\n(.*?)<script>\n", t, re.S).group(1)
js = re.search(r"<script>\n(\{\nlet drawMap.*?\n\})\n</script>", t, re.S).group(1)

# ---------- company data: comes from the flight file
js = cut(js, "/* Special area brief:", "function renderSAB(){", "const SAB = window.COMPANY.sab;\n")
js = cut(js, "const ETIHAD = new Set(", "D.apts.forEach(a => { if (/ETOPS", "const ETIHAD = new Set(window.COMPANY.dest), EEY = new Set(window.COMPANY.eralt);\n")
js = cut(js, "const MILCIV = new Set(", "const milOf", "const MILCIV = new Set(window.COMPANY.milciv);\n")
js = js.replace("Etihad airport category list", "company airport category list").replace("Etihad ", "EY ")

# ---------- weather: from the site's own weather files instead of a Claude web search
js = sub(js, "let sample = null, busy = false;", "let busy = false;")
js = cut(js, "(async () => {\n  try { sample = await", "// Live weather/NOTAM lookups", "")
js = cut(js, "async function fetchAids(a){", "/* take-off as Date (UTC) */", "")
js = cut(js, "// Live weather/NOTAM lookups", "let timer = null;", r'''
// METARs and TAFs come from the weather relay (relay/worker), or from this site's weather files (wx/<first letter>.json) if it does not answer.
// NOTAMs stay as printed in the OFP: no free worldwide NOTAM source.
const RELAY = "__RELAY__";
let wxIds = null;
const wxList = () => wxIds = wxIds || [...new Set([...D.apts.map(a => a.icao), ...G.apts.map(a => a.icao), ...Object.keys(window.ESCAPE_APT || {}), ...Object.keys(F.wxAll || {})])].filter(i => /^[A-Z]{4}$/.test(i)).sort();
async function refreshAll(){
  if (busy) return;
  busy = true; $("refresh").disabled = true; $("livestatus").textContent = "Updating weather…";
  let at = 0, reached = false;
  const get = async (url, opt = {}) => {
    const ctl = new AbortController(), tm = setTimeout(() => ctl.abort(), 30000);
    try {
      const r = await fetch(url, {signal:ctl.signal, ...opt});
      if (r.status === 404 && !opt.must) return null;     // no reporting station under this letter
      if (!r.ok) throw new Error(r.status);
      const w = await r.json(); w.made = Date.parse(w.at);
      if (!w.made || !w.m || !w.t) throw new Error("bad file");
      return w;
    } finally { clearTimeout(tm); }
  };
  const use = w => {
    if (w.made < wxAt_) return;                           // never replace newer reports with older ones
    const zt = hm(new Date(w.made).getUTCHours()*60 + new Date(w.made).getUTCMinutes());
    for (const icao of new Set([...Object.keys(w.m), ...Object.keys(w.t)])) {
      if (!wanted(icao)) continue;
      const p = live[icao] || {}, metar = w.m[icao] || p.metar || ofpWx(icao).metar || "", taf = w.t[icao] || p.taf || ofpWx(icao).taf || "";
      live[icao] = {ok:true, metar, taf, notams:[], closed:[], sources:[], at:zt};
    }
    at = Math.max(at, w.made);
  };
  // 1. the relay: current reports, fetched now, for the airports of this flight
  if (RELAY) try {
    const ids = wxList(), parts = [];
    for (let i = 0; i < ids.length; i += 380) parts.push(ids.slice(i, i + 380));
    const L = await Promise.all(parts.map(x => get(`${RELAY}/wx?ids=${x}`, {must:true})));
    if (L.some(w => Object.keys(w.m).length)) { L.forEach(use); reached = true; }
  } catch(e) {}
  // 2. backup: the site's own weather files, which can be some hours old
  if (!reached) {
    const L = await Promise.allSettled([...new Set(wxList().map(i => i[0]))].map(c => get(`wx/${c}.json`, {cache:"no-cache"})));
    L.forEach(r => { if (r.status === "fulfilled" && r.value) use(r.value); });
    reached = L.every(r => r.status === "fulfilled");
  }
  if (at) { wxAt_ = at; try { localStorage.setItem(LASTKEY, String(at)); } catch(e) {} saveLive(); }
  wxFail = !reached; busy = false; $("refresh").disabled = false;
  render(); showWx();
}
const ofpWx = icao => { const o = OFPA[icao] || {}, W = (F.wxAll || {})[icao] || {}; return {metar:o.metar || W.metar, taf:o.taf || W.taf}; };
const wanted = icao => wxList().includes(icao);
let wxAt_ = 0, wxFail = false;
const ago = ms => { const m = Math.max(0, Math.round(ms/60000)); return m < 60 ? `${m} min` : `${Math.floor(m/60)} h ${String(m%60).padStart(2,"0")} min`; };
function showWx(){
  const pill = $("wxpill"), old = Date.now() - wxAt_, zt = wxAt_ ? z(new Date(wxAt_)) : "";
  const lost = wxFail || !navigator.onLine;
  pill.textContent = !wxAt_ ? "Weather from OFP" : `Weather ${zt} · ${ago(old)} old`;
  pill.className = wxAt_ && old < 90*60000 ? "ok" : "warn";
  $("livestatus").textContent = (!wxAt_ ? "Showing the weather printed in the OFP." : `METARs and TAFs collected ${zt}, ${ago(old)} ago (aviationweather.gov).`) + (lost ? " No connection: showing the last saved data." : "") + " NOTAMs are the ones in the OFP.";
}
const ageTxt = s => { const i = issued(s); return i === null ? "" : `· ${z(new Date(i))}` + (Date.now() - i > 0 ? `, ${ago(Date.now() - i)} old` : ""); };
$("refresh").addEventListener("click", refreshAll);
''')
js = sub(js, "__RELAY__", RELAY)
js = cut(js, "// Update everything automatically when the page opens", "$(\"findto\").addEventListener", '''
// Update when the app opens or comes back to the front (unless the data is under 10 min old), when the connection returns, and every 30 min.
function autoStart(){
  try { wxAt_ = +localStorage.getItem(LASTKEY) || 0; } catch(e) {}
  $("auto").checked = true; clearInterval(timer); timer = setInterval(refreshAll, 30*60000);
  showWx(); setInterval(showWx, 60000);
  const go = () => { if (document.visibilityState === "visible" && $("auto").checked && Date.now() - wxAt_ > 10*60000) refreshAll(); };
  document.addEventListener("visibilitychange", go); addEventListener("online", go); addEventListener("offline", showWx); go();
}
''')
js = cut(js, "$(\"findto\").addEventListener", "$(\"planto\").addEventListener", "")
js = sub(js, "setInterval(render, 60000);\nrender();\n", "setInterval(render, 60000);\nrender();\nautoStart();\n")

# ---------- live position: the phone's own GPS instead of a flight tracker
js = cut(js, "async function getLive(){", "const caCache = {};", r'''
async function getLive(){
  const st = $("mapstatus"); if (!livePos) st.textContent = "Getting the GPS position…";
  try {
    const g = await new Promise((ok, no) => navigator.geolocation ? navigator.geolocation.getCurrentPosition(ok, no, {enableHighAccuracy:true, timeout:45000, maximumAge:30000}) : no({code:0}));
    if (mode !== "live") return;
    const {latitude:lat, longitude:lon, speed, accuracy} = g.coords, m = progFromLatLon(lat, lon), q = posAt(m), off = nmDist(lat, lon, q.lat, q.lon);
    if (off > 300) { livePos = null; prog = estProg(); st.textContent = `GPS puts you ${Math.round(off)} NM from this route. Showing the estimate.`; }
    else { prog = m; livePos = {lat, lon, gs: speed ? Math.round(speed*1.94384) : null};
      st.textContent = `GPS position ${z(new Date(g.timestamp))} · ${ll(lat, lon)}${livePos.gs ? ` · GS ${livePos.gs} kt` : ""} · ${Math.round(off)} NM from the planned route · accuracy ${Math.round(accuracy)} m. Updates every minute.`; }
  } catch(e) {
    if (mode !== "live") return;
    livePos = null; prog = estProg();
    st.textContent = (e.code === 1 ? "Location is off for this app. Allow it in iPhone Settings > Privacy & Security > Location Services." : "No GPS signal. Hold the phone near a window and try again.") + " Showing the estimate.";
  }
  drawMap();
}
const estProg = () => Math.max(0, Math.min(LAST, (Date.now() - toDate())/60000));
''')
js = sub(js, "liveTimer = setInterval(getLive, 30*60000); }", "liveTimer = setInterval(getLive, 60000); } else $(\"mapstatus\").textContent = \"\";")

# ---------- buttons that asked Claude
js = sub(js, '${sample ? `<p><button id="dlgfetch" data-apt="${esc(icao)}">Refresh weather, NOTAMs and ILS</button></p>` : `<p class="src">Live lookups need the page open on claude.ai.</p>`}', "")
js = cut(js, "  const f = e.target.closest(\"#dlgfetch\");", "  if (e.target.id === \"dlgclose\")", "")
js = cut(js, "\n      ${sample ? ` <button data-wx", "</small>\n", "")
js = cut(js, "$(\"near\").addEventListener(\"click\"", "$(\"m-est\").addEventListener", "")
js = cut(js, "/* Offline copy: one self-contained", "/* ---------- Claude (sample) ---------- */", "")
js = js.replace("/* ---------- Claude (sample) ---------- */", "/* ---------- weather updates ---------- */")
js = sub(js, "// offline copy: start from the weather/NOTAM/ILS data saved in the file\n", "")
js = cut(js, "if (window.__OFFLINE)", "const saveAids", "aids = Object.assign({}, window.AIDS || {}, aids);\n")
js = cut(js, "const saveAids", "const catRank", "")

# ---------- report times and ages shown next to every METAR and TAF
js = sub(js, '<h4>METAR ${L ? "· live" : "· OFP " + esc(a.wxtime)}</h4>', "<h4>METAR ${ageTxt(metar)}</h4>")
js = sub(js, '<h4 style="margin-top:8px">TAF</h4>', '<h4 style="margin-top:8px">TAF ${ageTxt(taf)}</h4>')
js = sub(js, '<h4>METAR ${L ? "· live " + esc(L.at) : "· OFP " + esc(F.wxtime)}</h4>', "<h4>METAR ${ageTxt(metar)}</h4>")
js = sub(js, '<h4>TAF</h4>', "<h4>TAF ${ageTxt(taf)}</h4>")
js = sub(js, 'd.setAttribute("open",""); } }', 'd.setAttribute("open",""); } } d.scrollTop = 0;')
js = sub(js, "Fetched ${esc(L.at)}", "Collected ${esc(L.at)}")

if re.search(r"\bsample\b|claude", js, re.I):
    sys.exit("left over: " + str(re.findall(r".*(?:\bsample\b|claude).*", js, re.I)[:3]))

# ---------- markup
body = sub(body, '      <button id="findto">Find actual online</button>\n', "")
body = sub(body, '      <button id="saveoff" class="ghost" hidden>Save offline copy</button>\n', "")
body = sub(body, "Refresh live weather, NOTAMs and ILS", "Refresh weather")
body = sub(body, "Auto-update all airports every 30 min (on by default)", "Auto-update every 30 min")
body = sub(body, ">Live position</button>", ">GPS position</button>")
shell = sub((ROOT / "tools" / "shell.html").read_text(), " __RELAY__;", (" " + RELAY if RELAY else "") + ";")
(SITE / "index.html").write_text(sub(shell, "<!--BRIEFING-->\n", body))
(SITE / "briefing.js").write_text("// Generated by tools/build_app.py. Do not edit.\n" + js + "\n")
(SITE / "briefing.css").write_text("/* Generated by tools/build_app.py. Do not edit. */\n" + css)

# ---------- service worker: file list and version
files = sorted(str(p.relative_to(SITE)) for p in SITE.rglob("*") if p.is_file() and p.name not in ("sw.js",) and not p.name.endswith("LICENSE.txt") and "wx/" not in str(p.relative_to(SITE)))
sw = (ROOT / "tools" / "sw.js").read_text()
h = hashlib.sha256(sw.encode())
for f in files:
    h.update(f.encode() + (SITE / f).read_bytes())
(SITE / "sw.js").write_text(sw.replace("__VERSION__", h.hexdigest()[:10]).replace("__FILES__", json.dumps(files)))
print("built", h.hexdigest()[:10], len(files), "files")
