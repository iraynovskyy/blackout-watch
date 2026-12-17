"""Official schedule reader with a validated JSON mirror fallback."""
import logging
import re
import ssl
from datetime import datetime, time, timedelta
from html.parser import HTMLParser

import httpx

from .models import DaySchedule, KYIV, Outage, Snapshot, now_kyiv

SOURCE = "https://poweron.loe.lviv.ua/"
API = "https://api.loe.lviv.ua/api/menus?page=1&type=photo-grafic"
FALLBACK_SOURCE = "https://github.com/yaroslav2901/OE_OUTAGE_DATA"
FALLBACK_API = "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/Lvivoblenerho.json"
HEADER = re.compile(r"Графік\s+погодинних\s+(?:відключень|вимкнень)\s+на\s+(\d{2}\.\d{2}\.\d{4})", re.I)
GROUP = re.compile(r"(?:Група|Черга)\s+(\d+[.-]\d+)\s*[.:]?", re.I)
PERIOD = re.compile(r"з\s+(\d{1,2}:\d{2})\s+до\s+(\d{1,2}:\d{2})", re.I)


class ProviderError(ValueError):
    pass


class TextParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("p", "div", "br", "h1", "h2", "h3", "li"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip = max(0, self.skip - 1)
        if tag in ("p", "div", "h1", "h2", "h3", "li"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def _raw_blocks(payload):
    stack = [payload]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            if isinstance(item.get("rawHtml"), str):
                yield item["rawHtml"]
            stack.extend(v for k, v in item.items() if k != "rawHtml")
        elif isinstance(item, list):
            stack.extend(item)


def _instant(day, value):
    if value == "24:00":
        return datetime.combine(day + timedelta(days=1), time(), KYIV)
    return datetime.combine(day, datetime.strptime(value, "%H:%M").time(), KYIV)


def parse_payload(payload, fetched_at: datetime | None = None) -> Snapshot:
    found = {}
    try:
        for raw in _raw_blocks(payload):
            parser = TextParser()
            parser.feed(raw)
            text = re.sub(r"\s+", " ", "".join(parser.parts)).strip()
            headers = list(HEADER.finditer(text))
            for index, header in enumerate(headers):
                day = datetime.strptime(header[1], "%d.%m.%Y").date()
                end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
                section = text[header.end():end]
                updated = re.search(r"станом\s+на\s+(\d{2}:\d{2})\s+(\d{2}\.\d{2}\.\d{4})", section, re.I)
                publication = (datetime.strptime(updated[2] + " " + updated[1], "%d.%m.%Y %H:%M").replace(tzinfo=KYIV)
                               if updated else None)
                groups = list(GROUP.finditer(section))
                if not groups:
                    raise ProviderError("A dated schedule section has no recognized queue data")
                for number, group in enumerate(groups):
                    tail = groups[number + 1].start() if number + 1 < len(groups) else len(section)
                    description = section[group.end():tail].strip()
                    periods = PERIOD.findall(description)
                    if periods:
                        remainder = PERIOD.sub("", description)
                        remainder = re.sub(r"Електроенергії\s+немає|\bта\b|\bі\b", "", remainder, flags=re.I)
                        if remainder.strip(" .,;:—-\n"):
                            raise ProviderError("Unrecognized text alongside outage intervals")
                        outages = tuple(Outage(start=_instant(day, a), end=_instant(day, b)) for a, b in periods)
                    elif description.rstrip(". ").casefold() in {
                        "відключень не заплановано", "відключення не прогнозуються",
                        "електроенергія є", "відключень немає",
                    }:
                        outages = ()
                    else:
                        raise ProviderError("Unrecognized queue schedule")
                    parsed = DaySchedule(queue=group[1], date=day, outages=outages, source_updated_at=publication)
                    key = (parsed.queue, parsed.date)
                    if key in found and found[key] != parsed:
                        previous = found[key]
                        if not previous.source_updated_at or not parsed.source_updated_at:
                            raise ProviderError("Conflicting schedules without revision times")
                        if previous.source_updated_at == parsed.source_updated_at:
                            raise ProviderError("Conflicting schedules at the same revision")
                        if previous.source_updated_at > parsed.source_updated_at:
                            continue
                    found[key] = parsed
        if not found:
            raise ProviderError("No supported schedule text found in the response")
        return Snapshot(days=tuple(found.values()), fetched_at=fetched_at or now_kyiv(), source_url=SOURCE)
    except (ValueError, TypeError) as exc:
        raise ProviderError(str(exc)) from exc


def parse_fallback(payload, fetched_at: datetime | None = None) -> Snapshot:
    now = fetched_at or now_kyiv()
    try:
        if payload["regionId"] != "Lviv":
            raise ProviderError("Unexpected mirror region")
        fact = payload["fact"]
        updated = datetime.strptime(fact["update"], "%d.%m.%Y %H:%M").replace(tzinfo=KYIV)
        checked = datetime.fromisoformat(payload["lastUpdated"].replace("Z", "+00:00"))
        if checked.tzinfo is None or not -300 <= (now - checked).total_seconds() <= 3600:
            raise ProviderError("Mirror has not refreshed within the last hour")
        days = []
        for stamp, groups in fact["data"].items():
            day = datetime.fromtimestamp(int(stamp), KYIV).date()
            for group, slots in groups.items():
                if not re.fullmatch(r"GPV[1-6]\.[12]", group):
                    raise ProviderError("Unrecognized mirror queue")
                if set(slots) != {str(hour) for hour in range(1, 25)}:
                    raise ProviderError("Incomplete mirror day")
                outages = []
                midnight = datetime.combine(day, time(), KYIV)
                for hour, status in slots.items():
                    if status not in {"yes", "no", "first", "second"}:
                        raise ProviderError("Unknown or uncertain mirror slot")
                    if status == "yes":
                        continue
                    start = midnight + timedelta(hours=int(hour) - 1)
                    end = start + timedelta(hours=1)
                    if status == "first":
                        end -= timedelta(minutes=30)
                    elif status == "second":
                        start += timedelta(minutes=30)
                    outages.append(Outage(start=start, end=end))
                days.append(DaySchedule(queue=group[3:], date=day, outages=tuple(outages),
                                        source_updated_at=updated))
        if not days:
            raise ProviderError("No mirror schedules found")
        return Snapshot(days=tuple(days), fetched_at=now, source_url=FALLBACK_SOURCE)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError) as exc:
        raise ProviderError(f"Invalid mirror schedule: {exc}") from exc


def _fetch_json(url):
    try:
        # Use the operating system's trusted CA store, including Windows certificates.
        with httpx.Client(timeout=10, verify=ssl.create_default_context()) as client:
            with client.stream("GET", url, headers={"Accept": "application/json"}) as response:
                response.raise_for_status()
                data = bytearray()
                for chunk in response.iter_bytes():
                    data.extend(chunk)
                    if len(data) > 16 * 1024 * 1024:
                        raise ProviderError("Schedule response exceeds 16 MiB")
        import json
        return json.loads(data)
    except (httpx.HTTPError, ValueError, OSError) as exc:
        raise ProviderError(f"Could not fetch schedule: {exc}") from exc


def fetch_snapshot() -> Snapshot:
    errors = []
    for url, parser in ((API, parse_payload), (FALLBACK_API, parse_fallback)):
        try:
            snapshot = parser(_fetch_json(url))
            today = now_kyiv().date()
            queues = {day.queue for day in snapshot.days if day.date == today}
            if queues != {f"{group}.{part}" for group in range(1, 7) for part in (1, 2)}:
                raise ProviderError("Source has no complete schedule for today")
            return snapshot
        except ProviderError as exc:
            logging.warning("Schedule source %s failed: %s", url, exc)
            errors.append(str(exc))
    raise ProviderError("Official and backup sources failed: " + "; ".join(errors))


def demo_snapshot() -> Snapshot:
    now = now_kyiv()
    days = []
    for offset in (0, 1):
        day = now.date() + timedelta(days=offset)
        schedules = ({"1.1": ((10, 13.5), (17, 20)), "5.1": ((6, 9), (14, 17))}
                     if offset == 0 else
                     {"1.1": ((2, 5), (16, 19)), "5.1": ((1, 4), (11.5, 14.5), (20, 22))})
        for queue, periods in schedules.items():
            intervals = []
            for start, end in periods:
                intervals.append(Outage(
                    start=datetime.combine(day, time(int(start), int(start % 1 * 60)), KYIV),
                    end=datetime.combine(day, time(int(end), int(end % 1 * 60)), KYIV),
                ))
            days.append(DaySchedule(queue=queue, date=day, outages=tuple(intervals)))
    return Snapshot(days=tuple(days), fetched_at=now, source_url=SOURCE, mode="demo")
