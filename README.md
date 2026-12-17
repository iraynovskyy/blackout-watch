# Blackout Watch

A small Windows tray application for Lviv outage schedules. Python + **Pydantic** define and validate the data; PySide6 supplies the window and tray icon.

## Run now

If this checkout already has a prepared `.venv`, use the launchers below. After cloning from GitHub, complete the setup section first.

- Double-click **Start Demo.cmd** to try the interface without internet. Every screen is labeled **DEMO**; the sample times are not a real schedule.
- Double-click **Start.cmd** to start in the Windows tray and request the official Lviv-region schedule. Click the yellow lightning icon beside the clock to open the window. If it is hidden, open the **^** overflow area. Use the **Demo data** checkbox to switch modes.
- Choose a queue, view today/tomorrow, or press **Refresh**. Close the window to hide it in the tray. Right-click the tray icon and choose **Quit** to stop. If no tray is available, closing the window exits.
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

## Live source status

The adapter targets the [public Lvivoblenergo endpoint](https://api.loe.lviv.ua/api/menus?page=1&type=photo-grafic), extracting dated schedule text from `rawHtml` fields. The format is based on the [published integration notes](https://github.com/fastiuk/ukraine-energy-monitor/blob/main/docs/SOURCES.md) and [official schedule text](https://poweron.loe.lviv.ua/).

**A live response has not yet been verified in this development session.** Local network requests are blocked, so parser tests use explicitly synthetic examples, not a captured response. An unfamiliar response, conflicting revision, or network failure produces an unavailable state; it never silently displays demo data or an all-day power schedule. The next integration check is to run live mode on an unrestricted connection and compare queue/date/intervals against the official page. If the schema differs, capture a public response and update the adapter and fixture together.

The app displays scheduled availability, not a physical electricity measurement. Missing tomorrow data remains unknown. It refreshes every five minutes, backs off on errors, and labels retained/stale data. Times use `Europe/Kyiv` regardless of the machine timezone.

Settings, cache, and the diagnostic `app.log` live in Qt's per-user application-data directory, normally `%LOCALAPPDATA%\BlackoutWatch\BlackoutWatch`. Demo data is never saved as the live cache. No autostart, notifications, installer, or macOS acceptance testing is included in this first runnable version.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q
```

Tests exercise Pydantic validation, half-open interval boundaries, missing schedules, midnight, cache corruption, queue selection, demo/live isolation, and closing the window. The 25 automated tests use Qt's offscreen platform. A separate native Windows smoke check also passed window creation, queue switching, close-to-tray and reopening; actual mouse interaction with the tray overflow was not tested.

The Windows CET error encountered by the agent belongs to its command runner, not the application. Dependencies for this checkout were installed offline from pre-existing local package caches. Installed versions are recorded in `requirements-tested.txt`.
