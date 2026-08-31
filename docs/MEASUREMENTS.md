# Measurements

Every number this project is allowed to quote, with how it was obtained.

**Read this before putting a number in a plan, a budget or a contract.** If a figure is
not here and not derived from something here, it is a guess — say so when you use it.

---

## Instagram wire cost

`MEASURED` · 30 August 2026 · single datacenter address, no proxy, `curl_cffi`
impersonating Chrome · account `nasa` (id `528817151`)

| Endpoint | Wire (gzip) | Decompressed | Ratio |
|---|---:|---:|---:|
| `web_profile_info` | **85,761 B** (~86 KB) | 444,207 B | 5.2× |
| `users/{id}/info/` | **546 B** (~0.5 KB) | 755 B | 1.4× |

Both returned HTTP 200 with `content-encoding: gzip`.

### The number that gets billed is the compressed one

Proxy providers charge for bytes transferred, which is the compressed stream.
**86 KB is the cost figure. 444 KB is irrelevant to spend.** A budget built on the
decompressed number overstates bandwidth cost roughly fivefold.

This was worth checking: the decompressed figure looked like a 5× blowout against the
~80 KB planning estimate, and was not.

### What makes `web_profile_info` large

Breakdown of the 444 KB decompressed payload:

| Field | Bytes | Share |
|---|---:|---:|
| `edge_felix_video_timeline` | 206,802 | 47% |
| `edge_owner_to_timeline_media` | 171,303 | 39% |
| `edge_related_profiles` | 32,435 | 7% |
| everything else, incl. all profile metrics | ~33,700 | 7% |

The profile fields — followers, following, posts, bio, category, verified — are about
**5 KB**. The endpoint returns posts and a video timeline whether you want them or not;
there is no way to ask for less.

The practical consequence: one request already delivers profile *and* recent media. Do
not budget a second request for posts.

### The cheap endpoint carries identity only

`users/{id}/info/` returns exactly: `id`, `pk`, `strong_id__`, `username`,
`profile_pic_url`, `highlights_tray_type`, `show_ig_app_switcher_badge`.

**Absent:** `full_name`, `follower_count`, `following_count`, `media_count`,
`biography`, `is_verified`, `is_private`, `category`.

So it can never back a snapshot. It answers exactly one question — *is this handle
still this account* — at **1/157th the wire cost**. That is what makes dormant-account
liveness checks affordable. See [CAPACITY.md](CAPACITY.md).

---

## Live throughput

`MEASURED` · 30 August 2026 · `scripts/benchmark_runtimes.py --runtime asyncio`
3 accounts, one datacenter address, no proxy, no session warming

| | |
|---|---|
| Requested / returned | 3 / 3 |
| Outcomes | 2 `OK`, 1 `TRANSPORT_ERROR` |
| Wall clock | 10.88 s |
| Median latency (successes) | 2,499 ms |
| Egress attempts (incl. retries) | 5 |
| Success rate | 40% |

**Do not extrapolate this.** Three accounts from one unproxied datacenter address is
not a throughput measurement — it is proof the pipeline runs end to end. The 40%
success rate is, however, a fair indication of what a bare cloud address achieves
against Instagram, and it is the number that argues for the address pool.

> **Reporting note.** `bytes_per_success` in the benchmark output reports ~464 KB
> because `curl_cffi` exposes decompressed content. The billed figure is ~86 KB. The
> counter should be corrected to record wire bytes; until then, divide by ~5.2.
> `DESIGNED`.

---

## Code quality gate

`MEASURED` · 30 August 2026

| Command | Result |
|---|---|
| `pytest tests/ -q` | **106 passed** in 0.81 s, no network |
| `ruff format --check` | 44 files already formatted |
| `ruff check` | All checks passed |
| `python -m compileall app config scripts` | Clean |

`mypy` is configured in `pyproject.toml` and has **not** been run. Do not claim type
coverage.

