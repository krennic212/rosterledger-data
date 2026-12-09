# Extensions

No Chrome extension was built on the 2026-12-09 run.

Every site that passed the hard rules worked with plain HTTP scripts (see `scripts/`).
The sites that plain requests could not load (Franklin County OH Publicview, Miami-Dade MDCR
Inmate Search behind a Cloudflare bot challenge) could not be inspected, so their page layout
and whether they show photo + race are unverified. An extension written without seeing the page
would be guesswork. If a normal browser shows photo + race on those pages without a captcha or
login, a Manifest V3 extension limited to that one domain can be added under `extensions/<site>/`.
