#!/usr/bin/env python3
"""Merge this run's (already minor-filtered) collector output into the master store.

Master store: data/records/<jurisdiction>/<jurisdiction>_NNNN.json, each <= ~19 MB,
pretty-printed UTF-8: {"meta": {...}, "records": [...]}.
Dedupe key: source_agency + booking_number (fallback: record_url).
Each record carries first_seen. last_seen lives OUTSIDE the shards, in
data/records/<jurisdiction>/last_seen.json ({key: date}), so shards only change when a
record is added or one of its non-volatile fields changes (keeps git history small).
Volatile fields (fetched_at, source_last_updated, age_status) alone never rewrite a shard.
Records are never deleted.
Collectors may also list `seen_only` keys (already stored people seen again whose details
were not re-fetched); their last_seen is bumped.

Writes work/<date>/merge_stats.json and work/<date>/merged/<jurisdiction>.json
(this run's merged records, used to build data/latest/).
"""
import glob
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
from common import MASTER, ROOT, out_dir, run_date, now_iso, is_placeholder  # noqa

MAX_BYTES = 19 * 1024 * 1024


def dumps(obj):
    return json.dumps(obj, indent=2, ensure_ascii=False) + "\n"


VOLATILE = {"fetched_at", "source_last_updated", "age_status", "last_seen"}


def stable(r):
    return {k: v for k, v in r.items() if k not in VOLATILE}


def last_seen_path(j):
    return os.path.join(MASTER, j, "last_seen.json")


def load_last_seen(j):
    p = last_seen_path(j)
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}


def key_of(r):
    return f"{r.get('source_agency','')}|{r.get('booking_number') or r.get('record_url','')}"


def shard_path(j, n):
    return os.path.join(MASTER, j, f"{j}_{n:04d}.json")


def load_shards(j):
    shards = {}
    for p in sorted(glob.glob(os.path.join(MASTER, j, f"{j}_*.json"))):
        n = int(re.search(r"_(\d{4})\.json$", p).group(1))
        shards[n] = json.load(open(p, encoding="utf-8"))
    return shards


def write_shards(j, shards, stamp):
    """Write only shards whose records changed; split any that exceed MAX_BYTES."""
    os.makedirs(os.path.join(MASTER, j), exist_ok=True)
    nxt = max(shards) + 1 if shards else 1
    for n in sorted(shards):
        recs = shards[n]["records"]
        if len(dumps({"meta": {}, "records": recs})) > MAX_BYTES:
            chunks, cur, size = [], [], 0
            for r in recs:
                sz = len(json.dumps(r, indent=2, ensure_ascii=False)) + 8
                if cur and size + sz > MAX_BYTES * 0.9:
                    chunks.append(cur); cur, size = [], 0
                cur.append(r); size += sz
            chunks.append(cur)
            shards[n]["records"] = chunks[0]
            shards[n]["_dirty"] = True
            for c in chunks[1:]:
                shards[nxt] = {"meta": {}, "records": c, "_dirty": True}
                nxt += 1
    info = []
    for n in sorted(shards):
        sh = shards[n]
        path = shard_path(j, n)
        meta = sh.get("meta", {})
        if sh.get("_dirty") or not os.path.exists(path):
            meta = {"jurisdiction": j, "shard": n, "record_count": len(sh["records"]), "updated_at": stamp}
            with open(path, "w", encoding="utf-8") as f:
                f.write(dumps({"meta": meta, "records": sh["records"]}))
        info.append({"path": os.path.relpath(path, ROOT).replace(os.sep, "/"),
                     "record_count": len(sh["records"]), "updated_at": meta.get("updated_at", stamp),
                     "bytes": os.path.getsize(path)})
    return info


