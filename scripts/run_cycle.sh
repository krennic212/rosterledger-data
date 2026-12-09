#!/usr/bin/env bash
# Roster Ledger cycle: collect -> verify photo URLs -> merge into master store -> summary/report/latest/index
# -> commit only if changed -> push (normal push; never force).
#   scripts/run_full.sh   = run_cycle.sh full   (everything: full rosters, full Orange list, 200 name searches/site)
#   scripts/run_quick.sh  = run_cycle.sh quick  (newest bookings only; ~15 min; safe every 6 hours)
# Resume-safe: work/<date>/ is never wiped; long collectors checkpoint every 50 people and skip what is
# already checkpointed, and any earlier day's unmerged work is merged first.
# Env: RL_NO_PUSH=1 skips the push; RL_SMOKE=1 uses tiny caps.
set -u
MODE="${1:-full}"
cd "$(dirname "$0")/.."
export TZ=America/Chicago
export RUN_DATE="${RUN_DATE:-$(date +%F)}"
mkdir -p logs work state
exec 9>"work/.run.lock"
if ! flock -n 9; then echo "another run is in progress; exiting"; exit 0; fi
START=$(date +%s)

# 1) merge leftovers from earlier days that were collected but not merged (e.g. an interrupted run)
for d in work/20??-??-??; do
  [ -d "$d" ] || continue
  dd=$(basename "$d"); [ "$dd" = "$RUN_DATE" ] && continue
  if [ ! -f "$d/merge_stats.json" ] || [ -n "$(find "$d" -maxdepth 1 -name '*.json' ! -name merge_stats.json -newer "$d/merge_stats.json")" ]; then
    echo "merging leftover work from $dd"
    RUN_DATE=$dd python3 scripts/merge_master.py && RUN_DATE=$dd python3 scripts/build_summary.py
  fi
done

TYLER=$(python3 -c "import json;print(' '.join(s['slug'] for s in json.load(open('scripts/sites_tyler_newworld.json'))))")
if [ "$MODE" = "quick" ]; then
  TY="--since-days 2"; OR="--max-people 60"; DQ="--max-queries 15"; TQ="--max-queries 15 --max-people 40"; MK="--days 1"
else
  TY=""; OR="--max-people 0"; DQ="--max-queries 200"; TQ="--max-queries 200 --max-people 500"; MK="--days 3"
fi
if [ "${RL_SMOKE:-0}" = "1" ]; then TY="$TY --max-people 3"; OR="--max-people 3"; DQ="--max-queries 2"; TQ="--max-queries 2 --max-people 3"; MK="--days 1"; fi

pids=()
# Different hosts run in parallel; each host is still polite (one request at a time, delayed; stop on any block).
for s in $TYLER; do
  python3 -u scripts/tyler_newworld.py "$s" --delay 2.5 $TY >> "logs/$RUN_DATE-$s.log" 2>&1 & pids+=($!)
done
python3 -u scripts/dallas_county_tx.py --delay 4 $DQ >> "logs/$RUN_DATE-dallas.log" 2>&1 & pids+=($!)
python3 -u scripts/tarrant_county_tx.py --delay 3 $TQ >> "logs/$RUN_DATE-tarrant.log" 2>&1 & pids+=($!)
python3 -u scripts/orange_county_fl.py --delay 2 $OR >> "logs/$RUN_DATE-orange_fl.log" 2>&1 & pids+=($!)
python3 -u scripts/mecklenburg_county_nc.py --delay 2 $MK >> "logs/$RUN_DATE-mecklenburg.log" 2>&1 & pids+=($!)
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
  git -c user.name="Roster Ledger Bot" -c user.email="bot@localhost" commit -qm "roster run $RUN_DATE ($MODE): +$NEW new"
  if [ "${RL_NO_PUSH:-0}" != "1" ] && git remote get-url origin >/dev/null 2>&1; then
    git -c credential.helper='!/usr/local/bin/gh auth git-credential' push origin main
  fi
fi
echo "$MODE run finished in $(( $(date +%s) - START )) s; +$NEW new"
