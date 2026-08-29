# app/Platforms/Instagram/InstagramFingerprint.py
"""Header profile paired with curl_cffi TLS impersonation.

Header rotation alone stopped working years ago — JA3/JA4 and the HTTP/2
SETTINGS frame are what actually classify you. curl_cffi replays Chrome's real
TLS stack; these headers only have to stay consistent with that story.

X_IG_APP_ID is the public web client id Instagram's own frontend sends.
"""

X_IG_APP_ID = "936619743392459"

IMPERSONATE_TARGET = "chrome"

_BASE_HEADERS: dict[str, str] = {
    "x-ig-app-id": X_IG_APP_ID,
    "accept": "*/*",
    "accept-language": "en-US,en;q=0.9",
    "sec-fetch-site": "same-site",
    "sec-fetch-mode": "cors",
    "sec-fetch-dest": "empty",
    "referer": "https://www.instagram.com/",
    "origin": "https://www.instagram.com",
}


def headers() -> dict[str, str]:
    return dict(_BASE_HEADERS)
