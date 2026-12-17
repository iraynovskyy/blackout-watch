# Blackout Watch Implementation Plan

> **For agentic workers:** Use `superpowers:executing-plans` to implement this plan task by task. Checkboxes track implementation, not planning progress. Prefer one implementer and focused verification to minimize repeated context.

**Goal:** Build a Windows tray app that shows Lviv power-outage schedules for a selected queue, with a later macOS version.

**Architecture:** One local Python application: an isolated data provider, schedule calculations and JSON storage, and a PySide6 tray/popup interface. Network work runs outside the GUI thread. The same schedule logic will serve both operating systems.

**Tech stack:** Python 3.12, PySide6, HTTPX, Pydantic models, standard-library JSON/zoneinfo, tzdata, pytest, PyInstaller. Verify compatible dependency versions during setup and record them.

**Spec:** The scope and decisions below form the compact design brief. The first runnable subset is implemented; see ../../progress.md for verified work and remaining live-source/release checks.

## Context and scope

- Reviewed the earlier planning discussion from 16 December 2026: Python/PySide6, tray/menu bar, today/tomorrow, countdown, cache, optional notifications and autostart.
- The workspace was empty when inspected on 17 December 2026; no `.git` directory was present. Initialize Git during implementation if still absent.
- For Lviv, use **Lvivoblenergo** as the schedule authority. The [official schedule](https://poweron.loe.lviv.ua/) currently lists 1.1, 1.2, 2.1, 2.2, 3.1, 3.2, 4.1, 4.2, 5.1, 5.2, 6.1, 6.2. Do not invent 1.3. Accept `1-1` as an input alias for `1.1`; populate choices from validated provider data.
- Windows first: a notification-area icon beside the clock opens a compact schedule window. Closing that window returns to the tray; the menu has an explicit Quit action. Windows controls whether the icon appears directly or in its overflow area.
- Proposed first-run default: queue 1.1, visibly selectable and persisted. Show today and tomorrow side by side, a 24-hour timeline, outage intervals, scheduled current state, next transition/countdown, source, and last successful refresh.
- macOS later: an icon in the **top menu bar**, using the shared core. A permanent textual countdown in the menu bar is a separate enhancement.

## Decisions and alternatives

Recommend Python + PySide6 because the user works in Python and Qt supports tray icons on both target systems. A minimal tray-menu-only app reduces UI work but does not provide the desired visual schedule. A web-wrapper or separate native apps introduce additional stacks for this small project.

Ship one provider and a local cache first. Keep the provider boundary replaceable; a second live provider, multi-city support, address lookup, accounts, servers, and AI calls are outside version 0.1. Notifications and autostart follow after the schedule viewer works.

## Global constraints

- All schedule dates and calculations use `Europe/Kyiv`, independent of the computer's timezone. Bundle timezone data for Windows.
- Show **scheduled** power status, never claim to measure actual electricity availability.
- Missing/unpublished, explicitly outage-free, stale, and failed data are different states. Never turn missing data into a green all-day schedule.
- Proposed refresh interval: 300 seconds; request timeout: 10 seconds. Refresh on startup and after resume, allow manual refresh, prevent overlapping requests, and back off on failures or rate limits.
- After a failed refresh, label retained data as cached; after 10 minutes without a successful check, label it stale. Preserve the source publication time separately from the fetch time.
- Store settings/cache under `QStandardPaths.AppLocalDataLocation`, outside the repository and executable directory. Keep previous valid cache data when parsing or writing fails.
- New code, comments, documentation, and initial UI copy are in English. Add localization separately if requested.

## Data-source checkpoint

The earlier chat suggested `https://api.loe.lviv.ua/api/menus?page=1&type=photo-grafic`. A direct response could **not** be inspected through the research browser in this planning session. Treat it as a candidate, not a verified supported API or a known JSON schema.

Task 1 must determine the current public request used by the official site, confirm date/queue/interval fields and update semantics, and save a real public response as a test fixture. Prefer structured data; parse text/HTML deterministically only if needed. If only images are available, reassess the source before adding OCR or building the UI around an assumed schema.

The [Lapka developer page](https://lapka.help/dlya-rozrobnykiv) describes a structured API but requires login/key creation. It is an optional alternative if the official source cannot be used reliably; do not assume credentials exist or embed a personal key in a distributed executable.

## File boundaries

| Files to create | Responsibility |
| --- | --- |
| `pyproject.toml`, `.gitignore`, `README.md` | Dependencies, setup, run/build instructions |
| `src/blackout_watch/__init__.py`, `__main__.py` | Package and application entry point |
| `src/blackout_watch/provider.py` | Fetch, validate, and normalize official data |
| `src/blackout_watch/schedule.py` | Models, scheduled state, next transition |
| `src/blackout_watch/storage.py` | Queue preference and versioned JSON cache |
| `src/blackout_watch/app.py` | Worker lifecycle, refresh, timers, tray actions |
| `src/blackout_watch/window.py` | Queue selector and two-day schedule display |
| `tests/test_provider.py`, `test_schedule.py`, `test_storage.py`, `test_app.py` under `tests/` | Focused behavioral checks |
| `tests/fixtures/loe-response.json` or `.html` | Real response in its observed format |
| `packaging/blackout-watch.spec`, `docs/windows-smoke-check.md` | Executable packaging and manual release checks |

Shared contract: `DaySchedule(queue: str, date: date, published: bool, outages: tuple[Outage, ...], source_updated_at: datetime | None)`; `Outage(start: datetime, end: datetime)` uses aware, half-open intervals. `ScheduleSnapshot(days: tuple[DaySchedule, ...], fetched_at: datetime, source_url: str)` contains all available queues/days. `fetch_snapshot() -> ScheduleSnapshot` either returns validated data or raises a provider error. `evaluate(day: DaySchedule | None, now: datetime) -> ScheduleState` returns `status` (`on`, `off`, `unknown`) and `next_transition_at: datetime | None`; freshness is tracked separately. Do not infer tomorrow from today's final interval.

## Steps

### 1. Prove the data source

- [x] Prepare `.venv`/project configuration and Git; used the Node runner after the CET failure and installed dependencies offline.
- [ ] Inspect the real official request, save a public fixture, and implement `provider.py` against the observed schema and shared contract.
- [ ] Add `test_provider.py` cases for queue 1.1, date selection, missing tomorrow, explicitly empty published schedules, changed markup/schema, and invalid responses. Run `python -m pytest tests/test_provider.py -q`.

**Done:** A live request produces intervals matching the official page for the same queue, date, and publication revision. Record the working endpoint/schema in README; the UI is not needed yet.

### 2. Implement the schedule calculations

- [ ] Implement `schedule.py`, normalizing source `24:00` to the next local midnight and validating/merging overlapping outage intervals.
- [ ] In `test_schedule.py`, cover exact start/end, half-hour slots, midnight, absent tomorrow, and Kyiv times when the host timezone differs. Use an injected `now`, including DST transition cases. Run `python -m pytest tests/test_schedule.py -q`.

**Done:** Status and countdown are correct at interval boundaries; unknown dates remain unknown.

### 3. Build the Windows tray and popup

- [x] Implement `app.py`, `window.py`, and `__main__.py`: queue selection, today/tomorrow panels, timelines, countdown, freshness/source, Refresh/Open source/Quit actions, and explicit demo mode. Live adapter acceptance remains pending.
- [x] Implement close-to-tray, a process lock, and explicit Quit; offscreen close behavior verified, native tray check pending.
- [ ] Run `python -m blackout_watch` after editable installation. Manually verify choosing two queues, closing/reopening the popup, an unpublished day, and Quit; record results in the smoke checklist.

**Done:** One click opens the selected queue's schedule; closing the popup leaves the tray app running without a console window in the packaged build.

### 4. Add refresh, persistence, and offline behavior

- [x] Implement `storage.py`, Qt worker signals, persisted queue, and versioned atomic JSON cache in the app-data directory.
- [ ] Test timeout/cache retention, corrupt cache, stale labeling, queue changes during a slow response, resume, and date rollover. A late response must not replace the selected queue's display with another queue.
- [ ] Run `python -m pytest tests/test_storage.py tests/test_app.py -q`; manually check UI responsiveness with a delayed request and internet disconnected.

**Done:** Restart preserves the queue; offline mode retains clearly labeled data; time/date changes do not present yesterday as today.

### 5. Package and accept Windows version 0.1

- [ ] Add the PyInstaller spec, icon assets, timezone data, and README build/run instructions. Start with an `onedir`, windowed distribution containing `BlackoutWatch.exe`.
- [ ] Run `python -m pytest -q`, then `python -m PyInstaller packaging/blackout-watch.spec` on Windows.
- [ ] On a Windows account or machine without Python, verify launch, both queues, current/tomorrow dates, tray reopen/Quit, restart, offline mode, sleep/resume, midnight, and display scaling. Record which checks were actually performed.

**Done:** Deliver the portable folder/ZIP with its executable and a verified smoke checklist. A single-file executable or installer is optional later.

### 6. Add convenience features in version 0.2

- [ ] Add optional notifications 15/30 minutes before outages and when the selected queue's schedule changes; deduplicate and reschedule after updates. Suppress reminders based on stale data.
- [ ] Add an opt-in, reversible Windows autostart toggle. Verify enable/disable and one notification per event; account for OS notification settings.

### 7. Port to macOS after Windows acceptance

- [ ] Reuse provider, calculations, cache, and popup. Adapt tray activation, menu-bar appearance, notifications, and optional login startup on a Mac.
- [ ] Build `.app` on macOS and test on the target MacBook. Signing/notarization for broader distribution is a separate release step.

## Review focus

| Failure condition | Verification owner |
| --- | --- |
| Tomorrow absent or source format changed | Task 1: explicit unknown/error, no invented all-day power |
| Midnight, half-hour slots, DST, non-Kyiv host | Task 2: aware boundaries and correct dates |
| Offline start, corrupt cache, stale data | Task 4: recover safely and show freshness |
| Queue switch during request; resume/date rollover | Task 4: current selection/date wins, refresh once |
| Missing Qt resources or timezone data after packaging | Task 5: run the distribution without Python installed |

## Low-context execution handoff

Use the stronger model for this plan, Task 1's uncertain source integration, and a final review. Once the endpoint and fixture are verified, a smaller model can implement the remaining bounded steps without repeating the chat search. Update checkboxes and append only the completed step, verification result, and next action here. Avoid parallel implementers for this small, sequential app.

Suggested future prompt: "Read docs/superpowers/plans/2026-12-17-blackout-watch.md and the files for the next unchecked Windows v0.1 task. Implement that task, run its checks, and update the plan with the result and next action. Keep the chosen architecture and do not add later-version features."

Planning environment note: the shell tool failed before executing commands with a Windows CET-support error; a read-only Node filesystem inspection confirmed the empty workspace. No application tests, dependency installations, or live API probes were run. Recheck shell availability at implementation time.

## Technical references

- [Qt tray support on Windows and macOS](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QSystemTrayIcon.html).
- [PyInstaller packaging and per-platform builds](https://pyinstaller.org/en/stable/index.html).
