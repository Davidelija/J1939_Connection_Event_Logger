# Design change log

Every change to the design made during development is recorded here, in order. The baseline is the specification as of the Nov 10, 2026 cut-over: the requirements, hand-off (decisions X1 to X42 in its decision log), log format, module contracts (`docs/modules.md`) and error table. Entries continue from DC-1.

Read this file at the start of every session, after `CLAUDE.md`.

## Rules

1. **No silent deviations.** Any code that departs from the requirements, a module contract, the log format or the error table needs an entry here first. Claude Code may write the entry as **proposed**; it does not build on a proposed change. It either works on something else or stops and asks.
2. **Who approves.** A project member (Vaughan Lynn or Elijah Umaru) changes the status to **accepted** or **rejected**, with their name and the date. Claude Code never accepts its own proposal.
3. **Specs change in the same pull request.** When an entry is accepted, the affected documents are edited in the same change as the code, so the specs always describe the current design. This log records what moved and why; it does not replace the specs.
4. **Contracts are versioned.** A change to a module's inputs, outputs, errors or config keys raises that module's contract version in `docs/modules.md` and names it here.
5. **Formats.** A change to a record, field or file format follows `CLAUDE.md` rule 7 (update `docs/log-format.md` first, raise the format version once a release has shipped, add a format history line).
6. **Nothing is deleted.** Rejected and superseded entries stay, so the same idea is not proposed twice. A later entry that replaces an earlier one says "supersedes DC-n".
7. **Open questions** are proposed entries with "Question:" in the change line, so there is one place to look.
8. **Releases.** Each tagged release's `CHANGELOG.md` entry lists the DC entries it includes.
9. **Parallel sessions.** A proposed entry takes a provisional ID, `DC-new-<yyyymmdd>-<topic>`, so two sessions never collide; the next free number is assigned when it is accepted and merged. Each session works on its own branch (one per build step or module) and claims it in the pull request title.

## Entry template

```markdown
## DC-n — <short title>  (proposed | accepted | rejected | superseded by DC-m), <date>
- **Raised by:** <person, or Claude Code with the build step and pull request>
- **Decided by:** <name, date> (blank while proposed)
- **Change:** <what is different from the baseline or the last entry>
- **Why:** <the evidence or reason: a test result, a bench measurement, a review finding>
- **Affects:** <requirement IDs; modules and their new contract versions; config keys; record types; files>
- **Docs updated in the same change:** <requirements.md, modules.md, log-format.md, errors.md, user-manual.md, ...>
- **Tests:** <tests added or changed, named by requirement ID>
```

## Entries

## DC-30 — The Raspberry Pi is the bench logger; the Beacon is the witness and device stand-in  (accepted, 2026-12-05)
- **Raised by:** Claude (chat session with Elijah Umaru, 2026-12-05), after the bench was rebuilt
- **Decided by:** Elijah Umaru, 2026-12-05 (chose the Pi as the logger in the chat session; one reviewer is enough)
- **The problem:** build step 2a (the Beacon go/no-go) has not been run: the results sheet in `docs/step-2a-procedure.md` and the "2a. Beacon go/no-go" row in `docs/reviews.md` are empty. There is no `platform/beacon.py` and no `release/` yet. Whether the Beacon gives SocketCAN, listen-only, a usable Python and free CAN channels is still unknown, and the semester deadline leaves no time to find out before the acceptance tests. Decision X21 allows the backup platform only after the Beacon fails the go/no-go.
- **Change (accepted):**
  - **Logger hardware on the bench:** a Raspberry Pi 4 (the backup-platform class in `docs/porting.md` §2) with a PEAK PCAN-USB adapter as the logger's interface (`can1` on the Pi). A second USB-CAN adapter (`can0` on the Pi) is a spare recorder and the bus-error source for the NP-18 tests. This is chosen for schedule, not because the Beacon failed; step 2a stays open and X21's order (Beacon first) is set aside for the bench.
  - **The Beacon's role:** the bench witness (channel 0, `candump`) and device stand-in (channel 1: address claims, requests, contests and flagged control PGNs sent with can-utils), the roles `docs/test-bench.md` gave Beacon 2.
  - **New platform implementation:** `src/j1939logger/platform/pi.py`, `PiPlatform`, a subclass of `DesktopPlatform` that keeps its raw socket, paths and host clocks and changes: `open_can` sets listen-only or normal mode on the controller with `ip link` (down, `type can bitrate <rate> listen-only on|off restart-ms 0`, up) before opening the socket, and raises `can_down` if that fails (needs root); `bitrate_check` confirms the interface's configured 250 or 500 kbit/s from clean received frames (error-active, at least 10 frames since the first sample, no receive or bus error counted), sampling `ip -details -statistics -json` at most every 0.5 s and never blocking; `set_light` drives the board's activity LED through sysfs and counts failures instead of raising; `watchdog_kick` and the first `on_wake` send `WATCHDOG=1` and `READY=1` to systemd's `NOTIFY_SOCKET`; `fault(op)` does nothing.
  - **Entry point:** `main` gains `--platform desktop|pi` (default `desktop`) and `--bitrate` (default 250000).
- **Known limitations (recorded gaps):**
  - **No bit-rate search (A1, SC-2):** the Pi confirms the bit rate set on the interface; it does not try 250 and then 500 kbit/s. A1 is run at each rate by setting it first.
  - **No real-time clock (HW-7, PLT-3, A7):** the Pi 4 has none. `rtc_ok()` is True when `/dev/rtc0` exists (an added RTC module) or systemd-timesyncd reports the clock synchronized, and the reading is reported with source `rtc`. Without network or an RTC module the logger runs on elapsed time. A7 is a gap unless a module is fitted.
  - **Termination (HW-2):** the PEAK adapter has no switchable termination; the bench's own termination is used and the adapter adds none.
  - **Bench only.** The Pi's supply input is not a truck supply (6 to 32 V, cranking dips); nothing here moves the logger onto a vehicle.
- **Why:** the Pi runs the merged code with a recent Python, systemd and root, and `DesktopPlatform` already opens real SocketCAN sockets, so the acceptance tests can start the same night. The only parts `vcan0` could not test (controller listen-only and a confirmed bit rate) are the parts this entry adds.
- **Affects:** NP-1, NP-2, NP-17, SC-2, PLT-1, PLT-2, STS-1, STS-18, HW-2, HW-7, PLT-3 (bench results on the Pi); `platform` contract unchanged (`PiPlatform` implements the same nine functions; `docs/modules.md` names it); `main` (two new options); no record, format or config key change.
- **Docs updated in the same change:** `docs/test-bench.md` (the rebuilt bench, roles and remote working), `docs/porting.md` (the Pi is the bench platform), `docs/modules.md` (platform purpose names the Pi implementation), `docs/module-map.md`, `CHANGELOG.md`.
- **Tests:** `tests/unit/test_pi_platform.py`, with a fake `ip` that keeps the link's state, so no hardware is needed: `test_SC_6_pi_platform_conforms_to_platform_protocol`, `test_NP_1_pi_open_listen_only_sets_controller_mode`, `test_NP_2_pi_normal_mode_turns_listen_only_off`, `test_NP_1_pi_mode_already_set_leaves_link_alone`, `test_NP_1_pi_mode_change_refused_raises_can_down`, `test_PLT_1_pi_missing_interface_raises_can_missing`, `test_SC_2_pi_bitrate_confirmed_after_clean_frames`, `test_SC_2_pi_bitrate_errors_restart_the_count`, `test_SC_2_pi_bitrate_not_confirmed` (no bit rate, 125 kbit/s, error-passive), `test_SC_2_pi_bitrate_check_is_throttled`, `test_STS_1_pi_light_patterns_drive_the_led`, `test_STS_1_pi_light_failure_is_counted_not_raised`, `test_STS_18_pi_watchdog_and_ready_notify_systemd`, `test_HW_7_pi_clock_valid_with_rtc_or_synchronized_clock`, `test_LOG_22_pi_fault_does_nothing_on_hardware`, `test_DC_30_main_selects_pi_platform`. The real controller behaviour is checked on the bench in A1, A2 and A8.

## DC-29 — A laptop script that runs the step 2a checks on both Beacons  (accepted, 2026-11-17)
- **Raised by:** Claude Code, branch `bench-docs` (after `docs/step-2a-procedure.md`; asked for by Vaughan Lynn)
- **Decided by:** Vaughan Lynn, 2026-11-17 (accepted in the Claude Code session; one reviewer is enough, so no further confirmation is needed)
- **The problem:** step 2a (`docs/step-2a-procedure.md`) is 32 checks typed by hand on two Beacons, with every output saved through `tee`, copied back with `scp` and judged against a pass condition. That is half a day of typing with room for slips (a missed `tee`, a check run on the wrong unit, a pass condition misread).
- **Change (accepted):** a new developer-owned tool, `tools/step2a.py`, run on the maintenance laptop:
  - **Where it runs:** on the laptop, standard library only (Python 3.9), driving both Beacons over SSH with the system OpenSSH client (`ssh`, `scp`), as `j1939ctl` does. Nothing is installed on the Beacons, so it works even if B2 finds no Python there.
  - **What it does:** runs each check in the procedure's order with the procedure's exact commands, saves each output to `docs/test-evidence/2a_<date>/<check>.txt` on the laptop, judges the pass condition where a machine can, and writes `docs/test-evidence/2a_<date>/results.md`: the procedure's results sheet, pre-filled with a suggested Pass, Fail or Gap and the evidence for it. The operator confirms or changes each suggestion before the sheet is final.
  - **Automatic** (about 22 checks): B1, B2, B5, A1, A2 (lists the services; stopping them is confirmed by the operator), A3, A4, A5, A8, A9, A10, B3 and B4 (from wheel folders given on the command line), B6 (installs, checks and removes the watchdog test unit), C1, C4, D1, D2, E1 (lists the LEDs and blinks one for the operator to watch), F2 to F6.
  - **Guided** (the tool prompts, waits for Enter, then checks): A6 and A7 (disconnect Beacon 2 or short the bus), C2, C3 and B7 (power off for 10 minutes and on again; the tool then compares the clocks and finds `hctosys`), F1 (plug in the cable).
  - **Manual only, recorded through prompts:** G1 (datasheet temperature range), G2 (no terminator on the tap), and confirming by eye that the LED blinks.
  - **Go/no-go:** if A1, A3 or A4 fails, it stops, writes the sheet so far with **No-go**, and points to the backup platform (X21).
