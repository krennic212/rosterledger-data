#!/usr/bin/env python3
"""Collector for Tyler Technologies 'New World Inmate Inquiry' public rosters.

Method 1 (full public roster): pages through the official in-custody list
(InCustody=True&Page=N), then opens each person's official detail page and reads
name, subject number, race, gender, DOB/age, photos, booking history and charges.

Usage: python3 scripts/tyler_newworld.py [slug ...] [--delay 2.5] [--max-people N]
Sites live in scripts/sites_tyler_newworld.json.
"""
import argparse
import json
import os
import re
import sys
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse

from bs4 import BeautifulSoup

sys.path.insert(0, os.path.dirname(__file__))
from common import (Fetcher, Blocked, ROBOTS, blank_record, now_iso, write_output,  # noqa
                    write_status, verify_photo, out_dir)
import datetime


def page_url(list_url, n):
    p = urlparse(list_url)
    q = parse_qs(p.query)
    q["Page"] = [str(n)]
    return urlunparse(p._replace(query=urlencode({k: v[0] for k, v in q.items()})))


def txt(el):
    return el.get_text(" ", strip=True) if el else ""


def field(scope, cls):
    li = scope.find("li", class_=cls) if scope else None
    return txt(li.find("span")) if li and li.find("span") else ""


def parse_detail(html, url, agency, fetched):
    soup = BeautifulSoup(html, "html.parser")
    demo = soup.find(id="DemographicInformation")
    rec = blank_record()
    rec["full_name"] = field(demo, "Name")
    rec["subject_number"] = field(demo, "SubjectNumber")
    rec["race"] = field(demo, "Race")
    rec["sex"] = field(demo, "Gender")
    dob, age = field(demo, "DateOfBirth"), field(demo, "Age")
    rec["age_or_dob"] = "; ".join(x for x in [f"DOB {dob}" if dob else "", f"Age {age}" if age else ""] if x)
    photo = soup.select_one("#Photos img")
    if photo and photo.get("src"):
        full = photo.find_parent("a")
        rec["photo_url"] = urljoin(url, full["href"] if full and full.get("href") else photo["src"])
        rec["photo_date"] = txt(photo.find_next("span"))
    bookings = []
    for b in soup.select("#BookingHistory div.Booking"):
        data = b.find("div", class_="BookingData")
        charges = []
        for tr in b.select("div.BookingCharges tbody tr, table tbody tr"):
            d = tr.find("td", class_="ChargeDescription")
            if d:
                desc = txt(d)
                extra = [txt(tr.find("td", class_=c)) for c in ("CrimeClass", "Disposition")]
                extra = [e for e in extra if e]
                charges.append(desc + (f" ({'; '.join(extra)})" if extra else ""))
        bookings.append({
            "booking_number": txt(b.find(id="BookingNumberHeading")) or txt(b.select_one("h3 span")),
            "booking_datetime": field(data, "BookingDate"),
            "release_date": field(data, "ReleaseDate"),
            "facility_housing": field(data, "HousingFacility"),
            "booking_origin": field(data, "BookingOrigin"),
            "prisoner_type": field(data, "PrisonerType"),
            "classification": field(data, "ClassificationLevel"),
            "total_bond": field(data, "TotalBondAmount"),
            "charges": charges,
        })
    if bookings:
        cur = next((b for b in bookings if not b["release_date"]), bookings[0])
        rec["booking_number"] = cur["booking_number"] or rec["subject_number"]
        rec["booking_datetime"] = cur["booking_datetime"]
        rec["facility_housing"] = cur["facility_housing"]
        rec["charges"] = cur["charges"]
        rec["arresting_or_origin_agency"] = cur["booking_origin"]
        rec["total_bond"] = cur["total_bond"]
        rec["prisoner_type"] = cur["prisoner_type"]
        rec["classification"] = cur["classification"]
        rec["prior_bookings"] = [
            {k: b[k] for k in ("booking_number", "booking_datetime", "release_date", "charges")}
            for b in bookings if b is not cur]
    else:
        rec["booking_number"] = rec["subject_number"]
    rec["record_url"] = url
    rec["source_agency"] = agency
    rec["source_last_updated"] = f"not stated on page; fetched {fetched}"
    rec["fetched_at"] = fetched
    return rec


