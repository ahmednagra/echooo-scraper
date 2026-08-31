# Adding a platform

The day-to-day guide. Start here if you are onboarding platform #2 or later.

**The claim:** adding a platform means adding one directory and one registry row. You
do not open the fetch client, the egress pool, the session pool or the raw store.

**What is honestly true today:** you also edit two files — `app/Platforms/registry.py`
(one row) and `app/Domain/enums.py` (one enum member). Both are configuration rather
than logic. Getting to literally zero would need either a directory scan at startup
(slow, breaks packaged builds) or every adapter registering itself on import (loads all
45 to find one). Both are worse architectures bought to make a sentence sound better.
**Two config lines is the honest number, and it is the stronger one.**

## Scaffold it in one command

```bash
PYTHONPATH=. python scripts/new_platform.py twitch --root https://www.twitch.tv
```

Copies `app/Platforms/_Template/`, renames every file and symbol, rewrites the
URL pattern, and prints the three lines you still add by hand (enum member,
registry row, config block). `--dry-run` shows what it would write.

Worked examples live in `app/Platforms/Tiktok/` and `app/Platforms/Youtube/`,
each with a `NOTES.md` carrying the platform-specific research. **Read the notes
before the code** — YouTube's says not to scrape it at all.

## Before writing code: find the JSON

The single highest-leverage decision, made before any code exists.

Platforms serve their own front-ends from internal JSON endpoints. Use those. Do not
render HTML and do not parse the DOM.

| Approach | Wire bytes/profile | Why |
|---|---|---|
| Rendered HTML via browser | ~1 MB `ESTIMATE` | Full page, assets, and a browser to run it |
| Internal JSON endpoint | **86 KB** `MEASURED` | Instagram `web_profile_info`, gzipped |

JSON shapes also change far less often than DOM does, so the parser you write survives
longer. gallery-dl gives the same advice as a general rule across 300+ sites.

Then look for a **second, cheaper endpoint.** Most platforms have one that returns
identity fields only. Instagram's costs 0.5 KB against 86 KB — 172× less — and it is
what makes dormant-account liveness checks affordable. See [CAPACITY.md](CAPACITY.md)
for what that is worth.

## The five methods

A platform author writes these and nothing else.

| Method | Does | I/O allowed |
|---|---|---|
| `resolve(identifier)` | handle \| id \| url → `AccountRef` | None |
| `build_request(ref, mode)` | → `FetchRequest`. `mode` picks the endpoint | None |
| `sign(request, session)` | Apply cookies, csrf, tokens, signatures | None |
| `classify(status, body)` | → `FetchOutcome` | None |
| `parse(body, ref)` | bytes → `AccountSnapshot` | None |

Plus two optional hooks: `absorb(session, headers, body)` folds `set-cookie` and tokens
back into the identity so it warms over its life; override `sign()` when the platform
needs a computed signature rather than just cookies.

**Every one is pure.** The kernel does the fetching, the leasing, the budgeting and the
saving. A platform author cannot get retries, budgets or save-before-parse wrong
because they are never handed anything that could.

## Directory layout

```
app/Platforms/Twitch/
├── __init__.py
├── TwitchAdapter.py          the five methods
├── TwitchIdentity.py         handle | url | id normalisation
├── TwitchEndpoints.py        URL builders, one per mode
├── TwitchFingerprint.py      header profile + impersonation target
└── Parsers/
    ├── __init__.py
    ├── ProfileParserV1.py    full snapshot
    └── IdentityParserV1.py   cheap resolution
```

Naming follows `echooo-backend`: PascalCase modules, a repo-relative path comment on
line 1 of every file.

## Step by step

**1 — Class attributes.** These drive routing, so get them right first.

