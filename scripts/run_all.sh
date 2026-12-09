#!/usr/bin/env bash
# Daily Roster Ledger cycle, end to end:
#   collect (minor filter is applied inside every collector) -> verify photo URLs -> merge into master store
#   (last_seen goes to data/records/<j>/last_seen.json, so unchanged shards are not rewritten)
#   -> rebuild summary/report/run_counts, data/latest/, index.json -> commit only if changed -> push.
# Usage: scripts/run_all.sh          (set RL_QUICK=1 for a tiny smoke test, RL_NO_PUSH=1 to skip the push)
set -u
cd "$(dirname "$0")/.."
export TZ=America/Chicago
export RUN_DATE="${RUN_DATE:-$(date +%F)}"
mkdir -p logs work
rm -rf "work/$RUN_DATE"
if [ "${RL_QUICK:-0}" = "1" ]; then T="--max-people 4"; O="--max-people 4"; Q="--max-queries 2"; M="--days 1"; else T=""; O=""; Q=""; M=""; fi
pids=()
# Different hosts run in parallel; each host is still polite (one request at a time, delayed).
for s in lorain_county_oh chesapeake_va muskingum_county_oh hancock_county_oh; do
  python3 -u scripts/tyler_newworld.py "$s" --delay 2.5 $T > "logs/$RUN_DATE-$s.log" 2>&1 & pids+=($!)
done
python3 -u scripts/dallas_county_tx.py --max-queries 40 --delay 4 ${Q:+$Q} > "logs/$RUN_DATE-dallas.log" 2>&1 & pids+=($!)
python3 -u scripts/tarrant_county_tx.py --max-queries 40 --max-people 150 --delay 3 ${Q:+$Q} ${T:+$T} > "logs/$RUN_DATE-tarrant.log" 2>&1 & pids+=($!)
python3 -u scripts/orange_county_fl.py --max-people 400 --delay 2 ${O:+$O} > "logs/$RUN_DATE-orange_fl.log" 2>&1 & pids+=($!)
python3 -u scripts/mecklenburg_county_nc.py --days 3 --delay 2 ${M:+$M} > "logs/$RUN_DATE-mecklenburg.log" 2>&1 & pids+=($!)
for p in "${pids[@]}"; do wait "$p"; done
python3 scripts/verify_photos.py mecklenburg_county_nc
python3 scripts/verify_photos.py dallas_county_tx
python3 scripts/merge_master.py
python3 scripts/build_summary.py
python3 scripts/publish_latest.py
NEW=$(python3 -c "import json;print(json.load(open('work/$RUN_DATE/merge_stats.json'))['total_new'])")
git add -A
if git diff --cached --quiet; then
  echo "no changes to commit"
else
  git -c user.name="Roster Ledger Bot" -c user.email="bot@localhost" commit -qm "roster run $RUN_DATE: +$NEW new"
  if [ "${RL_NO_PUSH:-0}" != "1" ] && git remote get-url origin >/dev/null 2>&1; then
    git -c credential.helper='!/usr/local/bin/gh auth git-credential' push origin main
  fi
fi
