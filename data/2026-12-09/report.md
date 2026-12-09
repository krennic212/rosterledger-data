# Roster Ledger run report - 2026-12-09

Generated 2026-12-09T12:18:13-06:00 (America/Chicago). Only official agency pages were used. Every record kept shows both a booking photo and a race value on the official page itself; race is copied exactly as shown and never inferred.

- Records collected this run: **280** (new to the master store: **160**)
- Total unique records in master store: **1995**
- Dropped as under 18 as of the run date: **2** (never written to disk, counted only)
- Dropped because the page marks the record juvenile/expunged/sealed: **0**
- Kept with no age or DOB shown: **3** this run, 3 in the master store
- Kept only because of the as-of-run-date rule (under 18 when booked, 18+ now): **0** this run, 0 in the master store

Age rule: age is judged as of the run date, using DOB when shown; if only an age is shown it is treated as the current age at fetch. Under-18s are dropped and re-checked on every run, so someone held out is added on the first run where they are 18+ and still listed.

## Facilities that met the rules

| Jurisdiction | Collected | New | Master total | Minors dropped | Juvenile/expunged dropped | No age | Method |
|---|---|---|---|---|---|---|---|
| allen_county_oh | 15 | 15 | 15 | 0 | 0 | 0 | 1: full public roster (plain HTTP) |
| birmingham_al | 24 | 24 | 24 | 0 | 0 | 0 | 1: full public roster (plain HTTP) |
| chesapeake_va | 30 | 3 | 590 | 0 | 0 | 0 | 1: full public roster (plain HTTP) |
| crawford_county_ks | 3 | 3 | 3 | 0 | 0 | 3 | 1: full public roster (plain HTTP) |
| hancock_county_oh | 9 | 1 | 92 | 0 | 0 | 0 | 1: full public roster (plain HTTP) |
| jefferson_county_al | 32 | 32 | 32 | 0 | 0 | 0 | 1: full public roster (plain HTTP) |
| lorain_county_oh | 41 | 1 | 339 | 0 | 0 | 0 | 1: full public roster (plain HTTP) |
| madison_county_in_regional | 18 | 18 | 18 | 0 | 0 | 0 | 1: full public roster (plain HTTP) |
| mecklenburg_county_nc | 40 | 3 | 184 | 0 | 0 | 0 | 1: official recent-arrests list by arrest date (plain HTTP) |
| muskingum_county_oh | 10 | 2 | 185 | 0 | 0 | 0 | 1: full public roster (plain HTTP) |
| orange_county_fl | 24 | 24 | 290 | 1 | 0 | 0 | 1: full in-custody list via A-Z prefix search (plain HTTP) |
| tarrant_county_tx | 34 | 34 | 180 | 1 | 0 | 0 | 2: targeted surname search (plain HTTP), incomplete by design |

Name-search sites (Dallas, Tarrant) are **incomplete by design**: each run queries a rotating slice of the Census 2010 top-200 surnames (about 40 queries per site), so coverage grows run over run.

## Facilities skipped

