from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from typing import Any

import app.providers.base as provider_base

# HTTP status codes that are worth retrying (server-side / transient errors).
# 4xx errors (auth, bad request) are NOT retried — they won't change on retry.
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}


def http_post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    *,
    timeout: int = 120,
    retries: int = 2,
    retry_delay_seconds: float = 1.2,
) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    last_error: Exception | None = None

    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json", **headers},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            # Read the body once, immediately — the stream can only be read once.
            detail = e.read().decode("utf-8", errors="replace")
            last_error = e
            if e.code not in _RETRYABLE_STATUS or attempt >= retries:
                raise provider_base.ProviderResponseError(
                    f"HTTP {e.code} from provider: {detail}"
                ) from e
            time.sleep(retry_delay_seconds * (attempt + 1))
        except (TimeoutError, ConnectionError, OSError) as e:
            # Network-level errors are always retryable.
            last_error = e
            if attempt >= retries:
                raise provider_base.ProviderResponseError(
                    f"Provider request failed (network): {e}"
                ) from e
            time.sleep(retry_delay_seconds * (attempt + 1))
        except Exception as e:
            # Unexpected errors — don't retry, fail fast.
            raise provider_base.ProviderResponseError(f"Provider request failed: {e}") from e

    raise provider_base.ProviderResponseError(f"Provider request failed after {retries} retries: {last_error}")
