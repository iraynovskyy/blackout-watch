import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from blackout_watch.app import Controller
from blackout_watch.provider import demo_snapshot


@pytest.fixture(scope="module")
def qt():
    return QApplication.instance() or QApplication([])


def test_demo_selection_hide_and_cache_isolation(qt, tmp_path):
    controller = Controller(qt, tmp_path, demo=True, tray_enabled=False)
    controller.window.show()
    qt.processEvents()
    assert "ДЕМО" in controller.window.banner.text()
    assert [controller.window.queue.itemText(i) for i in range(controller.window.queue.count())] == ["1-1", "5-1"]
    controller.window.queue.setCurrentText("5-1")
    assert controller.selected_queue == "5.1"
    assert controller.window.timeline.day.queue == "5.1"
    assert controller.window.timeline.slot_off(12) is True
    assert controller.preview.timeline.day == controller.window.timeline.day
    assert not controller.window.timeline.circular
    controller.window.set_chart_mode(True)
    assert controller.window.timeline.circular
    assert controller.window.tomorrow_timeline.circular
    assert not controller.preview.timeline.circular
    assert "Є світло 18 год 00 хв" in controller.window.today_totals.text()
    controller.window.grab()
    controller.window.set_chart_mode(False)
    assert not controller.window.timeline.circular
    assert not (tmp_path / "cache.json").exists()
    controller.window.hide_on_close = True
    controller.window.close()
    qt.processEvents()
    assert not controller.window.isVisible()
    controller.shutdown()


def test_late_live_response_does_not_overwrite_demo(qt, tmp_path):
    controller = Controller(qt, tmp_path, demo=True, tray_enabled=False)
    before = controller.snapshot
    controller.received(0, demo_snapshot().model_copy(update={"mode": "live"}), "")
    assert controller.snapshot is before
    assert controller.snapshot.mode == "demo"
    controller.shutdown()


def test_live_failure_is_unknown_and_retains_cached_snapshot(qt, tmp_path):
    controller = Controller(qt, tmp_path, demo=False, tray_enabled=False, auto_refresh=False)
    controller.received(controller.generation, None, "Network unavailable")
    assert controller.snapshot is None
    assert "Немає" in controller.window.status.text()
    assert "Не вдалося" in controller.window.banner.text()
    saved = demo_snapshot().model_copy(update={"mode": "live"})
    controller.received(controller.generation, saved, "")
    controller.received(controller.generation, None, "Network unavailable")
    assert controller.snapshot is saved
    assert "Збережений" in controller.window.banner.text()
    controller.shutdown()


def test_quiet_card_countdown_and_slots(qt, tmp_path, monkeypatch):
    from datetime import datetime
    from blackout_watch.models import KYIV
    from blackout_watch import app, provider
    now = datetime(2026, 12, 17, 11, 45, tzinfo=KYIV)
    monkeypatch.setattr(app, 'now_kyiv', lambda: now)
    monkeypatch.setattr(provider, 'now_kyiv', lambda: now)
    controller = Controller(qt, tmp_path, demo=True, tray_enabled=False)
    controller.window.queue.setCurrentText('5-1')
    assert controller.window.action.text() == 'Наступне відключення через'
    assert controller.window.countdown.text() == '02:15:00'
    assert controller.window.timeline.slot_off(27) is False
    assert controller.window.timeline.slot_off(28) is True
    now = now.replace(hour=14, minute=0)
    controller.render()
    assert controller.window.action.text() == 'Відновлення через'
    assert controller.window.countdown.text() == '03:00:00'
    assert '03:00:00' in controller.preview.detail.text()
    controller.shutdown()


@pytest.mark.parametrize("revision", ["2026-12-17T08:00:00+02:00", "2026-12-17T14:00:00+02:00", None])
def test_older_conflicting_or_unversioned_response_preserves_cache(qt, tmp_path, revision):
    from datetime import date, datetime
    from blackout_watch.models import DaySchedule, Outage, Snapshot
    day = DaySchedule(queue="1.1", date=date(2026, 12, 17),
        source_updated_at="2026-12-17T14:00:00+02:00",
        outages=(Outage(start="2026-12-17T17:00:00+02:00", end="2026-12-17T20:00:00+02:00"),))
    previous = Snapshot(days=(day,), fetched_at="2026-12-17T14:01:00+02:00", source_url="https://poweron.loe.lviv.ua/")
    candidate = previous.model_copy(update={"days": (DaySchedule(queue="1.1", date=day.date, outages=(), source_updated_at=revision),)})
    controller = Controller(qt, tmp_path, tray_enabled=False, auto_refresh=False)
    controller.received(controller.generation, previous, "")
    controller.received(controller.generation, candidate, "")
    assert controller.snapshot == previous
    assert controller.error
    controller.shutdown()


def test_demo_does_not_change_live_preference(qt, tmp_path):
    from blackout_watch.storage import save_queue, load_queue
    save_queue(tmp_path / "settings.json", "1.1")
    controller = Controller(qt, tmp_path, demo=True, tray_enabled=False)
    controller.window.queue.setCurrentText("5-1")
    assert load_queue(tmp_path / "settings.json") == "1.1"
    controller.shutdown()
