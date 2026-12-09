#!/usr/bin/env python3
"""Dallas County (TX) Online Jail Search collector - method 2 (targeted name search).

The official app (https://www.dallascounty.org/jaillookup/) has no public full roster.
Its name search REQUIRES first name (a first initial works as a prefix), last name,
race and sex. The site shows a booking photo and race on results and detail pages.

Strategy: Census-2010 surnames (top 200, rotated daily), cycling the required race/sex/initial selectors.
INCOMPLETE BY DESIGN - it only finds people whose names match the queries.
Polite: >=4 s between requests; stops on HTTP 429 ('search limit'), 403, 503 or captcha.
Only people with no release date (currently in custody) are kept.

Usage: python3 scripts/dallas_county_tx.py [--max-queries 40] [--delay 4]
"""
import argparse
import itertools
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import (Fetcher, Blocked, ROBOTS, blank_record, now_iso, write_output,  # noqa
                    write_status, verify_photo, SURNAME_POOL, known_keys, get_rotation, set_rotation)

BASE = "https://www.dallascounty.org/jaillookup"
API = BASE + "/api"
AGENCY = "Dallas County Sheriff's Office (TX) - Online Jail Search"
# Values offered by the official form's required dropdowns.
RACES = ["Black", "White", "Hispanic", "Asian"]
SEXES = ["M", "F"]
INITIALS = list("JMDCARSBTKLE")


def query_plan():
    """Each surname x every race option, rotating sex/initial (800 queries per cycle).
    Position is persisted in state/rotation.json so runs walk through the whole pool."""
    init = itertools.cycle(INITIALS)
    sex = itertools.cycle(["M", "M", "F"])  # jail populations are mostly male
    plan = []
    for surname in SURNAME_POOL:
        for race in RACES:
            plan.append({"firstName": next(init), "lastName": surname, "race": race, "sex": next(sex),
                         "dobMonth": "", "dobDay": "", "dobYear": ""})
    return plan


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-queries", type=int, default=200)
    ap.add_argument("--delay", type=float, default=4.0)
    a = ap.parse_args()
    slug = "dallas_county_tx"
    f = Fetcher(delay=a.delay)
    ok, robots_note = ROBOTS.check(API + "/search/name")
    status = {"jurisdiction": slug, "url": BASE + "/", "robots_note": robots_note,
              "method": "2: targeted surname search (plain HTTP), incomplete by design"}
    hits, queries, stop, seen_only = {}, 0, "", []
    try:
        plan = query_plan()
        pos = get_rotation(slug)
        for q in plan[pos:] + plan[:pos]:
            if queries >= a.max_queries:
                break
            queries += 1
            r = f.post(API + "/search/name", json=q, headers={"Accept": "application/json"})
            if r.status_code != 200:
                print("query", q, "->", r.status_code, r.text[:200])
                continue
            for row in r.json().get("results") or []:
                hits.setdefault(row["bookinNumber"], row)
        set_rotation(slug, (pos + queries) % len(plan))
        known = known_keys(slug)
        seen_only = [str(bn) for bn in hits if str(bn) in known]
        hits = {bn: v for bn, v in hits.items() if str(bn) not in known}
        print(f"[{slug}] {queries} queries, {len(hits)} new bookings, {len(seen_only)} already stored")
        recs = []
        for bn in hits:
            r = f.get(f"{API}/defendant/{bn}", headers={"Accept": "application/json"})
            if r.status_code != 200:
                continue
            d = r.json()
            if d.get("releaseDate"):
                continue  # keep current custody only
            fetched = now_iso()
            rec = blank_record()
            rec["full_name"] = f"{d.get('lastName','')}, {d.get('firstName','')}".strip(", ")
            rec["booking_number"] = d.get("bookinNumber", "")
            rec["race"] = d.get("race") or ""
            rec["ethnicity"] = d.get("ethnicity") or ""
            rec["sex"] = d.get("sex") or ""
            rec["age_or_dob"] = f"DOB {d['dateOfBirth']}" if d.get("dateOfBirth") else ""
            rec["charges"] = [c.get("charge", "") for c in d.get("charges") or [] if c.get("charge")]
            rec["charge_details"] = d.get("charges") or []
            rec["holds"] = d.get("holds") or []
            rec["booking_datetime"] = d.get("bookinDate") or ""
            rec["facility_housing"] = " / ".join(x for x in [d.get("jailLocation"), d.get("tankLocation")] if x)
            rec["total_bond_amount"] = d.get("totalBondAmount")
            img = d.get("imageUrl")
            rec["photo_url"] = f"{API}/image/{img}" if img else ""
            rec["record_url"] = f"{BASE}/defendant/{rec['booking_number']}"
            rec["source_agency"] = AGENCY
            rec["source_last_updated"] = (f"bond valid as of {d['bondAmountValidDate']} (UTC, as stated); "
                                          f"fetched {fetched}") if d.get("bondAmountValidDate") else f"not stated; fetched {fetched}"
            rec["fetched_at"] = fetched
            recs.append(rec)
    except Blocked as e:
        stop = f"stopped early: {e}"
        print(f"[{slug}] {stop}")
        recs = locals().get("recs", [])
        if "pos" in locals() and "plan" in locals():
            set_rotation(slug, (pos + queries) % len(plan))
    samples = [r["photo_url"] for r in recs if r["photo_url"]][:3]
    checks = {s: verify_photo(f, s) for s in samples}
    meta = {"jurisdiction": slug, "source_agency": AGENCY, "source_url": BASE + "/",
            "method": "targeted surname search (Census 2010 top surnames), incomplete by design",
            "queries_made": queries, "seen_only": seen_only, "robots_note": robots_note, "photo_url_sample_checks": checks,
            "stop_reason": stop,
            "note": "Search form requires race and sex selections; race values in records are as returned by the official site, not inferred."}
    path, meta = write_output(slug, meta, recs)
    status.update(status_="included" if meta["record_count"] else "skipped",
                  reason=("met all rules; name-search only, incomplete by design" if meta["record_count"]
                          else "no qualifying records") + (f"; {stop}" if stop else ""),
                  record_count=meta["record_count"], file=os.path.basename(path))
    write_status(slug, status)


if __name__ == "__main__":
    main()
