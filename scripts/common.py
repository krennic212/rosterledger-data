"""Shared helpers for Roster Ledger collectors.

Rules enforced here:
  * robots.txt is checked before any page fetch (urllib.robotparser, UA '*').
  * Polite delay between requests to the same host.
  * Stop immediately on HTTP 429/403/503 or any captcha marker in a response.
Only official agency hosts are configured by the site scripts.
"""
import datetime as dt
import json
import os
import re
import time
import urllib.robotparser
from urllib.parse import urlparse

import requests

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124 Safari/537.36 RosterLedgerCollector/1.0")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHICAGO = dt.timezone(dt.timedelta(hours=-6))

FIELDS = ["full_name", "booking_number", "race", "sex", "age_or_dob", "charges",
          "booking_datetime", "facility_housing", "photo_url", "prior_bookings",
          "record_url", "source_agency", "source_last_updated", "fetched_at"]


class Blocked(Exception):
    """Raised when a site rate-limits, blocks, or shows a captcha. Callers stop."""


def now_iso():
    return dt.datetime.now(CHICAGO).isoformat(timespec="seconds")


def run_date():
    return os.environ.get("RUN_DATE") or dt.datetime.now(CHICAGO).date().isoformat()


def out_dir():
    """Per-run scratch folder (gitignored): raw filtered collector output + status files.
    The committed outputs are built from it by merge_master.py / build_summary.py."""
    d = os.path.join(ROOT, "work", run_date())
    os.makedirs(d, exist_ok=True)
    return d


def run_day():
    return dt.date.fromisoformat(run_date())


class Robots:
    def __init__(self):
        self.cache = {}

    def check(self, url):
        """Return (allowed: bool, note: str) for UA '*' on this URL."""
        p = urlparse(url)
        base = f"{p.scheme}://{p.netloc}"
        if base not in self.cache:
            rp = urllib.robotparser.RobotFileParser()
            note = ""
            try:
                r = requests.get(base + "/robots.txt", headers={"User-Agent": UA}, timeout=20,
                                 allow_redirects=False)
                if r.status_code == 200 and "text/html" not in r.headers.get("content-type", ""):
                    rp.parse(r.text.splitlines())
                    note = f"robots.txt 200 at {base}/robots.txt"
                else:
                    rp.parse([])  # no robots file => everything allowed
                    note = f"no robots.txt ({r.status_code}) at {base}"
            except requests.RequestException as e:
                rp.parse([])
                note = f"robots.txt fetch failed ({type(e).__name__}); treated as none"
            self.cache[base] = (rp, note)
        rp, note = self.cache[base]
        ok = rp.can_fetch("*", url)
        return ok, note + ("; path allowed for *" if ok else "; PATH DISALLOWED for *")


ROBOTS = Robots()
CAPTCHA_RE = re.compile(r"g-recaptcha|hcaptcha|cf-turnstile|captcha-container|grecaptcha\.execute", re.I)


class Fetcher:
    def __init__(self, delay=3.0, max_requests=None):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = UA
        self.delay = delay
        self.last = 0.0
        self.count = 0
        self.max_requests = max_requests

    def _wait(self):
        gap = time.time() - self.last
        if gap < self.delay:
            time.sleep(self.delay - gap)
        self.last = time.time()

    def request(self, method, url, check_captcha=True, **kw):
        ok, note = ROBOTS.check(url)
        if not ok:
            raise Blocked(f"robots.txt disallows {url}: {note}")
        if self.max_requests and self.count >= self.max_requests:
            raise Blocked(f"request cap {self.max_requests} reached")
        self._wait()
        self.count += 1
        r = self.s.request(method, url, timeout=40, **kw)
        if r.status_code in (429, 403, 503):
            raise Blocked(f"HTTP {r.status_code} on {url}")
        ctype = r.headers.get("content-type", "")
        if check_captcha and "text" in ctype and CAPTCHA_RE.search(r.text):
            raise Blocked(f"captcha marker in response from {url}")
        return r

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)


def verify_photo(fetcher, url):
    """GET a photo URL and confirm it returns an image. Returns 'image/jpeg' etc or error text."""
    try:
        r = fetcher.get(url, check_captcha=False)
        ct = r.headers.get("content-type", "")
        if r.status_code == 200 and ct.startswith("image/") and len(r.content) > 500:
            return f"ok {ct} {len(r.content)} bytes"
        return f"FAIL {r.status_code} {ct}"
    except Exception as e:  # noqa
        return f"FAIL {e}"


