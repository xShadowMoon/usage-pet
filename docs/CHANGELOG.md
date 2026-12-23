# Changelog

All notable changes to **Usage Pet** (formerly Claude Pet) are documented in this file.

## v1.3.0 (2026-12-23)
> Updating from v1.1.7 or older still runs the old update script. Close Claude Code before updating, so its hooks cannot start the pet halfway.

- **feat(alerts)**: The pet warns when a limit is being used clearly faster than its time passes, for example 70% used after 40% of the 5 hours. It warns once per window, also after a restart, and has its own switch on the settings page. It replaces the fixed notices at 50% of the 5-hour and 75% of the weekly Claude limit. Existing installs keep it off if quota alerts were off.
- **feat(quota)**: Quota bars carry a time mark that shows how much should be left at an even pace.
- **feat(polling)**: Quotas are queried at most every 25 minutes while the screen is locked or the computer has been idle for 10 minutes and no AI session is working. Everything is refreshed on return.
- **feat(status)**: The list says when the official status page of Claude, OpenAI Codex or GitHub Copilot reports a problem, and when the platform is fine but the pet got no data. The pages are read every 10 minutes without any personal data, and this can be turned off on the connection health page.
- **feat(settings)**: Settings alone can be exported to a `.json` file and imported on another computer. Keys, the webhook address, the proxy, window positions and statistics are left out. The full `.zip` backup is unchanged, except that the pet restarts after restoring one so that every setting takes effect.
- **fix(alerts)**: Low Claude quota alerts are also sent to system notifications and the webhook, like those of the other platforms.
- **fix(sync)**: The reporter for other computers no longer counts the part of a forked Codex session that was copied from the original.
- **fix(deepseek)**: The low balance alert is not repeated after every restart.
- **fix(custom)**: The Zhipu and MiniMax presets use the balance addresses that current third-party tools use. The old ones could not be found in any documentation. Existing entries are not changed, so pick the preset again if yours does not work. Neither has been checked with a real account yet, and the presets say so.
- **fix(custom)**: Errors that an API returns inside a successful reply, as Zhipu and MiniMax do, are shown as a wrong key or a service error instead of a missing field.
- **fix(panel)**: The forecast on the list names the limit it is about.

## v1.2.0 (2026-12-23)
> Updating from v1.1.7 or older still runs the old update script. Close Claude Code before updating, so its hooks cannot start the pet halfway.

- **feat(ui)**: The panel opens on one list. Each platform is a row with one number, and clicking a row opens its details in place. The navigation row, the platform tabs and the header are gone from this page.
- **feat(strip)**: New "简洁" style shows one icon and one number per platform. The number turns amber and shows a countdown only when 20% or less is left, and the weekly limit takes its place when that is the tighter one. Existing installs switch to it once. The ring and classic styles are still in settings.
- **feat(settings)**: Settings start on one page with what to show, platforms and alerts. Everything else is under "更多".
- **feat(settings)**: The theme can follow the system, "only the top strip" is remembered after a restart, and alerts for finished or waiting tasks have their own switch.
- **feat(menu)**: The right-click menu has 6 items. The removed ones are in settings or on the daily page.
- **fix(server)**: Rejected web page requests are read to the end first, so the caller gets the 403 instead of a dropped connection. A body that never arrives is given up after 5 seconds.

## v1.1.9 (2026-12-23)
> Updating from v1.1.7 or older still runs the old update script. Close Claude Code before updating, so its hooks cannot start the pet halfway.

- **feat(quota)**: Weekly limits that apply to a single Claude model (such as Fable) are shown and warned about. Claude now reports them in a separate list that was ignored.
- **fix(stats)**: Gemini CLI 0.39 and later saves chats as `.jsonl`, which was not read, so its usage stayed at zero.
- **fix(stats)**: Archiving a Codex session older than two months no longer counts it twice, and a forked session no longer counts the part copied from the original.
- **fix(stats)**: The statistics page includes Gemini and other agents in the model and device lists, keeps each platform's own top sessions, says which platforms have no cost estimate, updates when another computer syncs, and keeps opened rows open.
- **fix(antigravity)**: A Google token that was revoked early is renewed once before asking to sign in again, and a rejected request on one quota endpoint falls through to the next instead of being reported as an expired sign-in.
- **fix(copilot)**: "Unlimited" is only shown when GitHub says so. A missing quota is reported as missing, and an ended subscription as ended.
- **fix(codex)**: Plans with only a weekly limit no longer show a 5-hour card that waits forever.
- **fix(panel)**: Countdowns and ages on the overview page keep moving when the numbers do not change. "Extra usage: off" is only shown when Claude reported it. The price table lists every model. The range buttons on the Claude statistics page are no longer cut off at the default width.
- **fix(threads)**: Turning AI mode off and on quickly no longer pauses local statistics for up to 30 seconds or leaves an extra polling thread.
- **fix(sync)**: Data received less than 30 seconds before the pet is killed is no longer lost, and turning the sync hub off no longer freezes the window for half a second.

## v1.1.8 (2026-12-23)
> Upgrading from v1.1.7 or older still runs the old update script. Close Claude Code before updating, so its hooks cannot start the pet halfway.

