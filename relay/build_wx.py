#!/usr/bin/env python3
"""Collect the current worldwide METARs and TAFs into small files the app can read.

Usage: python3 relay/build_wx.py OUT_DIR [metars.csv.gz tafs.xml.gz]

aviationweather.gov does not let web pages read it directly, so a scheduled job runs this and publishes the
result beside the app: OUT_DIR/<first letter>.json = {"at": time, "m": {ICAO: METAR}, "t": {ICAO: TAF}}.
Everything is collected, so the site never learns which flight is being briefed.
"""
import csv
import gzip
import io
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://aviationweather.gov/data/cache/"


def get(name):
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(BASE + name, headers={"User-Agent": "flight-briefing-relay/1.0"}), timeout=60) as r:
                return r.read()
        except OSError as e:
            print(name, "try", n + 1, e, file=sys.stderr)
            time.sleep(10 * (n + 1))
    sys.exit("could not download " + name)


def text(b):
    return (gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b).decode("utf-8", "replace")


def clean(raw, kind):
    raw = " ".join(raw.split())
    return raw if re.match(r"(METAR|SPECI|TAF)\b", raw) else f"{kind} {raw}"


ICAO = re.compile(r"[A-Z]{4}$")
out = Path(sys.argv[1])
src = [Path(p).read_bytes() for p in sys.argv[2:4]] if len(sys.argv) > 3 else [get("metars.cache.csv.gz"), get("tafs.cache.xml.gz")]
files = defaultdict(lambda: {"m": {}, "t": {}})

# METARs: a few information lines come before the header row. Keep the newest per station.
c = text(src[0])
newest = {}
for r in csv.DictReader(io.StringIO(c[c.index("raw_text"):])):
    s, raw, at = r.get("station_id") or "", r.get("raw_text") or "", r.get("observation_time") or ""
    if ICAO.match(s) and raw and at >= newest.get(s, ""):
        newest[s] = at
        files[s[0]]["m"][s] = clean(raw, "METAR")
# TAFs: newest issue per station
issued = {}
for f in ET.fromstring(text(src[1])).iter("TAF"):
    s, raw, at = f.findtext("station_id") or "", f.findtext("raw_text") or "", f.findtext("issue_time") or ""
    if ICAO.match(s) and raw and at >= issued.get(s, ""):
        issued[s] = at
        files[s[0]]["t"][s] = clean(raw, "TAF")

print(len(newest), "METARs", len(issued), "TAFs", "newest METAR", max(newest.values(), default="-"))
if len(sys.argv) <= 3 and (len(newest) < 2000 or len(issued) < 1000):
    sys.exit("too few reports: keeping the files already published")
out.mkdir(parents=True, exist_ok=True)
at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
for k, v in files.items():
    (out / f"{k}.json").write_text(json.dumps({"at": at, **v}, separators=(",", ":")))
