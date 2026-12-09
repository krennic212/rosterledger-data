#!/usr/bin/env python3
"""One-off: re-process the first (unfiltered, run-folder style) 2026-12-09 output into the new layout:
apply the minor filter, compress embedded photos once, key Tarrant by CID."""
import glob, json, os, sys
os.environ["RUN_DATE"] = "2026-12-09"
sys.path.insert(0, os.path.dirname(__file__))
import common
RAW = os.path.join(common.ROOT, "work", "raw_orig")
OLD = "/tmp/rl-orig/2026-12-09"
for p in sorted(glob.glob(RAW + "/*.json")):
    slug = os.path.basename(p)[:-5]
    d = json.load(open(p, encoding="utf-8"))
    recs = d["records"]
    for r in recs:
        if r.get("photo_file") and not r.get("photo_url"):
            r["_photo_raw"] = open(os.path.join(OLD, r["photo_file"]), "rb").read()
            r["_photo_name"] = r.pop("cid", None) or r["booking_number"]
            r.pop("photo_file")
        if slug == "tarrant_county_tx":
            r["booking_number"] = r["_photo_name"]
    meta = {k: v for k, v in d["meta"].items() if k not in ("record_count", "dropped_missing_photo_or_race", "generated_at")}
    path, m = common.write_output(slug, meta, recs)
    print(slug, m["record_count"], m["minor_filter"])
