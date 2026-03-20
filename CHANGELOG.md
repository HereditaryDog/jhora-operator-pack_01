# Changelog

All notable changes to this project should be recorded here.

This repository now follows a simple release rule:
- every code update goes to Git
- every releasable update must bump `VERSION`
- every releasable update must add a matching changelog entry

## 1.1.8 - 2026-03-21

### Fixed
- Expanded the report engine from three core volumes to seven fixed volumes so multi-volume runs stop collapsing sections together.
- Locked current Dasha wording to `CURRENT_DASHA_LOCK`, including Mahadasha, Antardasha, and the exact current window.
- Removed the automatic filler injectors that kept appending repetitive `分析：因为...` boilerplate and crowding out real content.

### Changed
- Raised the quality gate to validate all seven volumes, detailed Dasha/Antardasha date windows, and relationship timing nodes.
- Updated the reader contract so relationship timing, partner encounter windows, and seven-volume structure are explicit hard requirements.

## 1.1.9 - 2026-03-21

### Fixed
- Stopped restoring sensitive draft content into the chat box on page load; request and draft state now stay in session storage instead of persisting across browser restarts.
- Reset request runtime state before each new submission so old progress bars and ETA values no longer bleed into the next request.
- Changed degraded auth bootstrap behavior so the login panel remains visible when `/api/me` is intercepted or unavailable instead of leaving the page stuck on the opening state.

### Changed
- Extended progress copy for volume 4-7 in the main portal status card.

## 1.1.7 - 2026-03-21

### Fixed
- Hardened the portal startup flow so a non-JSON `/api/me` response, tunnel interception page, or temporary gateway error no longer leaves the UI stuck on “正在确认访问状态…”.
- Added safe JSON parsing for auth, login, submit, and status reads so external HTML responses degrade into user-facing messages instead of uncaught script failures.

### Changed
- Refined startup and gateway-error copy to distinguish app failures from temporary tunnel or external entry-point interception.

## 1.1.6 - 2026-03-21

### Changed
- Rebuilt the recognized-info area into a product-style summary card instead of a dense key-value table.
- Strengthened action hierarchy so the primary submit flow is visually dominant and auxiliary actions no longer compete with it.
- Added a smooth progress renderer with a live star shimmer endpoint and a countdown ETA beneath the progress bar.
- Refined workspace language and layout so the preview, fields, and progress areas read as one guided flow instead of a cramped tool stack.

## 1.1.5 - 2026-03-20

### Fixed
- Removed the duplicate parsed preview node so the work area no longer depends on invalid duplicated IDs.

### Changed
- Reworked the GUI tabs into a lighter workspace navigation strip instead of three equal-width pills forced into the same row.
- Grouped tabs and panels inside a dedicated workspace container so the preview, fields, and progress sections read as one area instead of a cramped stack.

## 1.1.4 - 2026-03-20

### Fixed
- Added explicit handling for external gateway and tunnel interception so `HTTP 511` no longer looks like an internal generation failure.
- Added version headers and client-side version drift warnings so stale deployed pages are visible instead of silently serving old UI.
- Tightened location parsing further to strip leading separators like `/安宁`.

### Changed
- Refactored the main portal into a chat composer plus GUI work tabs for recognized fields, precise fields, and generation progress.
- Reworked narrow-screen actions so the primary submit action, utility buttons, and work tabs no longer crowd each other.

## 1.1.3 - 2026-03-20

### Fixed
- Hardened web request status storage with atomic JSON writes and a stable snapshot cache so polling does not break on partially-written files.
- Added backend fallback snapshots for transient read failures so `/api/requests/<id>` no longer drops the connection when status files are mid-write.
- Fixed frontend polling so temporary transport errors keep the last stable progress and show a reconnecting state instead of `ERROR + 100%`.
- Corrected failed-progress rendering so incomplete runs no longer jump to 100% unless a final report is actually ready.

### Changed
- Refined status copy further to remove more internal language from the primary portal flow.

## 1.1.2 - 2026-03-20

### Changed
- Simplified the web portal copy so the main page and verification page no longer expose internal terms like pipeline or gate.
- Improved small-width layout for action controls and buttons so they stop collapsing into a cramped row.
- Tightened prompt parsing so appended topics like `未来三年` or `结婚时间` no longer leak into the detected location field.
- Refined status presentation into user-facing progress language instead of raw internal phase labels.

## 1.1.1 - 2026-03-20

### Added
- Persistent browser-side request recovery for the web portal, including refresh-safe request status, progress, and final report download links.
- Fixed bottom-right version badge sourced from the project version.

### Changed
- Refined the main web portal typography, spacing, contrast, and visual hierarchy to improve readability and reduce cramped controls.
- Upgraded parsed preview and status presentation so key fields and request state are easier to scan.
- `/api/health` and `/api/me` now expose the current app version for frontend display.

## 1.1.0 - 2026-03-20

### Added
- Web-first deployment path with `Dockerfile`, `docker-compose.yml`, and web-only deployment docs.
- Browser-based entrypoint via `web_app.py` and `web/static/index.html`.
- Git collaboration and server update flow via `GIT_COLLAB_WORKFLOW.md`, `scripts/server_update.sh`, and `scripts/repo_safety_check.sh`.
- Report assembly and docx export support through `report_assembler.py` and `docx_export.py`.

### Changed
- Reader prompt updated to the current prompt v10 baseline in `prompts/reader_prompt.md`.
- Delivery flow is now treated as Git-first; `.tgz` bundles are fallback transport only.
- Web intake and parser alignment was tightened so location resolution and request validation fail earlier and more clearly.

### Operational rule
- From this version onward, do not treat download bundles as the source of truth.
- The source of truth is the Git repository on `main`.
- Future updates must include both a version bump and a changelog entry before push.
