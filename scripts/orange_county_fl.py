#!/usr/bin/env python3
"""Orange County (FL) Corrections 'BestJail' inmate search collector.

Official app: https://netapps.ocfl.net/BestJail/Home/Inmates
The public name search matches by prefix, so querying the letters A-Z lists every
person the official search returns (the in-custody list). Each person's official
details call returns race, gender, age, cell, booking date/time and an inline
mugshot (base64, shown on the page as a data: URI); charges come from getCharges.

First-run cap: details are opened for the --max-people most recent booking numbers
(default 300). Photos are saved to data/<date>/photos/orange_county_fl/<booking>.jpg;
photo_url is blank because the site has no separate image URL.
Usage: python3 scripts/orange_county_fl.py [--max-people 300] [--delay 2]
"""
import argparse
import base64
import os
import string
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import (Fetcher, Blocked, ROBOTS, blank_record, now_iso, write_output,  # noqa
                    write_status, out_dir, known_keys, save_photo)

BASE = "https://netapps.ocfl.net/BestJail"
AGENCY = "Orange County Corrections Department (FL) - BestJail inmate search"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-people", type=int, default=400)
    ap.add_argument("--delay", type=float, default=2.0)
    a = ap.parse_args()
    slug = "orange_county_fl"
    known = known_keys(slug)
    f = Fetcher(delay=a.delay)
    ok, robots_note = ROBOTS.check(BASE + "/Home/getInmates/A")
    status = {"jurisdiction": slug, "url": BASE + "/Home/Inmates", "robots_note": robots_note,
              "method": "1: full in-custody list via A-Z prefix search (plain HTTP)"}
    listed, recs, stop, seen_only = {}, [], "", []
    try:
        for letter in string.ascii_uppercase:
            for row in f.post(f"{BASE}/Home/getInmates/{letter}", data={"id": ""}).json() or []:
                listed.setdefault(row["bookingNumber"], row["inmateName"].strip())
        print(f"[{slug}] {len(listed)} people listed")
        seen_only = [b for b in listed if b in known]  # already stored: only last_seen is bumped
        order = sorted((b for b in listed if b not in known), reverse=True)[: a.max_people]
        print(f"[{slug}] {len(seen_only)} already stored, {len(order)} new details to open")
        for bn in order:
            det = f.post(f"{BASE}/Home/getInmateDetails/{bn}", data={"id": ""}).json() or []
            if not det:
                continue
            d = det[0]
            ch = f.post(f"{BASE}/Home/getCharges/{bn}", data={"id": ""}).json() or []
            fetched = now_iso()
            rec = blank_record()
            rec["full_name"] = (d.get("NAME") or listed[bn]).strip()
            rec["booking_number"] = d.get("BOOKING") or bn
            rec["race"] = d.get("RACE") or ""
            rec["sex"] = d.get("GENDER") or ""
            rec["age_or_dob"] = f"Age {d['BIRTH']}" if d.get("BIRTH") else ""
            rec["charges"] = [c.get("Charge") for c in ch if c.get("Charge")]
            rec["charge_details"] = [{k: c.get(k) for k in ("Charge", "CaseStatus", "BondAmount",
                                     "ArrestingAgency", "CourtCaseNumber", "CourtLocation", "Note")} for c in ch]
            rec["booking_datetime"] = " ".join(x for x in [d.get("DATEBOOKED"), d.get("TIMEBOOKED")] if x)
            rec["facility_housing"] = f"Cell {d['CELL']}" if d.get("CELL") else ""
            rec["holds_count"] = d.get("HOLDS")
            rec["has_immigration_hold"] = d.get("HasImmigrationHold")
            if d.get("IMAGE"):
                rec["_photo_raw"], rec["_photo_name"] = base64.b64decode(d["IMAGE"]), bn  # saved by write_output only if the record passes the minor filter
                rec["photo_note"] = "photo embedded inline (data URI) in official search page; no separate public image URL"
            rec["record_url"] = f"{BASE}/Home/Inmates (search booking/name; details load via {BASE}/Home/getInmateDetails/{bn})"
            rec["source_agency"] = AGENCY
            rec["source_last_updated"] = f"not stated on page; fetched {fetched}"
            rec["fetched_at"] = fetched
            recs.append(rec)
            if len(recs) % 50 == 0:
                print(f"[{slug}] {len(recs)} details", flush=True)
    except Blocked as e:
        stop = f"stopped early: {e}"
        print(f"[{slug}] {stop}")
    meta = {"jurisdiction": slug, "source_agency": AGENCY, "source_url": BASE + "/Home/Inmates",
            "method": "A-Z prefix search lists in-custody people; details opened for most recent booking numbers up to cap",
            "people_listed_by_official_search": len(listed), "detail_cap": a.max_people, "seen_only": seen_only,
            "robots_note": robots_note, "stop_reason": stop}
    path, meta = write_output(slug, meta, recs)
    status.update(status_="included" if meta["record_count"] else "skipped",
                  reason=(f"met all rules; first run new people only, capped at {a.max_people}/run; {len(listed)} listed; photo inline (no separate URL)"
                          if meta["record_count"] else "no qualifying records") + (f"; {stop}" if stop else ""),
                  record_count=meta["record_count"], file=os.path.basename(path))
    write_status(slug, status)


if __name__ == "__main__":
    main()