- **Safety:** the only frames it sends are the procedure's own: `cangen` from Beacon 2 in A2, A3, A5, A6 and A9, and the single Request for Address Claim in A4. Before the first CAN check it asks the operator to confirm the setup is the bench, not a vehicle, and it refuses `--host` addresses not given on the command line. At the end, or on Ctrl-C, it puts both CAN interfaces back to 250 kbit/s, normal mode, termination off, and removes its test units.
- **Command line:** `python tools/step2a.py --beacon1 <host> --beacon2 <host> --can can0 --wheels <dir> [--crypto <dir>] [--only A1,A3] [--resume <folder>]`. `--resume` continues a run after the power-off or on a second day.
- **Why:** it cuts the run to about an hour or two, most of it the 10-minute power-off; it makes every run record the same evidence in the same place; and it applies the procedure's pass conditions the same way every time. The procedure stays the reference: the tool runs what it says, and a person can still run any check by hand.
- **Ownership:** DC-4 lists the developers' areas as `src/`, unit and contract tests, `tools/check_verification.py`, CI and docs; `tools/troubleshooting.py` was added by DC-22. This entry adds `tools/step2a.py` and its tests to the developers' areas. `bench/` (procedures A1 to A8 and the checklists) stays with the test-script writers; the tool serves step 2a only.
- **Affects:** `tools/step2a.py` (new); `docs/step-2a-procedure.md` (a "Run it with the script" section; the manual steps stay); `docs/module-map.md`; `docs/handoff.md` (repository layout). No requirement, contract, record or format change; nothing in `src/` changes.
- **Built as:** `tools/step2a.py` (standard library only). B3 and B4 copy the wheel folders to the Beacon with `scp` instead of a USB stick. An interrupted run removes the watchdog test unit but keeps the boot test unit, which the power-off checks need on `--resume`; a finished or no-go run removes both. `--only A7,C1` reruns single checks into the same evidence folder.
- **Docs updated in the same change:** `docs/step-2a-procedure.md` ("Run it with the script"), `docs/module-map.md`, `docs/handoff.md` (repository layout), `CHANGELOG.md`.
- **Tests:** in `tests/unit/test_step2a.py`, with a fake SSH runner that replays recorded command output, so no Beacon is needed: `test_DC_29_each_check_runs_the_procedures_commands_and_saves_evidence`, `test_DC_29_pass_conditions_judge_recorded_outputs` (pass and fail samples for A1, A3, A4, A8, A9, A10, B2, B6, C2, C3, D1, F5), `test_DC_29_go_no_go_stops_after_a1_a3_or_a4_fails` (A1 and A3 cases), `test_DC_29_results_sheet_matches_the_procedures_sheet`, `test_DC_29_cleanup_restores_the_interfaces_and_removes_test_units`, `test_DC_29_refuses_to_send_without_the_bench_confirmation`, `test_DC_29_resume_continues_after_the_power_off`. The tool is first used for real on the step 2a bench day; anything it gets wrong there is fixed before its results are recorded. The tool is first used for real on the step 2a bench day; anything it gets wrong there is fixed before its results are recorded.

## DC-28 — `bench/checklists.md`: one observer is enough  (accepted, 2026-11-17)
- **Raised by:** Claude Code, branch `cleanup-feed`, after Vaughan Lynn dropped every two-person requirement on 2026-11-17 (`docs/reviews.md`)
- **Decided by:** Vaughan Lynn, 2026-11-17 (accepted in the Claude Code session; one reviewer is enough, so no further confirmation is needed)
- **Change:** in `bench/checklists.md`, the Observer convention "the person who watched or inspected, not the person who ran the step (two people where possible: Vaughan Lynn, Elijah Umaru)" becomes "the person who watched or inspected: Vaughan Lynn or Elijah Umaru; one person is enough, and may be the person who ran the step". No checklist item changes.
- **Why:** the project now accepts one reviewer, Vaughan Lynn or Elijah Umaru, for everything, including safety-critical paths and DC confirmations (`docs/reviews.md`, 2026-11-17). `bench/checklists.md` is the last document asking for two people.
- **Who changes it:** `bench/` belongs to the test-script writers (DC-4); a change from the developers' side needs this entry. The developers made the one-line edit in the same pull request (`cleanup-feed`, PR #43); the test-script writers are told in the PR.
- **Affects:** `bench/checklists.md` (the Observer line only). No requirement, contract, record or format change.
- **Docs updated in the same change:** `bench/checklists.md`, `CHANGELOG.md`.
- **Tests:** none.

