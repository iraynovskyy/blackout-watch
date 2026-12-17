# Windows runnable MVP progress

Scope: the user's latest request is the minimum runnable application, not the complete release roadmap.

- Use Pydantic models instead of the originally proposed dataclasses, following the user's correction.
- Implemented queue selection, two-day timelines, scheduled state/countdown, tray lifecycle, asynchronous refresh, cache, and explicit demo mode.
- Runtime uses PySide6-Essentials, HTTPX, Pydantic, and tzdata. Test runner: pytest.
- Initialized Git on `feature/windows-mvp`; retained the user's `.idea` folder untouched and ignored it.
- The standard command runner fails with a CET error even after escalation. Local execution works through the Node process runner.
- Network requests are blocked. Installed dependencies from existing local wheel caches without network access.
- Live API endpoint/schema is still unverified. Synthetic parser tests are deliberately labeled. Do not mark the source-integration checkpoint complete until a real response matches the official page.
- Core tests first failed because the package did not exist, then passed (14 tests). GUI tests first failed because the application module did not exist, then the combined suite passed (17 tests).
- An offscreen screenshot was generated for visual inspection. Actual Windows tray interactions and a fresh machine without Python still need manual verification.
- Deferred by scope: executable packaging, notifications, autostart, macOS testing, and an unrestricted live-source acceptance check.

## Final verification

- Independent code review completed. Fixed all four important findings: unknown midnight restoration, missing cache intervals, skipped unknown revisions, and revision rollback. Also separated demo queue preferences from live preferences.
- Regression checks reproduced 8 failing cases before fixes; the complete suite now passes: 25 tests. `pip check` reports no broken requirements.
- Native Windows Qt smoke check passed: actual window creation, queue switch to 1.2, tray icon present, close-to-tray, reopening, and clean exit. Visual screenshot inspected at `.cache/native-window.png`. Offscreen font boxes were specific to the offscreen renderer; native Windows reports 254 fonts and renders correctly.
- No remaining review findings. Actual mouse interaction with the Windows overflow tray, live API acceptance, sleep/resume across a real outage, and packaged deployment remain unverified.

- Added a yellow lightning tray icon with a status dot; Start.cmd now launches live mode hidden in the tray. START HERE.txt documents one-click startup and the live-source limitation. The 25-test suite passed after this change.