- **feat(health)**: Settings has a new "连接健康" page that lists every data source with its last success, the reason when it fails, and a one-click repair.
- **feat(quota)**: The Claude quota page draws the 5-hour and weekly usage of the last 24 hours and marks each reset.
- **feat(prices)**: The price table can be updated from Anthropic's official pricing page, by hand or weekly (off by default). Prices edited by hand always win, and a page that cannot be read or looks wrong is ignored.
- **fix(history)**: Quota history keeps one point per 4 minutes with its peak, so frequent `statusLine` pushes no longer erase peaks or break the "runs out in" forecast for the 5-hour and weekly windows.
- **fix(codex)**: Codex windows are named by their duration instead of their position, windows an account no longer has disappear, and a 5-hour window that just reset shows "待刷新" in place instead of letting the weekly number take its spot. The quota is asked again a few seconds after a reset.
- **fix(threads)**: Toggling AI mode while a request is running no longer leaves duplicate polling threads or freezes the window.
- **feat(quota)**: The 5-hour and weekly cards show where each number came from and how old it is. Numbers older than 20 minutes turn grey.
- **feat(alerts)**: Claude and Codex low-quota alerts follow the threshold in settings, with an optional value for each. With the default of 20%, the weekly alert steps change from 75/90/100% used to 80/95/100%.
- **fix(security)**: The local port rejects requests that come from web pages (foreign `Host`, `Origin` or `Sec-Fetch-Site`) with 403.
- **fix(sessions)**: Pressing Esc ends the "thinking" state within a few seconds (read from the transcript, and from Claude Code's own status file). Helper counts reset each turn, and tool events that arrive after the turn stopped no longer bring the busy state back.
- **fix(agents)**: "Waiting" reported by Gemini CLI, Cursor or a webhook agent stays until the agent reports something else, for up to 10 minutes, instead of being cleared after a second.
- **fix(hooks)**: `settings.json` is only rewritten when something changes, is replaced atomically, and keeps the first backup plus the latest 3. If the pet had to switch ports, the Claude Code, Gemini CLI and Cursor hooks follow it on the next start.
- **fix(server)**: On Windows a port already used by another program is now detected instead of being shared with it.
- **fix(settings)**: Quiet hours can start or end at 0:00, and daily or monthly budget alerts are not repeated after a restart.
- **fix(data)**: A data file that cannot be parsed is kept as `.broken` before it is overwritten.
- **fix(strip)**: The top bar no longer hides for maximized windows when the taskbar auto-hides, or during Alt+Tab, and picks the right screen when monitors use different scaling.
- **fix(updater)**: Updates without a SHA256 file are refused, and a failed update also restores `assets`, `tools` and top-level files.
- **fix(updater)**: Claude Code hooks can no longer start the pet while an update is replacing files, which locked the program files and broke both the update and its rollback. A pet started from the same folder during the update is closed before files are overwritten. The auto-wake setting is left as it was.
- **fix(updater)**: When GitHub cannot be reached, checking and downloading are retried twice, and the message says to check the network instead of showing the raw error.
- **fix(panel)**: The accent color label and its custom button are no longer cut off when the window is at its narrowest.
- **fix(panel)**: Quota cards no longer flash squashed for a moment when the numbers refresh. Toggling AI mode repeatedly no longer sends a quota request each time, and old provider signals are disconnected properly.

## v1.1.7 (2026-12-22)
- **fix(autowake)**: `/wake` now opens the quota panel only for an explicit user relaunch (`{"source": "user"}`). Requests without a source, such as those sent by an older Usage Pet copy or a stale `wake.vbs` that a `SessionStart` hook still points to, are ignored. v1.1.6 only fixed the launcher script in the current install folder, so those callers could still pop up the panel.
- **fix(autowake)**: A second instance launched from a Claude Code hook environment (`CLAUDE_PROJECT_DIR` / `CLAUDECODE`) exits silently even when the launcher script lacks `--autowake`.
- **feat(diagnostics)**: Every `/wake` request is recorded in the local event ledger as `opened` or `ignored`, so the diagnostic report shows whether a popup came from this path.
- **fix(strip)**: The top bar's right-click menu opens again (it raised an error on every click since v1.1.4), and the bar returns to the top within about 2 seconds after sinking below normal windows, without taking focus.
- **fix(agents)**: One-click Gemini CLI / Cursor setup no longer replaces a config it cannot parse (comments, broken JSON); it stops and shows why. Files with a BOM are accepted, and the original is saved as `.usage-pet.bak` before a change.
- **fix(quota)**: Continuous `statusLine` pushes no longer postpone the usage API forever. Model-specific weekly windows and extra usage refresh at least every 15 minutes and show their own age when older.
- **fix(prices)**: Added Opus 5.6, Sonnet 5.6, Fable 5.2 and Mythos 5.2, and corrected the Sonnet 5.5 cache price. Costs already recorded are not recalculated.
- **fix(approval)**: Approval cards show the whole command, and the allow buttons stay locked until long content has been scrolled to the end.

## v1.1.6 (2026-12-21)
- **fix(autowake)**: Added `--autowake` flag to `main.py` and `wake.vbs` (auto-repaired on startup for existing installs), so background `SessionStart` hook wake-ups exit silently when Usage Pet is already running instead of sending `/wake` and unexpectedly popping up the main panel.
- **fix(panel-settings)**: Reset sticky `settings` section back to the default quota view when `Pet.open_panel()` is triggered without an explicit `tab` (e.g. tray click, hover HUD click, middle-click, or context menu "打开用量面板"), preventing the Settings page from repeatedly reappearing after closing it.
- **fix(hud)**: Changed `QuotaHud` click handling from immediate `mousePressEvent` to deliberate `mouseReleaseEvent` (`< 6px` drag tolerance within bounds) to prevent accidental panel popups when hovering near the pet.

## v1.1.5 (2026-12-13)
- **feat(codex-rpc)**: Gracefully close `codex app-server` stdin before falling back to process-tree termination (preventing intermittent Windows `git.exe 0xc0000142` error dialogs), and add automatic Windows WSL fallback (`wsl_running_distros` / `find_wsl_codex`) when local Codex is unavailable and WSL is already running.
- **feat(yield)**: Added temporary hover-`Ctrl` (macOS `⌥`) click-through yield (`yield_next` / `Pet._sync_yield_hover`): pressing `Ctrl` while hovering over the pet makes it translucent and click-through until the cursor leaves the pet, allowing normal clicks on buttons behind it without toggling global click-through.
- **feat(peak-hours)**: Added `src/petapp/peak_hours.py` and `PeakHoursBar` displaying a 24h Beijing-time (UTC+8) peak/valley bar and next-transition countdown on DeepSeek and Zhipu GLM provider cards.
- **feat(whats-new)**: Added post-upgrade `WhatsNewCard` floating discovery card, Settings → `✨ 新功能` section with unread indicator, and `去设置 ›` deep-link scroll-and-highlight navigation (`SettingsPage.jump_to_setting`).
- **feat(diagnostics)**: Added privacy-safe dual-side rolling JSONL event ledger (`src/petapp/ledger.py`, hook + pet streams, 6-char hashed session IDs, zero prompts/paths/secrets) and categorized diagnostic export (`all / action / quota / display`).

## v1.1.3 (2026-12-13)
- **fix(quota-lifecycle)**: Fixed a critical bug where toggling Pure Pet Mode off and back on left `UsageHub` and `CodexMonitor` background polling threads permanently stopped (`_stop` not reset on `start()`), causing Claude/Codex quotas to freeze on stale values.
- **fix(statusline-upgrade)**: Detected stale legacy `claude-pet-cli.exe` entries in `~/.claude/settings.json`'s `statusLine` inside `hooks_status()` and added silent startup auto-repair (`Pet._auto_repair_hooks_path()`) so upgrades from `v0.9.x` automatically restore live per-turn Claude Code quota pushing without manual reconnection.
- **fix(claude-quota-accuracy)**: Hardened `UsageHub.update_from_statusline()` to parse ISO-8601 / millisecond / second `resets_at`, clear stale error states, persist `data/quota.json`, and defer redundant `/api/oauth/usage` polls to reduce HTTP 429 rate limits; prevented in-flight background polls from overwriting fresher `statusLine` readings; stopped `UsageHub.window()` from falsely displaying `100%` remaining indefinitely when a window passed reset during active fetch errors.

## v1.1.2 (2026-12-09)
- **fix(wellness-ui)**: Preserved RGBA alpha channel in `ReminderCard.apply_theme()` (`_css_color`) so the snooze button ("15分后再说") renders as frosted translucent glass with crisp white ink under the **Glass Dark** theme instead of opaque white-on-white, and added hover styling.
- **fix(settings-ui)**: Added `QSpinBox` and `QSpinBox:focus` selectors across all 4 theme stylesheets and the dynamic accent override in `panel.py`, fixing white-on-white integer spinboxes in Dark and Glass Dark themes.
- **fix(pure-pet)**: Guarded `QuotaStrip.apply_visibility()` and `_sync_timers()` with `_is_suppressed()` (`ai_mode_on == False` and Boss-Key hidden state) and wired `suppressed_fn` / `set_suppressed()` from `Pet`, preventing the 2-second fullscreen check timer from resurfacing the top quota bar in Pure Pet Mode or Boss-Hidden mode.

## v1.1.1 (2026-12-09)
- **fix(updater)**: Automatically remove stale legacy `claude-pet.exe` / `claude-pet-cli.exe` binaries after upgrading to `usage-pet.exe` (both in `apply_update.ps1` and Inno Setup `[InstallDelete]`) so users upgrading from `v0.9.x` never accidentally relaunch old embedded bytecode; fixed prerelease-to-stable comparison (`1.0.0 > 1.0.0-beta`) via `_version_sort_key()`; hardened ZIP staging against cross-platform backslash/drive-letter Zip-Slip attacks (`_is_safe_zip_member` + `os.path.commonpath`).
- **fix(security-invariants)**: Hardened sanitized backup export (`backup.py`) to redact `webhook_url`, credentialed multi-scheme URLs (`socks5://`, `https://`), and secret/token settings keys, and made `import_backup()` validate all entries atomically before writing to disk; fixed `WellnessStore` todo-toggle and water undo/redo XP & goal-hit farming and stabilized incremental `water_ml` updates; deduplicated `StripPrefs.arrange()` in $O(N)$ and fixed `strip_pos_for()` top-dock height clamping; fixed `_FitScrollArea` horizontal clipping on scrollbar appearance via `viewportEvent`.
- **perf(hot-paths)**: Achieved 105×–351× speedups on recurring UI hot paths (`SettingsPage.refresh()` 351× via snapshot short-circuit & mtime caches, `panel_qss()` 130×, `approval.theme_qss()` 114×, `common.palette()` 105×), plus 4.8× on `custom.eval_path_expr()` IR caching and 2.7× on `sprite_slicer.save_animated_gif()` integer-key LZW encoding.
- **test(properties)**: Added `tests/test_properties_and_invariants.py` with 20 deterministic randomized property & invariant tests covering every fixed bug and system invariant (290/290 tests passing).

## v1.1.0 (2026-12-09)
- **feat(pure-pet)**: Added **Pure Pet & Health Companion Mode** (`ai_mode_on` toggle in Welcome Wizard, Settings → Daily & Health, and pet/tray right-click menu) so non-AI users can enjoy Usage Pet with zero AI polling, no AI quota bars/HUD, and a clean default **🌿 Daily (`日常`)** Bento dashboard — while preserving all AI settings when toggling back anytime.
- **feat(wellness)**: Added `src/petapp/wellness.py` (`data/wellness.json`, auto-included in backups) and `src/petapp/wellness_ui.py` featuring independently toggleable, customizable health & daily tools:
  - **Sit Reminder & 1-Click Stand Countdown** (`start_stand` / pause / resume / early complete / cancel, automatically logging stand count & minutes and resetting continuous sit timer).
  - **Water Reminder & Daily Cup Tracker** (`log_water` +1/-1 undo, customizable interval, daily cup goal & cup mL, auto-postponing next reminder after drinking and celebrating daily goal hits).
  - **20-20-20 Eye Rest Countdown**, **Pomodoro Focus stats**, **Quick Custom Alarms** (`5/15/30m` or custom label), and **Off-Work Countdown** (`HH:MM` target).
  - **Today's To-Do Checklist** with pet celebration feedback, plus **7-Day / 30-Day History Bar Charts** (`WellnessHistoryChart`) and **Daily Streak** tracking.
- **feat(overlays-bond)**: Added **Head-Top Mini Timer Pill (`MiniTimerPill`)** showing live stand/eye/alarm/focus countdowns, **Lightweight Desktop Reminder Action Cards (`ReminderCard`)** with 1-click Stand/Drink/Snooze buttons, and a zero-penalty **Affinity / Mood / Snack Feeding & Floating Heart/Star Particle** system (`bond_enabled` toggleable).

## v1.0.0 (2026-12-08)
- **fix(pet-drag)**: Fixed a critical stuck-drag bug where a missed `mouseReleaseEvent` (e.g. interrupted by right-click, Alt+Tab, or popup) combined with `setMouseTracking(True)` caused the pet to repeatedly jump away from the cursor off-screen without recovering. Added `Qt.LeftButton` verification in `Pet`, `QuotaStrip`, and `UsagePanel` `mouseMoveEvent()`, a `tick()` button-state failsafe, virtual-desktop clamping during drag, and clean drag cancellation on `contextMenuEvent` / `focusOutEvent` / `hideEvent` / `dragEnterEvent` / click-through toggle.
- **fix(ux)**: Suppressed floating `QuotaHud` hover popups while **Click-Through Mode** is enabled, fixed double-click `"wave"` animation being immediately overwritten by `"patted"` on release, prevented `QuotaStrip` from collapsing while its right-click menu is open, restored `hotkey_click_through` on backup import, and hardened all `primaryScreen()` lookups against `None` during monitor hot-plug / RDP / wake transitions.
- **chore(brand-packaging)**: Completed full **Usage Pet v1.0.0** unification across executables, installers, and CI workflows (`usage-pet.exe`, `usage-pet-cli.exe`, `usage-pet-v1.0.0-win-x64.zip`, `usage-pet-v1.0.0-win-x64-setup.exe`, `UsagePet.app`, `packaging/usage-pet.spec`, `packaging/usage-pet.iss`), while keeping backwards-compatible fallback for legacy `claude-pet.exe` in `updater.py`, `install_hooks.py`, and `scripts/*.bat`.
- **feat(about)**: Added an in-app **About & Disclaimer (`ℹ 关于与免责声明`)** card inside Settings → System showing version, MIT license, local-first zero-telemetry guarantee, non-affiliation disclaimer, and quick links to GitHub, Issues, and Credits.
- **docs(legal-community)**: Prepared the repository for public v1.0.0 release with rewritten [`CREDITS.md`](../CREDITS.md) (original Witch Hanaki / Pixel Cat / Cyber Bot artwork attribution + third-party brand trademark notices + OSS dependency table), [`SECURITY.md`](../SECURITY.md) (privacy architecture, SHA-256 verification & Windows SmartScreen guide), GitHub Issue/PR templates (`.github/ISSUE_TEMPLATE/`, `.github/pull_request_template.md`), and bilingual Disclaimer & SmartScreen FAQ sections in `README.md` / `README.en.md`.

## v0.9.9 (2026-12-08)
- **feat(lifecycle)**: Upgraded single-instance guard so re-launching Usage Pet automatically wakes and brings the running pet and main panel to the foreground (`POST /wake` + `wake_running_instance()`).
- **feat(sync)**: Added automatic **Sleep / Wake Recovery Refresh** (detects OS suspend gaps ≥ 60s and triggers `refresh_all_quotas()` across all active providers) plus post-reset auto-fetch 3s after a 5h quota window expires.
- **feat(alerts)**: Added **Codex 5h Full-Recovery Cheer & Notification** and forwarded both Claude & Codex recovery cheers to external Toast / Webhook channels.
- **feat(strip)**: Added **per-ring accent hover highlights** on the collapsed top pill & edge dock, plus an optional **Show Platform Name (`圆环显示平台名`)** toggle in Settings and the strip context menu.
- **feat(custom-api)**: Added `NewAPI / OneAPI (CNY)`, `DeepSeek #2`, and `OpenAI Subscription` presets, surfaced available JSON keys whenever a path misses, and added actionable `diagnose_custom_error()` feedback distinguishing API key, 404 URL, path mismatch, and proxy/network errors.
- **feat(skins)**: Added a 1-click **Visual Skin Thumbnail Card Grid** in Settings → Appearance so users can switch between Hanaki, Pixel Cat, Cyber Bot, and custom skins visually.
- **fix(settings)**: Blocked accidental mouse-wheel value changes on dropdowns (`QComboBox`, including the skin picker) and sliders while scrolling Settings so scrolling down never unintentionally switches skins or settings.
- **art(hanaki)**: Replaced all 9 default Hanaki animated GIF sprites (`01_dizzy.gif`–`09_walk_left.gif`, including a true 4-frame stride walk cycle), `app.ico`, and README showcase screenshots with brand-new original 16-bit witch-outfit Hanaki pixel art (`docs/hanaki_spritesheet.png`).
- **docs(readme)**: Updated `README.md` and `README.en.md` highlights for all `v0.9.5`–`v0.9.9` features.

## v0.9.8.1 (2026-12-08)
- **fix(hud)**: Automatically hide the head-top floating quota bar (`QuotaHud`) and suppress speech bubbles whenever the pet right-click menu or tray menu is open (`_is_menu_open()`), preventing the periodic `hud.raise_()` from covering context menu items.
- **feat(updater)**: Added full 4-segment version parsing and comparison (`v0.9.8.1`, `v0.9.8.2`, etc.) in `updater.parse_version()` so future hotfix releases work seamlessly with in-app updates.

## v0.9.8 (2026-12-07)
- **feat(strip)**: Surfaced **reset countdown + exact reset clock time** directly beside every ring in the **Dynamic Ring Bar** (`◎ 灵动圆环`) without needing to hover:
  - Top Pill (`sm` / `md` / `lg`): displays `↻ 2:10·15:30` (compact) or dedicated 2nd line `↻ 2:10 · 15:30` / `↻ 2:10 · 15:30重置` (with weekly remaining moved neatly next to the main value on line 1).
  - Left / Right Edge Dock: displays compact reset time (`↻2:10·15:30` / `↻周四15:00`) directly beneath each ring.
  - Hover Glass Popover: widened slightly (`360px`) so each window bar shows both relative countdown and exact clock time (`2:10后 · 15:30重置`), and harmonized popover hover highlights with the user's accent color.

## v0.9.7 (2026-12-07)
- **feat(theme)**: Added customizable **Accent Theme Color** across all 4 themes (Light, Dark, Glass Dark, Glass Light) — defaulting to **Sakura Pink (`#d65c8c`)** — with 7 curated color swatch presets plus a non-modal always-on-top **Custom Color Picker (`QColorDialog`)** in Settings → Appearance.
- **fix(settings-ui)**: Replaced Windows native blue checkboxes (`QCheckBox` & `QListWidget`) with custom rounded indicators filled in the user's accent color and a crisp rendered checkmark icon, harmonized glass right-click menus and dropdown selections, and replaced disabled-grey option buttons with unmistakable solid-accent active pills across Settings (theme cards, window mode, strip style / dock / size, and nav tabs).
- **feat(settings-dnd)**: Replaced `↑`/`↓` arrow buttons in Settings → Top Bar Order with direct **Drag-and-Drop AI Platform Reordering** (`DraggableOrderList` + `QuotaStrip.set_order`) featuring drag handles (`⠿`), official brand icons, and inline show/hide checkboxes.

## v0.9.6 (2026-12-07)
- **fix(updater-ui)**: Converted the update prompt, self-check, and multi-device sync dialogs from application-modal (`exec()`) to **non-modal + always-on-top** (`Qt.NonModal`, `Qt.WindowStaysOnTopHint`) with Win32 `SetWindowPos(HWND_TOPMOST)` + `SetForegroundWindow` (`winutil.bring_to_front`). The update popup now surfaces above fullscreen windows, never freezes the pet's right-click/tray menu, and re-clicking "Check Updates" immediately brings an already-open update dialog back to the very front.

## v0.9.5 (2026-12-07)
- **fix(approval)**: Completely fixed approval/notification cards overlapping or getting stuck unclickable:
  - Detached replaced widgets immediately (`setParent(None)`) in `clear_layout()` and placed long commands in a bounded scrollable viewer so widgets never overlap or push buttons off-screen.
  - Auto-hide `MiniHud` while `ApprovalCard` is visible and offset card placement away from the top `QuotaStrip` and pet body so HUD never covers card buttons.
  - Switched the 600ms misclick lock to `time.monotonic()` with a dedicated unlock timer + 150ms `_on_tick` failsafe unlock, added an always-clickable top-right `×` close button & `Esc` key dismiss, added automatic expiry dismissal, and loosened `PostToolUse` stale-card matching.
- **feat(custom-api)**: Added a safe AST arithmetic formula evaluator (`eval_path_expr`) supporting `+ - * /` and parentheses; upgraded **OpenRouter** preset to `data.total_credits - data.total_usage` (true remaining USD) and **NewAPI / OneAPI** preset to `data.quota / 500000` (USD).
- **feat(notify)**: Added **Monthly Spending Budget** alerts, **System Tray Toast notifications**, and **Async Webhook Push** (auto-adapting Feishu/Lark, WeCom, DingTalk, Discord, Slack, and generic JSON) with a one-click Test Push button in Settings.
- **feat(ux)**: Added **Click-through Mode** (tray, Settings & `Alt+Shift+X` global hotkey), **Multi-monitor unplug recovery** (`screenRemoved`) + **Reset All Window Positions**, live **Skin Thumbnail Preview** in Settings, and clickable **`↗` Official Billing/Usage Portal** links in the top bar popover & context menu.
- **chore(updater)**: Prepared `updater.py` to recognize both `usage-pet-*` and `claude-pet-*` portable ZIP/EXE names ahead of `v1.0.0`.

## v0.9.2 (2026-12-06)
- **fix(pet)**: Fixed a regression introduced in `v0.9.1` where `QMovie.CacheAll` cached frame 0 at native resolution before `setScaledSize()` was applied, causing the pet to repeatedly pulse big/small on every GIF loop when pixel-sharp mode was off or after resizing. `QMovie` now always decodes at native size while `Animator.frame()` caches scaled pixmaps uniformly for both smooth and pixel-sharp modes.
- **chore(license)**: Added MIT `LICENSE`, package metadata, and README license badges.

## v0.9.1 (2026-12-06)
- **perf(pet)**: Replaced the fixed 60 FPS main loop with a **3-tier adaptive frame rate** (`33ms` ~30 FPS while moving/dragging/hopping, `100ms` 10 FPS while stationary, `500ms` 2 Hz when hidden), deduplicated native `move()` / `SetWindowPos` calls across pet/HUD/bubble windows, enabled `QMovie.CacheAll` for pixel GIFs, and paused GIF decoding automatically whenever the pet is hidden.
- **perf(timers)**: Switched `ApprovalCard` (`150ms`), `UsagePanel` (`1s`), and `QuotaStrip` (`2s` fullscreen + `10s` tick) timers to strictly on-demand (stopped whenever hidden/disabled), and eliminated redundant 30s Codex stats disk writes when no transcript files changed.
- **docs(readme)**: Set Simplified Chinese (`README.md`) as the default repository homepage and moved the English README to `README.en.md` (with performance FAQ added to both).

## v0.9.0 (2026-12-06)
- **chore(brand)**: Rebranded the application, installer, UI headers, onboarding wizard, usage share cards, and CLI entry points (`usage-pet` / `usage-pet-cli` alongside backwards-compatible `claude-pet` aliases) to **Usage Pet** (`xShadowMoon/usage-pet`), while keeping `QSettings`, Credential Manager keys, and portable `.exe` update compatibility 100% seamless for existing users.
- **docs(readme)**: Redesigned `README.md` & `README.zh-CN.md` with 4 authentic high-DPI UI showcase screenshots (`docs/screenshots/`), a 30-second beginner Quick Start, a clear platform difficulty matrix, and collapsible FAQ; cleaned up legacy v4.1 screenshots and empty folders.

## v0.8.10 (2026-12-04)
- **feat(ui)**: Upgraded **Claude** (`QuotaPage`), **Codex** (`CodexPage`), and **Gemini / DeepSeek / Copilot / Custom** (`ProvidersPage`) to responsive 2-column Bento layouts in wide window mode so progress bars stay crisp and balanced instead of stretching full-width.
- **feat(glass)**: Expanded the glass opacity slider from `25%–85%` to **`5%–95%`** (default `38%`) and lowered opacity floors across Qt cards, inner glass boxes, top strip sheen, and Windows DWM Acrylic tint for crystal-clear glass.
- **fix(strip)**: Unified upper (5h) and lower (weekly) semicircle arc healthy colors to the same platform brand color (independently turning amber/red when a window drops low).

## v0.8.8 – v0.8.9 (2026-12-04)
- **feat(icons)**: Replaced hand-drawn symbols with 13 authentic official AI brand logos (`128×128` RGBA PNGs with dark/light adaptive variants) embedded directly in `petapp.brand_icons_data` and synced by `updater.py`.
- **feat(strip)**: Added **Small (`26px`) / Medium (`34px`) / Large (`42px`)** top bar size presets (right-click menu & Settings) and redesigned dual-window gauges into split upper (5h) / lower (weekly) semicircle arcs.

## v0.8.6 (2026-12-04)
- **fix(glass)**: Eliminated the Windows 11 Acrylic outer halo border by collapsing outer margins to `0` in glass mode, applying `DWMWA_COLOR_NONE`, and aligning 8px hardware corners.

## v0.8.5 (2026-12-03)
- **feat(onboarding)**: Upgraded `WelcomeDialog` into a 3-step guided wizard (**Appearance & Skin** → **Auto-Detect Local AI Tools** including Claude Code, Codex, Gemini/AG, Gemini CLI, GitHub Copilot, Cursor, OpenCode → **Desktop Mode** `Pet + Strip` / `Pet Only` / `Strip Only`).
- **feat(reports)**: Added `src/petapp/reports.py` and an export toolbar on the Unified Stats page for 1-click **CSV** (UTF-8-SIG Excel-friendly), **JSON**, and themed **PNG usage share cards** (saved & copied straight to clipboard).
- **feat(skins)**: Added community `.petpkg` / `.zip` skin package export & safe import (`export_skin_package`, `import_skin_package`) with zip-slip validation and drag-and-drop support onto the pet or Settings page.
- **feat(dialogue-sound)**: Added `src/petapp/dialogue.py` with 3 built-in dialogue personality packs (**默认元气 Hanaki**, **傲娇模式**, **极简播报**) + custom JSON pack import/template export, custom `.wav` done/waiting chimes, and overnight **Quiet Hours** scheduling.
- **feat(controls)**: Added tray & global hotkey controls for **Pet-Only Hide (keep Quota Strip)** and **Quick Cycle Theme**, plus 1-click **Copy Diagnostic Info** in Settings with expanded multi-agent diagnostics.
- **feat(updater)**: Hardened `updater.py` with strict `.sha256` validation & corrupted archive cleanup plus automatic PowerShell rollback backup (`$Rollback`) if an in-place upgrade fails mid-copy.
- **docs(ci)**: Refreshed bilingual `README.md` / `README.zh-CN.md` with a complete multi-agent support matrix and added an on-demand macOS `.app` build workflow (`.github/workflows/build-macos.yml`).

## v0.7.8 (2026-12-03)
- **feat(agents)**: Added zero-config **GitHub Copilot** live quota provider (`src/petapp/providers/copilot.py`), background local scanners for **OpenCode** (`opencode.db` + JSON fallback) and **Cline / Roo Code** (`taskHistory.json`), and 1-click **Cursor** hook installation (`~/.cursor/hooks.json`).
- **feat(glass)**: Added a real-time **Glass Opacity** slider (`25%–85%`, default `52%`) synced across all windows and native Windows Acrylic blur, plus fixed Qt 6 stylesheet caching on hidden `ApprovalCard` frames.

## v0.7.7 (2026-12-03)
- **fix(actions)**: Added an anti-flicker animation dwell guard (`WORK_STATE_MIN_HOLD_S = 2.8s`) to stop rapid pose flickering during back-to-back tool calls while keeping instant preemption for `waiting`, `done`, `failed`, `idle`, and manual poses.

## v0.7.6 (2026-12-03)
- **fix(glass)**: Delivered true translucent frosted glass across `UsagePanel`, `QuotaStrip`, `ApprovalCard`, `QuotaHud`, `Bubble`, and context menus (eliminating drop-shadow bleed behind glass cards).

## v0.7.5 (2026-12-03)
- **feat(ui)**: Introduced the **Dark Pink (`☾ 暗夜粉`)** theme, renamed the built-in default pixel character to **Hanaki**, redesigned the Unified Stats page into per-platform expandable `PlatformSectionCard` blocks, added Gemini CLI scanner + 1-click hooks, universal `POST /agent/event` self-service connector, Zhipu/MiniMax presets, and daily spending alerts.

## v0.6.0 (2026-11-30)
- **feat(ui)**: Added 1-click **Compact Card ↔ Wide Window** toggle (`⤢` / `⤡`) in `UsagePanel` with independent remembered geometry (wide mode defaults to ~1120×720, resizable up to 1600×900, never fullscreen) and a responsive 2-column `OverviewPage` with a 7-day usage summary.
- **feat(settings)**: Reorganized `SettingsPage` into 6 cleanly separated sections (**外观与皮肤**, **行为与动作**, **顶部余额栏**, **AI 与审批**, **提醒与热键**, **备份与更新**) with a pinned left navigation sidebar in wide mode, compact 2×3 top pills in compact mode, and a live action status & 1-click pose preview bar.
- **fix(actions)**: Fixed pet action switching during active AI work — `PostToolUse` now transitions back to `thinking` (or `agent` if subagents remain), `SessionEnd` resets `base_state` to `idle`, Codex `interrupt` / session removal resets immediately instead of lingering for 150s, permission approval restores the real tool action kind (`running`/`working`/`reading`), and quiet transitions sync immediately without waiting for `_sweep`.
- **feat(hotkeys)**: Added zero-dependency Windows global hotkeys (`src/petapp/hotkeys.py`) for **Boss Key** hide/restore (`Alt+Shift+P`) and **Quick DND** (`Alt+Shift+D`) with tray-click restore and conflict detection.
- **feat(backup)**: Added pure-Python 1-click `.zip` backup & restore (`src/petapp/backup.py`) for settings, data files, and custom skins (`assets/skins/`) with default secret redaction and zip-slip protection.
- **feat(providers)**: Added a generic OpenAI-compatible relay (`credit_grants`) preset to custom providers, and updated bilingual README & Configuration documentation.

## v0.5.1 (2026-11-30)
- **feat(sync)**: Built multi-device sync client (`AgentWorker`) directly into the desktop pet UI (**⇄ 多设备同步** page + quick **⇄ 同步** shortcut in Settings) — no `tools\agent.bat` or manual `agent_config.json` editing required. Supports 1-click pairing code copy/auto-split, live connection test, immediate push, and instant address editing.
- **fix(sync)**: Filtered out unusable `169.254.x.x` link-local virtual adapter IPs from `sync_hub.local_addresses()` and prioritized Tailscale / `192.168.x.x` LAN addresses.
- **fix(ui)**: Scoped `QScrollArea` viewport transparent stylesheet to `QWidget#qt_scrollarea_viewport` so `#primary` rose buttons keep full contrast in Light mode.

## v0.5.0 (2026-11-30)
- **feat(strip)**: Made the top quota bar freely reorderable — fixed `QuotaStrip.move_provider()` skipping disabled providers, added direct cell right-click move/pin-first actions, and added a visual `↑/↓` & visibility order editor in Settings (`⚡ 常用设置`).
- **feat(packaging)**: Added a zero-admin Windows One-Click Installer (`packaging/claude-pet.iss`, Inno Setup 6) built alongside the portable ZIP in `release.yml` (creates desktop/start menu shortcuts and clean uninstaller automatically).
- **feat(ui)**: Added an all-in-one **Overview** page (`❖ 总览`) summarizing all enabled AI quotas/balances in the user's strip order with click-to-open cards, plus friendly empty-state action cards in `QuotaPage`.
- **feat(skins)**: Bundled 2 additional original 16-bit pixel preset skins under `assets/presets/` (**像素橘猫** `preset/cat` and **赛博小机** `preset/bot`) and enabled drag-and-drop import of sprite sheets, GIFs, or skin folders onto the pet or Settings page.
- **feat(diagnostics)**: Added a 1-click **Copy Diagnostic Info** button in the GUI self-check dialog with automatic secret/API-key redaction.

## v0.4.8 (2026-11-30)
- **feat(onboarding)**: Added first-launch local AI auto-discovery (`~/.claude`, `~/.codex`, Antigravity) and a 1-screen themed Welcome card (`src/petapp/onboarding.py`) with 1-click in-app Claude Code connection (no `.bat` scripts required).
- **feat(settings)**: Simplified Settings (`⚙`) into beginner-first top-level cards (3×3 visual skin editor, 6 everyday switches, 1-click Claude Code connect/disconnect & GUI self-check, version & update) while folding power-user knobs into a collapsed `🔧 高级选项` drawer.
- **feat(updater)**: Added silent daily background update checks (once per 24h) with a subtle `⚙•` badge and one-time gentle bubble when a newer release is available, plus `tools/` mirroring in `apply_update.ps1`.
- **feat(packaging)**: Embedded a custom multi-size pixel `app.ico` into `claude-pet.exe` and `claude-pet-cli.exe`, and moved helper `.bat`/`.cmd` scripts into `tools/` inside the portable ZIP for a clean root directory.
- **fix(ui)**: Fixed horizontal text cutoff on the Settings page after switching light/dark theme via `_FitScrollArea` width clamping and horizontal `QSizePolicy.Ignored` on skin controls.
- **fix(assets)**: Regenerated `assets/default/06_idle.gif` blink frame 3 directly on the base sprite grid so the character no longer jumps in scale when blinking.

## v0.4.7 (2026-11-29)
- **fix(updater)**: Replaced detached `cmd.exe` updater (`timeout` failure without console) with a UTF-8 BOM PowerShell self-updater (`apply_update.ps1`) that reliably waits for process exit, verifies `claude-pet.exe` & `_internal\python312.dll` unlock before copying, logs to `data\updates\update.log`, and cleanly restarts.
- **fix(tray)**: Hide system tray icon cleanly on `quit_app()` to prevent ghost tray icons on Windows restart.
- **ci(release)**: Added a live frozen `claude-pet.exe` startup smoke test to `release.yml` before publishing releases.

## v0.4.6 (2026-11-29)
- **feat(ui)**: Replaced cramped `◈` button with an equal dynamic provider icon bar (`Claude`, `Codex`, `Gemini`, `DeepSeek`, custom APIs, plus `＋` manage button); clicking any provider opens its dedicated view directly.
- **feat(skins)**: Added an inline 3×3 visual action-slot grid in Settings (`⚙`) so users can click any action image directly to swap GIF / PNG / WebP files and rename skins inline.
- **feat(providers)**: Prioritized non-zero DeepSeek currencies (hiding `$0.00` when another currency has balance) and removed raw English quota descriptions from Antigravity/Gemini cards.
- **fix(behavior)**: Mapped `web` and `bye` away from the napping sprite (`04_smile.gif`) and restricted random wandering/walk animation strictly to `idle` state.
- **feat(bubble)**: Dynamic 5s–14s reading duration with cursor hover-to-pause (while preserving click-through), stripped shell prefixes & markdown noise from tool/reply summaries.

## v0.4.5 (2026-11-29)
- **feat(ui)**: Visual 2-column System dashboard with `RingGauge` and `MiniSparkline`, compact icon top bar, opaque dark-mode card, and auto-hidden disabled Codex tab.
- **fix(updater)**: Fixed `make_url_opener()` callable invocation in `updater.py`.

## v0.4.4 (2026-11-29)
- **feat(skins)**: Multi-skin manager (`assets/skins/<name>/`, built-in `default`, legacy root fallback) with instant switching.
- **feat(settings)**: Unified scrollable Settings page (`⚙`) and slim right-click menu.
- **feat(updater)**: One-click in-app self-updater preserving `data/` and custom skins.
- **feat(strip)**: Automatically hide disabled providers from the top quota strip.

## v0.4.3 (2026-11-29)
- **feat(assets)**: Bundled original 16-bit pixel default pet (`assets/default/`), AI prompt guide (`docs/ASSET-PROMPTS.md`), zero-dependency sprite sheet slicer (`sprite_slicer.py`), and pixel-sharp rendering mode.

## v0.4.2 (2026-11-29)
- **feat(providers)**: Antigravity / Gemini dual-channel quota provider (local RPC + Google OAuth PKCE), global proxy, universal quota alerts, custom POST presets, light/dark themes, auto-hiding strip, and Windows portable ZIP releases.

## v4.1 / v4.0 / v3.x
- Top quota strip, pluggable provider architecture, DeepSeek balance, custom HTTP APIs, multi-device LAN/Tailscale sync hub & agent, Codex dual-assistant support, hover quota HUD, and Claude Code hooks/approval cards.