def done_urls(slug):
    path = os.path.join(out_dir(), f"{slug}.json")
    if not os.path.exists(path):
        return set()
    return {r.get("record_url") for r in json.load(open(path, encoding="utf-8")).get("records", [])}


def with_since(list_url, since_days):
    """Quick mode: the official form's BookingFromDate filter (newest bookings only)."""
    if not since_days:
        return list_url
    d = (datetime.date.today() - datetime.timedelta(days=since_days)).strftime("%m/%d/%Y")
    p = urlparse(list_url)
    q = {k: v[0] for k, v in parse_qs(p.query).items()}
    q["BookingFromDate"] = d
    return urlunparse(p._replace(query=urlencode(q)))


def run_site(site, delay, max_people, since_days=0):
    slug = site["slug"]
    site = dict(site, list_url=with_since(site["list_url"], since_days))
    f = Fetcher(delay=delay)
    ok, robots_note = ROBOTS.check(site["list_url"])
    status = {"jurisdiction": slug, "url": site["list_url"], "method": "1: full public roster (plain HTTP)",
              "robots_note": robots_note}
    if not ok:
        status.update(status_="skipped", reason="robots.txt disallows roster path", record_count=0)
        write_status(slug, status)
        return
    links, n, stop_reason = [], 1, ""
    try:
        while True:
            r = f.get(page_url(site["list_url"], n))
            soup = BeautifulSoup(r.text, "html.parser")
            new = [urljoin(r.url, a["href"]) for a in soup.select("a[href*='Inmate/Detail']")]
            new = [u for u in dict.fromkeys(new) if u not in links]
            if not new:
                break
            links.extend(new)
            n += 1
            if n > 200:
                break
        print(f"[{slug}] {len(links)} people on {n-1} roster pages")
        done = done_urls(slug)  # resume: skip people already checkpointed today
        todo = [u for u in links if u not in done][: max_people or None]
        recs = []
        for i, u in enumerate(todo):
            r = f.get(u)
            recs.append(parse_detail(r.text, u, site["agency"], now_iso()))
            if len(recs) >= 50:  # checkpoint
                write_output(slug, {"jurisdiction": slug, "source_agency": site["agency"],
                                    "source_url": site["list_url"], "robots_note": robots_note}, recs, append=True)
                print(f"[{slug}] checkpoint {i+1}/{len(todo)}", flush=True)
                recs = []
    except Blocked as e:
        stop_reason = f"stopped early: {e}"
        print(f"[{slug}] {stop_reason}")
        recs = locals().get("recs", [])
    samples = [r["photo_url"] for r in recs if r.get("photo_url")][:3]
    checks = [verify_photo(f, s) for s in samples]
    meta = {"jurisdiction": slug, "source_agency": site["agency"], "source_url": site["list_url"],
            "method": ("in-custody roster filtered to bookings in the last %d days (quick run)" % since_days if since_days
                       else "full public in-custody roster + official detail pages (plain HTTP)"),
            "robots_note": robots_note, "roster_people_listed": len(links),
            "photo_url_sample_checks": dict(zip(samples, checks)), "stop_reason": stop_reason}
    path, meta = write_output(slug, meta, recs, append=True)
    status.update(status_="included" if meta["record_count"] else "skipped",
                  reason=("met all rules" if meta["record_count"] else "no records with photo+race")
                  + (f"; {stop_reason}" if stop_reason else ""),
                  record_count=meta["record_count"], file=os.path.basename(path))
    write_status(slug, status)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slugs", nargs="*")
    ap.add_argument("--delay", type=float, default=2.5)
    ap.add_argument("--max-people", type=int, default=0)
    ap.add_argument("--since-days", type=int, default=0, help="quick mode: only bookings from the last N days")
    a = ap.parse_args()
    sites = json.load(open(os.path.join(os.path.dirname(__file__), "sites_tyler_newworld.json")))
    for s in sites:
        if not a.slugs or s["slug"] in a.slugs:
            run_site(s, a.delay, a.max_people, a.since_days)


if __name__ == "__main__":
    main()
