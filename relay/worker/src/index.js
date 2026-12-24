// Weather relay for the flight briefing app. aviationweather.gov does not let web pages read it directly,
// so this fetches the current METARs and TAFs for the airports the app asks for and passes them on.
// GET /wx?ids=OMAA,OPKC  ->  {"at": time, "m": {ICAO: METAR}, "t": {ICAO: TAF}}. It stores nothing.
const APP = "https://engcamilli-dotcom.github.io";
const SOURCE = "https://aviationweather.gov/api/data/";
const MAX = 380; // aviationweather.gov returns at most 400 reports per request

const reply = (body, status = 200) => new Response(JSON.stringify(body), {status, headers: {
  "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "access-control-allow-origin": APP, "vary": "origin"}});

async function reports(kind, ids){
  const r = await fetch(`${SOURCE}${kind}?format=raw&ids=${ids}`, {headers: {"user-agent": "flight-briefing-relay/1.0"}, signal: AbortSignal.timeout(15000)});
  if (r.status === 204) return {}; // valid request, no reports
  if (!r.ok) throw new Error(`${kind} ${r.status}`);
  const out = {};
  // one report per line; the lines of a TAF after the first are indented
  for (const raw of (await r.text()).replace(/\r?\n[ \t]+/g, " ").split("\n")) {
    const s = raw.replace(/\s+/g, " ").trim(), m = s.match(/^(?:(?:METAR|SPECI|TAF|COR|AMD) )*([A-Z]{4}) /);
    if (m && !out[m[1]]) out[m[1]] = /^(METAR|SPECI|TAF)\b/.test(s) ? s : `${kind.toUpperCase()} ${s}`;
  }
  return out;
}

export default {
  async fetch(req){
    const u = new URL(req.url);
    if (req.method !== "GET" || u.pathname !== "/wx") return reply({error: "Use GET /wx?ids=OMAA,OPKC"}, 404);
    const ids = [...new Set((u.searchParams.get("ids") || "").split(","))];
    if (ids.length > MAX || !ids.every(i => /^[A-Z]{4}$/.test(i))) return reply({error: "Send 1 to " + MAX + " ICAO codes"}, 400);
    try {
      const [m, t] = await Promise.all([reports("metar", ids), reports("taf", ids)]);
      return reply({at: new Date().toISOString(), m, t});
    } catch (e) { return reply({error: "Weather source not available"}, 502); }
  }
};
