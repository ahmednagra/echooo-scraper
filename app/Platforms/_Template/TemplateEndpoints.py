# app/Platforms/_Template/TemplateEndpoints.py
"""URL builders. One per mode.

FIND THE JSON BEFORE WRITING ANY OF THIS. Platforms serve their own front-end
from internal JSON endpoints; use those, never rendered HTML.

    rendered HTML   ~1 MB per profile     ESTIMATE
    internal JSON   86 KB per profile     MEASURED (Instagram web_profile_info)

Then look for a SECOND, CHEAPER endpoint that returns identity fields only.
Instagram's costs 0.5 KB against 86 KB - 157x less - and it is what makes
dormant-account liveness checks affordable. See docs/CAPACITY.md.

Name builders by surface: web_* for the public front-end, gql_* for GraphQL.
Keep rotating values (GraphQL doc_id, api keys) in config/, never inline, so a
rotation is a config change and not a deploy.
"""

from urllib.parse import urlencode

WEB_BASE = "https://www.example.com"  # TODO: real host
API_BASE = "https://api.example.com"  # TODO: real host


def web_profile(handle: str) -> str:
    """TODO: the full profile endpoint. Expensive, carries the metrics."""
    return f"{API_BASE}/v1/users/?{urlencode({'username': handle})}"


def identity_by_id(platform_account_id: str) -> str:
    """TODO: the cheap endpoint. Identity fields only, no metrics.

    If the platform has none, delete this and drop "identity" from
    build_request. Do not fake it by calling the expensive one.
    """
    return f"{API_BASE}/v1/users/{platform_account_id}/"