### How to count the tests, so the numbers stop disagreeing

Three different numbers are all correct, and quoting the wrong one starts an argument:

| Number | What it counts |
|---:|---|
| **73** | `def test_` functions across 3 files |
| **106** | tests *collected and run* — `@pytest.mark.parametrize` decorators expand those 73 |
| 51 | **stale.** The count before the admission gate landed |

**Quote 106.** It is what CI runs and what a failure count is measured against.

> **Correction — 31 August 2026.** This table said `51 passed` while `README.md` said 73
> and a `def test_` count gave 48. Three numbers, no way to reconcile them from the
> documents. Found by Abdullah reading the repo, not by us.
>
> The cause: the admission-gate change updated the counts in `README.md`,
> `docs/README.md` and `ARCHITECTURE.md` and missed this file. **The document whose
> entire job is provenance was the one carrying the stale figure.** Worth recording
> rather than quietly overwriting, because the failure mode is the interesting part:
> a number repeated in four places will go stale in at least one of them, and the fix
> is to derive it in CI rather than to write it more carefully.

---

## Carried from the *Creator Analytics* deck

`UNVERIFIED` — these describe the `src/echooo` system, whose source is not in this
repository and has not been read. Reproduced because plans depend on them, and flagged
because nobody here has checked them.

| Figure | Deck label | Note |
|---|---|---|
| ~6 requests per account | `MEASURED` | Full capture: profile + up to 12 feed pages, target 60 reels |
| ~4 s per account | `MEASURED` | |
| ~60 KB over the wire | `MEASURED` | See reconciliation below |
| 180 requests/hr/address | configured | A setting, not an observation |
| ~30 accounts/hr/address | `DERIVED` | 180 ÷ 6 |
| 97 tests, 24.9 s <!-- not-ours --> | `MEASURED` | Corrects an earlier claim of 84 |
| mypy: 23 errors in 10 of 40 files | `MEASURED` | Non-blocking in their CI |
| 45 platforms researched, 12–15 sustainable | research | ~3 adapters break per week at 20 |

### Reconciling ~60 KB against 86 KB

Not a contradiction. Both are single-account measurements and the payload is dominated
by media timelines, which vary enormously by account — NASA carries a heavy video
timeline. **State it as a range: 60–90 KB per profile capture, account-dependent.**

Worth doing properly: sample 100 accounts stratified by post count and publish a
distribution. Wire bytes per capture is the dominant variable cost, and a point
estimate is the wrong shape for it.

---

## Third-party benchmarks

`UNVERIFIED` — published third-party results, 2026. Reproduced because they drive the
"HTTP client over browser" decision in [ADR-0003](decisions/ADR-0003-http-over-browser.md).

31 Cloudflare-protected targets, three sweeps, single residential address:

| Tool | Passed | Engine |
|---|---:|---|
| nodriver | 28/31 | System Chrome, raw CDP |
| CloakBrowser | 26/31 | Patched Chromium |
| **curl_cffi** | **26/31** | **HTTP only, no JS** |
| Patchright | 25/31 | Playwright, CDP leaks patched |
| Camoufox | 25/31 | Firefox, patched in C++ |
| vanilla Playwright | 24/31 | Baseline |

---

## What is missing, and worth measuring next

Ordered by what the answer is worth.

| Unknown | Why it matters | Cost to measure |
|---|---|---|
| **Dormancy ratio** | The single input to the backfill question. Could halve required capacity | ~1 day: 10,000 accounts, ping twice a week apart |
| Sustained accounts/hr on a real mobile address | Every capacity number rests on the configured 180 req/hr, which is a setting nobody has validated | 1 week, 5 modems |
| Wire-byte distribution across 100 accounts | Turns a point estimate into a planning range | ~2 hours |
| Crawlee runtime, anything at all | It has never been executed | ~1 hour |
| Real block rate at volume | Every rate in the deck's Sankey is an alarm threshold, not an observation | Requires the address pool |
