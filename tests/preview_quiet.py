"""Render a deterministic demo for manual layout inspection."""
import os
import sys
from pathlib import Path
from datetime import datetime
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from blackout_watch import app, provider
from blackout_watch.models import KYIV

qt = QApplication([])
QFontDatabase.addApplicationFont('C:/Windows/Fonts/segoeui.ttf')
now = datetime(2026, 12, 17, 11, 45, tzinfo=KYIV)
from blackout_watch import window
app.now_kyiv = provider.now_kyiv = window.now_kyiv = lambda: now
controller = app.Controller(qt, Path('.preview-settings'), demo=True, tray_enabled=False)
controller.window.queue.setCurrentText('5-1')
controller.window.show()
controller.preview.show()
qt.processEvents()
controller.window.grab().save('blackout-window-scale.png')
controller.preview.grab().save('blackout-tray-queue-selector.png')
controller.window.set_chart_mode(True)
for button in controller.window.findChildren(window.QPushButton, 'chartMode'):
    if button.text() == 'Коло':
        button.setChecked(True)
qt.processEvents()
controller.window.grab().save('blackout-window-circle.png')
controller.shutdown()
