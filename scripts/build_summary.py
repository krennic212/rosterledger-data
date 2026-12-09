#!/usr/bin/env python3
"""Build the small dated run folder data/<date>/: summary.csv, report.md, run_counts.json.
Inputs: work/<date>/_status/*.json, work/<date>/merge_stats.json, scripts/skipped_facilities.json."""
import csv
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, out_dir, run_date, now_iso  # noqa

LAWS = open(os.path.join(os.path.dirname(__file__), "mugshot_laws.md")).read()


def main():
    work = out_dir()
    d = os.path.join(ROOT, "data", run_date())
    os.makedirs(d, exist_ok=True)
    ms = json.load(open(os.path.join(work, "merge_stats.json")))["jurisdictions"] \
        if os.path.exists(os.path.join(work, "merge_stats.json")) else {}
    rows = []
    for p in sorted(glob.glob(os.path.join(work, "_status", "*.json"))):
        s = json.load(open(p))
        m = ms.get(s["jurisdiction"], {})
        f = m.get("minor_filter_this_run", {})
        rows.append({"jurisdiction": s["jurisdiction"], "url": s["url"], "status": s.get("status_", ""),
                     "reason": s.get("reason", ""), "method": s.get("method", ""),
                     "record_count": m.get("records_in_this_run_file", s.get("record_count", 0)), "robots_note": s.get("robots_note", ""),
                     "new_records": m.get("new_records", 0),
                     "total_unique_in_master": m.get("total_unique_in_master", 0),
                     "dropped_minors": f.get("dropped_minor_as_of_run_date", 0),
                     "dropped_juvenile_or_expunged": f.get("dropped_marked_juvenile_or_expunged", 0),
                     "no_age_or_dob": f.get("kept_no_age_or_dob", 0),
                     "kept_only_because_of_as_of_rule": f.get("kept_only_because_of_as_of_rule", 0)})
    done = {r["jurisdiction"] for r in rows}
    for s in json.load(open(os.path.join(os.path.dirname(__file__), "skipped_facilities.json"))):
        if s["jurisdiction"] in done:
            continue
        rows.append({"jurisdiction": s["jurisdiction"], "url": s["url"], "status": "skipped",
                     "reason": s["reason"], "method": s["method"], "record_count": 0,
                     "robots_note": s["robots_note"], "new_records": 0, "total_unique_in_master": 0,
                     "dropped_minors": 0, "dropped_juvenile_or_expunged": 0, "no_age_or_dob": 0,
                     "kept_only_because_of_as_of_rule": 0})
    with open(os.path.join(d, "summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    inc = [r for r in rows if r["status"] == "included"]
    skp = [r for r in rows if r["status"] != "included"]
    tot = lambda k: sum(int(r[k]) for r in inc)  # noqa
    counts = {"run_date": run_date(), "generated_at": now_iso(),
              "records_collected_this_run": tot("record_count"), "new_records": tot("new_records"),
              "total_unique_in_master": sum(v.get("total_unique_in_master", 0) for v in ms.values()),
              "dropped_minors_as_of_run_date": tot("dropped_minors"),
              "dropped_juvenile_or_expunged": tot("dropped_juvenile_or_expunged"),
              "kept_no_age_or_dob_this_run": tot("no_age_or_dob"),
              "kept_only_because_of_as_of_rule_this_run": tot("kept_only_because_of_as_of_rule"),
              "master_records_no_age_or_dob": sum(v.get("master_no_age_or_dob", 0) for v in ms.values()),
              "master_records_kept_only_because_of_as_of_rule": sum(v.get("master_kept_only_because_of_as_of_rule", 0) for v in ms.values()),
              "per_jurisdiction": {r["jurisdiction"]: {k: r[k] for k in (
                  "record_count", "new_records", "total_unique_in_master", "dropped_minors",
                  "dropped_juvenile_or_expunged", "no_age_or_dob", "kept_only_because_of_as_of_rule")} for r in inc}}
    json.dump(counts, open(os.path.join(d, "run_counts.json"), "w"), indent=2)
    L = [f"# Roster Ledger run report - {run_date()}", "",
         f"Generated {now_iso()} (America/Chicago). Only official agency pages were used. "
         "Every record kept shows both a booking photo and a race value on the official page itself; "
         "race is copied exactly as shown and never inferred.", "",
         f"- Records collected this run: **{counts['records_collected_this_run']}** (new to the master store: **{counts['new_records']}**)",
         f"- Total unique records in master store: **{counts['total_unique_in_master']}**",
         f"- Dropped as under 18 as of the run date: **{counts['dropped_minors_as_of_run_date']}** (never written to disk, counted only)",
         f"- Dropped because the page marks the record juvenile/expunged/sealed: **{counts['dropped_juvenile_or_expunged']}**",
         f"- Kept with no age or DOB shown: **{counts['kept_no_age_or_dob_this_run']}** this run, {counts['master_records_no_age_or_dob']} in the master store",
         f"- Kept only because of the as-of-run-date rule (under 18 when booked, 18+ now): **{counts['kept_only_because_of_as_of_rule_this_run']}** this run, "
         f"{counts['master_records_kept_only_because_of_as_of_rule']} in the master store", "",
         "Age rule: age is judged as of the run date, using DOB when shown; if only an age is shown it is treated as the "
         "current age at fetch. Under-18s are dropped and re-checked on every run, so someone held out is added on the "
         "first run where they are 18+ and still listed.", "",
         "## Facilities that met the rules", "",
         "| Jurisdiction | Collected | New | Master total | Minors dropped | Juvenile/expunged dropped | No age | Method |",
         "|---|---|---|---|---|---|---|---|"]
    for r in inc:
        L.append(f"| {r['jurisdiction']} | {r['record_count']} | {r['new_records']} | {r['total_unique_in_master']} | "
                 f"{r['dropped_minors']} | {r['dropped_juvenile_or_expunged']} | {r['no_age_or_dob']} | {r['method']} |")
    L += ["", "Name-search sites (Dallas, Tarrant) are **incomplete by design**: each run queries a rotating slice of the "
          "Census 2010 top-200 surnames (about 40 queries per site), so coverage grows run over run.", "",
          "## Facilities skipped", "", "| Jurisdiction | Reason | robots.txt |", "|---|---|---|"]
    for r in skp:
        L.append(f"| {r['jurisdiction']} | {r['reason']} | {r['robots_note']} |")
    L += ["", "## Not checked", "",
          "Other large counties in OH, IN, TX, VA, NC, FL, GA and KY beyond those listed above were not checked.", "", LAWS]
    open(os.path.join(d, "report.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print(f"summary rows={len(rows)} included={len(inc)} master_total={counts['total_unique_in_master']}")


if __name__ == "__main__":
    main()
