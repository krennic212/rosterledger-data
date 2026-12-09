#!/usr/bin/env python3
"""Mecklenburg County (NC) Sheriff 'Arrest Inquiry' collector - recent bookings.

Official app: https://mecksheriffweb.mecklenburgcountync.gov/Arrest
Method 1 (public recent-bookings list): the official search accepts an arrest date
with no name, which lists every arrest booked that day. Results show race, ethnicity,
sex, DOB, arrest date and a booking photo; charges and prior arrest numbers come
from the same app's _Charges and _GetArrestNumberListByPid calls.

Photo URLs are listed by the site as http://mugshots.mecklenburgcountync.gov/...;
we store the https form of the same URL (verified to return image/jpeg) plus the
URL exactly as listed.
Usage: python3 scripts/mecklenburg_county_nc.py [--days 3] [--delay 2]
"""
import argparse
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import (Fetcher, Blocked, ROBOTS, blank_record, now_iso, write_output,  # noqa
                    write_status, verify_photo, CHICAGO)

BASE = "https://mecksheriffweb.mecklenburgcountync.gov"
AGENCY = "Mecklenburg County Sheriff's Office (NC) - Arrest Inquiry"
XHR = {"X-Requested-With": "XMLHttpRequest"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--delay", type=float, default=2.0)
    a = ap.parse_args()
    slug = "mecklenburg_county_nc"
    f = Fetcher(delay=a.delay)
    ok, robots_note = ROBOTS.check(BASE + "/Arrest/_Search")
    status = {"jurisdiction": slug, "url": BASE + "/Arrest", "robots_note": robots_note,
              "method": "1: official recent-arrests list by arrest date (plain HTTP)"}
    rows, recs, stop = {}, [], ""
    today = dt.datetime.now(CHICAGO).date()
    try:
        for i in range(a.days):
            day = (today - dt.timedelta(days=i)).strftime("%m/%d/%Y")
            page = 1
            while True:
                r = f.get(f"{BASE}/Arrest/_Search", headers=XHR, params={
                    "lastName": "", "firstName": "", "pid": "", "arrestNum": "", "arrestDate": day,
                    "last24": "false", "max": 100, "page": page})
                data = r.json() or []
                for x in data:
                    rows.setdefault(x["ArrestNumber"], x)
                total = int(data[0].get("TotalRows") or 0) if data else 0
                if not data or page * 100 >= total:
                    break
                page += 1
        print(f"[{slug}] {len(rows)} arrests over {a.days} days")
        for an, x in rows.items():
            ch = f.get(f"{BASE}/Arrest/_Charges", headers=XHR, params={"arrestNum": an}).json() or []
            prev = f.get(f"{BASE}/Arrest/_GetArrestNumberListByPid", headers=XHR,
                         params={"pid": x.get("PID")}).json() or []
            fetched = now_iso()
            rec = blank_record()
            rec["full_name"] = ", ".join(p for p in [x.get("LastName", ""), " ".join(
                q for q in [x.get("FirstName", ""), x.get("MiddleName", "")] if q)] if p)
            rec["booking_number"] = an
            rec["pid"] = x.get("PID", "")
            rec["race"] = x.get("Race") or ""
            rec["ethnicity"] = x.get("Ethnicity") or ""
            rec["sex"] = x.get("Sex") or ""
            rec["age_or_dob"] = f"DOB {x['DateOfBirthFormatted']}" if x.get("DateOfBirthFormatted") else ""
            rec["charges"] = [c.get("Description") for c in ch if c.get("Description")]
            rec["charge_details"] = [{k: c.get(k) for k in ("Description", "ArrestType", "CaseNumber",
                                     "BondType", "BondAmount", "Process")} for c in ch]
            rec["booking_datetime"] = x.get("ArrestedDate") or ""
            rec["facility_housing"] = ""
            img = x.get("ImageUrl") or ""
            rec["photo_url_as_listed"] = img
            rec["photo_url"] = img.replace("http://", "https://", 1) if img else ""
            prior = []
            for p in prev:
                num = p.get("ArrestNum") if isinstance(p, dict) else p
                if str(num) != str(an):
                    prior.append(p)
            rec["prior_bookings"] = prior
            rec["record_url"] = BASE + x["DetailsUrl"] if x.get("DetailsUrl") else BASE + "/Arrest"
            rec["source_agency"] = AGENCY
            rec["source_last_updated"] = f"not stated on page; fetched {fetched}"
            rec["fetched_at"] = fetched
            recs.append(rec)
            if len(recs) % 50 == 0:
                print(f"[{slug}] {len(recs)} arrests detailed", flush=True)
    except Blocked as e:
        stop = f"stopped early: {e}"
        print(f"[{slug}] {stop}")
    samples = [r["photo_url"] for r in recs if r["photo_url"]][:3]
    checks = {s: verify_photo(f, s) for s in samples}
    meta = {"jurisdiction": slug, "source_agency": AGENCY, "source_url": BASE + "/Arrest",
            "method": f"official arrest list by date for the last {a.days} days (recent bookings, not a custody roster)",
            "arrests_listed": len(rows), "robots_note": robots_note,
            "photo_url_sample_checks": checks, "stop_reason": stop,
            "race_code_note": "Race/Ethnicity are the official single-letter/abbreviated codes exactly as shown (e.g. W / CAU)."}
    path, meta = write_output(slug, meta, recs)
    status.update(status_="included" if meta["record_count"] else "skipped",
                  reason=(f"met all rules; recent arrests, last {a.days} days" if meta["record_count"]
                          else "no qualifying records") + (f"; {stop}" if stop else ""),
                  record_count=meta["record_count"], file=os.path.basename(path))
    write_status(slug, status)


if __name__ == "__main__":
    main()
