from datetime import timedelta

import pytest

from blackout_watch import provider
from test_core import at


def mirror():
    slots = {str(hour): "yes" for hour in range(1, 25)}
    slots.update({"11": "second", "12": "no", "13": "first", "24": "no"})
    return {"regionId": "Lviv", "lastUpdated": at(12).isoformat(), "fact": {
        "update": "17.12.2026 11:55",
        "data": {str(int(at(0).timestamp())): {
            f"GPV{group}.{part}": slots.copy() for group in range(1, 7) for part in (1, 2)
        }},
    }}


def test_half_hours_and_midnight():
    result = provider.parse_fallback(mirror(), at(12))
    day = result.day("1.1", at(12).date())
    assert [(x.start, x.end) for x in day.outages] == [(at(10, 30), at(12, 30)), (at(23), at(0, day=18))]
    assert day.source_updated_at == at(11, 55)


@pytest.mark.parametrize("status", ["maybe", "unknown", None])
def test_uncertain_slots_rejected(status):
    data = mirror()
    next(iter(data["fact"]["data"].values()))["GPV1.1"]["1"] = status
    with pytest.raises(provider.ProviderError):
        provider.parse_fallback(data, at(12))


def test_incomplete_and_stale_mirror_rejected():
    data = mirror()
    next(iter(data["fact"]["data"].values()))["GPV1.1"].pop("1")
    with pytest.raises(provider.ProviderError):
        provider.parse_fallback(data, at(12))
    with pytest.raises(provider.ProviderError):
        provider.parse_fallback(mirror(), at(14))


@pytest.mark.parametrize("failure", ["network", "old", "partial"])
def test_fallback_on_failure_or_missing_today(monkeypatch, failure):
    monkeypatch.setattr(provider, "now_kyiv", lambda: at(12))
    calls = []
    def fetch(url):
        calls.append(url)
        if url == provider.API and failure == "network":
            raise provider.ProviderError("Network failure")
        return mirror()
    def official(data):
        snapshot = provider.parse_fallback(data, at(12))
        if failure == "old":
            return snapshot.model_copy(update={"days": tuple(
                day.model_copy(update={"date": day.date - timedelta(days=1)}) for day in snapshot.days)})
        return snapshot.model_copy(update={"days": snapshot.days[:1]})
    monkeypatch.setattr(provider, "_fetch_json", fetch)
    monkeypatch.setattr(provider, "parse_payload", official)
    assert provider.fetch_snapshot().source_url == provider.FALLBACK_SOURCE
    assert calls == [provider.API, provider.FALLBACK_API]


def test_primary_success_does_not_request_backup(monkeypatch):
    monkeypatch.setattr(provider, "now_kyiv", lambda: at(12))
    calls = []
    monkeypatch.setattr(provider, "_fetch_json", lambda url: calls.append(url) or mirror())
    monkeypatch.setattr(provider, "parse_payload", lambda data: provider.parse_fallback(data, at(12)))
    provider.fetch_snapshot()
    assert calls == [provider.API]


def test_both_sources_fail(monkeypatch):
    monkeypatch.setattr(provider, "_fetch_json", lambda url: {})
    with pytest.raises(provider.ProviderError, match="Official and backup"):
        provider.fetch_snapshot()
