#!/usr/bin/env python3
"""Check every photo_url in data/<date>/<slug>.json returns an image; drop records whose
photo does not load (the site shows a placeholder for them). Used for sites that always
list an image URL even when no photo exists (Mecklenburg).
Usage: python3 scripts/verify_photos.py <slug> [--delay 1.5]"""
import argparse, json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from common import Fetcher, out_dir, now_iso, write_status, known_keys  # noqa

ap = argparse.ArgumentParser(); ap.add_argument("slug"); ap.add_argument("--delay", type=float, default=1.5)
a = ap.parse_args()
path = os.path.join(out_dir(), a.slug + ".json")
d = json.load(open(path, encoding="utf-8"))
f = Fetcher(delay=a.delay)
known = known_keys(a.slug)  # already-stored people were verified on an earlier run
kept, dropped = [], 0
for r in d["records"]:
    if str(r.get("booking_number")) in known:
        kept.append(r)
        continue
    try:
        x = f.get(r["photo_url"], check_captcha=False)
        good = x.status_code == 200 and x.headers.get("content-type", "").startswith("image/") and len(x.content) > 1000
    except Exception:
        good = False
    if good:
        kept.append(r)
    else:
        dropped += 1
d["records"] = kept
d["meta"]["record_count"] = len(kept)
d["meta"]["dropped_photo_not_loading"] = dropped
d["meta"]["all_photos_verified_at"] = now_iso()
json.dump(d, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
sp = os.path.join(out_dir(), "_status", a.slug + ".json")
s = json.load(open(sp)); s["record_count"] = len(kept)
s["reason"] += f"; every photo URL checked, {dropped} dropped (no image)"
json.dump(s, open(sp, "w"), indent=2)
print(f"[{a.slug}] kept {len(kept)} dropped {dropped}")
