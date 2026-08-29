# config/platforms.py
"""Per-platform tunables. Kept out of code so a rate change is a config change.

Egress budgets are deliberately conservative — Instagram's web_profile_info
cools down for 10-15 minutes after a handful of requests from one IP.

browser_engine records what to reach for when an endpoint genuinely needs JS.
The 2026 anti-detect benchmark (31 Cloudflare targets, three sweeps, single
residential IP) is unambiguous about the ordering:

    nodriver              28/31   drives system Chrome over raw CDP
    curl_cffi             26/31   HTTP only, no JS at all
    Patchright            25/31   Playwright with the CDP leaks patched
    Camoufox              25/31   Firefox fork, fingerprint patched at C++ level
    vanilla Playwright    24/31   baseline

curl_cffi beating both patched browsers is the load-bearing result: a 6.4MB
wheel matched a 130MB patched Chromium. Browsers are the fallback for JS-gated
endpoints, never the default. Where one is unavoidable, Patchright is the
drop-in and nodriver the escalation — plain Playwright is never the right answer.
"""

PLATFORM_CONFIG: dict[str, dict[str, object]] = {
    "instagram": {
        "state": "enabled",
        "requests_per_ip_per_hour": 60,
        "burst": 5,
        "impersonate": "chrome",
        "egress_provider": "residential",
        "session_pool_size": 8,
        "browser_engine": None,
        "parser_version": "v1",
    },
    "tiktok": {
        "state": "disabled",  # no adapter built yet
        "requests_per_ip_per_hour": 240,
        "burst": 10,
        "impersonate": "chrome",
        "egress_provider": "residential",
        "session_pool_size": 8,
        # TikTok signs requests with X-Bogus via window.byted_acrawler.frontierSign(),
        # so a JS runtime is required to mint signatures — but only to mint them.
        # Bulk collection still goes over curl_cffi with a signature from the pool.
        "browser_engine": "patchright",
        "parser_version": "v1",
    },
    "youtube": {
        "state": "disabled",  # no adapter built yet
        # Official Data API — quota-bound, not IP-bound. No proxy, no session pool.
        "requests_per_ip_per_hour": 10_000,
        "burst": 100,
        "impersonate": None,
        "egress_provider": "direct",
        "session_pool_size": 1,
        "browser_engine": None,
        "parser_version": "v1",
    },
}
