# Roster Ledger data

Public jail booking and roster records for Roster Ledger / Mugshot Mayhem.

- **Collection date:** 2026-12-09 (America/Chicago)
- **Sources:** only public, official agency pages (sheriff, police, jail or corrections websites). No third-party mugshot sites.

## Hard rules used

A facility is collected only if all of these hold. Anything that fails one is skipped and the reason is logged.

1. It is an official agency page.
2. The public page itself shows a booking photo **and** race/ethnicity.
3. There is no login, account, captcha, or paywall, and robots.txt does not disallow the pages fetched. Each collector checks robots.txt before every request.
4. The data is a current roster or recent bookings.

Records follow the same rule one by one: a record is kept only if the official page shows both a photo and a race. Race is copied exactly as shown and is never inferred from a name or photo. Nothing is estimated; counts are what was extracted.

## Layout

```
index.json                                  START HERE: every shard (path, record count, updated time), every run, total unique records
data/records/<jurisdiction>/<jurisdiction>_NNNN.json   MASTER STORE: all unique records ever collected, sharded (each < ~20 MB)
data/records/<jurisdiction>/last_seen.json             key -> last run date seen (changes daily; shards don't)
data/latest/                                pointer copy of the newest run: <jurisdiction>.json (that run's records), summary.csv, report.md, run_counts.json
data/<YYYY-MM-DD>/                          small dated run folder: summary.csv, report.md, run_counts.json
photos/<jurisdiction>/<booking_number>.jpg  one compressed JPEG per person for sites that embed the photo (Orange FL, Tarrant TX)
scripts/                                    collectors, merge, report and publish scripts
extensions/                                 Chrome extensions (none built yet; see extensions/README.md)
.nojekyll                                   serve files as-is on GitHub Pages
```

Each shard is `{"meta": {...}, "records": [...]}`, pretty-printed UTF-8. Records are deduped by `source_agency` + `booking_number` (fallback `record_url`), carry `first_seen`, and are never deleted automatically. `last_seen` is kept outside the shards in `data/records/<jurisdiction>/last_seen.json` (a map of `<source_agency>|<booking_number or record_url>` to the last run date the record was seen). That way a shard only changes when a record is added or one of its fields really changes; fetch timestamps alone don't rewrite it. Tarrant TX uses the CID as `booking_number` (stable per person; real booking numbers are in `booking_numbers`).

Record fields: `full_name, booking_number, race, sex, age_or_dob, charges[], booking_datetime, facility_housing, photo_url, prior_bookings[], record_url, source_agency, source_last_updated, fetched_at, first_seen, age_status`, plus site-specific extras (`ethnicity`, `charge_details`, `holds`, ...). Photos: if `photo_url` is set it is a direct official image URL (nothing is stored here); if `photo_file` is set the image is stored in this repo at that path (relative to the repo root).

## Age rule (minors)

Age is judged as of each run date, using DOB when the page shows it (if only an age is shown it is treated as the current age at fetch). Anyone under 18 as of the run date is dropped, and the check repeats every run, so a person held out earlier is added on the first run where they are 18+ and still listed. Anyone who was under 18 when booked but is 18+ now is kept and flagged `under_18_at_booking_but_adult_now`. Records the page marks juvenile, expunged or sealed are dropped. If neither age nor DOB is shown the record is kept and counted as "no age" in the report. Dropped minors are only counted; their data is never written to disk.

## Use without GitHub tools

Everything is plain, pretty-printed UTF-8 JSON, CSV or Markdown, readable with an ordinary HTTP GET. No GitHub login, plugin or API is needed.

- Raw file pattern: `https://raw.githubusercontent.com/krennic212/rosterledger-data/main/<path>`
- GitHub Pages pattern (`.nojekyll` is present so files are served as-is): `https://krennic212.github.io/rosterledger-data/<path>`

Steps:
1. Fetch `index.json`. `total_unique_records` is the overall count; `jurisdictions[<name>].shards[]` lists every master-store shard with its `path`, `record_count`, `updated_at`.
2. Fetch each shard path with either URL pattern to read all records. For last-seen dates, fetch `jurisdictions[<name>].last_seen_file`. Records in `data/latest/` already include `last_seen`. Fetch `data/latest/<jurisdiction>.json` for only the newest run's records, or `data/latest/summary.csv` / `data/latest/report.md` for the run summary.
3. For a record with `photo_file`, fetch `<base>/<photo_file>`; for one with `photo_url`, fetch that official URL directly.

Examples:

- https://raw.githubusercontent.com/krennic212/rosterledger-data/main/index.json
- https://raw.githubusercontent.com/krennic212/rosterledger-data/main/data/records/tarrant_county_tx/tarrant_county_tx_0001.json
- https://raw.githubusercontent.com/krennic212/rosterledger-data/main/data/latest/summary.csv
- https://raw.githubusercontent.com/krennic212/rosterledger-data/main/photos/orange_county_fl/26039726.jpg
- https://krennic212.github.io/rosterledger-data/index.json
- https://krennic212.github.io/rosterledger-data/data/records/tarrant_county_tx/tarrant_county_tx_0001.json

## How to rerun

```
pip install requests beautifulsoup4 pillow
scripts/run_full.sh  # full cycle: every roster in full, the whole Orange FL list, 200 name searches per site
scripts/run_quick.sh # quick cycle (~15 min, safe every 6 h): bookings from the last 2 days, newest Orange bookings, small name-search caps
# both: collect -> minor filter -> verify photos -> merge into master store
                     # -> summary/report/index/latest -> commit if changed -> push
```

Each collector can also be run on its own:

| Script | Site | Method |
|---|---|---|
| `scripts/tyler_newworld.py [slug]` | Tyler New World Inmate Inquiry rosters listed in `scripts/sites_tyler_newworld.json` | full public roster |
| `scripts/orange_county_fl.py` | Orange County FL Corrections BestJail | A-Z list of in-custody people, details capped (default 300 most recent) |
| `scripts/mecklenburg_county_nc.py` | Mecklenburg County NC Arrest Inquiry | arrests by date, last N days |
| `scripts/dallas_county_tx.py` | Dallas County TX Online Jail Search | surname search, incomplete by design |
| `scripts/tarrant_county_tx.py` | Tarrant County TX Inmate Search | surname search, incomplete by design |
| `scripts/build_summary.py` | - | builds summary.csv and report.md |
| `scripts/merge_master.py` | - | merges the run into data/records/ (dedupe, first_seen/last_seen, sharding) |
| `scripts/verify_photos.py <slug>` | - | checks photo URLs return images; drops ones that do not |
| `scripts/publish_latest.py` | - | rebuilds data/latest/ and index.json |

Name searches use the 200 most common US surnames (Census 2010), walked in order with the position saved in state/rotation.json so each run continues where the last stopped, with 3 to 4 seconds between requests and up to 200 queries per site per full run. They stop at the first rate limit, block or captcha.

## Resume safety

Runs never wipe `work/<date>/`. Long collectors (Orange FL, Tarrant, Tyler New World sites) checkpoint every 50 people and skip people already checkpointed that day, so an interrupted run keeps its progress. At the start of each run, any earlier day's collected but unmerged work is merged first. A lock file stops two runs from overlapping.
