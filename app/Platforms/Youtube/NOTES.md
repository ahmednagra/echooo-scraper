# YouTube — read before writing any of this

**Status:** `DESIGNED` — scaffold only, shipped `disabled`. No code path works yet.

## Do not scrape YouTube

This is the one platform in the plan where scraping is the wrong answer, and the
scaffold is deliberately misleading if you follow it literally.

**YouTube Data API v3** gives 10,000 quota units/day free *per Cloud project*.
`channels.list` costs 1 unit. That is **10,000 channels/day per project, free**,
with no blocking, no proxy, no fingerprinting, no anti-bot arms race, and no
adapter to keep alive as the DOM changes.

Multiple projects scale it linearly. If YouTube is any meaningful share of the
universe, this is free capacity that costs nothing but a service account.

## What that changes in the scaffold

| Template assumes | YouTube reality |
|---|---|
| Metered per IP | **Metered per Cloud project.** `egress_provider: "direct"` — a proxy is pointless and adds latency |
| Needs TLS impersonation | Needs an **API key**, not a fingerprint. Drop `YoutubeFingerprint.py` |
| `SessionPool` for cookies | No session. `session_pool_size: 1` |
| Classify on body shape | Classify on the API's own error envelope — `quotaExceeded`, `forbidden`, `notFound` |
| `CHALLENGE` outcome | Cannot happen. There is no checkpoint on an API key |

`config/platforms.py` already reflects this: `impersonate: None`,
`egress_provider: "direct"`, `requests_per_ip_per_hour: 10_000`.

## Quota is the real budget

`TokenBucket` currently budgets requests per address. For YouTube the scarce
resource is **quota units per project per day**, and different calls cost
different amounts:

```
channels.list       1 unit
playlistItems.list  1 unit
search.list       100 units   <-- avoid; burns 1% of a day's quota per call
```

`search.list` at 100 units means 100 searches exhausts a project. Resolve handles
through `channels.list?forUsername=` or `forHandle=` instead.

Budgeting this properly needs a per-project quota ledger, which does not exist.
Until it does, YouTube stays `disabled`.

## Identity

Four forms, all real, all needing different handling:

```
UC-prefixed channel id      UCX6OQ3DkcsbYNE6H8uQQuVA   canonical, stable
@handle                     @MrBeast                    stable-ish, user-changeable
/c/CustomName               legacy custom URL           may not resolve
/user/LegacyName            very old username URLs      often dead
```

Only the `UC…` id is stable. Everything else must resolve to one before storage —
`AccountRef.platform_account_id` should always be the `UC…` form.

## Open question

Whether to use the official API at all, or the same public-JSON approach as
Instagram. The API is free, stable and legitimate; it is also rate-limited in a
way that caps daily throughput per project, and it does not expose everything the
public pages do. **Decide before writing the adapter** — the two paths share
almost no code.
