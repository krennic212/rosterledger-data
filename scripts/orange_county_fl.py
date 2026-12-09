#!/usr/bin/env python3
"""Orange County (FL) Corrections 'BestJail' inmate search collector.

Official app: https://netapps.ocfl.net/BestJail/Home/Inmates
The public name search matches by prefix, so querying A-Z lists every person the official
search returns (the in-custody list). Each person's details call returns race, gender, age,
cell, booking date/time and an inline mugshot (base64); charges come from getCharges.

Full run (default, --max-people 0): opens details for EVERY listed person not already in the
master store (newest booking numbers first). Already-stored people only get last_seen bumped.
Resume-safe: progress is checkpointed to the work file every 50 people; a re-run on the same
day skips people already checkpointed. Quick run: --max-people 50 (newest bookings only).
Photos: one compressed JPEG per person at photos/orange_county_fl/<booking>.jpg.
Usage: python3 scripts/orange_county_fl.py [--max-people 0] [--delay 2]
"""
import argparse
import base64
import os
import string
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import (Fetcher, Blocked, ROBOTS, blank_record, now_iso, write_output,  # noqa
                    write_status, known_keys, checkpoint_keys)

BASE = "https://netapps.ocfl.net/BestJail"
AGENCY = "Orange County Corrections Department (FL) - BestJail inmate search"
SLUG = "orange_county_fl"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-people", type=int, default=0, help="0 = all new people")
    ap.add_argument("--delay", type=float, default=2.0)
    a = ap.parse_args()
    f = Fetcher(delay=a.delay)
    ok, robots_note = ROBOTS.check(BASE + "/Home/getInmates/A")
    status = {"jurisdiction": SLUG, "url": BASE + "/Home/Inmates", "robots_note": robots_note,
              "method": "1: full in-custody list via A-Z prefix search (plain HTTP)"}
    known = known_keys(SLUG)
    done = checkpoint_keys(SLUG)
    listed, batch, stop, seen_only, opened = {}, [], "", [], 0
    meta = {"jurisdiction": SLUG, "source_agency": AGENCY, "source_url": BASE + "/Home/Inmates",
            "method": "A-Z prefix search lists in-custody people; details opened for every person not yet stored",
            "robots_note": robots_note}
    try:
        for letter in string.ascii_uppercase:
            for row in f.post(f"{BASE}/Home/getInmates/{letter}", data={"id": ""}).json() or []:
                listed.setdefault(row["bookingNumber"], row["inmateName"].strip())
        seen_only = [b for b in listed if b in known]
        order = sorted((b for b in listed if b not in known and b not in done), reverse=True)
        if a.max_people:
            order = order[: a.max_people]
        print(f"[{SLUG}] {len(listed)} listed, {len(seen_only)} already stored, {len(done)} checkpointed, {len(order)} to open", flush=True)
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
                rec["_photo_raw"], rec["_photo_name"] = base64.b64decode(d["IMAGE"]), bn
            rec["record_url"] = f"{BASE}/Home/Inmates (search booking/name; details load via {BASE}/Home/getInmateDetails/{bn})"
            rec["source_agency"] = AGENCY
            rec["source_last_updated"] = f"not stated on page; fetched {fetched}"
            rec["fetched_at"] = fetched
            batch.append(rec)
            opened += 1
            if len(batch) >= 50:  # checkpoint
                write_output(SLUG, dict(meta, seen_only=seen_only), batch, append=True)
                batch = []
    except Blocked as e:
        stop = f"stopped early: {e}"
        print(f"[{SLUG}] {stop}")
    meta.update({"people_listed_by_official_search": len(listed), "detail_cap": a.max_people,
                 "details_opened_this_invocation": opened, "seen_only": seen_only, "stop_reason": stop})
    path, m = write_output(SLUG, meta, batch, append=True)
    status.update(status_="included" if m["record_count"] else "skipped",
                  reason=(f"met all rules; {len(listed)} listed; new people opened (cap {a.max_people or 'none'}); photo inline (stored once, compressed)"
                          if m["record_count"] else "no new qualifying records") + (f"; {stop}" if stop else ""),
                  record_count=m["record_count"], file=os.path.basename(path))
    write_status(SLUG, status)


if __name__ == "__main__":
    main()
