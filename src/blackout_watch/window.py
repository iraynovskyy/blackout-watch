from datetime import datetime, time, timedelta
from math import atan2, degrees, hypot
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QAction, QColor, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QToolTip, QVBoxLayout, QWidget
from .models import KYIV, now_kyiv

MONTHS = ('січня', 'лютого', 'березня', 'квітня', 'травня', 'червня', 'липня', 'серпня', 'вересня', 'жовтня', 'листопада', 'грудня')

def date_label(day):
    return f'{day.day} {MONTHS[day.month - 1]}'

STYLE = '''
QWidget { background:#202124; color:#f3f4f5; font-family:'Segoe UI'; font-size:13px; }
QLabel#muted { color:#afb3bb; font-size:12px; }
QLabel#clock { font-size:48px; font-weight:500; color:#eba36c; }
QLabel#previewClock { font-size:15px; font-weight:600; color:#eba36c; }
QLabel#brand { font-size:15px; font-weight:600; }
QComboBox, QPushButton { background:#292b30; border:1px solid #41444b; border-radius:8px; padding:6px 10px; }
QComboBox QAbstractItemView { background:#292b30; selection-background-color:#55504a; }
QComboBox { min-width:46px; padding-right:22px; }
QComboBox::drop-down { border:0; width:22px; }
QComboBox:hover { border-color:#777a83; }
QPushButton#refresh { background:#3f352e; border-color:#786351; }
QPushButton#refresh:hover { background:#524236; }
QPushButton:disabled { color:#989aa2; }
QPushButton:hover { background:#3b3d43; }
QPushButton#chartMode:checked { color:#ffc497; background:#473329; border-color:#a6714b; }
QLabel#dayTotals { color:#d6d7da; background:#292b30; border-radius:6px; padding:4px 8px; }
QMenu { background:#292b30; border:1px solid #41444b; padding:6px; }
QMenu::item { padding:8px 16px; }
QMenu::item:selected { background:#41444b; }
QToolTip { background:#292b30; color:#f3f4f5; border:1px solid #555861; padding:6px; }
'''

class Timeline(QWidget):
    def __init__(self, compact=False):
        super().__init__()
        self.day = None
        self.compact = compact
        self.circular = False
        self.setFixedHeight(52 if compact else 84)
        self.setMouseTracking(True)
        self.setAccessibleName('Графік: 48 поділок по 30 хвилин')

    def slot_off(self, index):
        if not self.day:
            return None
        start = datetime.combine(self.day.date, time(), KYIV) + timedelta(minutes=index * 30)
        end = start + timedelta(minutes=30)
        return any(o.start < end and o.end > start for o in self.day.outages)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        now = now_kyiv()
        current = now if self.day and self.day.date == now.date() else None
        if self.circular:
            self.paint_circle(p, current)
            p.end()
            return
        width = self.width() - 12
        step = width / 48
        height = 19 if self.compact else 29
        top = 6 if self.compact else 25
        p.setPen(Qt.PenStyle.NoPen)
        for index in range(48):
            off = self.slot_off(index)
            p.setBrush(QColor('#eba36c' if off else '#41444b' if off is False else '#303238'))
            p.drawRoundedRect(QRectF(6 + index * step, top, max(1, step - 2), height), 2, 2)
        p.setPen(QColor('#afb3bb'))
        for hour in (0, 6, 12, 18, 24):
            x = max(0, min(self.width() - 28, 6 + hour / 24 * width - 14))
            p.drawText(QRectF(x, top + height + 6, 28, 20), Qt.AlignmentFlag.AlignCenter, f'{hour:02d}')
        if current:
            x = 6 + (now.hour * 60 + now.minute) / 1440 * width
            p.setPen(QPen(QColor('#f3f4f5'), 2))
            p.drawLine(int(x), top - 4, int(x), top + height + 4)
            if not self.compact:
                label_x = max(0, min(self.width() - 100, x - 50))
                p.setPen(QColor('#ffc497'))
                p.drawText(QRectF(label_x, 0, 100, 20), Qt.AlignmentFlag.AlignCenter, f'Зараз {now:%H:%M}')
        p.end()

    def set_circular(self, enabled):
        self.circular = enabled
        self.setFixedHeight(184 if enabled else 84)
        self.update()

    def paint_circle(self, painter, current):
        painter.translate(self.width() / 2, self.height() / 2)
        for index in range(48):
            painter.save()
            painter.rotate((index + 0.5) * 7.5)
            painter.setPen(Qt.PenStyle.NoPen)
            off = self.slot_off(index)
            painter.setBrush(QColor('#eba36c' if off else '#41444b' if off is False else '#303238'))
            painter.drawRoundedRect(QRectF(-3, -69, 6, 16), 2, 2)
            painter.restore()
        if current:
            painter.save()
            painter.rotate((current.hour * 60 + current.minute) / 4)
            painter.setPen(QPen(QColor('#202124'), 2))
            painter.setBrush(QColor('#ffc497'))
            painter.drawEllipse(QPointF(0, -62), 4, 4)
            painter.restore()
        painter.setPen(QColor('#afb3bb'))
        for x, y, label in ((-23, -92, '00:00'), (70, -10, '06:00'),
                            (-23, 72, '12:00'), (-116, -10, '18:00')):
            painter.drawText(QRectF(x, y, 46, 20), Qt.AlignmentFlag.AlignCenter, label)
        if current:
            painter.setPen(QColor('#ffc497'))
            painter.drawText(QRectF(-52, -10, 104, 20), Qt.AlignmentFlag.AlignCenter, f'Зараз {current:%H:%M}')

    def mouseMoveEvent(self, event):
        if self.circular:
            x = event.position().x() - self.width() / 2
            y = event.position().y() - self.height() / 2
            if not 49 <= hypot(x, y) <= 73:
                QToolTip.hideText()
                return
            index = int((degrees(atan2(x, -y)) % 360) / 7.5)
        else:
            index = max(0, min(47, int((event.position().x() - 6) / max(1, self.width() - 12) * 48)))
        start, end = index * 30, (index + 1) * 30
        label = {None: 'Немає даних', True: 'Відключення', False: 'Світло є'}[self.slot_off(index)]
        QToolTip.showText(event.globalPosition().toPoint(), f'{start // 60:02d}:{start % 60:02d}–{end // 60:02d}:{end % 60:02d} · {label}', self)