```python
class TwitchAdapter(PlatformAdapter):
    category: ClassVar[str] = "twitch"
    subcategory: ClassVar[str] = "profile"
    pattern: ClassVar[re.Pattern[str]] = re.compile(
        r"(?:https?://)?(?:www\.)?twitch\.tv/", re.IGNORECASE
    )
    root: ClassVar[str] = "https://www.twitch.tv"
    platform: ClassVar[Platform] = Platform.TWITCH
```

`pattern` is what lets a bare URL route to its platform without the caller naming one.
This is gallery-dl's `extractor.find()` and it matters because the public API accepts
"handle **or** id **or** url".

**2 — Identity.** Handle a URL with query strings, an `@` prefix, mixed case, trailing
slash, a numeric id, and reject content URLs (a post, not a profile). See
`InstagramIdentity.py`; its eight accepted forms are all tested.

**3 — Endpoints.** One builder per mode. Name them by surface — `web_*` for the public
front-end, `gql_*` for GraphQL. Keep rotating values like GraphQL `doc_id` in config,
never inline, so a rotation is not a deploy.

**4 — Classify.** The important one. Read [OUTCOMES.md](OUTCOMES.md) before writing it.

**A 200 is not success.** Instagram serves an empty or login-walled body with a healthy
status line when throttling. Latency stays flat while the success rate collapses, which
is why a latency-based throttle (Scrapy's AutoThrottle, Crawlee's status-code retry)
cannot see it. Classify on the body.

**5 — Parse.** Name it `ProfileParserV1` and never edit it in place once it has run
against production data. See [STORAGE_AND_REPLAY.md](STORAGE_AND_REPLAY.md).

Raise on a shape change; never return a silent `None`. A null follower count that
looks like a real zero poisons every downstream average, and nobody finds out.

**6 — Register.** One row:

```python
_Entry(
    platform="twitch",
    path="app.Platforms.Twitch.TwitchAdapter:TwitchAdapter",
    pattern=re.compile(r"(?:https?://)?(?:www\.)?twitch\.tv/", re.IGNORECASE),
),
```

The pattern lives in the registry table as well as on the class, so URL matching needs
no import at all. That is this codebase's answer to yt-dlp's generated
`lazy_extractors` — same benefit, no codegen step to keep in sync.

**7 — Config.** Add a `config/platforms.py` block: request budget, burst, impersonation
target, egress provider, session pool size.

**8 — Test offline.** Capture real responses once, commit them as fixtures, and test
against those. Recorded replies are fast, repeatable and free; a test fails only when
*our* code is wrong. Testing against the live platform spends the scarcest resource we
have on every run and a red build caused by a platform outage teaches nothing.

Cover at minimum: every identity form, every outcome your `classify` can return, a
successful parse, and a shape change that must raise.

## Definition of done

- [ ] Identity resolution handles url, handle, `@handle`, mixed case, numeric id
- [ ] Content URLs (a post, not a profile) are rejected
- [ ] Both endpoint modes wired, if the platform has a cheap one
- [ ] `classify` reads the **body**, not just the status code
- [ ] Challenge is distinguished from block — see [OUTCOMES.md](OUTCOMES.md)
- [ ] Parser raises on shape change
- [ ] Fixtures committed; tests run with no network
- [ ] `ruff format --check` and `ruff check` clean
- [ ] Wire bytes per capture measured and recorded in [MEASUREMENTS.md](MEASUREMENTS.md)

That last one is not ceremony. Bytes per capture is the dominant variable cost, and a
platform whose cost nobody measured cannot be planned for.

## Realistic expectations

The deck's research puts the honest planning number at **12–15 platforms kept alive,
not 45** `UNVERIFIED`, and estimates that at 20 adapters roughly 3 break per week.

Instagram breaks scrapers roughly every 3–6 months — a field renames, a signature
scheme changes, a limit tightens. Onboarding a platform is a maintenance commitment,
not a one-off task. Budget accordingly, and prefer official APIs wherever one exists:
YouTube's Data API gives 10,000 quota units/day free per project with no blocking and
no proxy, which beats anything scraped.
