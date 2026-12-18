import argparse
import logging
import time
from datetime import timedelta
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRunnable, QThreadPool, QTimer, QUrl, QStandardPaths, QLockFile, Signal, Slot
from PySide6.QtGui import QColor, QCursor, QDesktopServices, QIcon, QPainter, QPen, QPixmap, QPolygon
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from .models import KYIV, evaluate, now_kyiv, validate_revision
from .provider import SOURCE, FALLBACK_SOURCE, demo_snapshot, fetch_snapshot
from .storage import load_queue, load_snapshot, save_queue, save_snapshot
from .window import Window, TrayPreview, date_label


def make_icon(color, crossed=False):
    image = QPixmap(32, 32)
    image.fill(QColor("transparent"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QColor(color))
    painter.setPen(QColor(color))
    painter.drawPolygon(QPolygon([
        QPoint(19, 2), QPoint(5, 18), QPoint(13, 18),
        QPoint(10, 30), QPoint(26, 12), QPoint(17, 12),
    ]))
    if crossed:
        painter.setPen(QPen(QColor("#202124"), 6))
        painter.drawLine(5, 5, 27, 27)
        painter.setPen(QPen(QColor("#d7dce2"), 3))
        painter.drawLine(5, 5, 27, 27)
    painter.end()
    return QIcon(image)


class Result(QObject):
    ready = Signal(int, object, str)


class Fetch(QRunnable):
    def __init__(self, generation):
        super().__init__()
        self.generation = generation
        self.result = Result()

    def run(self):
        try:
            snapshot = fetch_snapshot()
            self.result.ready.emit(self.generation, snapshot, "")
        except Exception as exc:
            logging.exception("Schedule refresh failed")
            self.result.ready.emit(self.generation, None, str(exc))


class Controller(QObject):
    def __init__(self, qt, data_dir, demo=False, tray_enabled=True, auto_refresh=True):
        super().__init__()
        self.qt = qt
        self.data_dir = Path(data_dir)
        self.demo_mode = demo
        self.auto_refresh = auto_refresh
        self.generation = 1
        self.workers = {}
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.snapshot = demo_snapshot() if demo else load_snapshot(self.data_dir / "cache.json")
        self.cached = bool(self.snapshot and not demo)
        self.error = ""
        self.failures = 0
        self.next_refresh = time.monotonic() + 300
        self.last_tick = time.time()
        self.last_date = now_kyiv().date()
        self.selected_queue = load_queue(self.data_dir / "settings.json")
        self.window = Window()
        self.preview = TrayPreview()
        self.hover_timer = QTimer(self)
        self.hover_timer.timeout.connect(self.check_tray_hover)
        self.window.demo.setChecked(demo)
        self.window.demo.toggled.connect(self.change_mode)
        self.window.queue.currentTextChanged.connect(self.select_queue)
        self.preview.queue_requested.connect(self.window.queue.setCurrentText)
        self.window.refresh_requested.connect(self.refresh)
        self.window.source_requested.connect(lambda: QDesktopServices.openUrl(QUrl(SOURCE)))
        self.window.quit_requested.connect(qt.quit)
        self.tray = None
        self.icons = {
            "on": make_icon("#ffd166"),
            "soon": make_icon("#ff943d"),
            "imminent": make_icon("#ff4747"),
            "off": make_icon("#aab2bd", crossed=True),
            "unknown": make_icon("#8391a8"),
        }
        self.window.setWindowIcon(self.icons["unknown"])
        if tray_enabled and QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(self.icons["unknown"], self)
            menu = QMenu(self.window)
            menu.addAction("Показати графік", self.show)
            menu.addAction("Оновити", self.refresh)
            menu.addAction(self.window.demo)
            backup = menu.addMenu("Про резервні дані")
            backup.addAction("OE_OUTAGE_DATA", lambda: QDesktopServices.openUrl(QUrl(FALLBACK_SOURCE)))
            backup.addAction("Повідомити про помилку", lambda: QDesktopServices.openUrl(QUrl("https://t.me/OUTAGE_CHAT")))
            menu.addSeparator()
            menu.addAction("Вийти", qt.quit)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(self.activate)
            self.tray.show()
            self.window.hide_on_close = True
            self.hover_timer.start(250)
        self.sync_queues()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)
        self.render()
        if auto_refresh and not demo:
            QTimer.singleShot(0, self.refresh)

    def sync_queues(self):
        queues = ("1.1", "5.1")
        if self.selected_queue not in queues:
            self.selected_queue = queues[0]
        self.window.queue.blockSignals(True)
        self.window.queue.clear()
        for queue in queues:
            self.window.queue.addItem(queue.replace(".", "-"), queue)
        self.window.queue.setCurrentIndex(self.window.queue.findData(self.selected_queue))
        self.window.queue.blockSignals(False)

    def select_queue(self, queue):
        queue = queue.replace("-", ".")
        self.selected_queue = queue
        try:
            if not self.demo_mode:
                save_queue(self.data_dir / "settings.json", queue)
        except OSError:
            logging.exception("Could not save selected queue")
            self.error = "Could not save your queue preference"
        self.render()

    def show(self):
        self.preview.hide()
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()

    def check_tray_hover(self):
        if not self.tray or self.tray.contextMenu().isVisible():
            self.preview.hide()
            return
        position = QCursor.pos()
        anchor = self.tray.geometry()
        if not anchor.isEmpty() and anchor.contains(position):
            screen = self.qt.screenAt(position) or self.qt.primaryScreen()
            self.preview.present(anchor, screen)
        elif not self.preview.geometry().adjusted(-8, -8, 8, 8).contains(position):
            self.preview.hide()

    def activate(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger, QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show()

    def change_mode(self, demo):
        self.generation += 1
        self.demo_mode = demo
        if not demo:
            self.selected_queue = load_queue(self.data_dir / "settings.json")
        self.snapshot = demo_snapshot() if demo else load_snapshot(self.data_dir / "cache.json")
        self.cached = bool(self.snapshot and not demo)
        self.error = ""
        self.failures = 0
        self.sync_queues()
        self.render()
        if not demo:
            self.refresh()

    def refresh(self):
        if self.demo_mode:
            self.snapshot = demo_snapshot()
            self.sync_queues()
            self.render()
            return
        if self.workers:
            return
        worker = Fetch(self.generation)
        worker.result.ready.connect(self.received)
        self.workers[self.generation] = worker
        self.window.refresh.setEnabled(False)
        self.window.banner.setText("Оновлюємо графік…")
        self.window.banner.show()
        self.pool.start(worker)

    @Slot(int, object, str)
    def received(self, generation, snapshot, error):
        self.workers.pop(generation, None)
        self.window.refresh.setEnabled(True)
        if generation != self.generation or self.demo_mode:
            if not self.demo_mode and self.auto_refresh:
                self.refresh()
            return
        if snapshot is not None:
            try:
                validate_revision(self.snapshot, snapshot)
            except ValueError as exc:
                snapshot, error = None, str(exc)
        self.error = error
        if snapshot is not None:
            self.snapshot = snapshot
            self.cached = False
            self.failures = 0
            try:
                save_snapshot(self.data_dir / "cache.json", snapshot)
            except OSError:
                logging.exception("Could not write schedule cache")
                self.error = "Schedule loaded, but offline cache could not be saved"
        else:
            self.cached = self.snapshot is not None
            self.failures = min(self.failures + 1, 3)
        self.next_refresh = time.monotonic() + min(300 * 2 ** self.failures, 1800)
        self.sync_queues()
        self.render()

    def tick(self):
        now = now_kyiv()
        elapsed = time.time() - self.last_tick
        resumed = elapsed > 30 or elapsed < 0
        date_changed = now.date() != self.last_date
        self.last_tick = time.time()
        self.last_date = now.date()
        if self.demo_mode and date_changed:
            self.snapshot = demo_snapshot()
        if self.auto_refresh and not self.demo_mode and (resumed or date_changed or time.monotonic() >= self.next_refresh):
            self.refresh()
        self.render()

    def render(self):
        now = now_kyiv()
        snapshot = self.snapshot
        day = snapshot.day(self.selected_queue, now.date()) if snapshot else None
        tomorrow = snapshot.day(self.selected_queue, now.date() + timedelta(days=1)) if snapshot else None
        state = evaluate(day, now, tomorrow)
        age = now.timestamp() - snapshot.fetched_at.timestamp() if snapshot else 0
        stale = bool(snapshot and (age > 600 or age < -60))
        uncertain = self.cached or stale
        labels = {"on": "Світло є · за графіком", "off": "Відключення · за графіком", "unknown": "Немає актуального графіка"}
        self.window.status.setText(labels[state.status])
        transition = state.next_transition_at
        if transition is None and state.status == "on" and tomorrow and tomorrow.outages:
            transition = tomorrow.outages[0].start
        if transition:
            seconds = max(0, int(transition.timestamp() - now.timestamp()))
            h, remainder = divmod(seconds, 3600)
            m, s = divmod(remainder, 60)
            self.window.action.setText("Відновлення через" if state.status == "off" else "Наступне відключення через")
            self.window.countdown.setText(f"{h:02}:{m:02}:{s:02}")
            self.window.status.setText(f"О {transition.astimezone(KYIV):%H:%M} · {labels[state.status]}")
        else:
            if state.status == "off":
                message = "Час відновлення поки невідомий"
            else:
                message = "Сьогодні більше відключень не заплановано" if day else "Немає актуального графіка"
            self.window.action.setText(message)
            self.window.countdown.setText("—")
        if self.demo_mode:
            banner = "ДЕМО · приклад, не реальний графік"
        elif self.workers:
            banner = "Оновлюємо графік…"
        elif uncertain:
            banner = "Збережений графік · актуальність не підтверджена"
        elif self.error:
            banner = "Не вдалося оновити дані"
        else:
            banner = "" if snapshot else "Очікуємо графік"
        self.window.banner.setText(banner)
        self.window.banner.setVisible(bool(banner))
        self.window.banner.setToolTip(self.error)
        updated = day.source_updated_at.astimezone(KYIV) if day and day.source_updated_at else None
        self.window.freshness.setText(f"Оновлено {date_label(updated)} о {updated:%H:%M}" if updated else "Час оновлення джерела невідомий")
        self.window.freshness.setToolTip(f"Перевірено о {snapshot.fetched_at.astimezone(KYIV):%H:%M} · Київський час" if snapshot else "")
        self.window.render_days(snapshot, self.selected_queue, now.date())
        prefix = "ДЕМО · " if self.demo_mode else "Збережені дані · " if uncertain else ""
        self.preview.set_queue(self.selected_queue.replace(".", "-"), prefix)
        self.preview.detail.setText(
            f'{self.window.action.text()} <span style="color:#eba36c; font-weight:600">'
            f'{self.window.countdown.text()}</span>'
        )
        self.preview.set_days(day, tomorrow)
        self.preview.updated.setText(self.window.freshness.text())
        if self.tray:
            status = state.status
            if status == "on" and transition:
                remaining = transition.timestamp() - now.timestamp()
                if remaining <= 15 * 60:
                    status = "imminent"
                elif remaining <= 60 * 60:
                    status = "soon"
            self.tray.setIcon(self.icons[status])
            self.tray.setToolTip("")

    def shutdown(self):
        self.timer.stop()
        self.hover_timer.stop()
        self.preview.hide()
        if self.tray:
            self.tray.hide()
        self.pool.waitForDone()
        self.window.hide()


def main():
    args = argparse.ArgumentParser(description="Lviv outage schedules in the system tray")
    args.add_argument("--demo", action="store_true", help="Use clearly labeled sample data without network requests")
    args.add_argument("--tray", action="store_true", help="Start with the window hidden when the tray is available")
    args = args.parse_args()
    qt = QApplication([])
    qt.setApplicationName("BlackoutWatch")
    qt.setOrganizationName("BlackoutWatch")
    qt.setQuitOnLastWindowClosed(False)
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=folder / "app.log", level=logging.WARNING, encoding="utf-8")
    lock = QLockFile(str(folder / "instance.lock"))
    if not lock.tryLock(0):
        QMessageBox.information(None, "Blackout Watch", "Додаток уже працює. Відкрийте його через блискавку біля годинника.")
        return 0
    controller = Controller(qt, folder, demo=args.demo)
    qt.aboutToQuit.connect(controller.shutdown)
    if not args.tray or controller.tray is None:
        controller.show()
    code = qt.exec()
    lock.unlock()
    return code