class Window(QWidget):
    refresh_requested = Signal()
    source_requested = Signal()
    quit_requested = Signal()

    def __init__(self):
        super().__init__()
        self.hide_on_close = False
        self.setWindowTitle('Blackout Watch')
        self.setFixedWidth(480)
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)
        top = QHBoxLayout()
        brand = QLabel('ϟ Blackout Watch')
        brand.setObjectName('brand')
        top.addWidget(brand)
        top.addStretch()
        top.addWidget(QLabel('Черга'))
        self.queue = QComboBox()
        self.queue.setAccessibleName('Черга відключень')
        top.addWidget(self.queue)
        self.refresh = QPushButton('Оновити')
        self.refresh.setObjectName('refresh')
        self.refresh.clicked.connect(self.refresh_requested.emit)
        top.addWidget(self.refresh)
        source = QPushButton('Source')
        source.setToolTip('Офіційний сайт Львівобленерго')
        source.clicked.connect(self.source_requested.emit)
        top.addWidget(source)
        self.demo = QAction('Демонстраційні дані', self)
        self.demo.setCheckable(True)
        layout.addLayout(top)
        self.banner = QLabel()
        self.banner.setObjectName('muted')
        self.banner.setWordWrap(True)
        layout.addWidget(self.banner)
        layout.addSpacing(6)
        self.action = QLabel('Наступне відключення через')
        self.action.setObjectName('muted')
        layout.addWidget(self.action)
        self.countdown = QLabel('—')
        self.countdown.setObjectName('clock')
        layout.addWidget(self.countdown)
        self.status = QLabel()
        self.status.setObjectName('muted')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addSpacing(12)
        self.today = QLabel()
        chart_header = QHBoxLayout()
        chart_header.addWidget(self.today)
        chart_header.addStretch()
        for title, circular in (('Шкала', False), ('Коло', True)):
            button = QPushButton(title)
            button.setObjectName('chartMode')
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setChecked(not circular)
            button.clicked.connect(lambda checked, mode=circular: self.set_chart_mode(mode))
            chart_header.addWidget(button)
        layout.addLayout(chart_header)
        self.timeline = Timeline()
        layout.addWidget(self.timeline)
        self.today_totals = QLabel()
        self.today_totals.setObjectName('dayTotals')
        layout.addWidget(self.today_totals, alignment=Qt.AlignmentFlag.AlignLeft)
        self.tomorrow = QLabel()
        layout.addWidget(self.tomorrow)
        self.tomorrow_timeline = Timeline()
        layout.addWidget(self.tomorrow_timeline)
        self.tomorrow_totals = QLabel()
        self.tomorrow_totals.setObjectName('dayTotals')
        layout.addWidget(self.tomorrow_totals, alignment=Qt.AlignmentFlag.AlignLeft)
        legend = QLabel('<span style="color:#eba36c">■</span> Відключення &nbsp; <span style="color:#afb3bb">■</span> Світло є · 30 хв / поділка')
        legend.setObjectName('muted')
        layout.addWidget(legend)
        self.freshness = QLabel()
        self.freshness.setObjectName('muted')
        layout.addWidget(self.freshness)
        self.resize(480, 400)

    def set_chart_mode(self, circular):
        self.timeline.set_circular(circular)
        self.tomorrow_timeline.set_circular(circular)
        self.adjustSize()

    @staticmethod
    def update_totals(label, day):
        label.setVisible(day is not None)
        if day is None:
            return
        start = datetime.combine(day.date, time(), KYIV)
        end = start + timedelta(days=1)
        off = sum(outage.end.timestamp() - outage.start.timestamp() for outage in day.outages)
        on = end.timestamp() - start.timestamp() - off

        def duration(seconds):
            hours, minutes = divmod(int(seconds) // 60, 60)
            return f'{hours} год {minutes:02d} хв'

        label.setText(f'Є світло {duration(on)}  ·  Без світла {duration(off)}')

    def render_days(self, snapshot, queue, today):
        self.today.setText(f'Сьогодні · {date_label(today)}')
        self.timeline.day = snapshot.day(queue, today) if snapshot else None
        self.update_totals(self.today_totals, self.timeline.day)
        self.timeline.update()
        next_date = today + timedelta(days=1)
        next_day = snapshot.day(queue, next_date) if snapshot else None
        self.tomorrow.setText(f'Завтра · {date_label(next_date)}')
        self.tomorrow_timeline.day = next_day
        self.update_totals(self.tomorrow_totals, next_day)
        self.tomorrow.setVisible(next_day is not None)
        self.tomorrow_timeline.setVisible(next_day is not None)
        self.tomorrow_timeline.update()

    def closeEvent(self, event):
        if self.hide_on_close:
            self.hide()
            event.ignore()
        else:
            self.quit_requested.emit()
            event.accept()

class TrayPreview(QWidget):
    queue_requested = Signal(str)

    def __init__(self):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setStyleSheet(STYLE)
        self.setFixedWidth(340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        self.heading = QLabel()
        header = QHBoxLayout()
        header.addWidget(self.heading)
        header.addStretch()
        self.queue_buttons = {}
        for queue in ('1-1', '5-1'):
            button = QPushButton(queue)
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setObjectName('previewQueue')
            button.setStyleSheet(
                'QPushButton#previewQueue:checked { color:#ffc497; background:#473329; '
                'border-color:#a6714b; font-weight:600; }'
            )
            button.clicked.connect(lambda checked, value=queue: self.queue_requested.emit(value))
            self.queue_buttons[queue] = button
            header.addWidget(button)
        layout.addLayout(header)
        self.detail = QLabel()
        self.detail.setTextFormat(Qt.TextFormat.RichText)
        self.detail.setWordWrap(True)
        self.timeline = Timeline(compact=True)
        self.tomorrow = QLabel()
        self.tomorrow_timeline = Timeline(compact=True)
        self.updated = QLabel()
        self.updated.setObjectName('muted')
        for widget in (self.detail, self.timeline, self.tomorrow, self.tomorrow_timeline, self.updated):
            layout.addWidget(widget)

    def set_queue(self, queue, prefix):
        self.heading.setText(f'{prefix}Черга')
        for value, button in self.queue_buttons.items():
            button.setChecked(value == queue)

    def set_days(self, today, tomorrow):
        self.timeline.day = today
        self.timeline.update()
        self.tomorrow_timeline.day = tomorrow
        self.tomorrow.setText(f'Завтра · {date_label(tomorrow.date)}' if tomorrow else '')
        self.tomorrow.setVisible(tomorrow is not None)
        self.tomorrow_timeline.setVisible(tomorrow is not None)
        self.tomorrow_timeline.update()
        self.adjustSize()

    def present(self, anchor, screen):
        self.adjustSize()
        bounds = screen.availableGeometry()
        x = min(max(bounds.left(), anchor.center().x() - self.width() // 2), bounds.right() - self.width() + 1)
        y = anchor.top() - self.height() - 8
        if y < bounds.top():
            y = anchor.bottom() + 8
        y = min(max(bounds.top(), y), bounds.bottom() - self.height() + 1)
        self.move(x, y)
        self.show()
