# TikTok — read before writing any of this

**Status:** `DESIGNED` — scaffold only, shipped `disabled`. No code path works yet.

Expect this to be the hardest adapter in the set. Budget accordingly.

## Requests must be signed, and signing needs a JS runtime

TikTok signs web requests with **`X-Bogus`** and **`msToken`**, computed by
`window.byted_acrawler.frontierSign()` in page JavaScript. An unsigned request is
refused regardless of how good the TLS fingerprint is.

This is the one place in the plan where a browser is unavoidable — and it stays
narrow:

```
browser (Patchright)  ->  mint signature   ->  cache it
curl_cffi             ->  bulk requests using the cached signature
```

**Never route bulk collection through the browser.** One browser instance handles
~0.5–2 req/s at 300MB–1GB RAM; curl_cffi is limited only by the rate budget. Use
Patchright as the drop-in and nodriver as the escalation — plain Playwright is
last in the benchmark and its CDP leaks are exactly what gets detected.

`config/platforms.py` already sets `browser_engine: "patchright"` for this.

`sign()` on the adapter is where the cached signature is applied. That is what
the hook exists for — do not put it in `build_request()`, which must stay pure.

## Three independent rate-limit layers

TikTok's edge enforces three separate limits. Without rotating residential or
mobile addresses you trip at least one within minutes, and a single address doing
more than a few dozen requests/minute is throttled to captcha or empty results.

`requests_per_ip_per_hour: 240` in config is a **guess**, not a measurement.
Measure it on a real address before trusting any capacity number that uses it.

## The `msToken` is session state, not config

It is issued per identity and expires. It belongs in the `Session` cookie jar and
should be refreshed via `absorb()` when a response hands back a new one — that is
precisely what `absorb()` is for. Putting it in a config file guarantees every
worker shares one token and gets it invalidated together.

## Endpoints

```
api/user/detail/?uniqueId={handle}        profile — the main one
api/post/item_list/?secUid={secUid}       posts, needs secUid not the handle
```

`secUid` is an opaque per-user string returned by the profile call. It is **not**
the numeric id and not the handle. Posts cannot be fetched without first fetching
the profile, so a full capture is at minimum two sequential requests.

## Identity

```
@handle           the uniqueId — user-changeable
numeric id        stable
secUid            opaque, needed for post endpoints, obtained from the profile call
```

Store the numeric id as `platform_account_id`. Keep `secUid` alongside it — it is
required for the second request and re-fetching the profile just to get it doubles
the cost of every post capture.

## Legitimate alternative

TikTok has an official **Research API**. Approval-gated and scope-limited, but
unblocked and stable. Worth pricing against the engineering cost of the above
before committing — the signing scheme changes, and every change is an outage.
