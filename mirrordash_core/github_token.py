# SPDX-License-Identifier: AGPL-3.0-only
"""The owner's GitHub token (Settings → Developer), sent with the mirror's requests to GitHub's API and nowhere else.

Without one, GitHub allows 60 requests an hour per public IP address, shared by everything on the home
network; with one 5000, the account's own. A token without permissions is enough: everything asked is public."""

import urllib.error
import urllib.request

from mirrordash_core.config import load_config

API_HOST = "https://api.github.com/"


def github_token() -> str:
    return load_config().get("github", {}).get("token", "")


def urlopen(request: urllib.request.Request, timeout: float):
    """urllib's urlopen, with the token on a request to GitHub's API. GitHub answers an expired or withdrawn
    token with 401, also for what is public: then it is asked again without, so the updates keep coming."""
    if request.full_url.startswith(API_HOST) and (token := github_token()):
        request.add_unredirected_header("Authorization", f"Bearer {token}")  # never follows a redirect elsewhere
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code != 401:
                raise
            request.remove_header("Authorization")
    return urllib.request.urlopen(request, timeout=timeout)
