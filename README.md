# Check Your Politician

**Follow the money. Follow the votes.**

A public-records site for Los Angeles that places two sets of public records side by side for each covered officeholder:

- **Campaign funding:** who contributed to the official's campaign committees
- **Public actions:** how the official has proposed, seconded, or voted on legislative matters

The project makes public records easier to inspect. It does not assert that a contribution caused a particular decision.

## Status

**V1 is complete and maintained.** The site covers the Mayor and all 15
Los Angeles City Council seats. As of the December 2026 roster transition,
it contains **19 profiles: 15 current officeholders and 4 former
officeholder profiles**, with District 4 represented as a vacant seat.

V1 includes:

- An index of current officeholders and vacant seats, with a separate
  section for former officeholders
- Per-official funding and public-action profiles
- A citywide Leaflet map with a separate Mayor marker and a distinct vacant
  seat marker, with hover/focus tooltips and keyboard navigation
- A squarified donor treemap (area proportional to contribution total,
  color-coded by donor type) alongside the sortable donor table
- Donor filtering by type and sorting by donor, type, employer,
  contribution count, latest contribution, and total
- Expandable contribution details with filing links where a verified
  source match is available
- Filterable public-action tables, split by term, with primary-source
  links where available
- A sourced Party field and funding/public-action freshness notes that
  distinguish build status, source retrieval, reporting period and
  human review dates
- Sourced Ask-AI Q&A on current officeholder profiles, served through a
  Vercel serverless function
- Monthly refresh pull requests with snapshot validation, change
  reports, CI checks and human review before merge

