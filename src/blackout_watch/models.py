from datetime import date as Date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict, field_validator, model_validator

KYIV = ZoneInfo("Europe/Kyiv")


def now_kyiv() -> datetime:
    return datetime.now(KYIV)


class Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Outage(Model):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if self.end.timestamp() <= self.start.timestamp():
            raise ValueError("Outage end must follow its start")
        return self


class DaySchedule(Model):
    queue: str
    date: Date
    outages: tuple[Outage, ...]
    source_updated_at: AwareDatetime | None = None

    @field_validator("queue")
    @classmethod
    def normalize_queue(cls, value):
        import re
        value = value.strip().replace("-", ".")
        if not re.fullmatch(r"[1-9]\d*\.[1-9]\d*", value):
            raise ValueError("Expected a queue such as 1.1")
        return value

    @model_validator(mode="after")
    def validate_and_merge(self):
        lower = datetime.combine(self.date, time(), KYIV)
        upper = datetime.combine(self.date + timedelta(days=1), time(), KYIV)
        merged = []
        for interval in sorted(self.outages, key=lambda item: item.start.timestamp()):
            if interval.start.timestamp() < lower.timestamp() or interval.end.timestamp() > upper.timestamp():
                raise ValueError("Outage must belong to the schedule's Kyiv date")
            if merged and interval.start.timestamp() <= merged[-1].end.timestamp():
                merged[-1] = Outage(start=merged[-1].start,
                                    end=max(merged[-1].end, interval.end, key=lambda d: d.timestamp()))
            else:
                merged.append(interval)
        object.__setattr__(self, "outages", tuple(merged))
        return self


class Snapshot(Model):
    schema_version: Literal[1] = 1
    days: tuple[DaySchedule, ...]
    fetched_at: AwareDatetime
    source_url: str
    mode: Literal["live", "demo"] = "live"

    @model_validator(mode="after")
    def unique_days(self):
        keys = [(day.queue, day.date) for day in self.days]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate queue/date in snapshot")
        return self

    def day(self, queue: str, date: Date) -> DaySchedule | None:
        return next((d for d in self.days if d.queue == queue and d.date == date), None)

    @property
    def queues(self) -> list[str]:
        return sorted({d.queue for d in self.days}, key=lambda q: tuple(map(int, q.split("."))))


class ScheduleState(Model):
    status: Literal["on", "off", "unknown"]
    next_transition_at: AwareDatetime | None = None


def validate_revision(previous: Snapshot | None, candidate: Snapshot) -> None:
    if previous is None:
        return
    for day in candidate.days:
        old = previous.day(day.queue, day.date)
        if old is None or old.source_updated_at is None:
            continue
        if day.source_updated_at is None or day.source_updated_at < old.source_updated_at:
            raise ValueError("The source returned an older or unversioned schedule; keeping the previous data")
        if day.source_updated_at == old.source_updated_at and day.outages != old.outages:
            raise ValueError("The source returned conflicting schedules at the same revision")


def evaluate(day: DaySchedule | None, now: datetime, tomorrow: DaySchedule | None = None) -> ScheduleState:
    if now.tzinfo is None:
        raise ValueError("An aware time is required")
    if day is None or now.astimezone(KYIV).date() != day.date:
        return ScheduleState(status="unknown")
    for outage in day.outages:
        if now.timestamp() < outage.start.timestamp():
            return ScheduleState(status="on", next_transition_at=outage.start)
        if now.timestamp() < outage.end.timestamp():
            transition = outage.end
            if outage.end.astimezone(KYIV).date() != day.date:
                if tomorrow is None or tomorrow.queue != day.queue or tomorrow.date != day.date + timedelta(days=1):
                    transition = None
                elif tomorrow.outages and tomorrow.outages[0].start.timestamp() == outage.end.timestamp():
                    transition = tomorrow.outages[0].end
                    if transition.astimezone(KYIV).date() != tomorrow.date:
                        transition = None
            return ScheduleState(status="off", next_transition_at=transition)
    return ScheduleState(status="on")