## DC-27 — A public seam for feeding frames to the logger in level 2 tests  (accepted, 2026-11-17)
- **Raised by:** Claude Code, branch `qc-fixes-4` (QC-4: the test-writers brief tells level 2 tests to call the private `Capture._ingest`)
- **Decided by:** Vaughan Lynn, 2026-11-17 (option (a) accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-17, in the PR #42 review, as reported by Vaughan Lynn in the session)
- **The problem:** level 2 (component) tests run `session` in-process and need to put frames on the "bus". Today the developers' session tests call `session.capture._ingest(frame)`, a private method of `capture.py`, and `docs/test-writers-brief.md` points the test-script writers at it. A private name can change without a DC, and it skips `capture`'s socket receive path (kernel timestamps, the SO_RXQ_OVFL drop count, the receive buffer).
- **Change (option (a), accepted):** `DesktopPlatform` gains a frame feed for tests:
  - `DesktopPlatform(..., feed=True)` makes `open_can()` return an in-memory socket instead of opening `vcan0`;
  - `platform.feed(frames, drops=None)` queues `Frame`s on it; `recvmsg` hands them to `capture` one at a time with the ancillary data a real SocketCAN socket gives (`SO_TIMESTAMP` from `Frame.ts_kernel`, `SO_RXQ_OVFL` from `drops`), and times out when the queue is empty;
  - `send()` on that socket records what the logger transmits (`platform.sent_frames`: mono time, CAN ID, data), as the session tests' `RecordingSocket` does today;
  - the fault plan's socket faults (`can_down`, `enobufs`) apply to it as to a real socket.

  `capture` and the `Platform` Protocol do not change: the feed exists only on the desktop implementation. The `platform` contract (`docs/modules.md` §4) gains the feed under its test seam, and `docs/test-plan.md` §3 lists it with the other injection points (time, faults, commands).
- **Option (b), not chosen:** make `Capture._ingest` public as `Capture.ingest(frame, drops=None)`. Smaller, but it changes the contract of `capture.py`, which is safety-critical (DC-25), and level 2 tests would still bypass the socket path.
- **Why (a):** level 2 is meant to exercise the logger as it runs (test plan §2); feeding through a socket keeps `capture`'s receive path, timestamps and drop counting under test, and keeps the seam inside `platform`, where hardware stand-ins already live (fault plan, `FakeClock`).
- **Affects:** `platform` (desktop implementation only; the `Platform` Protocol unchanged); `docs/modules.md` §4 (`platform` test seam) and §5; `docs/test-plan.md` §3 (injection points); `docs/test-writers-brief.md` (use the feed, not `_ingest`). No requirement, record or format change. `platform/` is safety-critical (DC-25): the change needs a code-owner review.
- **Built as:** `DesktopPlatform(..., feed=True)` and `feed(frames, drops=None) -> bool`. `feed()` returns once `capture` has taken in every frame fed so far (it waits until `capture` asks the socket for its next frame), so the next `session.step()` sees them; it returns False if no socket is open yet (the frames wait in the queue) or `capture` stopped reading (for example after `can_down`). The kernel timestamp is the one that gives back each frame's `ts_mono` under the platform clock. `platform` contract v2 to v3 (test seam only; the `Platform` Protocol is unchanged).
- **Docs updated in the same change:** `docs/modules.md` (`platform` v3 test seam), `docs/test-plan.md` §3 (injection points), `docs/test-writers-brief.md`, `CHANGELOG.md`.
- **Tests:** `test_DC_27_feed_delivers_frames_through_capture_with_timestamps`, `test_DC_27_feed_reports_drops_as_kernel_drops`, `test_DC_27_feed_records_what_the_logger_sends`, `test_DC_27_socket_faults_apply_to_the_feed`, `test_DC_27_a_session_on_the_feed_logs_a_new_device` (in `tests/unit/test_desktop_platform.py`). The developers' session tests moved from `_ingest` to the feed in the follow-up `cleanup-feed` (all 71 calls in 9 files).

## DC-26 — At `train start`, ask VIN and identity again, as a bounded exception to NP-14  (accepted, 2026-11-14)
- **Raised by:** Claude Code, branch `qc-fixes-3` (QC finding R1: NP-12 and NP-13 disagree with NP-14)
- **Decided by:** Vaughan Lynn, 2026-11-14 (option (a) accepted in the Claude Code session; recorded by Claude Code; confirmed by Vaughan Lynn and Elijah Umaru, 2026-11-14, in the PR #36 review, as reported by Vaughan Lynn in the Claude Code session)
- **The conflict:** NP-12 asks for VIN "at every session start and during training"; NP-13 asks for identity "from every device during training". NP-14 says a failed request is not repeated in the session, and `requests` also asks each (PGN, destination) only once per session. Training starts mid-session (`train start`), so today:
  - VIN is not requested again at `train start`; only the session-start request counts.
  - A device already on the bus when training starts is asked for identity only if its NAME was unknown when it connected. On a retrain, the known ECUs are never asked, so the new inventory has no self-reported identity for them (TRN-7).
  - Only devices first seen during training are asked, as NP-13 intends.
- **Change (option (a), accepted):** at `train start`, `session` calls a new `requests.training_start(present)`:
  - VIN (65260) is requested again from `requests.vin_sa`;
  - Component ID, Software ID and ECU ID are requested from every device present (every address with a claimed NAME this session), except the logger itself;
  - a (PGN, destination) that already **replied** this session is not asked again; its reply is reused;
  - a (PGN, destination) that **failed** this session (NACK or no reply) is asked once more. This is the stated exception to NP-14, and happens at most once per `train start`; if it fails again it is not repeated for the rest of the session.

  Every request still goes through `transmit` with the 10 frames/s and one-outstanding-per-destination limits (NP-16), and only for PGNs on `requests.allow_list` (NP-9).
- **Option (b), not chosen:** reword NP-12 to "at every session start" and NP-13 to "and from every device first seen during training", and leave the code unchanged. A retrain then keeps no fresh self-reported identity for ECUs already present.
- **Why (a):** training builds the known-good inventory, and TRN-7 says each entry holds the device's self-reported identity. Under (b) a retrain on the same truck produces entries without it. The extra traffic is bounded: one VIN request plus at most three requests per device present, once per `train start`, inside the rate cap.
- **Affects:** NP-12, NP-13, NP-14 (text); `requests` contract v1 to v2 (new `training_start(present)`); `session` (calls it from `train_start`); `docs/modules.md`; `docs/test-plan.md` (a COM-09 note).
- **NP-14 new text (a):** "... and shall not repeat a failed request in the same session, except that `train start` asks each failed identity or VIN request once more (NP-12, NP-13)."
- **Docs updated in the same change:** `docs/requirements.md` (NP-12, NP-13, NP-14), `docs/modules.md` (`requests` v2), `docs/verification.md`, `docs/test-plan.md` (COM-09), `CHANGELOG.md`.
- **Built as:** `requests.training_start(present)` (v2), called by `session` from `train_start` with every other address holding a claimed NAME; identity replies already received this session are passed to training (reused). VIN follows the same rules: asked again unless it already replied.
- **Tests:** `test_NP_12_train_start_requests_vin_again`, `test_NP_12_train_start_requests_vin_unless_it_already_replied`, `test_NP_13_train_start_asks_identity_from_every_device_present`, `test_NP_14_train_start_repeats_a_failed_request_once_and_never_again`, `test_NP_14_train_start_does_not_ask_again_for_an_answered_request`.

## DC-25 — Add the transmit decisions in `session`, and `capture`, to the safety-critical paths  (accepted, 2026-11-14)
- **Raised by:** Claude Code, branch `dc-codeowners` (found after QC items 6 and 11: the NP-18 guard moved into the `session` package)
- **Decided by:** Vaughan Lynn, 2026-11-14 (accepted as proposed in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** `docs/modules.md` §2 names the safety-critical paths that need a review by Vaughan Lynn or Elijah Umaru on every change: `transmit`, allow-list validation in `config`, hashing in `eventlog`, and `platform`. Proposed: add
  - `session/can.py`: the bit-rate switch to normal mode (NP-1, NP-2, NP-17), turning transmit on, the NP-18 guard `_tx_call` and `_transmit_off`;
  - `session/core.py`: listen-only at session start, the NP-3 bus-state path, the NP-19 restart guard and building `Transmit`;
  - `capture.py`: listen-only mode and the send handle it gives `transmit` (NP-1, rule 4);
  - `tests/contract/`: the checks that only `transmit` sends and only `session` hands it the send handle (rule 4, DC-12), so they cannot be weakened unreviewed;
  - `.github/CODEOWNERS` itself, so the list cannot be shortened unreviewed.

  `.github/CODEOWNERS` gets the same paths with `@vaughan2017 @Davidelija`. A contract test, `test_DC_25_codeowners_covers_every_safety_critical_path`, reads the list in `docs/modules.md` §2 and fails if a path in it is missing from `.github/CODEOWNERS`.
- **Why:** Since the session split (PR #31) and the NP-18 fallback (PR #32), code that decides whether the logger transmits lives in `session/can.py` and `session/core.py`. Neither is in CODEOWNERS, so once branch protection requires code-owner review, a change there would still need no project-member review. The same holds for `capture.py`'s listen-only mode and for the contract tests that enforce rule 4.
- **Alternative (not chosen):** list the whole `session/` package. Simpler, but every change to commands, card handling or identification would then need a code-owner review too.
- **Affects:** `docs/modules.md` §2 (the safety-critical sentence); `.github/CODEOWNERS`; `docs/handoff.md` (the repository layout line for CODEOWNERS). No requirement, contract, record or format change; no module contract version change.
- **Docs updated in the same change:** `docs/modules.md` (§2 names every safety-critical path by file), `docs/handoff.md`, `.github/CODEOWNERS`, `CHANGELOG.md`, `docs/reviews.md`.
- **Tests:** `test_DC_25_codeowners_covers_every_safety_critical_path` and `test_DC_25_every_safety_critical_path_exists` in `tests/contract/test_codeowners.py`.

## DC-23 — The rate limits are config parameters that can lower the release cap but never raise it  (accepted, 2026-11-14)
- **Raised by:** Claude Code, branch `docs-qc-2` (QC report, after the QC-1 fixes in PR #30)
- **Decided by:** Vaughan Lynn, 2026-11-14 (accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** Wording only; the code already does this (QC-1, PR #30). NP-16's last sentence, "Both limits are config parameters.", becomes "Both limits are config parameters that may lower, but never raise, the release values of 10 frames per second and one outstanding request per destination; a config that asks for more, zero or a negative value is refused." The `transmit` contract's rate-cap rule (`docs/modules.md`) names the release values (`RELEASE_MAX_FPS` 10, `RELEASE_MAX_OUTSTANDING` 1 in `transmit.py`), says `config.validate` refuses a higher, zero or negative value and that `Transmit` clamps to the release value. The config table in `docs/requirements.md` notes "maximum; can only be lowered" against `transmit.max_frames_per_s` and `transmit.max_outstanding_per_dest`.
- **Why:** The requirement and the contract still read as if a config could set any rate, which disagrees with CLAUDE.md rule 4 ("never raise the rate cap") and with the code since QC-1. The specs should say what the code does.
- **Affects:** NP-16 (text only); `transmit` and `config` contracts (wording; no change to inputs, outputs, errors or keys, so no version change); config keys `transmit.max_frames_per_s` and `transmit.max_outstanding_per_dest` (description only).
- **Docs updated in the same change:** `docs/requirements.md` (NP-16 and the config table), `docs/modules.md` (`transmit` and `config`), `CHANGELOG.md`. The user manual does not list these keys.
- **Tests:** none new; already `test_NP_16_config_cannot_raise_the_rate_cap`, `test_NP_16_config_rejects_zero_or_negative_rate_limits`, `test_NP_16_transmit_clamps_to_the_release_cap`.

## DC-24 — The in-process session tests count as level 2 until `tests/component/` exists  (accepted, 2026-11-14)
- **Raised by:** Claude Code, branch `docs-qc-2` (QC report: the component and replay test levels are empty)
- **Decided by:** Vaughan Lynn, 2026-11-14 (accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session)); the first option was chosen
- **Change:** Until the test-script writers add `tests/component/` and `tests/replay/` (`docs/test-plan.md` §2, DC-4), the session tests in `tests/unit/test_session_*.py` are recorded as the level 2 (component) evidence. They already run as the test plan defines level 2: `session` in-process with `DesktopPlatform(fault_plan)` and `FakeClock`. `docs/test-plan.md` §2 gets a note saying so, and each COM case in §5 names the session tests that cover it today, or "not covered" where none does. Level 3 (replay, `canplayer` on `vcan0` with `ecu_sim` and the witness) is **not** claimed as covered: the two vcan tests (`test_NP_9_witness_on_vcan0_sees_only_allowed_frames_within_the_rate_cap`, `test_SC_2_...`) are listed as partial. The developer does not write in `tests/component/` or `tests/replay/` (DC-4); those stay with the test-script writers, and this note is removed when they land.
- **Alternative (not chosen):** leave levels 2 and 3 empty and mark every COM case "waiting for the test-script writers".
- **Why:** The test plan names four levels; levels 2 and 3 have no folders yet, so the QC report reads them as missing. Much of level 2 is in fact exercised, but under `tests/unit/`, which the plan does not say.
- **Affects:** `docs/test-plan.md` §2 and §5 (the COM table's coverage), `docs/verification.md` (Evidence column notes). No requirement, contract or format change.
- **Docs updated in the same change:** `docs/test-plan.md` (§2 note; §5 coverage table), `docs/verification.md` (a note under the matrix), `CHANGELOG.md`.
- **Tests:** none new.

## DC-22 — The troubleshooting table is generated from docs/errors.md, with an Operator column  (accepted, 2026-11-14)
- **Raised by:** Claude Code, branch `docs-troubleshooting` (CLAUDE.md rule 11)
- **Decided by:** Vaughan Lynn, 2026-11-14 (generator, markers and CI check accepted, and the Operator column chosen, in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** `docs/errors.md` gains a last column, **Operator**: what the operator should do, in plain words, one line per row. `tools/troubleshooting.py` reads the table and writes the user manual's troubleshooting table (light, what happened, what the logger does, what to do) between `<!-- troubleshooting:start -->` and `<!-- troubleshooting:end -->`; `--check` fails when the manual is out of date, and CI runs it. Parsers of `docs/errors.md` accept the extra column (`tools/check_verification.py`, the Kind contract test).
- **Why:** CLAUDE.md rule 11 says the troubleshooting table is generated from `docs/errors.md`; the table had no column for the operator's next step.
- **Affects:** `docs/errors.md` (Operator column), `docs/user-manual.md` (section 6), `tools/troubleshooting.py`, `tools/check_verification.py`, CI. No record or format change.
- **Docs updated in the same change:** the files above, `docs/module-map.md`, `CHANGELOG.md`.
- **Tests:** `test_DC_22_*` in `tests/unit/test_troubleshooting.py`.

## DC-21 — Step 7 freeze: protocol commands, operator identity, login records, retrieval, status file and light, unreviewed events, config push, restart and retrain, the laptop package, the report  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 7 freeze, branch `step-7-freeze`
- **Decided by:** Vaughan Lynn, 2026-11-14 (all ten items accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** how step 7 fills what the specs left open:
  1. **Protocol commands (STS-23).** `cmdserver` accepts these `cmd` values, one at a time, run by the main loop: `status`, `login`, `logout`, `train_start`, `train_status`, `train_finish`, `train_confirm` (`apply`), `events` (`all`), `approve` (`event`, `warning_shown`), `remove` (`entry`, `pgn`, `direction`, `warning_shown`), `clear` (`events`, `disposition`), `config_show`, `config_push` (`config`, `confirm`), `inventory_show`, `retrieve_list`, `retrieved` (`files`, `chain`, `last_hash`), `restart` and `retrain`. Each reply is the contract's `{"proto":1,"ok":...}` shape; a refusal carries `error` and `next` (LAP-15). The laptop-only commands (`inventory export`, `report`) never reach the logger. The socket is `/run/j1939-logger/cmd.sock` on the Beacon, and `main --socket PATH` elsewhere.
  2. **Operator identity (STS-5).** `j1939cmd` reads the key fingerprint from the file named by `SSH_USER_AUTH` (OpenSSH `ExposeAuthInfo`) and maps it to a name with the fingerprint-to-name file (`/etc/j1939-logger/operators`, kept by `release/keys.sh` in step 8; `--operators PATH` in tests). An unknown fingerprint, or none, is refused for every changing command.
  3. **Login records.** Each `j1939ctl` run sends `login` first and `logout` last, so `operator_login` and `operator_logout` bracket the commands of one run, with connection type "ssh" and the laptop tool version.
  4. **Retrieval (LAP-5, LAP-6, LAP-9, LOG-11).** `retrieve_list` (answered by `j1939cmd` from the card even when the service is down) gives each session file, raw capture and diagnostic file with its size and SHA-256. `j1939ctl` copies new or changed files with `scp` into `<folder>/<VIN>/`, skips files it already has with the same hash, re-copies partial ones, and keeps a same-name file with different content under a `.N` suffix. It cuts the open session's file at its last complete line, runs `verify_chain` with the last hash it keeps for that logger (reporting the open session as in progress), makes the folder read-only, then sends `retrieved`. The service writes the `retrieval` record and lists the files in the status file; `retention` treats them as retrieved.
  5. **Status file and light (STS-1 to STS-3).** `status` builds the `status-1` file (the fields of `docs/examples/status.json`, plus `training_coverage` while training, `transmit` and `vin_status`), which `store` writes at each state change and every `logging.sync_interval_s` while it changes. The light: off while starting and detecting the bit rate; fast blink for a high fault, a VIN mismatch, transmit off or a restart loop; slow blink for unreviewed high events, needs training, training running or card nearly full; otherwise steady. Each light change is a diagnostic-log line (the evidence log already has the cause).
  6. **Unreviewed events (STS-2, LAP-4, LAP-11).** `state.json` keeps the IDs of high events not yet cleared, across sessions. `clear` takes event IDs that are on that list (others are refused, with the reason), with one reason and a `disposition`, and writes `review_clear` with `light` the pattern after clearing. `approve` clears its source event in the same step (LAP-11).
  7. **Config push (STS-9, STS-17).** `j1939ctl` validates the file with `config.validate(new, old)` before sending it; the service validates it again, refuses a weakening change without `confirm`, saves the next version through `store` and writes `config_change` (notice, or high when it weakens detection, with the changed fields) or `config_rejected`. The new version applies from the next session. `main` loads the newest stored config and inventory at start; `--config` and `--inventory` seed the card when it has none (the demo and tests).
  8. **Restart and retrain (STS-11, STS-12).** `restart` writes `reset` (mode "restart", reason), the diagnostic restart cause "software restart", clears the restart guard (NP-19) and ends the process with exit code 75 so systemd restarts it. `retrain` writes `reset` (mode "retrain", what was archived: the inventory version) and records `inventory_active: false` in `state.json`, so the next session runs untrained until a training is confirmed; no file is deleted.
  9. **The laptop package (LAP-1).** `j1939ctl` is its own package, `src/j1939ctl/`, using only the standard library, `subprocess` for `ssh` and `scp`, and `j1939logger.config` and `tools/verify_chain.py`'s checker; import-linter forbids it any other logger module. Tests run it against a local logger with `ssh` replaced by a runner that calls `j1939cmd` directly.
  10. **The report (STS-7).** `report` writes the five sections in order to the screen and to `report-<UTC>.txt` in the folder, plus `events.csv` (one row per event: event ID, session, time, type, severity, SA, NAME, category, cleared). Events are grouped by NAME, or by SA for a device without one, across sessions. Changes since the last retrieval come from the `approval`, `rejection`, `inventory_remove`, `config_change` and `reset` records, weakening changes marked.
- **Why:** gaps found while freezing the step 7 contracts.
- **Affects:** STS-1 to STS-5, STS-7, STS-9, STS-11, STS-12, STS-17, STS-23, LAP-1 to LAP-15, LAP-17, LOG-8, LOG-11; `cmdserver`, `j1939cmd`, `j1939ctl`, `admin` and `status` v1 (frozen with these rules); `session` (status, unreviewed list, the command handlers); `main` (socket, loading from the card); `state.json` (`unreviewed`, `inventory_active`, `retrieved`); `docs/log-format.md` (`review_clear.disposition`, the status file fields). No release has shipped, so the formats stay `log-1` and `status-1`.
- **Docs updated in the same change:** `docs/modules.md`, `docs/log-format.md`, `docs/user-manual.md` (command reference), `CHANGELOG.md`.
- **Tests:** written with the step 7 code (`test_STS_*`, `test_LAP_*`, `test_LOG_8_*`).

## DC-20 — Step 6 freeze: operator calls, training, conditions, inventory versions, approvals, removals, VIN mismatch, raw captures, retention  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 6 freeze, branch `step-6-freeze`
- **Decided by:** Vaughan Lynn, 2026-11-14 (all ten items accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** how step 6 fills what the specs left open:
  1. **Operator calls before step 7.** `session` gets in-process methods that step 7's `cmdserver` will call: `train_start(operator)`, `train_finish(operator, pto_declared=False)` (returns the proposed inventory), `confirm_inventory(operator, apply)` (approval kind "inventory", or a rejection), `approve(event_id, operator, reason, warning_shown=False)` and `remove(entry_id, operator, reason, pgn=None, direction=None, warning_shown=False)`. Each returns a result the laptop can show (step 7). The confirmation prompts and their warning lines are the laptop's (step 7); the logger records whether a warning was shown.
  2. **Training mode (TRN-2, TRN-3, TRN-9).** Between `train_start` and `train_finish`, or until `training.timeout_min`, `inventory` observes every NAME (and every address that sends without claiming): addresses, PGNs sent, conditions seen and the identity replies (identity requests go to every device during training, NP-13). Detection keeps running as in untrained mode. At the timeout, observation stops and the proposal waits for `train_finish`, whose record carries `timed_out: true`. The proposal is held in memory; a restart before confirmation loses it.
  3. **Conditions (TRN-12).** From EEC1 (61444) engine speed (bytes 4 and 5, 0.125 rpm per bit), CCVS (65265) wheel-based vehicle speed (bytes 2 and 3, 1/256 km/h per bit) and PTO1 (65264) PTO speed (bytes 2 and 3; engaged above 0): "key-on engine off" below `training.engine_running_rpm`, "idle" at or above it with speed below `training.driving_kmh`, "driving" at or above that speed, "PTO" when engaged or declared by the operator at `train_finish`. Two new config keys, `training.engine_running_rpm` (400) and `training.driving_kmh` (5), with the labels taken from `training.states`. The example inventory's `states_seen` value "engine running" becomes "idle" to match `cfg-v3`.
  4. **Proposed entries (TRN-7, TRN-13).** Each NAME seen becomes a "vehicle ECU in baseline" entry with its decoded NAME fields, addresses, `states_seen`, `self_reported` (component, software and ECU ID text), `pgns_sent`, empty `pgns_approved`, `added` `{how: "training", inventory, utc}`, `make` (DC-17 text) and `model`; an address that never claimed becomes an entry with a null NAME. The vehicle configuration is copied from the previous inventory, else null. Training never creates approved external devices.
  5. **Entry IDs and versions (TRN-6, TRN-14).** A new entry gets `E` plus one more than the highest ID in any stored inventory version, so a removed ID is never reused. Each confirmed training, approval or removal writes the next version (`inv-vN+1`) through `store` with `previous`, `change`, `operator`, `source_session` and `created_utc`. Every change, approvals included, applies from the next session, as removals already do (TRN-14).
  6. **Approvals (TRN-5, TRN-10).** `approve(event_id)` reads the record from the session files (event ID "session-rec"). A `connection_start` gives kind "device": an "external device (approved)" entry with the NAME (or SA), its addresses, and the `pgns_sent` and requested PGNs from that connection's `connection_end` (empty if none yet) as `pgns_sent` and `requests_trained`. A `known_device_new_pgn` gives kind "PGN sent" or "PGN requested", added to that entry's `pgns_approved` with reason, date and operator. A notice `address_change` gives kind "address" and adds the address. Any other record is refused. The `approval` record lists `entries`, `new_inventory`, `reason`, `pgn`, `control_warning_shown` and `events_cleared` (the source event).
  7. **Removals (TRN-14, TRN-15).** `remove(entry_id)` drops the entry; `remove(entry_id, pgn=, direction=)` drops one trained or approved PGN. The `inventory_remove` record follows the log format, with `warning_shown` for a training ECU.
  8. **VIN mismatch (DET-14).** When `vin_check` finds a mismatch, a high `vin_mismatch` record is written (not capped) and the rest of the session runs untrained: `detect` v1.3 and `monitor` v1.3 gain `drop_inventory()`, after which no inventory matches and severities are capped at notice, and `requests` asks every new device for its identity. The header already written is not changed; `vin_check` and `vin_mismatch` record the switch.
  9. **Raw captures (LOG-10).** `rawcap` starts a capture at each `connection_start` and `control_flag`: the ring's frames from `logging.raw_before_s` before, then the frames `session` passes it until `logging.raw_after_s` after. It writes the file once the window closes, or at session end with what it has. The file is `raw/s<session 6 digits>_c<conn>_e<n>.log` in candump log format (`(seconds.micros) can0 ID#DATA`), where `n` counts that connection's captures (as in the example: e1 for its start, e2 for its control flag). The record's `raw_capture` holds the name. With `limits.raw_mb_per_session` used up, or only the reserve left (LOG-22), no capture starts and `raw_capture` is null.
  10. **Retention (LOG-11, LOG-22).** `retention` runs at session start and after each raw capture. When free space falls below `storage.event_reserve_mb` plus `limits.raw_mb_per_session`, it frees retrieved raw captures, then unretrieved ones, oldest first, until it is back above. It frees raw captures only, never diagnostic files, following LOG-11 rather than the contract's "and diagnostic files" (the diagnostic log already rotates itself, `diag.files`). It writes a notice fault at `storage.warn_pct` (once per session), and a high fault "card full; raw captures stopped" when only the reserve is left. The retrieved list comes from step 7; until then it is empty.
- **Why:** gaps found while freezing the step 6 contracts.
- **Affects:** TRN-2 to TRN-15, DET-14, LOG-10, LOG-11, LOG-22; `inventory` v1, `rawcap` v1 and `retention` v1 (frozen with these rules); `session` (operator calls, training, VIN switch), `detect` v1.3 and `monitor` v1.3 (`drop_inventory`); config keys `training.engine_running_rpm` and `training.driving_kmh` (`cfg-v3` example and `config` schema); `docs/log-format.md` (`training_finish.timed_out`, approval fields); `docs/examples/inv-v2.json` (`states_seen`). No release has shipped, so the formats stay `log-1`, `cfg-1` and `inv-1`.
- **Docs updated in the same change:** `docs/modules.md`, `docs/log-format.md`, `docs/requirements.md` (config table), the examples, `CHANGELOG.md`.
- **Tests:** written with the step 6 code (`test_TRN_*`, `test_DET_14_*`, `test_LOG_10_*`, `test_LOG_11_*`, `test_LOG_22_*`).

## DC-19 — A corrupt device library is a high fault; identification continues without it  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 5 PR 2 (session wiring), branch `step-5-session`
- **Decided by:** Vaughan Lynn, 2026-11-14 ("high fault, identify without it", chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** `session` loads the newest device library on the card (`library/lib-vN.json`, through `store`) at power-on and records its version in `session_start` (IDN-5). A missing library means no library matches. A library that fails `lib-1` validation gives a high `fault` "device library corrupt (reasons)" with logger action "identifying without it" in the first session; the logger keeps recording and identifies from NAME and self-reported replies only. `docs/errors.md` adds the case to the corrupt-file row.
- **Why:** `docs/errors.md` covered a corrupt inventory or config, not the library. Detection does not depend on the library, so the logger keeps recording, and the fault is high so the operator sees it, as for a corrupt inventory.
- **Affects:** IDN-5; `session` (library loading, contract text); `docs/errors.md` (Storage, corrupt file row). No record change; format stays `log-1`.
- **Docs updated in the same change:** `docs/errors.md`, `docs/modules.md`, `CHANGELOG.md`.
- **Tests:** `test_IDN_5_corrupt_library_is_a_high_fault_and_identification_continues`.

## DC-18 — Trailer devices are classified by the rule "NAME"  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 5 PR 1 (`identify`), branch `step-5-identify`
- **Decided by:** Vaughan Lynn, 2026-11-14 ("NAME", amend the note, chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** the requirements' Classification rule enumeration said "NAME is used in analysis only", but DET-18 classifies a trailer device from its NAME and DC-17 records that as rule "NAME". The note now reads: the logger writes NAME only for the trailer rule (DET-18); otherwise NAME is used in analysis only. `identify.classify` and `identify.reclassify` (a trailer claiming a known ECU's address) write "NAME".
- **Why:** the requirement and the enumeration note disagreed; the requirements win, and DET-18 is the requirement that needs the value.
- **Affects:** DET-18; `docs/requirements.md` (Enumerated values: Classification rule). `types.CLASSIFICATION_RULES` already holds "NAME". Format stays `log-1`.
- **Docs updated in the same change:** `docs/requirements.md`, `CHANGELOG.md`.
- **Tests:** `test_DET_18_trailer_name_is_a_trailer_device_at_notice`.

## DC-17 — Step 5 freeze: confidence, self-reported identity, make and profile fields, ties, classification rules, inputs  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 5 freeze, branch `step-5-freeze`
- **Decided by:** Vaughan Lynn, 2026-11-14 (all ten items accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** how `identify` fills the parts of IDN-3, IDN-4, DET-13 and DET-18 that the specs left open:
  1. **Confidence (IDN-3).** The base is the number of identification sources that agree: three (NAME, self-reported reply, request pattern) is high, two is medium, one is low. A source counts when it contributes: NAME when the matched entry's function gate is non-empty and passed, or a rule decided the category from the NAME; self-reported reply when a reply gave a make or model; request pattern when a library entry scored above 0. The IDN-3 and IDN-4 one-step reductions then apply, never below low. The session 142 example (NAME and request pattern, medium) follows this.
  2. **Self-reported identity (IDN-3).** Replies are ASCII fields separated by `*`. Component ID (65259): make is field 1, model is field 2. ECU ID (64965): make is field 5. Software ID (65242): no make or model; its first byte (the field count) is dropped. In the record, each request's `value` is the reply text without its trailing `*`.
  3. **Make without a source.** `make` is "unknown (mfr code N; no manufacturer list loaded)" when the list is empty, or "unknown (mfr code N not in the list)" when it is loaded, with `make_source` "none", as in the example.
  4. **Library-only make or model (IDN-4).** `make` and `model` hold the entry's values, `make_source` is "library", and a new field `profile_match` says "matches <make> <model> profile"; `profile_match` is null otherwise.
  5. **Disagreeing sources (IDN-3).** When two sources give different makes or models, the record uses the first by precedence and a new field `disagreements` lists every source's value as `{"source", "make", "model"}`; empty when they agree.
  6. **Type ties (IDN-4).** The broader category is the part of the tied types before the first comma when they share it ("diagnostic tool"), else "external device". The tied types go in a new field `candidates` (null when there is no tie). A type is guessed only when the best entry scores above 0; otherwise `type_guess` is null. Source-address hints (249, 250) break an exact tie only.
  7. **When identification runs.** `session` calls `identify` when all three identity requests for a connection have an outcome (NP-13), with `monitor`'s requested-PGN set at that moment; and again at connection end. `monitor` v1.2 adds `requested_pgns(conn)`, the distinct PGNs the connection has requested (bounded by `limits.pgns_per_conn`). Devices with a known NAME are not asked (NP-13), so approved devices get no `identification`.
  8. **Classification rules at connection start (DET-13, DET-18).** `identify` provides `classify(name, since_first_frame_s)`, which `detect` takes as an injected function from `session` (the two are independent siblings in the layers): trailer device (notice, rule "NAME") when the NAME's industry group is 1 (on-highway) and its vehicle system is `classify.trailer_vehicle_system`; else wake timing as now.
  9. **Reclassification (DET-13, DET-18(c)).** A vehicle ECU not in baseline or a trailer device that sends a diagnostic request (any Request other than for Address Claim), a control PGN, DM14 to DM18, or (trailer only) claims an address held this session by a known NAME or an inventory ECU's address, becomes "external device (unrecognized)", high. A not-in-baseline ECU whose connection ends before the session does becomes external at its end. The change and its reason go in the `identification` record (`category`, `classification_rule` "request activity" or "wake timing", `reclassified` with the reason), or in `final_identification` when it happens later; `connection_end` takes the final severity.
  10. **X15 rig check.** The DET-13 request-rule check against rig captures (handoff open check) needs the rig captures and is recorded by Vaughan or Elijah; the code keeps the rule as written until then.
- **Why:** gaps found while freezing the step 5 contracts.
- **Affects:** DET-13, DET-18, IDN-3, IDN-4; `identify` v1 (frozen with these rules), `monitor` v1.2 (`requested_pgns`), `detect` v1.2 (injected `classify`), `session`; `docs/log-format.md` (`identification` gains `profile_match`, `disagreements`, `candidates`, `category`, `classification_rule`, `reclassified`; `final_identification` the same). No release has shipped, so the format stays `log-1`.
- **Docs updated in the same change:** `docs/modules.md`, `docs/log-format.md`, `CHANGELOG.md`.
- **Tests:** written with the step 5 code (`test_DET_13_*`, `test_DET_18_*`, `test_IDN_3_*`, `test_IDN_4_*`, `test_IDN_6_*`).

## DC-16 — Acknowledgments to the logger are replies to it; monitor and detect interfaces named  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 4 PRs #14, #15 and #16 (gaps: PR #16 gap 3, PR #14 gap 2, PR #15 gap 1)
- **Decided by:** Vaughan Lynn, 2026-11-14 ("mark in decode" and "name them in the contracts", chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:**
  1. `decode` v3: `J1939Msg.reply_to_logger` is also true for an Acknowledgment (59392) whose address byte (byte 5) is the logger's address. J1939 sends a NACK or ACK to global, so before this change a vehicle ECU's NACK to one of the logger's own requests reached `detect` and `monitor` and could be logged as `known_device_new_pgn`. `requests` still reads these NACKs for its outcomes; it does not filter on `reply_to_logger`.
  2. `monitor` v1.1 and `detect` v1.1: the public methods already built in step 4 are named in `docs/modules.md` (constructor, `on_message`, `summary`, `end`, the test seams `open_transfers` and `table_sizes`; `poll`, `sweep_complete`, `no_sweep`, `waiting`, `end_all`, `connections`, `connection_for`, `entry_for`, `name_at`). `monitor`'s rule that an address claim is never a new PGN (step 4 PR 3) is written into its contract. No behaviour change.
- **Why:** NP-15 excludes replies to the logger from detection, and a NACK answering the logger is such a reply even though it is addressed to global. The step 4 methods were the contracts' inputs and outputs but were not named.
- **Affects:** NP-15, DET-12; `decode` v3, `monitor` v1.1, `detect` v1.1 in `docs/modules.md`. No record or format change; format stays `log-1`.
- **Docs updated in the same change:** `docs/modules.md`, `docs/module-map.md`, `CHANGELOG.md`.
- **Tests:** `test_NP_15_ack_naming_the_logger_is_a_reply_to_it`, `test_NP_15_ack_naming_another_address_is_not`, `test_NP_15_ecu_nack_to_the_logger_is_not_a_new_pgn`; `test_SC_6_monitor_public_names`, `test_SC_6_detect_public_names` extended.

## DC-15 — PGNs sent count the carried PGN, not TP.CM and TP.DT  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 4 PR 1 (`monitor`), pull request #14 (gap 1)
- **Decided by:** Vaughan Lynn, 2026-11-14 ("fix the example", chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** `connection_end.pgns_sent` counts the PGN each message carries. A transport-protocol transfer counts once, as its reassembled PGN; TP.CM (60416) and TP.DT (60160) frames are not counted, because `decode` v2 does not return them as messages. In the session 142 example, rec 9 loses its TP.CM and TP.DT rows and gains `pgns_dropped: 0` (DC-13). The chain is recomputed from rec 9, and the `retrieval` record's `last_hash` follows it.
- **Why:** the example listed TP.CM and TP.DT counts that no module produces. DET-7 asks for "each distinct PGN it sends", which is the carried PGN. Keeping `decode` as it is avoids a decode contract change and transport frames reaching `detect` and `monitor`.
- **Affects:** DET-7; `docs/log-format.md` (`connection_end` PGNs sent); `docs/examples/s000142_20261106T140211Z.jsonl` (rec 9; chain from rec 9). No contract change. Format stays `log-1`.
- **Docs updated in the same change:** the files above; `CHANGELOG.md`.
- **Tests:** `test_DET_7_summary_matches_the_example_connection_end_fields`, `test_LOG_5_example_session_142_hash_chain_verifies`.

## DC-14 — Monitor record fields: control_flag `via` and `raw_capture`, connection_end list entries  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 4 PR 1 (`monitor`), branch `step-4-monitor`
- **Decided by:** Vaughan Lynn, 2026-11-14 (all seven items accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** how the monitor fills the fields that DC-13 and `docs/log-format.md` list but did not spell out:
  1. `control_flag.via` (the field name in the session 142 example) takes DC-13's values: "single frame", "transport (BAM)", "transport (RTS/CTS)" or "requested". The example's `"via": "Request 59904"` becomes `"requested"`; the example chain is recomputed, as in DC-7.
  2. `control_flag.raw_capture` is null until `rawcap` exists (step 6), and afterwards whenever no capture was written (for example, `limits.raw_mb_per_session` used up).
  3. Each `requests_first_100` item is `"<pgn> <name> -> SA <n>"` or `"<pgn> <name> -> global"`, with the name left out for a PGN not in the logger's own short name table. The list holds up to `detection.requests_kept` items and carries no "...N more" item; the example's last item is shortened for the illustration only. `requests_dropped` counts the rest.
  4. `etp_transfers` items: `{"sender", "destination", "pgn", "bytes", "result": "completed" | "aborted", "memory_transfer"}`. A transfer still open at connection end is reported as "aborted".
  5. `new_pgns` items: `{"pgn", "name", "direction": "sent" | "requested"}`; `known_device_new_pgn` carries the same `direction` field.
  6. `pgns_dropped` counts messages whose PGN was not added to the table because the table already held `limits.pgns_per_conn` PGNs.
  7. `ecus_contacted` lists, in ascending order, every destination of a destination-specific message from the connection (not 255, and not the logger, by NP-15).
- **Why:** these values are needed to write `monitor.summary()` and `control_flag`. DC-13 named the values but not the field shapes, and `rawcap` comes later than step 4.
- **Affects:** DET-7 to DET-12; `monitor` v1 (no contract change: outputs as listed); `docs/log-format.md` (`control_flag`, `connection_end`, `known_device_new_pgn` field detail); `docs/examples/s000142_20261106T140211Z.jsonl` (rec 8 `via`; chain recomputed). Format stays `log-1`.
- **Docs updated in the same change:** `docs/log-format.md`, the session 142 example, `CHANGELOG.md`.
- **Tests:** `test_DET_7_*` to `test_DET_12_*` in `tests/unit/test_monitor.py`; Hypothesis on `monitor` (SC-12a).

## DC-13 — Step 4 freeze: connection_end writer, DET-3 connections, DET-5 evidence, ETP tracking, inventory input, control-flag fields, known-device new PGNs, silence end, moves, input limits  (accepted, 2026-11-14)
- **Raised by:** Claude Code, step 4 freeze pull request #13 (gaps 1 to 10)
- **Decided by:** Vaughan Lynn, 2026-11-14 (accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:**
  1. `detect` writes `connection_end` and takes the activity fields from `monitor.summary(conn)`.
  2. DET-3: a destination-specific message to an address no claimed NAME holds (not 254, 255, the logger's or a never-claiming inventory address) opens a connection keyed by that SA, trigger "replies sent to SA N".
  3. DET-5: the `sweep` record from `requests` (NAMEs added and missing) is the evidence; `detect` uses the sweep only for the first-sweep wait.
  4. `monitor` follows ETP from ETP.CM messages and records sender, destination, PGN, bytes, completed or aborted, and the memory-transfer flag.
  5. `detect` and `monitor` take `config.Inventory` (addresses, PGNs sent, approved PGNs, trained requests); step 1's `detect.InventoryEntry` is retired.
  6. `control_flag`: "how it was sent" is single frame, transport (BAM), transport (RTS/CTS) or requested; `target_sa` null for global; first occurrence per connection and PGN, running count in `connection_end`.
  7. `known_device_new_pgn`: once per session per NAME (or SA), PGN and direction, count 1; behind `detection.known_device_new_pgn`.
  8. DET-6: "silence" after `detection.silence_end_s` without frames from the connection while others arrive; key-off ends every open connection with "key-off".
  9. DET-4 moves and same-NAME conflicts as in X42: `address_change` after `detection.move_grace_s` of silence at the old address (info, or notice for another known ECU's address), once per NAME and address; old address still sending or both answering a sweep gives `address_conflict` "same NAME at two addresses", high.
  10. DET-8, DET-19: `pgns_dropped` after `limits.pgns_per_conn` distinct PGNs; `requests_dropped` after `detection.requests_kept`.
- **Why:** gaps found while freezing the step 4 contracts (pull request #13).
- **Affects:** `docs/modules.md` (`detect` and `monitor` rules; no version change: the outputs are those already listed, now defined); `docs/log-format.md` (`control_flag` values, `connection_end.pgns_dropped`); `session` passes `config.Inventory`. Format stays `log-1`.
- **Docs updated in the same change:** the files above; `CHANGELOG.md`.
- **Tests:** written with the step 4 code (`test_DET_*`), plus Hypothesis on `monitor` (SC-12a).

## DC-12 — Step 3 freeze: transfer replies, send handle, bit rate, rate cap, outstanding requests, breach rules, bus state, restart guard, VIN check, address choice  (accepted, 2026-11-13)
- **Raised by:** Claude Code, step 3 freeze pull request #9 (gaps 1 to 10)
- **Decided by:** Vaughan Lynn, 2026-11-13 (accepted in the Claude Code session, option B for the VIN; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:**
  1. `decode` v2 produces CTS and EOMA (as well as Connection Abort) `TxRequest`s for transfers addressed to the logger.
  2. `capture` v2 gives `transmit`, and only `transmit`, a send handle on its own socket (`transmit_handle()`), so the logger's frames keep `MSG_CONFIRM` and `Frame.own` stays exact; capture never sends.
  3. `session` stays listen-only until `platform.bitrate_check()` confirms 250000 or 500000, retrying, with a fault after `can.bitrate_fault_s`; then `capture.set_mode(listen_only=False)`.
  4. Rate cap: at most `transmit.max_frames_per_s` frames in any sliding 1 s window, all frames counted; protocol frames go first; a frame over the cap waits.
  5. Outstanding requests: `transmit` holds a second request to a destination until `requests` calls `release(da)`; global requests count as destination 255.
  6. Breach: a PGN outside `transmit.allow_list`; a Request for a PGN outside `requests.allow_list`; an Address Claim with another NAME; an Acknowledgment that is not a NACK; a TP.CM that is not CTS, EOMA or Abort; a kind that does not match its PGN. Refused, never sent; transmit off for the session with a high `tx_breach` fault.
  7. `decode.bus_state(frame)` reads bus-off and TX error-passive from error frames; `session` calls `transmit.disable(reason)` on either, and `transmit` disables itself on `ENOBUFS`.
  8. Restart guard: `state.json` gains `unclean_starts` (UTC times, or null); the guard holds when `restart_guard.count` fall within `restart_guard.window_min`; it clears after a clean end or an operator `restart`.
  9. VIN, option B: `session_start` at ready has `vin` null and `vin_status` "pending"; a new `vin_check` record (info) follows with the VIN, its status, the inventory VIN and the request outcome. `vin_mismatch` stays the high record for a mismatch (step 6).
  10. Address choice from `address.claim_from` down, skipping inventory, claimed and reserved addresses; lower NAME wins; wait `address.claim_wait_ms`; Cannot Claim from 254 after the last loss; answer Request for Address Claim, NACK other requests to the logger, ignore Commanded Address.
- **Why:** gaps found while freezing the step 3 contracts (pull request #9).
- **Affects:** `decode` v1 to v2, `capture` v1 to v2 (`docs/modules.md`); `transmit`, `address`, `session` wording; `docs/log-format.md` (`vin_check` record; `unclean_starts` in `state.json`); `docs/requirements.md` (VIN status "pending"). Formats stay `log-1` and `state-1` (no release has shipped).
- **Docs updated in the same change:** the files above; `CHANGELOG.md`.
- **Tests:** written with the step 3 code (`test_NP_*`), including the witness checks on `vcan0`.

## DC-11 — Record numbers continue across parts; session_start keeps every field from step 2  (accepted, 2026-11-13)
- **Raised by:** Claude Code, build step 2 PR 2 (branch `step-2-session`)
- **Decided by:** Vaughan Lynn, 2026-11-13 (chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:**
  1. `rec` counts within the session, not the file: it continues across parts, so event IDs (session and record number) stay unique after a roll-over.
  2. From step 2, `session_start` carries every field in `docs/log-format.md`. Values built in later steps are written as placeholders until then: `vin` null with `vin_status` "unavailable", `logger_sa` null, `logger_claim` "not claimed (transmit starts in step 3)", `restart_guard` "not checked (step 3)", `operator_keys` from the keys folder (empty until step 7), `bitrate_check` saying the bit rate came from the platform until step 3 confirms it from frames.
  3. The two `session_start` fields that log-format names but the example does not show are written as `prev_end_cause` (the cause from the diagnostic log, or null) and `bytes_cut_off` (bytes of an incomplete last line after a power loss, or 0).
- **Why:** `rec` "within the session file" would reuse event IDs in every part; a fixed header layout from step 2 keeps later steps from changing the record shape.
- **Affects:** `docs/log-format.md` (`rec`); `session`, `eventlog`. Format stays `log-1` (no release has shipped).
- **Docs updated in the same change:** `docs/log-format.md`, `CHANGELOG.md`.
- **Tests:** `test_LOG_2_*` (rec across parts), `test_LOG_6_*` (header fields).

## DC-10 — Step 2 freeze: time without a clock, vehicle time, state.json, parts, previous-session end, diagnostic log  (accepted, 2026-11-13)
- **Raised by:** Claude Code, step 2 freeze pull request #5 (gaps 1 to 10)
- **Decided by:** Vaughan Lynn, 2026-11-13 (accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:**
  1. With no valid time (`clock_source` `elapsed`), records have null `utc` and `written` and carry `elapsed_s` (seconds since wake, milliseconds); the session file is named `s<NNNNNN>_noclock.jsonl` when no valid time exists at session start.
  2. `clock` v2 adds `veh_time(ts_mono)` (vehicle time from the Time/Date offset, whole seconds, None before the first reply) and `elapsed_s(ts_mono)`.
  3. `session` writes `session_end.frames_not_j1939` with the log-format keys, mapping `DecodeStats.non_j1939["standard"]` to `std_11bit`.
  4. `state.json` layout `state-1`: `format`, `logger_id` (the logger NAME), `session` (last session number), `last_hash`.
  5. The manufacturer list is part of the device library file (IDN-2); `store` has no separate kind for it.
  6. The diagnostic log (LOG-20) is written by a minimal `admin` built in step 2 (`diag/logger.log`, rotated by `diag.max_bytes` and `diag.files`); the rest of `admin` comes in step 7.
  7. Previous session end: clean if the newest session file ends with `session_end`; otherwise the diagnostic log's last restart cause (software restart, watchdog restart); otherwise power loss, with the bytes cut off equal to any incomplete last line.
  8. After a crash the last complete line of the newest session file gives the last hash and wins over `state.json`; `state.json` is used only in the LOG-5 cases without session files.
  9. Roll-over: the closing part ends with `session_end` (reason "session roll-over"); the next part (`_p2.jsonl`, ...) starts with a repeated `session_start` with the same session number and `part` + 1; the chain continues.
  10. After key-off the logger waits listen-only and starts a new session (wake cause "CAN activity") on the next frame (sleep stays deferred, HW-5).
- **Why:** gaps found while freezing the step 2 contracts (pull request #5).
- **Affects:** `docs/log-format.md` (`utc`, `elapsed_s`, file names, parts, `state.json`; format history: `state-1` added, `log-1` unchanged as no release has shipped); `docs/modules.md` (`clock` v1 to v2; wording in `eventlog`, `store`, `session`, `admin` and §2); `docs/handoff.md` (step 2 scope).
- **Docs updated in the same change:** the files above; `CHANGELOG.md`.
- **Tests:** written with the step 2 code: `test_LOG_16_*` (elapsed mode, `veh_time`), `test_LOG_5_*` (`state.json`, crash recovery), `test_LOG_2_*` (parts), `test_LOG_12_*` and `test_LOG_18_*` (previous end), `test_LOG_20_*` (diagnostic log), `test_LOG_17_*` (key-off and next session).

## DC-9 — Step 1 runs the pipeline with a minimal session, a wake-timing category and the config file read directly  (accepted, 2026-11-13)
- **Raised by:** Claude Code, build step 1 PR 2 (branch `step-1-logic`)
- **Decided by:** Vaughan Lynn, 2026-11-13 (chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:**
  1. Step 1 includes a minimal `session`: a main loop that runs capture, decode, clock, detect and eventlog, and syncs at once after a `connection_start` (DET-16). The rest of `session` (header, end record, parts, roll-over, `state.json`, self-check, watchdog, restart guard) is built against its frozen contract in step 2.
  2. Step 1's minimal `detect`: an address claim by a NAME that is not in the inventory opens a connection and writes `connection_start` with `classification_rule` "wake timing": a first claim within `classify.wake_window_s` of the session's first frame gives "vehicle ECU not in baseline", a later one "external device (unrecognized)", both high. With no inventory the session is untrained and severity is capped at notice (TRN-9). An approved external device in the inventory gets an info `connection_start` in the short form (NAME and entry ID). Baseline ECUs get none. `identify` takes over classification in step 5; the rest of `detect` comes in step 4.
  3. Step 1 reads the settings it needs straight from the config file (cfg-1 JSON), without validation, in the entry point; the `config` module replaces this in step 2. The inventory's NAMEs, entry IDs and categories are read the same way until step 6.
- **Why:** the step 1 gate (a replayed new claim gives a chained `connection_start` within 2 s) needs a loop, a category and settings, and the modules that own them (`session`, `identify`, `config`, `inventory`) come in later steps.
- **Affects:** build plan step 1 scope (`docs/handoff.md`); `session`, `detect` and `main` exist in minimal form before their contracts freeze; no contract version changes.
- **Docs updated in the same change:** `docs/handoff.md` (build plan, step 1 scope), `CHANGELOG.md`.
- **Tests:** `test_DET_1_*`, `test_DET_16_*` (including the `vcan0` end-to-end check).

## DC-8 — Step 1 freeze: defined outputs for capture and decode, TxRequest in the shared types, eventlog's step 1 scope  (accepted, 2026-11-13)
- **Raised by:** Claude Code, step 1 freeze pull request #3 (gaps 1 to 6)
- **Decided by:** Vaughan Lynn, 2026-11-13 (accepted in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** before the step 1 contracts freeze, outputs that were named but not defined are defined:
  1. `CaptureStats`: `kernel_drops: int`, `rx_buffer_bytes: int`, `frames: dict[str, int]` (keys `extended`, `standard`, `remote`, `error`).
  2. `DecodeStats`: `non_j1939: dict[str, int]` (keys `standard`, `remote`, `error`), `tp_closed: dict[str, int]` and `malformed: dict[str, int]` (by reason), `etp_seen: int`. Decode's state is a `DecodeState` that only `decode` reads or changes.
  3. `TxRequest(pgn, da, data, kind)` moves, unchanged, from the `transmit` contract into the shared types (§1), so the frozen `decode` contract does not depend on `transmit`, which freezes in step 3.
  4. `eventlog`'s step 1 freeze ("append only") covers appending a `Record`, the hash rule, one `write()` per record with `O_APPEND`, `sync_now()` and the last hash; session parts, roll-over and crash recovery freeze in step 2.
  5. `capture.read_batch(max_n)` never waits: it returns the frames already in the ring, up to `max_n`, oldest first.
  6. `capture.window(start_mono, end_mono)` includes frames at both ends.
- **Why:** the step 1 contracts are frozen so tests can be written against them; these outputs had names but no fields, and `decode` depended on a type in an unfrozen contract.
- **Affects:** `docs/modules.md` §1 (`TxRequest`), `capture`, `decode`, `transmit` (input wording only) and `eventlog`. These contracts were not yet frozen, so their versions stay v1. `types.py` gains `TxRequest` and `TX_KINDS`.
- **Docs updated in the same change:** `docs/modules.md`, `CHANGELOG.md`.
- **Tests:** `test_SC_6_types_exports_exactly_the_contract_names`, `test_SC_6_shared_type_fields_match_the_contract` (now including `TxRequest`). `CaptureStats`, `DecodeStats` and `DecodeState` are tested with `capture` and `decode` in step 1 PR 2.

## DC-7 — Example files use the enumerated values; approval kind "inventory"  (accepted, 2026-11-13)
- **Raised by:** Claude Code, build step 1, pull request #2 (item 7, parts b and c)
- **Decided by:** Vaughan Lynn, 2026-11-13 (chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:**
  - (b) Record fields that take an Enumerated value hold exactly that value; detail goes in its own field. In the session 142 example: the Component ID request outcome "no reply after 1 retry" becomes "no reply" (NP-14 already means one retry); `classification_rule` "wake timing (first claim 29 min after the session's first frame)" becomes "wake timing", with the detail in a new `classification_detail` field on `connection_start`; `id_source` becomes a list of Identification source values, `["NAME", "request pattern"]` (the function code and library version are already in the record's NAME fields and the session header). In `inv-v2.json` an approved PGN's `kind` "sent" becomes "PGN sent". The session file's hash chain is recomputed from record 5, and the `retrieval` record's `last_hash` follows it.
  - (c) The requirements' Approval kind enum gains "inventory" (confirming a trained inventory), which `docs/log-format.md` already lists for the `approval` record.
- **Why:** the example is the worked reference for every record; values that differ from the enums would be copied into code and tests. A confirmed training needs an approval kind.
- **Affects:** `docs/requirements.md` (Enumerated values: Identification source, Approval kind); `docs/log-format.md` (`connection_start` gains `classification_detail`; `identification` `id_source` is a list); `types.py` (`APPROVAL_KINDS`); `docs/examples/s000142_20261106T140211Z.jsonl`, `docs/examples/inv-v2.json`. No release has shipped, so the formats stay `log-1` and `inv-1` (as X16, X28, X42).
- **Docs updated in the same change:** the files above; `CHANGELOG.md`.
- **Tests:** `test_LOG_5_example_session_142_hash_chain_verifies`, `test_LOG_5_example_retrieval_last_hash_is_the_chain_before_it`, `test_IDN_6_example_values_use_the_requirements_enumerations`, `test_TRN_13_example_inventory_approval_kinds_use_the_enumeration`.

## DC-6 — Step 1 interface clarifications  (accepted, 2026-11-13)
- **Raised by:** Claude Code, build step 1, pull request #2 ("[step 1 | interfaces] ...")
- **Decided by:** Vaughan Lynn, 2026-11-13 (chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** ten points the step 1 interface code exposed, each settled as follows:
  1. `Paths(card, flash, keys)` is defined in `platform/interface.py`, not in the shared types.
  2. Platform `now()` reports `rtc`, or `elapsed` with no wall time; only `clock` reports `vehicle`, from its own offset.
  3. `capture` sets the CAN receive buffer (`SO_RCVBUFFORCE`, `can.rx_buffer_bytes`) and reads it back; `open_can()` does not.
  4. Switching from listen-only to normal mode (NP-2): `capture` closes the socket and calls `open_can(listen_only=False)`. No new platform function. Any receive gap is measured in step 3.
  5. Dev tools are pinned by version in `pyproject.toml` and by hash in `requirements/dev.txt`.
  6. Enumerated values: a note in parentheses that names a config key, a synonym or a scope is not part of the value ("silence", "power loss", "needs training", "NAME"); the Category values keep their parentheses.
  7. `types.py` writes optional fields as `Optional[X]` (DC-1), because the shared types are evaluated at run time.
  8. Tests of project tooling start with the DC ID that defines the tool (`test_DC_2_...`) instead of a requirement ID.
  9. SC-2 stays at step 3; the step 1 `capture` test covers the reading side early.
  10. A bad argument to a platform function (an unknown light pattern or `fault()` operation) is a programming error and raises `ValueError`, not `PlatformError`.
- **Why:** gaps and disagreements between the specs found while writing the interface code (pull request #2, items 2 to 11).
- **Affects:** platform contract (wording only; the version change is DC-5); `capture` contract (buffer and mode change; wording, no version change); enumerations in `types.py`.
- **Docs updated in the same change:** `docs/modules.md` (§1, §4 platform and capture), `docs/porting.md` §3, `docs/requirements.md` (Enumerated values), `docs/test-plan.md` §2, §3 and §10, `docs/handoff.md` (Testing: Naming; Ground rules 3), `CLAUDE.md` rule 3.
- **Not decided here:** the session 142 example's spellings and approval kind "inventory"; both decided in DC-7.
- **Tests:** `test_SC_6_*` contract tests; `test_STS_1_set_light_rejects_unknown_pattern`; `test_PLT_2_fault_rejects_unknown_operation`; `test_DC_2_*`.

## DC-5 — Platform `fault(op)` for socket and storage fault injection  (accepted, 2026-11-13)
- **Raised by:** Claude Code, build step 1, pull request #2, as the question DC-new-20261113-fault-delivery
- **Decided by:** Vaughan Lynn, 2026-11-13 (option B; chosen in the Claude Code session; recorded by Claude Code; confirmed by Elijah Umaru, 2026-11-14, in the safety-critical review (reported by Vaughan Lynn in the Claude Code session))
- **Change:** the platform contract goes from v1 to v2 with a ninth function, `fault(op: str) -> None`. Layer 1 modules call it just before each operation in `FAULT_OPS`: `can_recv` (`capture`), `can_send` (`transmit`), `card_write` (`eventlog`, `store`, `rawcap`), `card_sync` (`eventlog`, `store`) and `flash_write` (`store`). `DesktopPlatform` raises `PlatformError(kind)` while a planned fault is active for that operation: `can_down` (`can_recv`, `can_send`), `enobufs` (`can_send`), `enospc`, `erofs` (`card_write`), `eio`, `card_removed` (`card_write`, `card_sync`), `state_unwritable` (`flash_write`); `slow_sync` delays `card_sync` by `args["s"]` seconds instead of raising. `args["ops"]` narrows a kind to some of its operations. Hardware implementations do nothing in `fault()`.
  Fault-plan semantics (all kinds the plan delivers): a fault is active from `at_mono` for `args["for_s"]` seconds, or for the rest of the run; `clock_jump` steps wall time by `args["s"]` when monotonic time reaches `at_mono`. The plan also delivers `can_missing` (`open_can()`), `no_bitrate` (`bitrate_check()` returns None) and `rtc_invalid` (`rtc_ok()` False, `now()` source `elapsed`).
- **Why:** the fault plan must inject the socket and storage errors in `docs/errors.md`, which are detected in modules that otherwise never call the platform. Of the options raised (A: route all I/O through the platform; B: one `fault(op)` hook; C: inject by harness and traffic only), B keeps the platform small and leaves real I/O in the layer 1 modules.
- **Not covered:** the other 35 kinds (bus traffic such as `bus_off`, `bad_frame`, `tp_error`, `claim_change`; file contents such as `truncated_line`, `corrupt_file`, `state_corrupt`; service events `exception`, `hang`, `restart_loop`; `rx_overflow`; vehicle time; `card_nearly_full`; and the command, laptop and install kinds). A plan naming one of them raises `NotImplementedError`. How each is injected (traffic, harness or test setup) is still to be decided, kind by kind, as its build step lands.
- **Affects:** platform contract v1 to v2 (`docs/modules.md` §4); `capture`, `transmit`, `eventlog`, `store` and `rawcap` call `platform.fault()` (a rule in each contract; their inputs, outputs and errors are unchanged, so their versions stay v1); `docs/modules.md` §5 (injection points); `docs/test-plan.md` §3 and §4; `docs/porting.md` §3.
- **Docs updated in the same change:** `docs/modules.md`, `docs/porting.md`, `docs/test-plan.md`.
- **Tests:** `test_PLT_2_fault_op_raises_each_planned_kind_on_its_operations`, `test_LOG_22_card_removed_fault_window_ends_after_for_s`, `test_LOG_22_fault_ops_arg_narrows_the_operations`, `test_LOG_3_slow_sync_fault_delays_card_sync_by_s`, `test_LOG_5_state_unwritable_fault_hits_flash_only`, `test_PLT_2_fault_plan_refuses_kinds_without_a_delivery_path`, `test_SC_6_platform_protocol_has_exactly_the_nine_functions`.

## DC-4 — Ownership of the test harness, component and replay tests and bench procedures  (accepted, 2026-11-09)
- **Raised by:** Claude, test plan review (test plan v2)
- **Decided by:** Vaughan Lynn, 2026-11-09
- **Change:** test-script writers also own `tools/fixtures/` (including `scenario.py`), `tests/harness/`, `tests/component/` (level 2, including its fixture runner), `tests/replay/` (level 3), `bench/` procedures and `bench/checklists.md`. Developers keep `src/`, unit tests and contract tests (`tests/contract/`). `scenario.py` writes the fixture folder (`traffic.log`, `manifest.json`) and the findings ground-truth file (`docs/findings-data/scenarios/<scenario>.json`) from one description. The pull request template adds: "affected fixtures, manifests and test-plan cases updated".
- **Why:** `docs/modules.md` §5 named only fixtures, manifests and `tools/findings/` for the test side; the harness, replay tests and bench procedures had no stated owner.
- **Affects:** `docs/modules.md` §5 (no contract version change); `.github/pull_request_template.md`; the repository layout.
- **Docs updated in the same change:** `docs/modules.md`, `.github/pull_request_template.md`, `docs/handoff.md` (repository layout, Testing), `CLAUDE.md` (Environment), `docs/test-plan.md` §2 and §3.
- **Tests:** none.

## DC-3 — Verify IDN-4 by test as well as analysis  (accepted, 2026-11-09)
- **Raised by:** Claude, test plan review (test plan v2)
- **Decided by:** Vaughan Lynn, 2026-11-09
- **Change:** IDN-4's verification method changes from A to T, A. Not-deferred T requirements become 95.
- **Why:** the score is exactly defined (function-code gate, Jaccard, never-PGN penalty, floor, tie margin, recalculation at connection end), so known-answer tests can check it; as A only, the coverage check did not require them.
- **Affects:** IDN-4; `docs/verification.md` row (Step 5).
- **Docs updated in the same change:** `docs/requirements.md` (IDN-4 Verify column), `docs/verification.md`, `docs/test-plan.md` §10.
- **Tests:** `test_IDN_4_*` unit known answers (including session 142: code reader 0.60, service tool 0.40 at identification time); DID-20, DID-34, DID-35, DID-37, DID-38.

## DC-2 — Stage the verification coverage check by build step  (accepted, 2026-11-09)
- **Raised by:** Claude, test plan review (test plan v2)
- **Decided by:** Vaughan Lynn, 2026-11-09
- **Change:** `tools/check_verification.py` requires a test for a non-deferred T requirement only once its build step has merged. `docs/verification.md` gains a Step column (from `docs/test-plan.md` §10; D, I and A-only rows take their step from `bench/checklists.md`). For step 8 requirements (SC-1, SC-4, SC-9, SC-10, SC-11, STS-20, HW-1, HW-3, HW-6, HW-7, HW-8, PLT-2, PLT-3, PLT-8), a `bench/` procedure ID in the Test-or-procedure column satisfies the check. Before a release tag, every T row needs a passing test, a procedure with a result, or a recorded gap.
- **Why:** as written, the check failed on the first pull request, when almost nothing has tests, and could never pass for requirements verified only by a bench procedure.
- **Affects:** CI; `tools/check_verification.py`; `docs/verification.md`.
- **Docs updated in the same change:** `docs/verification.md` (intro and Step column), `docs/handoff.md` (Testing: Naming line), `CLAUDE.md` (rule 3), `docs/test-plan.md` §10.
- **Tests:** tests of `check_verification.py`: a T requirement of an unmerged step passes; one of a merged step with no test fails; a step 8 requirement with a `bench/` ID passes; release mode fails on an empty row.

## DC-1 — Python version floor until the Beacon check  (accepted, 2026-11-09)
- **Raised by:** Claude, documentation review
- **Decided by:** Vaughan Lynn, 2026-11-09
- **Change:** CI and `pyproject.toml` target Python 3.9 as the minimum until build step 2a reads the Beacon's version (PLT-6). Code avoids language features newer than 3.9. `types.py` (and any module using `X | None` annotations) starts with `from __future__ import annotations`; `X | None` is never used in anything evaluated at run time (`isinstance`, casts), where `Optional[X]` is used instead. Accepted ahead of the Nov 10 baseline; it applies from the baseline.
- **Why:** step 1 needs a version now; the Beacon's version is an open check.
- **Affects:** PLT-6; CI; `pyproject.toml`.
- **Docs updated in the same change:** this log; `docs/handoff.md` (CI line, open checks); `docs/requirements.md` (open item); `docs/modules.md` (shared types). Step 2a raises or confirms the floor with a new entry.
- **Tests:** CI runs on 3.9.

## DC-0 — Baseline at the Nov 10, 2026 cut-over  (accepted, 2026-11-10)
- **Raised by:** Vaughan Lynn
- **Decided by:** Vaughan Lynn, 2026-11-10
- **Change:** none; this marks the starting point. Decisions before this date are in the hand-off decision log (X1 to X42).
- **Why:** development starts; the repo's `docs/` becomes the only copy of the specs (X19).
- **Affects:** all module contracts start at v1.
- **Docs updated in the same change:** `docs/design-changes.md` and `docs/modules.md` added; `CLAUDE.md` rule 16.
- **Tests:** none.
