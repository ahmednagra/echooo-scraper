# Capacity and cost

What a million accounts a day actually costs, and the option that changes the answer.

Every figure traces to [MEASUREMENTS.md](MEASUREMENTS.md). Labels are load-bearing.

## Bandwidth

Base: 86 KB per capture `MEASURED`, ×1.4 for retries and failures `ESTIMATE`.

```
1,000,000 captures/day × 86 KB × 1.4  =  ~120 GB/day  =  ~3.6 TB/month
```

| Proxy tier | $/GB `ESTIMATE` | Monthly |
|---|---:|---:|
| Aggressive residential | $1.00 | ~$3,600 |
| Mid-market (Decodo, SOAX) | $2.00 | ~$7,200 |
| Enterprise (Bright Data, Oxylabs) | $3.30 | ~$11,900 |
| Self-hosted modem farm, 100 units | — | **~$700–1,200** |

## Build against buy

At 30M records/month, retail managed-scraping rates `ESTIMATE`:

| | Monthly |
|---|---:|
| Bright Data Scraper API, $1.50/1K list | ~$45,000 |
| Oxylabs, $1.60/1K list | ~$48,000 |
| Enterprise discount, 20–40% off list | ~$27,000–38,000 |
| **This system, self-hosted** | **~$6,000–19,000** all-in |

Build wins on marginal cost by roughly 3–5×, which is exactly why every vendor in that
table built their own. What the vendor price also buys is the anti-bot arms race — the
2–3 engineers who keep adapters alive as platforms change. That is a permanent
commitment, not a project with an end date.

**Keep one managed vendor wired in as failover.** When the stack breaks at 3am — and
Instagram breaks scrapers roughly every 3–6 months — you fail over instead of going
dark on paying customers.

## Address arithmetic

Using the deck's figures `UNVERIFIED`:

```
180 requests/hr/address (configured)  ÷  6 calls/account  =  30 accounts/hr/address
1,000,000/day ÷ 24h = 41,667 accounts/hr  ÷  30  =  ~1,389 addresses
```

The deck reports that at 1,700 addresses the net deliverable is **946,000/day — a 5%
shortfall**, not the 22% headroom an earlier version claimed. Both the arithmetic and
the correction are theirs, and both are right.

> **The 180 is configured, not measured.** Nobody has validated the sustained rate a
> real mobile address achieves against Instagram. Every number in this section rests on
> it. It is the second-most valuable thing to measure — see
> [MEASUREMENTS.md](MEASUREMENTS.md).

## The backfill problem

The deck states it plainly, and it is the most important slide in it:

> 400 million accounts at a million a day is **400 days of backfill using 100% of
> capacity, with nothing left for refresh.**

Two options were offered: quadruple the address budget, or cut the universe to 30–40
million. Both are painful. **There is a third.**

### Vary the depth, not only the universe

A full capture costs 6 calls and ~86 KB. A liveness check using
`users/{id}/info/` costs 1 call and ~0.5 KB `MEASURED`.

If a dormant account gets a liveness ping and only earns a full capture when the ping
shows something changed, the average collapses. With `d` = the dormant fraction:

```
average calls/account  =  6(1 − d) + 1(d)  =  6 − 5d
```

| Dormant share | Avg calls | Accounts/hr/address | Days to backfill 400M | Avg wire bytes |
|---:|---:|---:|---:|---:|
| 0% — today | 6.00 | 30 | 400 | 86 KB |
| 40% | 4.00 | 45 | 267 | 52 KB |
| **60%** | **3.00** | **60** | **200** | **35 KB** |
| 75% | 2.25 | 80 | 150 | 22 KB |

At 60% dormancy this is a **2× capacity gain and a 60% bandwidth cut, for zero
additional addresses.**

It does not on its own make 400 million work. Combined with a cut to 60–80 million it
produces a real refresh cycle — which is an SLA you can sell, and a materially better
outcome than either original option.

> **The dormancy ratio is an `ESTIMATE` and everything here depends on it.** It is
> invented for illustration. Measuring it is roughly one day of work: take 10,000
> accounts, ping them twice a week apart, count how many changed. A day against a
> question worth 200 days of capacity.

### Why this works at all

Only because of [Rule 1](ARCHITECTURE.md): the profile endpoint returns posts and video
timeline whether asked or not, so a full capture is expensive and indivisible. The
cheap endpoint is the *only* way to ask a smaller question — and it was found by
measuring endpoints rather than reading documentation.

## Scheduling is the largest unbuilt lever

`DESIGNED`. Not started, and it decides *which* million.

The cheapest request is the one never made. Tiered TTL by posting velocity and account
importance:

| Tier | Refresh | Depth |
|---|---|---|
| High-velocity, high-follower | Daily | Full capture |
| Active | Weekly | Full capture |
| Low-velocity | Weekly | Liveness ping; full only on change |
| Dormant | Monthly | Liveness ping; full only on change |

Tiers belong in the database, not in code — they will be tuned weekly and should never
need a deploy.

## Compute and storage

| Line | Monthly `ESTIMATE` |
|---|---:|
| Fetch workers — raw HTTP, ~35–50 req/s | $300–800 |
| Browser tier, <5% of traffic | $400–900 |
| Postgres — ~90 GB/month growth | $800–3,000 |
| Raw store — ~2.6 TB/month | $200–600 |

Fetch and parse workers scale independently: **parse workers never touch a proxy**, so
they run on the cheapest compute available. Collapsing them into one process means
paying egress-adjacent costs for CPU work.

Partition the Postgres time-series from day one and set a retention policy. At 30M
rows/month, unpartitioned history becomes the biggest operational problem by month six.

## Summary

| | Monthly `ESTIMATE` |
|---|---:|
| Egress — modem farm + residential overflow | $1,700–4,200 |
| Compute | $700–1,700 |
| Storage | $1,000–3,600 |
| **Infrastructure** | **~$3,400–9,500** |
| Engineering | 2–3 engineers, permanent |

Against ~$27,000–48,000/month to buy the same volume. The build case is strong — but it
is strong *because of* owned address infrastructure and measured endpoint selection,
not by avoiding either.
