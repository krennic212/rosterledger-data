#!/usr/bin/env python3
"""Tarrant County (TX) Sheriff inmate search collector - method 2 (targeted name search).

Official app: https://inmatesearch.tarrantcounty.com/ (search by last name or CID only).
The detail page shows Race and an inline booking photo (a data: URI embedded in the
page, not a separate image URL). We save that embedded image to
data/<date>/photos/tarrant_county_tx/<CID>.jpg and leave photo_url blank.

INCOMPLETE BY DESIGN. Polite: >=3 s between requests; stops on 429/403/503/captcha.
Only InCustody == 'Yes' people are opened.

Usage: python3 scripts/tarrant_county_tx.py [--max-queries 40] [--max-people 150] [--delay 3]
"""
import argparse
import base64
import os
import re
import sys

from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(__file__))
from common import (Fetcher, Blocked, ROBOTS, blank_record, now_iso, write_output,  # noqa
                    write_status, out_dir, SURNAME_POOL, known_keys, checkpoint_keys, get_rotation, set_rotation)

BASE = "https://inmatesearch.tarrantcounty.com"
AGENCY = "Tarrant County Sheriff's Office (TX) - Inmate Search"
XHR = {"X-Requested-With": "XMLHttpRequest"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-queries", type=int, default=200)
    ap.add_argument("--max-people", type=int, default=500)
    ap.add_argument("--delay", type=float, default=3.0)
    a = ap.parse_args()
    slug = "tarrant_county_tx"
    known = known_keys(slug) | checkpoint_keys(slug)  # stored CIDs + this run's checkpoint (resume)
    seen_only = []
    f = Fetcher(delay=a.delay)
    ok, robots_note = ROBOTS.check(BASE + "/Home/GetSearchResults")
    status = {"jurisdiction": slug, "url": BASE + "/", "robots_note": robots_note,
              "method": "2: targeted surname search (plain HTTP), incomplete by design"}
    people, queries, stop, recs = {}, 0, "", []
    meta_base = {"jurisdiction": slug, "source_agency": AGENCY, "source_url": BASE + "/", "robots_note": robots_note,
                 "method": "targeted surname search (Census 2010 top-200 surnames, persisted rotation), incomplete by design"}
    try:
        f.get(BASE + "/")  # session cookie, same as a browser visit
        pos = get_rotation(slug)  # persisted rotation position in state/rotation.json
        pool = SURNAME_POOL[pos:] + SURNAME_POOL[:pos]
        surnames_done = 0
        for surname in pool:
            start = 0
            while queries < a.max_queries:
                queries += 1
                r = f.post(f"{BASE}/Home/GetSearchResults?jtStartIndex={start}&jtPageSize=50",
                           data={"lastName": surname, "firstName": "", "cid": "", "raceId": "All",
                                 "sexId": "Both", "recordsId": "50"}, headers=XHR)
                j = r.json()
                rows = j.get("Records") or []
                for row in rows:
                    if row.get("InCustody") == "Yes":
                        if row["CID"] in known:
                            if row["CID"] not in seen_only:
                                seen_only.append(row["CID"])
                        else:
                            people.setdefault(row["CID"], row)
                start += len(rows)
                if not rows or start >= int(j.get("TotalRecordCount") or 0):
                    surnames_done += 1
                    break
            if queries >= a.max_queries:
                break
        set_rotation(slug, (pos + surnames_done) % len(SURNAME_POOL))
        print(f"[{slug}] {queries} queries, {len(people)} new + {len(seen_only)} already-stored in-custody people")
        for cid, row in list(people.items())[: a.max_people]:
            url = f"{BASE}/Home/Details?CID={cid}"
            r = f.get(url)
            soup = BeautifulSoup(r.text, "html.parser")
            fetched = now_iso()
            dl = {dt.get_text(strip=True): dt.find_next_sibling("dd").get_text(" ", strip=True)
                  for dt in soup.select("dt") if dt.find_next_sibling("dd")}
            rec = blank_record()
            rec["full_name"] = f"{dl.get('Last Name', row.get('LastName',''))}, {dl.get('First Middle Name', row.get('FirstMiddleName',''))}"
            rec["cid"] = cid
            rec["race"] = dl.get("Race", "")
            rec["sex"] = dl.get("Sex", "")
            rec["age_or_dob"] = f"DOB {row['DOB']} (search results)" if row.get("DOB") else ""
            img = soup.select_one("img.inmate-photo")
            m = re.match(r"data:image/(\w+);base64,(.+)", img.get("src", "")) if img else None
            if m:
                rec["_photo_raw"], rec["_photo_name"] = base64.b64decode(m.group(2)), cid  # saved by write_output only if the record passes the minor filter
                rec["photo_note"] = "photo is embedded inline (data URI) on record_url; no separate public image URL"
            loc = soup.select_one("a[title='Open a map to the facility']")
            rec["facility_housing"] = loc.get_text(" ", strip=True) if loc else ""
            bookings = []
            for path, sort in (("/Home/GetActiveBookings", "ArrestDate ASC"),
                               ("/Home/GetNonCountyActiveBookings", "BookInDate ASC")):
                jr = f.post(BASE + path, data={"cid": cid, "jtSorting": sort}, headers=XHR).json()
                for b in jr.get("Records") or []:
                    b["_section"] = "Tarrant County Active Bookings" if "NonCounty" not in path else "Other Agency Active Bookings"
                    bookings.append(b)
            rec["charges"] = [b.get("Charge") for b in bookings if b.get("Charge")]
            rec["booking_details"] = bookings
            bn = [b.get("BookingNumber") for b in bookings if b.get("BookingNumber")]
            rec["booking_number"] = cid  # stable per-person key; actual booking numbers listed below
            rec["booking_numbers"] = list(dict.fromkeys(bn))
            dates = [b.get("BookInDate") for b in bookings if b.get("BookInDate")]
            rec["booking_datetime"] = ", ".join(dict.fromkeys(dates))
            rec["record_url"] = url
            rec["source_agency"] = AGENCY
            rec["source_last_updated"] = f"not stated on page; fetched {fetched}"
            rec["fetched_at"] = fetched
            recs.append(rec)
            if len(recs) >= 50:  # checkpoint (resume-safe)
                write_output(slug, dict(meta_base, seen_only=seen_only), recs, append=True)
                print(f"[{slug}] checkpoint +{len(recs)}", flush=True)
                recs = []
    except Blocked as e:
        stop = f"stopped early: {e}"
        print(f"[{slug}] {stop}")
    meta = {"jurisdiction": slug, "source_agency": AGENCY, "source_url": BASE + "/", "seen_only": seen_only,
            "method": "targeted surname search (Census 2010 top surnames), incomplete by design",
            "queries_made": queries, "in_custody_new_people_found": len(people),
            "detail_pages_opened": len(recs), "max_people_cap": a.max_people,
            "robots_note": robots_note, "stop_reason": stop,
            "photo_note": "Photos are inline data URIs on the official detail page; one compressed copy per person at photos/tarrant_county_tx/<CID>.jpg. booking_number is the CID (stable key)."}
    path, meta = write_output(slug, meta, recs, append=True)
    status.update(status_="included" if meta["record_count"] else "skipped",
                  reason=("met all rules; name-search only, incomplete by design; photo inline (no separate URL)"
                          if meta["record_count"] else "no qualifying records") + (f"; {stop}" if stop else ""),
                  record_count=meta["record_count"], file=os.path.basename(path))
    write_status(slug, status)


if __name__ == "__main__":
    main()
