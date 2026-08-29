# app/Platforms/Instagram/InstagramEndpoints.py
"""URL builders for Instagram's public JSON endpoints.

We never render HTML. The JSON payload is ~25-80KB against ~1MB for a rendered
page, and bandwidth is the dominant variable cost at volume. gallery-dl reaches
the same conclusion as a general rule: prefer a site's API over its markup
wherever one exists, because JSON shapes change far less often than DOM does.

Endpoint families, following instagrapi's naming discipline:

  web_*   public web surface, no authentication
  gql_*   GraphQL. Instagram has retired legacy query_hash values in favour of
          doc_id, so anything built on query_hash is already dead. doc_id values
          rotate and belong in config, never hardcoded in a call site.
"""

from urllib.parse import urlencode

WEB_BASE = "https://www.instagram.com"
API_BASE = "https://i.instagram.com"
GRAPHQL_URL = f"{WEB_BASE}/graphql/query"


def web_profile_info(handle: str) -> str:
    query = urlencode({"username": handle})
    return f"{API_BASE}/api/v1/users/web_profile_info/?{query}"


def web_user_info_by_id(platform_account_id: str) -> str:
    return f"{API_BASE}/api/v1/users/{platform_account_id}/info/"


def gql_query(doc_id: str, variables: str) -> str:
    """GraphQL by doc_id. Pass doc_id from config so a rotation is not a deploy."""
    return f"{GRAPHQL_URL}?{urlencode({'doc_id': doc_id, 'variables': variables})}"
