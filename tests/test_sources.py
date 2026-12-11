import httpx
import pytest

from gridwatch import aeso, fetch, weather


def _fake_get(payload, seen):
    def get(url, params=None, headers=None, timeout=None):
        seen.update(url=url, params=params, headers=headers)
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))
    return get


def test_pool_price_sends_key_and_unwraps(monkeypatch):
    seen = {}
    rec = {"begin_datetime_utc": "2024-01-01 07:00", "pool_price": "45.67"}
    monkeypatch.setenv("AESO_API_KEY", "k")
    monkeypatch.setattr(httpx, "get", _fake_get({"return": {"Pool Price Report": [rec]}}, seen))
    assert aeso.pool_price("2024-01-01", "2024-01-02") == [rec]
    assert seen["headers"] == {"API-KEY": "k"}
    assert seen["params"] == {"startDate": "2024-01-01", "endDate": "2024-01-02"}


def test_aeso_http_error_raises(monkeypatch):
    monkeypatch.setenv("AESO_API_KEY", "bad")
    monkeypatch.setattr(httpx, "get", lambda url, **kw: httpx.Response(
        401, request=httpx.Request("GET", url)))
    with pytest.raises(httpx.HTTPStatusError):
        aeso.internal_load("2024-01-01", "2024-01-02")


def test_weather_history_uses_city_coords(monkeypatch):
    seen = {}
    monkeypatch.setattr(httpx, "get", _fake_get({"hourly": {"time": ["2024-01-01T00:00"]}}, seen))
    assert weather.history("calgary", "2024-01-01", "2024-01-01") == {"time": ["2024-01-01T00:00"]}
    assert (seen["params"]["latitude"], seen["params"]["longitude"]) == weather.CITIES["calgary"]


def _flaky_get(failures, calls):
    """httpx.get that raises or returns each item of `failures` in turn, then succeeds."""
    def get(url, params=None, headers=None, timeout=None):
        calls.append(url)
        req = httpx.Request("GET", url)
        if len(calls) <= len(failures):
            f = failures[len(calls) - 1]
            if isinstance(f, Exception):
                raise f
            return httpx.Response(f, content=b"", request=req)
        return httpx.Response(200, json={"hourly": {"time": ["t"]}}, request=req)
    return get


def test_weather_retries_timeouts_500s_and_empty_bodies(monkeypatch):
    # The daily run used to fail on any one of these from Open-Meteo.
    calls, waits = [], []
    monkeypatch.setattr(fetch.time, "sleep", waits.append)
    monkeypatch.setattr(httpx, "get", _flaky_get(
        [httpx.ConnectTimeout("handshake timed out"), 500, 200], calls))
    assert weather.history("edmonton", "2024-01-01", "2024-01-01") == {"time": ["t"]}
    assert len(calls) == 4 and waits == list(fetch.DELAYS)


def test_weather_gives_up_after_the_last_retry(monkeypatch):
    calls = []
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    monkeypatch.setattr(httpx, "get", _flaky_get([503] * 10, calls))
    with pytest.raises(httpx.HTTPStatusError):
        weather.history("edmonton", "2024-01-01", "2024-01-01")
    assert len(calls) == len(fetch.DELAYS) + 1


def test_client_errors_are_not_retried(monkeypatch):
    calls = []
    monkeypatch.setenv("AESO_API_KEY", "bad")
    monkeypatch.setattr(fetch.time, "sleep", lambda s: None)
    monkeypatch.setattr(httpx, "get", _flaky_get([401] * 10, calls))
    with pytest.raises(httpx.HTTPStatusError):
        aeso.internal_load("2024-01-01", "2024-01-02")
    assert len(calls) == 1


@pytest.mark.live
def test_live_pool_price():
    rows = aeso.pool_price("2024-01-01", "2024-01-01")
    assert len(rows) == 24 and {"begin_datetime_utc", "pool_price"} <= rows[0].keys()