| Jurisdiction | Reason | robots.txt |
|---|---|---|
| dallas_county_tx | no qualifying records; every photo URL checked, 0 dropped (no image) | robots.txt 200 at https://www.dallascounty.org/robots.txt; path allowed for * |
| los_angeles_county_ca | Inmate Information Center search page loads Google reCAPTCHA (captcha barrier) | lasd.org robots: Disallow /wplasd only; app5.lasd.org has no robots.txt (404) |
| harris_county_tx | Find Someone in Jail uses reCAPTCHA v3 (siteKey + grecaptcha.execute 'findsomeoneinjail'); no captcha-free roster found | www.harriscountyso.org has no robots.txt (404) |
| maricopa_county_az | Public Mugshots page shows photo, booking #, name, charges, agency but NO race; inmate search needs name+exact DOB or booking # and its detail template has no race field | www.mcso.org robots: User-agent * Allow / (Content-Signal search=yes, ai-train=no, use=reference) |
| nyc_doc_ny | Person In Custody Lookup shows no booking photos (per NYC DOC service description) | www.nyc.gov robots: Disallow /html/misc/ only |
| cook_county_il | Individual in Custody Locator shows race but no booking photos; inmatelocator host also failed TLS from the collection box | cookcountysheriff.org robots: Disallow /wp-admin/, Crawl-delay 10; locator host not reachable from box |
| miami_dade_fl | Cloudflare managed bot challenge ('Just a moment... Enable JavaScript and cookies') on the search app; contents (photo+race) not verifiable without a browser; treated as a captcha/bot-check barrier | www2.miamidade.gov/robots.txt returned an HTML error page (no robots rules) |
| orange_county_ca | Inmate Information System requires creating an account and signing in | ocsheriff.gov robots.txt is the standard Drupal file (admin paths only) |
| san_bernardino_county_ca | Inmate Locator form is protected by Google reCAPTCHA | wp.sbcounty.gov robots: Disallow /wp-admin/ and calendar query URLs |
| broward_county_fl | Arrest Search loads Google reCAPTCHA; Booking Blotter (bookingblotter.sheriff.org) is a JS app behind a click-through disclaimer and was not verified to show photo+race | apps.sheriff.org and bookingblotter.sheriff.org have no robots.txt (404) |
| cuyahoga_county_oh | No public web roster; the Sheriff points to a mobile app for daily rosters | cuyahogacounty.gov robots.txt contains development-template rules; sheriff.cuyahogacounty.gov failed TLS from box |
| franklin_county_oh | Could not load from the collection box (TLS failure) and the fetch service timed out; sheriff.franklincountyohio.gov returned 403 Access Denied (Akamai) to plain requests. Search snippets suggest a Race field and photo date exist, but not verified, so not collected | robots.txt not retrievable (403 / TLS failure) |
| marion_county_in | Inmate Lookup Tool does not show booking photos or race (per public description); not collected | www.indy.gov robots: no disallow rules |
| hidalgo_county_tx | Sheriff site failed TLS from the box; county Odyssey portal (pa.co.hidalgo.tx.us) redirect-loops / returns NOT-FOUND to plain requests; photo+race not verified | pa.co.hidalgo.tx.us robots: User-agent * Allow / (Content-Signal search=yes, ai-train=no, use=reference) |
| duval_county_fl | JSO inmate search app uses Google reCAPTCHA | no robots rules (HTML returned) |
| hillsborough_county_fl | Arrest Inquiry uses Google reCAPTCHA | not needed (skipped on captcha) |
| palm_beach_county_fl | Blotter page uses reCAPTCHA/hCaptcha | not needed (skipped on captcha) |
| montgomery_county_oh | HTTP 403 to plain requests; not verified | not retrieved |
| bell_county_tx / henry_county_ga / butler_county_oh | Hosts failed TLS from the collection box; not verified this run | not retrievable |
| wayne_county_mi | Tyler New World roster: detail pages show no booking photo (and no race); the alternate host inmateinquiry.waynecounty.com fails TLS from the collection box | not reached |
| kankakee_county_il | Tyler New World roster: detail pages show no booking photo | no robots disallow found |
| flagler_county_fl | Tyler New World roster: detail pages show no booking photo | no robots disallow found |
| bartow_county_ga | Tyler New World roster: detail pages show no booking photo | no robots disallow found |
| josephine_county_or | Tyler New World roster: detail pages show race but no booking photo | no robots disallow found |
| lancaster_county_sc | Tyler New World roster: detail pages show race but no booking photo | no robots disallow found |
| kalamazoo_county_mi | Tyler New World roster: detail pages show race but no booking photo | no robots disallow found |
| paulding_county_ga | TLS/SSL connection fails from the collection box (could not verify page) | not reached |
| nassau_county_ny | TLS/SSL connection fails from the collection box (could not verify page) | not reached |
| kenosha_county_wi | HTTP 403 with a captcha/bot challenge - stopped per rules | not reached |
| dallas_county_ia | roster list returned HTTP 500 - stopped per rules | not reached |
| walton_county_fl | Tyler New World roster: in-custody detail pages show a booking photo but no race field (checked 7 detail pages) | no robots.txt (redirect) |

## Not checked

Other large counties in OH, IN, TX, VA, NC, FL, GA and KY beyond those listed above were not checked.

## State mugshot-publishing laws found (official sources only)

These were found while checking the covered states. This is not legal advice and is not a full survey; states not listed were not checked.

- **Florida - Fla. Stat. 901.43** (https://www.leg.state.fl.us/statutes/index.cfm?App_mode=Display_Statute&URL=0900-0999/0901/Sections/0901.43.html): anyone publishing arrest booking photos "may not solicit or accept a fee or other form of payment to remove the photographs"; must remove a photo within 10 calendar days of a written request (civil penalty $1,000 per day after an injunction).
- **Texas - Business & Commerce Code ch. 109** (https://statutes.capitol.texas.gov/Docs/BC/htm/BC.109.htm): covers businesses publishing criminal record information (including arrest photos) that charge $150+ to remove, or any fee to correct. They must publish complete and accurate information, give a dispute contact, investigate disputes within 45 business days, may not charge to fix inaccurate info, may not publish expunged/nondisclosed records or confidential juvenile records; $500 per violation per day.
- **Ohio - R.C. 2927.22** (https://codes.ohio.gov/ohio-revised-code/section-2927.22): no one publishing criminal record information may solicit or accept a fee to remove, correct, modify, or refrain from publishing it; a subject may recover $10,000 or actual and punitive damages, whichever is greater.
- **Georgia - O.C.G.A. 10-1-393.5** (Georgia AG Consumer Protection Division summary: https://consumer.georgia.gov/consumer-topics/mugshot-websites): commercial sites must remove a mugshot at no charge within 30 days of a written request in eight listed situations (e.g. charges dismissed or nolle prossed, record restricted).
- **California - Civil Code 1798.91.1** (https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=CIV&sectionNum=1798.91.1): unlawful to solicit, require or accept payment to remove, correct, modify or not publish a booking photo; $1,000 per violation or actual damages.
- **Illinois - 815 ILCS 505/2QQQ** (https://www.ilga.gov/legislation/ilcs/fulltext.asp?DocName=081505050K2QQQ): unlawful to solicit or accept a fee to remove, correct or modify criminal record information (including booking photos); for-profit publishers that charge for removal must correct errors within 5 business days of notice ($100 per day).
- Not checked this run: Arizona, New York, Indiana, Virginia, North Carolina, Kentucky.

