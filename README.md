# Blackout Watch

The main window and tray preview show today's schedule and a second row for tomorrow when published. The countdown includes the next day's first outage when today's schedule has no further outages.

## Quiet card interface

![Default segmented scale with current time and daily totals](blackout-window-scale.png)

![Circular view with the same half-hour segments and daily totals](blackout-window-circle.png)

![Tray preview with queue buttons, an orange countdown, and two daily schedules](blackout-tray-queue-selector.png)

Click either queue in the tray preview to switch schedules. The active queue is highlighted in orange.

Screenshots use demo data.

`Start.cmd` opens the compact Ukrainian-language window. Select queue **1-1** or **5-1** in the header. The 48 half-hour ticks show today's schedule, and hovering a tick reveals its time and status. The timer shows the next outage or restoration time. The footer displays the source publication time when available. Use **Оновити** to refresh or **Source** to open the official site. Demo mode and Quit are available in the tray menu.

Hovering the tray icon requests a compact schedule preview without activating the main window. Preview positioning uses the screen containing the icon. Actual Windows tray/overflow hover behavior still needs a native desktop check; automated coverage and offscreen layout inspection do not verify that OS interaction. Keep the icon visible beside the clock for convenient access. The `--tray` CLI option remains available for hidden startup.

Validation after the redesign: 36 tests passed; main-window and preview layouts were rendered and inspected with Segoe UI loaded explicitly for the offscreen renderer.

A small Windows tray application for Lviv outage schedules. Python + **Pydantic** define and validate the data; PySide6 supplies the window and tray icon.

## Run now

If this checkout already has a prepared `.venv`, use the launchers below. After cloning from GitHub, complete the setup section first.

- Double-click **Start Demo.cmd** to try the interface without internet. Every screen is labeled **DEMO**; the sample times are not a real schedule.
- Double-click **Start.cmd** to open the window and fetch the Lviv-region schedule.
- Close the window to hide it in the tray. Click the lightning icon to reopen it. If the icon is hidden, open the **^** overflow area. Right-click the icon and choose **Вийти** to quit. Without a tray, closing the window exits.
- A second launch displays a reminder to open the existing tray instance.

From PowerShell in this folder:

```powershell
.\.venv\Scripts\python.exe run.py --demo
# Request live data instead:
.\.venv\Scripts\python.exe run.py
# Start hidden in the tray:
.\.venv\Scripts\python.exe run.py --tray
```

## Set up another machine

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py --demo
```

The runtime uses `PySide6-Essentials`, which includes Qt Widgets and the system tray API without the larger optional Qt modules. No server or API key is needed.

To try the Python entry point on macOS with Python 3.12 installed:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

macOS startup and menu-bar behavior still need to be verified on a Mac.

## Live source status

The adapter targets the [public Lvivoblenergo endpoint](https://api.loe.lviv.ua/api/menus?page=1&type=photo-grafic), extracting dated schedule text from `rawHtml` fields. The format is based on the [published integration notes](https://github.com/fastiuk/ukraine-energy-monitor/blob/main/docs/SOURCES.md) and [official schedule text](https://poweron.loe.lviv.ua/).

If the official request fails, cannot be parsed, or lacks all 12 queues for today's Kyiv date, the app requests the [OE_OUTAGE_DATA JSON mirror](https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/Lvivoblenerho.json). It validates complete 24-hour data, half-hour intervals, publication time, and a mirror refresh within the last hour. Unknown or uncertain slot values are rejected. The UI labels backup data and links to [OE_OUTAGE_DATA](https://github.com/yaroslav2901/OE_OUTAGE_DATA) and its [data-error reporting chat](https://t.me/OUTAGE_CHAT). Both sources failing retains the existing labeled cache; demo data never replaces live data.

Live verification on 17 December 2026 successfully loaded all 12 queues for 17 and 18 December from the mirror after an official interval failed validation. This verifies retrieval and parsing, not independent agreement of every interval with the official published image. Run `.venv\Scripts\python.exe tests\live_check.py` for a manual network check. All 35 automated tests passed after adding fallback coverage.

The app displays scheduled availability, not a physical electricity measurement. Missing tomorrow data remains unknown. It refreshes every five minutes, backs off on errors, and labels retained/stale data. Times use `Europe/Kyiv` regardless of the machine timezone.

Settings, cache, and the diagnostic `app.log` live in Qt's per-user application-data directory, normally `%LOCALAPPDATA%\BlackoutWatch\BlackoutWatch`. Demo data is never saved as the live cache. No autostart, notifications, installer, or macOS acceptance testing is included in this first runnable version.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
```

Tests exercise Pydantic validation, half-open interval boundaries, missing schedules, midnight, cache corruption, queue selection, demo/live isolation, and closing the window. The 25 automated tests use Qt's offscreen platform. A separate native Windows smoke check also passed window creation, queue switching, close-to-tray and reopening; actual mouse interaction with the tray overflow was not tested.

The Windows CET error encountered by the agent belongs to its command runner, not the application. Dependencies for this checkout were installed offline from pre-existing local package caches. Installed versions are recorded in `requirements-tested.txt`.
