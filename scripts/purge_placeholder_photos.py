#!/usr/bin/env python3
"""Manual correction tool (not run automatically): remove master records whose stored photo is a
'no photo' placeholder (they fail the photo hard rule), delete those JPEGs and their last_seen keys."""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from common import ROOT, MASTER, is_placeholder
for jd in sorted(glob.glob(os.path.join(MASTER, "*"))):
    j = os.path.basename(jd)
    lsp = os.path.join(jd, "last_seen.json")
    seen = json.load(open(lsp)) if os.path.exists(lsp) else {}
    for p in sorted(glob.glob(os.path.join(jd, f"{j}_*.json"))):
        d = json.load(open(p, encoding="utf-8"))
        keep = []
        for r in d["records"]:
            f = r.get("photo_file")
            if f and os.path.exists(os.path.join(ROOT, f)) and is_placeholder(open(os.path.join(ROOT, f), "rb").read()):
                os.remove(os.path.join(ROOT, f))
                seen.pop(f"{r.get('source_agency','')}|{r.get('booking_number') or r.get('record_url','')}", None)
                print("removed placeholder-photo record", j, r.get("booking_number"))
                continue
            keep.append(r)
        if len(keep) != len(d["records"]):
            d["records"] = keep
            d["meta"]["record_count"] = len(keep)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(d, indent=2, ensure_ascii=False) + "\n")
    if os.path.exists(lsp):
        with open(lsp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(dict(sorted(seen.items())), indent=2, ensure_ascii=False) + "\n")
