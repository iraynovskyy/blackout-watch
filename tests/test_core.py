from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from blackout_watch.models import DaySchedule, Outage, Snapshot, evaluate
from blackout_watch.provider import ProviderError, parse_payload
from blackout_watch.storage import load_snapshot, save_snapshot

KYIV = ZoneInfo("Europe/Kyiv")


def at(hour, minute=0, day=17):
    return datetime(2026, 12, day, hour, minute, tzinfo=KYIV)


def sample():
    return DaySchedule(queue="1-1", date=date(2026, 12, 17), outages=(
        Outage(start=at(10), end=at(13, 30)),
    ))


@pytest.mark.parametrize("hour,minute,status,next_hour", [
    (9, 59, "on", 10), (10, 0, "off", 13), (13, 30, "on", None),
])
def test_half_open_intervals(hour, minute, status, next_hour):
    result = evaluate(sample(), at(hour, minute))
    assert result.status == status
    assert (result.next_transition_at.hour if result.next_transition_at else None) == next_hour


def test_missing_or_wrong_date_is_unknown():
    assert evaluate(None, at(12)).status == "unknown"
    assert evaluate(sample(), at(12, day=18)).status == "unknown"


def test_alias_and_host_timezone():
    day = sample()
    assert day.queue == "1.1"
    assert evaluate(day, datetime.fromisoformat("2026-12-17T08:00:00+00:00")).status == "off"


def test_invalid_interval_and_naive_time_rejected():
    with pytest.raises(ValidationError):
        Outage(start=at(13), end=at(10))
    with pytest.raises(ValidationError):
        Outage(start=datetime(2026, 12, 17, 10), end=at(13))


def payload(text):
    # Synthetic public-format example, not a captured API response.
    return {"hydra:member": [{"rawHtml": text}]}


HEADER = "<h2>Графік погодинних відключень на 17.12.2026</h2>"


def test_parse_midnight_and_empty_published_group():
    data = payload(HEADER + "<p>Група 1.1. Електроенергії немає з 21:00 до 24:00.</p>"
                   "<p>Група 1.2. Відключень не заплановано.</p>")
    result = parse_payload(data, at(12))
    assert result.day("1.1", date(2026, 12, 17)).outages[0].end == at(0, day=18)
    assert result.day("1.2", date(2026, 12, 17)).outages == ()
    assert result.day("1.1", date(2026, 12, 18)) is None


@pytest.mark.parametrize("text", [
    "Maintenance", HEADER + "Група 1.1. Очікуйте оновлення.",
    HEADER + "Група 1.1. Електроенергії немає з 25:00 до 26:00.",
    HEADER + "Група 1.1. Електроенергії немає з 10:00 до 13:00, з XX:YY до 20:00.",
])
def test_unrecognized_source_never_becomes_all_day_power(text):
    with pytest.raises(ProviderError):
        parse_payload(payload(text), at(12))


def test_conflicting_revisions_rejected():
    first = HEADER + "Група 1.1. Електроенергії немає з 10:00 до 13:00."
    second = HEADER + "Група 1.1. Електроенергії немає з 15:00 до 18:00."
    with pytest.raises(ProviderError):
        parse_payload([payload(first), payload(second)], at(12))


def test_cache_roundtrip_and_corruption(tmp_path):
    snapshot = Snapshot(days=(sample(),), fetched_at=at(9), source_url="https://poweron.loe.lviv.ua/")
    path = tmp_path / "cache.json"
    save_snapshot(path, snapshot)
    assert load_snapshot(path) == snapshot
    path.write_text("{broken", encoding="utf-8")
    assert load_snapshot(path) is None


def test_merge_overlapping_intervals():
    day = DaySchedule(queue="1.1", date=date(2026, 12, 17), outages=(
        Outage(start=at(10), end=at(12)), Outage(start=at(11), end=at(13)),
    ))
    assert len(day.outages) == 1
    assert evaluate(day, at(11, 30)).next_transition_at == at(13)


def test_incomplete_cache_cannot_become_an_outage_free_day(tmp_path):
    path = tmp_path / "cache.json"
    path.write_text('{"days":[{"queue":"1.1","date":"2026-12-17"}],'
                    '"fetched_at":"2026-12-17T09:00:00+02:00","source_url":"https://poweron.loe.lviv.ua/"}')
    assert load_snapshot(path) is None


def test_dated_unknown_revision_cannot_be_skipped():
    old = HEADER + "Група 1.1. Електроенергії немає з 10:00 до 13:00."
    unknown = HEADER + "Інформація станом на 15:00 17.12.2026. Очікуйте оновлення."
    with pytest.raises(ProviderError):
        parse_payload([payload(old), payload(unknown)], at(16))


def test_midnight_restoration_requires_tomorrow():
    day = DaySchedule(queue="1.1", date=date(2026, 12, 17), outages=(Outage(start=at(21), end=at(0, day=18)),))
    assert evaluate(day, at(22)).next_transition_at is None


def test_contiguous_outage_across_midnight():
    day = DaySchedule(queue="1.1", date=date(2026, 12, 17), outages=(Outage(start=at(21), end=at(0, day=18)),))
    tomorrow = DaySchedule(queue="1.1", date=date(2026, 12, 18), outages=(Outage(start=at(0, day=18), end=at(5, day=18)),))
    assert evaluate(day, at(22), tomorrow).next_transition_at == at(5, day=18)
    clear = DaySchedule(queue="1.1", date=date(2026, 12, 18), outages=())
    assert evaluate(day, at(22), clear).next_transition_at == at(0, day=18)