def blank_record():
    return {k: ([] if k in ("charges", "prior_bookings") else "") for k in FIELDS}


def write_output(slug, meta, records, append=False):
    """Keep only records with BOTH a photo and a race shown on the official page.
    append=True: merge this batch into the existing work file (checkpointing / resume) and
    sum the filter stats, so long runs keep their progress if interrupted."""
    placeholders = 0
    for r in records:  # embedded 'no photo' placeholder images do not count as a booking photo
        if r.get("_photo_raw") and is_placeholder(r["_photo_raw"]):
            r.pop("_photo_raw"); r.pop("_photo_name", None)
            placeholders += 1
    kept = [r for r in records if r.get("race") and (r.get("photo_url") or r.get("photo_file") or r.get("_photo_raw"))]
    dropped = len(records) - len(kept)
    import filters  # minor / juvenile / expunged filter, applied on every run
    kept, fstats = filters.apply(kept, run_day())
    for r in kept:  # photos are written only for records that passed the filter (no minors' images on disk)
        raw = r.pop("_photo_raw", None)
        name = r.pop("_photo_name", None)
        if raw:
            r["photo_file"] = save_photo(slug, name, raw)
            r["photo_note"] = "photo embedded inline on the official page; one compressed JPEG stored in this repo"
    path = os.path.join(out_dir(), f"{slug}.json")
    if append and os.path.exists(path):
        prev = json.load(open(path, encoding="utf-8"))
        pm = prev.get("meta", {})
        for k, v in (pm.get("minor_filter") or {}).items():
            fstats[k] = fstats.get(k, 0) + v
        placeholders += pm.get("dropped_placeholder_photo", 0)
        dropped += pm.get("dropped_missing_photo_or_race", 0)
        kept = prev.get("records", []) + kept
    # dedupe by booking_number + name
    seen, uniq = set(), []
    for r in kept:
        k = (r.get("booking_number"), r.get("full_name"))
        if k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    meta = dict(meta)
    meta["run_date"] = run_date()
    meta.update({"record_count": len(uniq), "dropped_missing_photo_or_race": dropped,
                 "minor_filter": fstats, "dropped_placeholder_photo": placeholders,
                 "generated_at": now_iso()})
    with open(path, "w") as f:
        json.dump({"meta": meta, "records": uniq}, f, indent=2, ensure_ascii=False)
    print(f"[{slug}] wrote {len(uniq)} records -> {path}")
    return path, meta


def write_status(slug, status):
    """Per-site status file consumed by build_summary.py."""
    d = os.path.join(out_dir(), "_status")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, f"{slug}.json"), "w") as f:
        json.dump(status, f, indent=2)


# Most frequent US surnames, Census 2010 surname file (top 40 by count, in rank order).
CENSUS_2010_TOP_SURNAMES = [
    "SMITH", "JOHNSON", "WILLIAMS", "BROWN", "JONES", "GARCIA", "MILLER", "DAVIS",
    "RODRIGUEZ", "MARTINEZ", "HERNANDEZ", "LOPEZ", "GONZALEZ", "WILSON", "ANDERSON",
    "THOMAS", "TAYLOR", "MOORE", "JACKSON", "MARTIN", "LEE", "PEREZ", "THOMPSON",
    "WHITE", "HARRIS", "SANCHEZ", "CLARK", "RAMIREZ", "LEWIS", "ROBINSON", "WALKER",
    "YOUNG", "ALLEN", "KING", "WRIGHT", "SCOTT", "TORRES", "NGUYEN", "HILL", "FLORES",
]


# ---- master store helpers -------------------------------------------------------------
MASTER = os.path.join(ROOT, "data", "records")
PHOTOS = os.path.join(ROOT, "photos")


def known_keys(slug):
    """Set of booking_numbers already in the master store for this jurisdiction."""
    import glob
    keys = set()
    for p in glob.glob(os.path.join(MASTER, slug, "*.json")):
        for r in json.load(open(p, encoding="utf-8")).get("records", []):
            keys.add(str(r.get("booking_number", "")))
    return keys


def is_placeholder(raw_bytes):
    """True for 'no photo' placeholder images (blank grey card, crossed-circle icon, etc.):
    near-uniform images with grayscale std-dev < 15. Real booking photos measured 23-80."""
    import io
    from PIL import Image, ImageStat
    try:
        im = Image.open(io.BytesIO(raw_bytes)).convert("L")
    except Exception:
        return True
    return ImageStat.Stat(im).stddev[0] < 15