The December 21, 2026 Pacific-time [main-branch CI run](https://github.com/akhilvasvani/check-your-politician/actions/runs/50957288051)
passed 294 Python tests and 35 JavaScript tests.

## V1 scope

V1 covers the **Mayor and City Council Districts 1–15**. City Attorney
and Controller profiles are deliberately out of scope because their work
should be represented with an office-appropriate public-actions model,
rather than being forced into a City Council voting schema.

The official roster is checked against the City of Los Angeles and City
Clerk current-elected-officials directories.

### December 2026 roster transition

The officeholder transition took effect on December 14, 2026, and the
corresponding site changes were merged on December 21 Pacific time in
[PR #32](https://github.com/akhilvasvani/check-your-politician/pull/32).
The [City Clerk roster](https://clerk.lacity.gov/articles/current-elected-officials)
and [certified election resolution](https://cityclerk.lacity.org/election/EXE-066-26%28with_attachments%29.pdf#page=49)
establish the new mayor and councilmembers for districts 3 and 9.

The [District 4 FAQ](https://cd4.lacity.gov/faq/) confirms the vacancy and
temporary caretaker Traci Park, who remains the elected District 11 member.
The map and index represent the vacant seat directly. The caretaker's
campaign funding and public actions are not attributed to District 4.

Former profiles retain their original IDs and data. Raman's District 4
and mayoral profiles are separate, which is why 19 profiles does not mean
19 distinct people. Default CLI refreshes rebuild current profiles while
carrying former profiles forward unchanged; explicitly target a former ID
only when reviewing corrections to that tenure.

New candidate mappings are based on exact names and IDs in the
[campaign statements dataset](https://data.lacity.org/d/br3a-db9a).
Only candidate committees are included, not independent expenditures or
the prior office's committees. New record samples are not complete; an
empty sample is not evidence of no actions. Bass's certified result is
recorded with the official election source.

## How it works

```text
data/officials.json
        │       └── profile ID, name, office, status, party and sources
        │
        ├── data/officials/<official-id>/funding.json
        │       └── campaign donors and contribution history
        │
        └── data/officials/<official-id>/record.json
                └── public actions, roles, outcomes, and terms

data/districts.json + data/geo/council_districts.geojson
        └── seat assignments, vacancy/caretaker details, district centroids
            and adopted boundaries, Mayor's citywide location

data/freshness.json
        └── per-profile build status, retrieval/reporting dates,
            human review dates and warnings

index.html ──> official.html?id=<official-id> ──> js/app.js
                                                   ├── js/map.js
                                                   ├── js/treemap.js
                                                   ├── js/freshness.js
                                                   └── js/ask-ai.js (current profiles)
```

1. The index reads the profile registry and district assignments, lists
   current officeholders and vacant seats, and lists former profiles
   separately. The Leaflet map shows current seat assignments.
2. Current and former profile cards open `official.html?id=<official-id>`.
   A vacant seat follows its official vacancy information rather than
   the caretaker's profile.
3. `js/app.js` loads the selected profile's funding, public-action and
   district data, including its party and office status.
4. `js/treemap.js` renders the donor treemap from the same funding data
   as the sortable donor table.
5. `js/freshness.js` reads `data/freshness.json` (v2) and shows separate
   funding and record notes. If that data cannot be read or validated,
   the profile remains usable and displays an unavailable-data note.
6. Current profiles include the district mini-map and Ask-AI Q&A.
   The Q&A frontend calls `api/ask-official.js`, which keeps the Perplexity
   API key server-side and returns an answer with citations.

There is no frontend framework or build step: the site uses HTML, CSS,
JavaScript, static JSON, and Python standard-library data scripts. The
map uses the Leaflet CDN build (no API key, no bundler) with OpenStreetMap
tiles.

## Data sources and methodology

### Campaign finance

Funding data is built from Los Angeles Ethics Commission campaign-contribution disclosures. `scripts/build_funding.py` resolves candidate-controlled campaign committees, groups itemized donor contributions, and writes `funding.json`. Public matching funds, unitemized aggregates, and candidate self-loans are not presented as ordinary donors.

Where a contribution can be matched to a verified Ethics Commission filing, its contribution record includes a `source_url` linking to the underlying filing. A missing link means that no verified filing match is available in the data snapshot; it is not a claim that no public filing exists.

### Legislative and mayoral actions

`record.json` is built from Los Angeles City Clerk Council File Management System (CFMS) records and, for the Mayor where applicable, mayoral executive directives. Councilmember actions are verified against role-specific records rather than inferred from text matches. Records that cannot be independently confirmed are excluded.

Each item describes the official's role (`proposed`, `seconded`, `voted_yes`, or `voted_no`), outcome, date, and term. The app links to a primary council-file record when a verified item-level URL is available.

### Interpretation and limitations

- The site shows funding and actions side by side for public scrutiny; it does **not** infer causation.
- Campaign-finance data reflects the available disclosure snapshot and should be read with its retrieval date and underlying filing in mind.
- A profile can have incomplete contribution-level source links when the local disclosure snapshot lacks a verified committee/filing match. The interface labels that limitation rather than fabricating a link.
- Legislative records are curated, verifiable public actions, not a complete account of every action an official has taken.

### District boundaries and the citywide map

District centroids and the citywide map (`data/districts.json`, `data/geo/council_districts.geojson`) use the City of Los Angeles's own adopted Council District boundaries: [LA GeoHub, "LA City Council Districts (Adopted 2021)"](https://geohub.lacity.org/datasets/lahub::la-city-council-districts-adopted-2021/about), also served from the [Boundaries MapServer](https://maps.lacity.org/lahub/rest/services/Boundaries/MapServer/13). The Mayor's marker uses Los Angeles City Hall's public address/coordinates and is rendered with a visually distinct marker and label. It is never plotted as, or implied to be, a district. `js/map.js` loads the Leaflet library from its public CDN and map tile imagery from the public OpenStreetMap tile servers; no API key or secret is required or stored anywhere in this repo.

### Party affiliation data

`data/officials.json` (schema: `data/schemas/officials.schema.json`) models each official's party affiliation as an optional, structured `party` field, never hard-coded HTML. LA municipal elections are officially nonpartisan (party does not appear on the ballot), so `affiliation` (`"Democrat"`, `"Republican"`, `"Independent"`, or `"Not publicly listed"`) is drawn from a credible secondary public record for each individual official, their own Ballotpedia or Wikipedia biography page, or an equivalent official bio, never guessed or inferred from voting record or ideology. Every populated entry carries a `source` (`name` + `url`) rendered as a citation next to the Party field on the profile page and in the citywide map's hover/focus tooltip. An official with no verifiable source renders "Not publicly listed" rather than a fabricated value.

## Project structure

```text
la-money-votes/
├── index.html                         # Official directory + citywide map
├── official.html                      # Per-official profile (party field, district map, donor treemap, record)
├── css/style.css                      # Site styles
├── js/
│   ├── app.js                         # Data loading and UI rendering
│   ├── map.js                         # Leaflet citywide map + per-official mini map (district markers + Mayor marker)
│   ├── treemap.js                     # Squarified donor treemap (from-scratch squarify() implementation, no charting dependency)
│   ├── freshness.js                  # Funding and record freshness notes
│   └── ask-ai.js                     # Current-profile Q&A module and mobile floating button
├── api/
│   └── ask-official.js                # Vercel serverless function: calls the Perplexity Sonar API server-side, returns answer + citations
├── vercel.json                        # Vercel config (function timeout). See DEPLOYMENT.md for the full deploy guide
├── DEPLOYMENT.md                      # Step-by-step: importing into Vercel, subdomain + CNAME setup, PERPLEXITY_API_KEY
├── data/
│   ├── officials.json                 # Current and former profile registry, party and sources
│   ├── officials/<official-id>/
│   │   ├── funding.json               # Donors and contribution detail (published)
│   │   └── record.json                # Public-action records (published)
│   ├── districts.json                 # Seat assignments, vacancy/caretaker data, centroids and Mayor's entry
│   ├── geo/council_districts.geojson  # City of Los Angeles adopted (2021) Council District boundaries (published)
│   ├── sources/
│   │   ├── registry.json              # Builder config, committee mappings and source attestations
│   │   ├── funding_period_attestations.json # Human-verified reporting periods
│   │   └── records/<official-id>.json # Curated record items, one file per official (build_record.py's input)
│   ├── schemas/*.schema.json          # JSON Schema documentation for every file above, including districts.schema.json and officials.schema.json
│   ├── build_report.json              # Machine-readable report from the last build_all.py run (gitignored)
│   └── freshness.json                 # Published v2 freshness metadata, read by the frontend
├── scripts/
│   ├── pipeline/                      # Validation, provenance, registry, Socrata, publication and recovery
│   ├── build_funding.py               # Ethics Commission API/CSV → funding.json, current or explicitly targeted profiles
│   ├── build_record.py                # Curated fixtures → record.json, current or explicitly targeted profiles
│   ├── build_all.py                   # Stages, validates, publishes and verifies data snapshots
│   ├── review_refresh.py              # Compares a candidate snapshot with the exact PR base
│   └── validate_data.py               # Offline schema and cross-reference validation
├── tests/                             # Python fixture tests and JavaScript tests, no live network calls
└── CONTRACT.md                        # Data contract and ownership boundaries
```

## Run locally

```bash
git clone https://github.com/akhilvasvani/check-your-politician.git
cd check-your-politician/la-money-votes
python -m http.server 8000
```

Open `http://localhost:8000`. A static server is required because profile pages fetch JSON files.

## Rebuilding the data

All commands run from `la-money-votes/`. The data scripts use the Python
standard library; there are no Python packages to install. Coordinated
snapshot publication uses a POSIX file lock (Linux/macOS).

```bash
# Build both datasets for current officeholders using the live Socrata API
python3 scripts/build_all.py --fetch-socrata

# Or build offline using a locally downloaded contributions CSV
python3 scripts/build_all.py --csv-path data/raw/contributions.csv

# Build just one current profile
python3 scripts/build_all.py --fetch-socrata --official mayor-raman

# Dry run: stage and validate without replacing published data
python3 scripts/build_all.py --fetch-socrata --skip-freshness

# Verify the publication of a specific run (choose an unused run ID)
python3 scripts/build_all.py --fetch-socrata --run-id example-2026-12
python3 scripts/build_all.py --verify-run example-2026-12

# Recover an interrupted publication before starting another build
python3 scripts/build_all.py --recover

# Validate the currently committed data without rebuilding
python3 scripts/validate_data.py

# Run the test suites (fixtures only, no network)
python3 -m unittest discover
node --test tests/js/*.test.js
```

The standalone `build_funding.py` and `build_record.py` commands are also
available for targeted work:

```bash
python3 scripts/build_funding.py --fetch-socrata --official mayor-raman
python3 scripts/build_funding.py --csv-path data/raw/contributions.csv
python3 scripts/build_record.py --official cd11-official
```

They write their output files directly and
are outside the coordinated snapshot publication path. Prefer
`build_all.py` for refreshes. By default, the builders target current
profiles only; use an explicit former profile ID only to review and
correct that historical tenure.

### Snapshot validation and publication

`build_all.py` checks the registry, previous snapshot, requested profile
IDs and human-supplied review dates before building. It holds an exclusive
build lock, stages generated files in a run-specific directory, and
validates the whole effective snapshot (new outputs plus retained files).

An expected per-official failure or skip retains previously valid data,
if available, and records the outcome. An unexpected exception, invalid
snapshot or missing publishable file stops publication. Dry runs never
replace published data.

The publication path creates a SHA-256 manifest and verified backups
before replacing files. It journals the replacements, writes
`freshness.json` last, then verifies the resulting files and their claims.
A failed publication rolls back or retains the journal and backups for
recovery with `--recover`.

Each individual replacement is atomic; the multi-file publication is
not crash-atomic. A process interrupted between replacements can leave
a mixed working tree until recovery completes. See
[`CONTRACT.md`](la-money-votes/CONTRACT.md) for the staging, publication,
rollback and recovery rules.

### Build reports and freshness

`data/build_report.json` (gitignored) records the build outcomes, run ID,
publication status and, for a verified publication, snapshot manifest.
A coordinated successful publication writes `data/freshness.json`
(committed, schema v2), tracking build attempts, successful builds and
the metadata for the data that remains published.

Funding retrieval time and reporting period are separate facts. Cached
data is not presented as newly retrieved; retrieval time is preserved only
when supported by its cache provenance. Failed and skipped builds retain
the previous published data's dates. A legislative `reviewed_through` date
is supplied by a human reviewer, not inferred from a build or commit date;
it can be revoked by setting it to `null`.

The profile UI reads this information separately for funding and
public actions, including source/cache warnings where applicable.

## Source policy

Prefer, in this order: an official API or open-data portal > a stable
official downloadable export > hand-curated entries individually verified
against an official page, cross-checked with news coverage. Scripted
browser access against an official site is a last resort, used only when no
stable data endpoint or downloadable export exists. Every factual record
must resolve to a URL in `scripts/pipeline/validation.py`'s
`ALLOWED_SOURCE_DOMAINS` allowlist (the LA Ethics Commission, City Clerk,
Mayor's office, City Controller, and `lacity.gov` itself). Anything else
fails validation rather than being trusted.

| Data | Source | Access method |
| --- | --- | --- |
| Campaign contributions | LA Ethics Commission, "City Campaign Contributions (and Misc. Increases to Cash)" | Public Socrata API, dataset [`m6g2-gc6c`](https://data.lacity.org/d/m6g2-gc6c), no auth required |
| Campaign statement filing links (for `contributions[].source_url`) | LA Ethics Commission, "City Campaign Statements Filed" | Public Socrata API, dataset [`br3a-db9a`](https://data.lacity.org/d/br3a-db9a), no auth required |
| Council votes, motions, ordinances | LA City Clerk's Council File Management System (CFMS) | **No official bulk API, CSV, or JSON export exists** (confirmed; CFMS is not built on Legistar, which is where such an export would normally live). Hand-curated per item at `data/sources/records/<official-id>.json`, each entry individually verified against its own CFMS record page and cross-checked with news coverage, then versioned like any other data change. An unofficial third-party paid API exists for CFMS; it was deliberately not used here; the project's policy is to prefer free, official access, and to ask before adopting any paid service. |
| Mayoral executive directives/orders | mayor.lacity.gov | Individually verified PDFs; use an explicit official per-item URL when available |

### Employer and occupation in funding refreshes

The December 21, 2026 review confirmed that the public Socrata contribution
dataset exposes `con_empr` and `con_occp`. Earlier refreshes discarded them;
the builder now maps both. Missing source values remain missing. Employer
and occupation are selected independently from the most recent nonblank
reported contribution, with deterministic same-date ordering. A source may
return no employment details; in that case the warning is retained.
The comparison report flags losses of previously populated details.

The builder selects the top 30 by descending total, then case-folded name,
then exact name. Same-date contribution ordering and employer selection are
also deterministic. Verified committee-name exceptions are kept in
`la-money-votes/scripts/pipeline/donor_types.py`, with filing links. The
public API does not expose the filing viewer's contributor type, so other
name-based classifications remain estimates to review against filings.

Continuing-officeholder filing-category corrections live in the profile's
`donor_type_attestations` in `data/sources/registry.json`. Newly reviewed
corrections require an exact match of the donor's complete contribution
multiset (date, amount, committee ID, period and filing ID); changed evidence
requires renewed review rather than silently reusing the correction.
The December source review also records both observations of McOsker filing
[137788](https://ethics.lacity.gov/viewdoc/137788): an earlier data response
returned Bass document 133962, while the December 22 UTC recheck returned
the expected McOsker committee and period. The cause is unknown. The
builder restores the link only for the name-qualified reviewed statement;
recheck the live filing when reviewing the replacement refresh.

### Filing amendments and carryover corrections

The December 21 Pacific-time [District 12 correction (PR #37)](https://github.com/akhilvasvani/check-your-politician/pull/37)
identified 12 signed contribution observations repeated across John Lee's
first pre-election statement and an amended second pre-election statement.
The reviewed overlap was $5,700 net ($6,200 in receipts less a $500 refund).

The builder counts each verified pair once, before ranking the top 30,
and retains the second filing's provenance in `also_reported_in`. The
correction is scoped to the reviewed committee, election, filing
identities, periods and contribution evidence. It is not a general
same-name/date/amount deduplication rule. Different gifts, refunds and
unmatched observations remain separate.

See the filing evidence and validation in PR #37; it documents the
before-and-after itemized totals and the reranked display.

## Refresh schedule

`.github/workflows/refresh-data.yml` checks every Monday at 15:00 UTC and
runs the funding and record build only when that Monday is the first Monday
of the month in `America/Los_Angeles`. This corresponds to 8:00 AM Pacific
during daylight saving time and 7:00 AM Pacific during standard time. It can
also be run manually with `workflow_dispatch`. It never pushes to `main`. It
opens or updates a pull request on the `automated/data-refresh` branch
containing the verified changed data, with the full build report and
snapshot comparison embedded in the PR body. An installation token scoped
to this repository is used to open the PR. A maintainer must review the
source evidence and merge manually after CI passes.

## CI and refresh authentication (maintainer setup)

CI (`.github/workflows/ci.yml`) runs on every pull request into `main`, on
pushes to `main`, and on manual dispatch; no path filter can leave the
required job pending on a docs-only PR. The `test` job uses a read-only token,
fixture tests, offline validation, a PR-base comparison, a non-publishing
build, and Node tests. No Socrata call is needed to pass CI. The offline
CI build can skip funding when a local contributions CSV is unavailable;
this is not evidence that a live funding refresh succeeded.

For a new installation or credential setup, configure the refresh credential:

1. In GitHub **Settings → Developer settings → GitHub Apps**, create an App
   owned by you, with webhooks disabled and repository permissions **Contents:
   Read & write** and **Pull requests: Read & write** only (plus mandatory
   metadata read access). Do not give it Actions, Workflows, Administration,
   or bypass permissions. Install it only on `check-your-politician`.
2. Generate its private key in GitHub and store the PEM in repository
   **Settings → Secrets and variables → Actions → Secrets** as
   `REFRESH_APP_PRIVATE_KEY`. Set Actions repository variable
   `REFRESH_APP_CLIENT_ID` to the App's Client ID. Never commit the key.
3. In **Settings → Rules → Rulesets** (or the existing `main` branch
   protection), require PRs and the actual passing `test` check from
   `la-money-votes CI` (select the check name from a completed run). Keep
   human review/merge, and do not exempt the App from the rules. Confirm
   direct pushes to `main` are disabled for the refresh App. If the owner is
   the sole maintainer, choose a review policy that does not require approving
   their own PRs; CI must still pass. Do not enable auto-merge for refresh PRs.
4. After configuring the credential, run **Refresh la-money-votes data**
   manually from `main` once. Verify that publication succeeds, the PR is
   created, and its CI starts without having to authorize the workflow.
   Confirm the check is attached to the new/current PR head and passes.

The refresh uses a short-lived installation token scoped to the current
repository; no fallback to `GITHUB_TOKEN` is allowed. Missing credentials or
failed PR creation fail the scheduled job. GitHub's separate authorization
of workflow-created PRs is avoided, not the human review of the PR. The
refresh only executes from `main`; the PR contents are still limited to the
verified generated outputs. The December 21 Pacific-time refresh
[run 50946809057](https://github.com/akhilvasvani/check-your-politician/actions/runs/50946809057)
completed successfully and led to [PR #35](https://github.com/akhilvasvani/check-your-politician/pull/35),
with 30 builder runs succeeding. See [GitHub workflow triggers](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow)
and [App token action](https://github.com/actions/create-github-app-token).

## How refresh PRs are reviewed

A refresh PR is not auto-mergeable. Before merging one, a maintainer should:

1. Read the build report in the PR body: confirm no failed builder and
   understand any skipped or unavailable-source rows. Confirm the publication
   was verified for this exact run.
2. Read the **Published snapshot comparison** in the PR body and CI summary.
   The `refresh-data-review` / `ci-data-comparison` artifacts have full JSON
   donor identities, added/removed/changed details, filing links, totals,
   warnings, matched counts and reporting-period changes. A 20% removal of
   the displayed list, changed donor types, loss of previously populated
   employment details, and retrievals that don't advance the reporting
   period are review warnings, not proof of new fundraising or a reason to
   silently drop data.
3. Spot-check changed dates, amounts, contributor types and source links
   against official filings. A valid URL is not a verification of its content.
   If a funding reporting period advances beyond any linked displayed donor
   row, the maintainer must verify the candidate's latest reporting period
   directly against the uncapped disclosure/filing, then add the exact
   official ID, `period_end` and linked Ethics filing to
   `la-money-votes/data/sources/funding_period_attestations.json`. For example
   (illustrative only; do not copy these values into the file):

   ```json
   {
     "official-id": {
       "period_end": "2026-06-30",
       "source_url": "https://ethics.lacity.gov/viewdoc/123456"
     }
   }
   ```

   This explicit, human-authored evidence handles the top-30 display cap;
   it does not prove complete coverage. Never add an attestation just to
   turn CI green. A new `reviewed_through` date similarly requires the
   corresponding curated record fixture to carry the actual review date.
4. Confirm that the required CI `test` job succeeds on the final PR head.
   Integrity errors (invalid values, totals, provenance, inconsistent or
   unsupported freshness claims) fail CI. All nonblocking warnings need
   maintainer disposition; neither the comparison nor a passing CI can
   replace the primary-source review.

Locally, after a verified rebuild or on a PR branch (use the exact merge
base commit, not the moving `main` branch):

```bash
python3 scripts/review_refresh.py --base <base-commit-sha> \
  --markdown /tmp/review.md --json /tmp/review.json
```

The refresh job deliberately uses `--report-only` to permit a PR to be
opened for review even when source evidence is still missing; required PR CI
never uses that flag. Only after review and successful CI merge manually.
Vercel Production picks up the push to `main` and redeploys.

## Methodology and known limitations

- The site presents sourced, factual funding and public-action records side
  by side. It does not claim, and its data model has no field for, causation
  between a contribution and a vote or position. See CONTRACT.md.
- Every contribution and record item carries a `provenance` block (source
  name, source URL, retrieval date, reporting period or meeting date, a
  stable record ID when one exists, and a methodology version). See
  CONTRACT.md "Additions."
- Legislative/voting data is hand-curated (see "Source policy" above for
  the lack of an official bulk export) and is therefore a curated, verifiable sample
  of an official's public actions, not a complete voting record.
- Employer and occupation reflect the source rows and may be absent. Review any loss of previously populated values.
- Donor types can be name-based estimates where filing categories have not
  been reviewed. Conflicting reviewed categories remain unknown. The top-30
  display is not a complete account of campaign contributions.
- `data/freshness.json` (v2) is displayed under the funding and public-action
  sections of profile pages. The notes distinguish build status, source
  retrieval time, reporting period and human review date. The older per-file
  `source.retrieved_at` is a build date, not a source freshness signal.
- Party affiliation is sourced from secondary public records (Ballotpedia,
  Wikipedia, or an equivalent official bio) because LA municipal races are
  officially nonpartisan and party does not appear on the ballot itself.
  See "Party affiliation data" above.
- The donor treemap visualizes the same itemized-contribution snapshot as the
  existing donor table (same `funding.json`, same reporting period); it does
  not introduce any new donor amounts or identities.
- District centroids in `data/districts.json` are simplified single points
  (not full polygon renders) for marker placement; the full adopted boundary
  polygons are in `data/geo/council_districts.geojson` for any future choropleth
  or overlay use.

## Data contract

Read [`la-money-votes/CONTRACT.md`](la-money-votes/CONTRACT.md) before changing data or scripts. It defines the JSON structure used by the application, including the optional, additive source-link fields.

Key rules:

- Do not silently change a JSON shape. Document and implement any schema extension in `CONTRACT.md`.
- Use primary public records where possible.
- Do not guess committee identity, donor identity, source links, votes, roles, dates, or outcomes. Flag or omit unresolved data instead.
- Keep data provenance visible to users.

## Deployment

The site is deployed on **Vercel**, which serves the static site (`index.html`,
`official.html`, `css/`, `js/`, `data/`) and the one serverless function
that powers the "Ask about this official" feature (`api/ask-official.js`).
A static-only host (like GitHub Pages, previously used here) can't run that
function, which is why the project moved to Vercel.

- **Production**: pushes to `main` auto-deploy to Vercel Production
  (`check-your-politician.vercel.app`).
- **Preview:** branches and pull requests can receive Vercel Preview
  deployments, according to project settings. Custom-domain assignments
  are managed in Vercel.

See [`la-money-votes/DEPLOYMENT.md`](la-money-votes/DEPLOYMENT.md) for the
full step-by-step (importing into Vercel, custom-domain/CNAME setup,
`PERPLEXITY_API_KEY`, and the rate-limiting env vars for Ask-AI).

## License

MIT. See [`LICENSE`](LICENSE).
