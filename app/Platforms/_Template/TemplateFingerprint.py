# app/Platforms/_Template/TemplateFingerprint.py
"""Header profile, paired with curl_cffi TLS impersonation.

Header rotation alone stopped working years ago. JA3/JA4 and the HTTP/2 SETTINGS
frame classify a client before a single header is read, and requests/httpx/
aiohttp all carry a Python-shaped signature. curl_cffi replays Chrome's real TLS
stack; these headers only have to stay consistent with that story.

Capture the real headers from browser devtools, then delete the ones that turn
out not to matter. Do not invent them.
"""

IMPERSONATE_TARGET = "chrome"

_BASE_HEADERS: dict[str, str] = {
    "accept": "*/*",
    "accept-language": "en-US,en;q=0.9",
    "sec-fetch-site": "same-site",
    "sec-fetch-mode": "cors",
    "sec-fetch-dest": "empty",
    # TODO: the platform's app-id / client-token header, if it has one.
    # Instagram needs x-ig-app-id and returns an empty body without it.
}


def headers() -> dict[str, str]:
    return dict(_BASE_HEADERS)