def save_photo(slug, name, raw_bytes, target_kb=(15, 25)):
    """Store one compressed JPEG at photos/<slug>/<name>.jpg (skip if present).
    Resizes/recompresses to land near 15-25 KB. Returns repo-relative path."""
    import io
    from PIL import Image
    rel = f"photos/{slug}/{name}.jpg"
    path = os.path.join(ROOT, rel)
    if os.path.exists(path):
        return rel
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    best = None
    for height in (360, 320, 280, 240, 200, 160):
        w = max(1, round(im.width * height / im.height)) if im.height > height else im.width
        h = min(height, im.height)
        small = im.resize((w, h), Image.LANCZOS) if (w, h) != im.size else im
        for q in (72, 62, 52, 42):
            buf = io.BytesIO()
            small.save(buf, "JPEG", quality=q, optimize=True, progressive=True)
            if best is None or len(buf.getvalue()) < len(best):
                best = buf.getvalue()
            if len(buf.getvalue()) <= target_kb[1] * 1024:
                best = buf.getvalue()
                break
        else:
            continue
        break
    with open(path, "wb") as f:
        f.write(best)
    return rel


SURNAMES_MORE = """GREEN ADAMS NELSON BAKER HALL RIVERA CAMPBELL MITCHELL CARTER ROBERTS GOMEZ PHILLIPS EVANS TURNER DIAZ
PARKER CRUZ EDWARDS COLLINS REYES STEWART MORRIS MORALES MURPHY COOK ROGERS GUTIERREZ ORTIZ MORGAN COOPER PETERSON
BAILEY REED KELLY HOWARD RAMOS KIM COX WARD RICHARDSON WATSON BROOKS CHAVEZ WOOD JAMES BENNETT GRAY MENDOZA RUIZ
HUGHES PRICE ALVAREZ CASTILLO SANDERS PATEL MYERS LONG ROSS FOSTER JIMENEZ POWELL JENKINS PERRY RUSSELL SULLIVAN
BELL COLEMAN BUTLER HENDERSON BARNES GONZALES FISHER VASQUEZ SIMMONS ROMERO JORDAN PATTERSON ALEXANDER HAMILTON
GRAHAM REYNOLDS GRIFFIN WALLACE MORENO WEST COLE HAYES BRYANT HERRERA GIBSON ELLIS TRAN MEDINA AGUILAR STEVENS
MURRAY FORD CASTRO MARSHALL OWENS HARRISON FERNANDEZ MCDONALD WOODS WASHINGTON KENNEDY WELLS VARGAS HENRY CHEN
FREEMAN WEBB TUCKER GUZMAN BURNS CRAWFORD OLSON SIMPSON PORTER HUNTER GORDON MENDEZ SILVA SHAW SNYDER MASON DIXON
MUNOZ HUNT HICKS HOLMES PALMER WAGNER BLACK ROBERTSON BOYD ROSE STONE SALAZAR FOX WARREN MILLS MEYER RICE SCHMIDT
GARZA DANIELS FERGUSON NICHOLS STEPHENS SOTO WEAVER RYAN GARDNER PAYNE GRANT DUNN KELLEY SPENCER HAWKINS""".split()
# Census 2010 most-frequent surnames, rank order (first 40 above + next ~160); rotated daily by the name-search collectors.
SURNAME_POOL = list(dict.fromkeys(CENSUS_2010_TOP_SURNAMES + SURNAMES_MORE))


def rotate(seq, step):
    """Daily rotation so each run covers a different slice: offset = day-ordinal * step."""
    off = (run_day().toordinal() * step) % len(seq)
    return seq[off:] + seq[:off]


def checkpoint_keys(slug):
    """booking_numbers already written to this run's work file (resume after interruption)."""
    path = os.path.join(out_dir(), f"{slug}.json")
    if not os.path.exists(path):
        return set()
    return {str(r.get("booking_number")) for r in json.load(open(path, encoding="utf-8")).get("records", [])}


STATE = os.path.join(ROOT, "state", "rotation.json")


def get_rotation(slug):
    try:
        return int(json.load(open(STATE)).get(slug, 0))
    except Exception:
        return 0


def set_rotation(slug, pos):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    try:
        d = json.load(open(STATE))
    except Exception:
        d = {}
    d[slug] = int(pos)
    with open(STATE, "w") as f:
        json.dump(d, f, indent=2, sort_keys=True)
        f.write("\n")
