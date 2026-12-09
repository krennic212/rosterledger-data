"""Minor / juvenile / expunged filter, applied to every run.

Rules (owner-approved):
  * Age is judged AS OF THE RUN DATE (the record's fetch date), not at booking.
    Someone under 18 when booked but 18+ now is KEPT. Someone under 18 now is dropped.
  * DOB is used when shown. If only an age is shown, it is treated as the current age at fetch.
  * If neither age nor DOB is shown (or unparseable), the record is kept and counted as 'no_age'.
  * Records the page marks juvenile / expunged / sealed are dropped (marker fields only,
    never free-text charge descriptions).
  * Minors' data is never written to disk: dropped records are only counted.
  * It runs on every collection, so a held-out person is added on the first run in which
    they are 18+ and still listed.
"""
import datetime as dt
import re

DOB_RE = re.compile(r"DOB\s+(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})")
AGE_RE = re.compile(r"Age\s+(\d{1,3})")
DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})|(\d{1,2})/(\d{1,2})/(\d{4})")
MARK_RE = re.compile(r"juvenile|expunge|expunction|sealed", re.I)
MARK_FIELDS = ("facility_housing", "prisoner_type", "classification",
               "arresting_or_origin_agency", "booking_origin")
MARK_DETAIL_KEYS = ("type", "court", "CaseStatus", "CaseStatusAdd", "Note", "CourtLocation", "Process")


def parse_date(s):
    m = DATE_RE.search(s or "")
    if not m:
        return None
    try:
        if m.group(1):
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return dt.date(int(m.group(6)), int(m.group(4)), int(m.group(5)))
    except ValueError:
        return None


def years_between(born, on):
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def dob_of(rec):
    m = DOB_RE.search(rec.get("age_or_dob", "") or "")
    return parse_date(m.group(1)) if m else None


def current_age(rec, run_day):
    """(age_as_of_run_date or None, source 'dob'|'age'|None)."""
    b = dob_of(rec)
    if b:
        a = years_between(b, run_day)
        if 0 <= a <= 120:
            return a, "dob"
    m = AGE_RE.search(rec.get("age_or_dob", "") or "")
    if m and 0 <= int(m.group(1)) <= 120:
        return int(m.group(1)), "age"
    return None, None


def marked_juvenile_or_expunged(rec):
    for k in MARK_FIELDS:
        if MARK_RE.search(str(rec.get(k, "") or "")):
            return True
    for c in rec.get("charge_details") or []:
        if isinstance(c, dict):
            for k in MARK_DETAIL_KEYS:
                if MARK_RE.search(str(c.get(k, "") or "")):
                    return True
    return False


def apply(records, default_day=None):
    """Return (kept, stats). Stats hold counts only - no identifying data."""
    kept = []
    st = {"input": len(records), "kept": 0, "dropped_minor_as_of_run_date": 0,
          "dropped_marked_juvenile_or_expunged": 0, "kept_no_age_or_dob": 0,
          "kept_only_because_of_as_of_rule": 0}
    for r in records:
        day = parse_date((r.get("fetched_at") or "")[:10]) or default_day or dt.date.today()
        if marked_juvenile_or_expunged(r):
            st["dropped_marked_juvenile_or_expunged"] += 1
            continue
        age, src = current_age(r, day)
        if age is None:
            st["kept_no_age_or_dob"] += 1
            r["age_status"] = "no age or DOB shown on page"
        elif age < 18:
            st["dropped_minor_as_of_run_date"] += 1
            continue
        else:
            r["age_status"] = f"{age} as of {day.isoformat()} ({'from DOB' if src == 'dob' else 'age shown on page, treated as current'})"
            b = dob_of(r)
            booked = parse_date(r.get("booking_datetime", ""))
            if b and booked and years_between(b, booked) < 18:
                st["kept_only_because_of_as_of_rule"] += 1
                r["under_18_at_booking_but_adult_now"] = True
        kept.append(r)
    st["kept"] = len(kept)
    return kept, st
