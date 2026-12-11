"""GET JSON with retries for the hiccups free public APIs have now and then.

Open-Meteo in particular sometimes times out the TLS handshake, drops the connection,
answers 500, or sends an empty body. Each of those failed the whole daily run before.
Client errors (401, 404, ...) are not retried: trying again won't fix them.
"""

import json
import time

import httpx

DELAYS = (5, 20, 60)  # seconds to wait before each retry; 4 tries in all


def _transient(e: Exception) -> bool:
    if isinstance(e, httpx.HTTPStatusError):
        return e.response.status_code == 429 or e.response.status_code >= 500
    return isinstance(e, (httpx.TransportError, json.JSONDecodeError))


def get_json(url: str, *, params: dict, headers: dict | None = None, timeout: float = 60):
    for delay in (*DELAYS, None):
        try:
            r = httpx.get(url, params=params, headers=headers, timeout=timeout)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            if delay is None or not _transient(e):
                raise
            print(f"retrying in {delay}s after {type(e).__name__}: {e}", flush=True)
            time.sleep(delay)
