#!/usr/bin/env python3
"""Fetch a business's hours from Google (Places API New) and write hours.json.

Environment:
  GOOGLE_PLACES_KEY  (required)  API key with "Places API (New)" enabled
  PLACE_ID           (optional)  Google Place ID; if blank, PLACE_QUERY is used to find it
  PLACE_QUERY        (optional)  e.g. "Red's Sandwich Shop 2250 Grand Ave Galesburg IL"
  TIMEZONE           (optional)  default America/Chicago
  OUT                (optional)  default hours.json

hours.json format (read by index.html):
  weekly:  {"0": [["10:30","15:00"]], ...}  0=Sunday ... 6=Saturday, [] = closed
  special: {"2026-12-24": []}               date-specific hours from Google; [] = closed
"""
import json, os, sys, urllib.request, urllib.error
from datetime import datetime, timezone

KEY = os.environ.get("GOOGLE_PLACES_KEY", "").strip()
PLACE_ID = os.environ.get("PLACE_ID", "").strip()
QUERY = os.environ.get("PLACE_QUERY", "").strip()
TZ = os.environ.get("TIMEZONE", "America/Chicago")
OUT = os.environ.get("OUT", "hours.json")
API = "https://places.googleapis.com/v1"


def call(url, mask, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                 method="POST" if body else "GET")
    req.add_header("X-Goog-Api-Key", KEY)
    req.add_header("X-Goog-FieldMask", mask)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"Google API error {e.code}: {e.read().decode()[:500]}")


def hm(p):
    return f"{p.get('hour', 0):02d}:{p.get('minute', 0):02d}"


def ymd(d):
    return f"{d['year']:04d}-{d['month']:02d}-{d['day']:02d}"


def main():
    if not KEY:
        sys.exit("GOOGLE_PLACES_KEY is not set")
    pid = PLACE_ID
    if not pid:
        if not QUERY:
            sys.exit("Set PLACE_ID or PLACE_QUERY")
        res = call(f"{API}/places:searchText", "places.id,places.displayName,places.formattedAddress",
                   {"textQuery": QUERY})
        places = res.get("places") or []
        if not places:
            sys.exit(f"No Google place found for: {QUERY}")
        pid = places[0]["id"]
        print(f"Found: {places[0].get('displayName', {}).get('text')} | "
              f"{places[0].get('formattedAddress')} | PLACE_ID={pid}")

    p = call(f"{API}/places/{pid}",
             "id,displayName,businessStatus,regularOpeningHours,currentOpeningHours")

    weekly = {str(d): [] for d in range(7)}
    for per in (p.get("regularOpeningHours") or {}).get("periods", []):
        o, c = per.get("open"), per.get("close")
        if not o:
            continue
        weekly[str(o["day"])].append([hm(o), hm(c) if c else "24:00"])
    for d in weekly:
        weekly[d].sort()

    cur = p.get("currentOpeningHours") or {}
    special = {}
    for sd in cur.get("specialDays", []):
        special[ymd(sd["date"])] = []
    for per in cur.get("periods", []):
        o, c = per.get("open"), per.get("close")
        if o and "date" in o and ymd(o["date"]) in special:
            special[ymd(o["date"])].append([hm(o), hm(c) if c else "24:00"])
    for d in special:
        special[d].sort()

    data = {
        "source": "google",
        "name": (p.get("displayName") or {}).get("text"),
        "placeId": pid,
        "businessStatus": p.get("businessStatus", "OPERATIONAL"),
        "timezone": TZ,
        "checked": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "weekly": weekly,
        "special": dict(sorted(special.items())),
    }
    if not any(weekly.values()) and data["businessStatus"] == "OPERATIONAL":
        sys.exit("Google returned no regular hours; leaving hours.json unchanged")
    with open(OUT, "w") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
