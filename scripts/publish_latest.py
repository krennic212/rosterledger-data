#!/usr/bin/env python3
"""Rebuild data/latest/ (newest run's per-jurisdiction files, records only - no photo copies)
and the top-level index.json (every shard, run, counts)."""
import glob
import json
import os
import re
import shutil
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, out_dir, run_date, now_iso, MASTER  # noqa

MAX_BYTES = 19 * 1024 * 1024
DATA = os.path.join(ROOT, "data")


def dump(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write("\n")


def write_latest(j, meta, recs, latest):
    parts, cur, size = [], [], 0
    for r in recs:
        sz = len(json.dumps(r, indent=2, ensure_ascii=False)) + 8
        if cur and size + sz > MAX_BYTES * 0.9:
            parts.append(cur); cur, size = [], 0
        cur.append(r); size += sz
    parts.append(cur)
    out = []
    for i, c in enumerate(parts, 1):
        name = f"{j}.json" if i == 1 else f"{j}_part{i}.json"
        m = dict(meta, part=i, parts=len(parts), part_record_count=len(c))
        dump(os.path.join(latest, name), {"meta": m, "records": c})
        out.append(f"data/latest/{name}")
    return out


def main():
    work = out_dir()
    latest = os.path.join(DATA, "latest")
    stats = json.load(open(os.path.join(work, "merge_stats.json")))
    shutil.rmtree(latest, ignore_errors=True)
    os.makedirs(latest)
    latest_files = {}
    for p in sorted(glob.glob(os.path.join(work, "merged", "*.json"))):
        j = os.path.basename(p)[:-5]
        d = json.load(open(p, encoding="utf-8"))
        m = stats["jurisdictions"][j]
        meta = dict(d["meta"], run_date=run_date(), records_in_this_run=len(d["records"]),
                    master_record_count=m["total_unique_in_master"],
                    master_shards=[s["path"] for s in m["shards"]],
                    note="Pointer copy: the records collected in the newest run (no photo copies). The full accumulated set is in master_shards.")
        latest_files[j] = write_latest(j, meta, d["records"], latest)
    for n in ("summary.csv", "report.md", "run_counts.json"):
        shutil.copy2(os.path.join(DATA, run_date(), n), os.path.join(latest, n))
    with open(os.path.join(latest, "RUN_DATE.txt"), "w") as f:
        f.write(run_date() + "\n")

    juris = {}
    for jd in sorted(glob.glob(os.path.join(MASTER, "*"))):
        j = os.path.basename(jd)
        shards = []
        lsp = os.path.join(jd, "last_seen.json")
        seen_map = json.load(open(lsp, encoding="utf-8")) if os.path.exists(lsp) else {}
        for p in sorted(glob.glob(os.path.join(jd, f"{j}_*.json"))):
            d = json.load(open(p, encoding="utf-8"))
            recs = d["records"]
            seen = sorted(seen_map.get(f"{r.get('source_agency','')}|{r.get('booking_number') or r.get('record_url','')}", "") for r in recs)
            shards.append({"path": os.path.relpath(p, ROOT).replace(os.sep, "/"), "record_count": len(recs),
                           "updated_at": d["meta"].get("updated_at", ""), "bytes": os.path.getsize(p),
                           "first_seen_min": min((r.get("first_seen", "") for r in recs), default=""),
                           "last_seen_max": seen[-1] if seen else ""})
        juris[j] = {"record_count": sum(s["record_count"] for s in shards), "shards": shards,
                    "last_seen_file": os.path.relpath(lsp, ROOT).replace(os.sep, "/"),
                    "last_seen_max": max(seen_map.values(), default="")}
    runs = []
    for rd in sorted(x for x in os.listdir(DATA) if re.match(r"^\d{4}-\d{2}-\d{2}$", x)):
        e = {"date": rd, "summary_csv": f"data/{rd}/summary.csv", "report_md": f"data/{rd}/report.md",
             "run_counts": f"data/{rd}/run_counts.json"}
        rc = os.path.join(DATA, rd, "run_counts.json")
        if os.path.exists(rc):
            c = json.load(open(rc))
            e.update({k: c.get(k) for k in ("records_collected_this_run", "new_records", "total_unique_in_master")})
        runs.append(e)
    photos = {}
    for pd in sorted(glob.glob(os.path.join(ROOT, "photos", "*"))):
        photos[os.path.basename(pd)] = len(glob.glob(os.path.join(pd, "*.jpg")))
    index = {"generated_at": now_iso(), "latest_run": run_date(),
             "total_unique_records": sum(v["record_count"] for v in juris.values()),
             "url_patterns": {"raw": "https://raw.githubusercontent.com/krennic212/rosterledger-data/main/<path>",
                              "pages": "https://krennic212.github.io/rosterledger-data/<path>"},
             "how_to_read": "Full data = every shard listed under jurisdictions[*].shards (data/records/...). data/latest/ holds only the newest run's records. last_seen dates are NOT in the shards: each jurisdiction's last_seen_file maps '<source_agency>|<booking_number or record_url>' to the last run date the record was seen. Records with photo_url have a direct official image URL; records with photo_file have a stored JPEG at that repo path.",
             "latest": {"files": latest_files, "summary_csv": "data/latest/summary.csv",
                        "report_md": "data/latest/report.md", "run_counts": "data/latest/run_counts.json"},
             "jurisdictions": juris, "runs": runs, "stored_photos_by_jurisdiction": photos}
    dump(os.path.join(ROOT, "index.json"), index)
    print(f"index: total_unique={index['total_unique_records']} runs={len(runs)}")


if __name__ == "__main__":
    main()