def main():
    day = run_date()
    stamp = now_iso()
    work = out_dir()
    stats = {"run_date": day, "jurisdictions": {}}
    os.makedirs(os.path.join(work, "merged"), exist_ok=True)
    for p in sorted(glob.glob(os.path.join(work, "*.json"))):
        if os.path.basename(p) in ("merge_stats.json",):
            continue
        j = os.path.basename(p)[:-5]
        run = json.load(open(p, encoding="utf-8"))
        shards = load_shards(j)
        seen_map = load_last_seen(j)
        for sh in shards.values():  # one-time migration: move last_seen out of records
            for r in sh["records"]:
                if "last_seen" in r:
                    seen_map.setdefault(key_of(r), r.pop("last_seen"))
                    sh["_dirty"] = True
        where = {}
        for n, sh in shards.items():
            for i, r in enumerate(sh["records"]):
                where[key_of(r)] = (n, i)
        new = upd = 0
        merged_now = []
        for r in run["records"]:
            k = key_of(r)
            pf = r.get("photo_file")
            if pf and (not os.path.exists(os.path.join(ROOT, pf))
                       or is_placeholder(open(os.path.join(ROOT, pf), "rb").read())):
                continue  # stored photo missing or a 'no photo' placeholder: does not meet the photo rule
            if k in where:
                n, i = where[k]
                old = shards[n]["records"][i]
                fresh = dict(old)
                fresh.update(r)
                fresh["first_seen"] = old.get("first_seen", day)
                if not fresh.get("photo_file") and old.get("photo_file"):
                    fresh["photo_file"] = old["photo_file"]
                if stable(fresh) != stable(old):  # real field change -> rewrite (with fresh fetch info)
                    shards[n]["records"][i] = fresh
                    shards[n]["_dirty"] = True
                    upd += 1
                else:
                    fresh = old
                seen_map[k] = day
                merged_now.append(dict(fresh, last_seen=day))
            else:
                r["first_seen"] = day
                seen_map[k] = day
                if not shards:
                    shards[1] = {"meta": {}, "records": []}
                last = max(shards)
                shards[last]["records"].append(r)
                shards[last]["_dirty"] = True
                where[k] = (last, len(shards[last]["records"]) - 1)
                new += 1
                merged_now.append(dict(r, last_seen=day))
        bumped = 0
        if run["meta"].get("seen_only"):
            seen = set(map(str, run["meta"]["seen_only"]))
            for sh in shards.values():
                for r in sh["records"]:
                    k2 = key_of(r)
                    if str(r.get("booking_number")) in seen and seen_map.get(k2) != day:
                        seen_map[k2] = day
                        bumped += 1
        info = write_shards(j, shards, stamp)
        with open(last_seen_path(j), "w", encoding="utf-8") as f:
            f.write(dumps(dict(sorted(seen_map.items()))))
        total = sum(s["record_count"] for s in info)
        noage = sum(1 for sh in shards.values() for r in sh["records"]
                    if str(r.get("age_status", "")).startswith("no age"))
        asof = sum(1 for sh in shards.values() for r in sh["records"] if r.get("under_18_at_booking_but_adult_now"))
        stats["jurisdictions"][j] = {
            "new_records": new, "updated_records": upd, "seen_again_not_refetched": bumped,
            "records_in_this_run_file": len(run["records"]), "total_unique_in_master": total,
            "master_no_age_or_dob": noage, "master_kept_only_because_of_as_of_rule": asof,
            "last_seen_file": os.path.relpath(last_seen_path(j), ROOT).replace(os.sep, "/"),
            "minor_filter_this_run": run["meta"].get("minor_filter", {}), "shards": info}
        json.dump({"meta": {k: v for k, v in run["meta"].items() if k != "seen_only"}, "records": merged_now},
                  open(os.path.join(work, "merged", j + ".json"), "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        print(f"[{j}] +{new} new, {upd} updated, {bumped} seen again; master total {total}")
    stats["total_new"] = sum(v["new_records"] for v in stats["jurisdictions"].values())
    json.dump(stats, open(os.path.join(work, "merge_stats.json"), "w"), indent=2)
    print(f"merge done: +{stats['total_new']} new")


if __name__ == "__main__":
    main()
