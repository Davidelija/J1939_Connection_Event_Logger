# Module map

What each module and script is for, where it lives, which build step brings it, and how far it has got. Contracts are in `docs/modules.md`, which wins on any boundary question; this page is the plain-language overview. **Update it in every pull request that adds or changes a module or script.**

Last updated: 2026-11-14, after build step 7, DC-22, QC-1 and the session split.

**Status:** ✅ built · 🟡 minimal or partial (finished in a later step) · ⬜ planned

## Layers

Modules may call only modules in the same layer or below (import-linter checks this in CI). Nothing imports `main`.

```mermaid
flowchart TB
  subgraph L5["5 · Entry points"]
    main["main 🟡"]; j1939cmd["j1939cmd ⬜"]
  end
  subgraph L4["4 · Orchestration"]
    session["session 🟡"]; admin["admin ✅"]
  end
  subgraph L3["3 · Logic"]
    detect["detect ✅"]; monitor["monitor ✅"]; identify["identify ✅"]; address["address ✅"]
    requests["requests ✅"]; inventory["inventory ✅"]; retention["retention ✅"]; status["status ✅"]
  end
  subgraph L2["2 · Pure"]
    decode["decode ✅"]; config["config ✅"]
  end
  subgraph L1["1 · Services"]
    capture["capture ✅"]; clock["clock ✅"]; eventlog["eventlog ✅"]; transmit["transmit ✅"]; store["store ✅"]; rawcap["rawcap ✅"]
  end
  subgraph L0["0 · Hardware"]
    interface["platform/interface ✅"]; desktop["platform/desktop ✅"]; pi["platform/pi ✅"]; beacon["platform/beacon ⬜"]
  end
  types["types ✅ (shared by all)"]
  L5 --> L4 --> L3 --> L2 --> L1 --> L0 --> types
```

## Logger modules (`src/j1939logger/`)

| Module | Layer | Purpose | Step | Status |
| --- | --- | --- | --- | --- |
| `types.py` | shared | The shared data types every module passes around (frames, J1939 messages, NAMEs, clock readings, records, connections, transmit requests, the platform error) and the allowed-value lists from the requirements. | 1 | ✅ |
| `platform/interface.py` | 0 | The hardware boundary: the nine functions any hardware must provide (open the CAN socket, check the bit rate, set the light, read the time, RTC state, wake times, watchdog kick, storage paths, fault hook). | 1 | ✅ |
| `platform/desktop.py` | 0 | The `vcan0` implementation used by every test, with `FakeClock` (tests move time) and a fault plan that injects 12 kinds of error at set times. | 1 | ✅ |
| `platform/pi.py` | 0 | The Raspberry Pi implementation used as the bench logger (DC-30): sets listen-only on the CAN controller with `ip link`, confirms the bit rate from clean frames, drives the activity LED and notifies the systemd watchdog. | 8 | ✅ |
| `platform/beacon.py` | 0 | The DG Beacon implementation of the same interface. | 8 | ⬜ |
| `capture.py` | 1 | The only CAN receiver: a thread that reads frames with kernel timestamps into a queue and a 12 s ring, and counts frames and kernel drops. Gives `transmit` alone a send handle on its socket, so the logger's own frames come back marked (v2). | 1, 3 | ✅ |
| `clock.py` | 1 | The only source of time: real-time clock, else vehicle time as an offset, else time since wake; turns frame times into record times, vehicle times and seconds since wake (v2); logs the first vehicle time and clock skew. | 1–2 | ✅ |
| `eventlog.py` | 1 | The only writer of session files: appends records with the SHA-256 hash chain, one write per record; syncs every 2 s on its own thread and at once after a new device; continues the chain into new parts; writes seconds since wake when there is no valid time; reads the last complete record after a crash. | 1–2 | ✅ |
| `transmit.py` | 1 | The only path to the bus. Refuses and turns transmit off for the session on any breach (PGN outside the allow-list, a request for a PGN not allowed, a claim with another NAME, anything but NACK, CTS, EOMA or Abort); at most 10 frames in any 1 s; one outstanding request per destination; protocol frames first; nothing but claims for 250 ms after a claim; off on bus-off, error-passive or a send error. | 3 | ✅ |
| `store.py` | 1 | The only writer of supporting files (status, inventory, config, library, `state.json` on internal flash): loading the newest or a given version, atomic writes, card space, freeing raw captures only. | 2 | ✅ |
| `rawcap.py` | 1 | Saves raw candump files from 10 s before to 60 s after each new connection and control flag (`raw/s000142_c2_e1.log`), within the session's raw budget; stops when only the card reserve is left; write errors become faults. | 6 | ✅ |
| `decode.py` | 2 | Raw frames to J1939 messages: ID split, NAME decode, multi-frame reassembly up to 1785 bytes with timeouts and limits; counts bad input and never crashes on it. Asks for CTS and EOMA for transfers to the logger, and reads bus-off and error-passive from error frames (v2). Marks replies to the logger, including Acknowledgments that name it (DC-16). | 1, 3 | ✅ |
| `config.py` | 2 | Validates the config (every key, type, allow-lists never widened, move grace at most 5 s, detection-weakening changes flagged) and the inventory and library files; refuses unknown formats. | 2 | ✅ |
| `detect.py` | 3 | Decides when a device connects, moves or ends: connections keyed by NAME, or by address for a device that never claims; the first-sweep wait; traffic from, and replies to, unclaimed addresses; moves (`address_change`) and conflicts (`address_conflict`); silence and key-off ends with `connection_end` filled from `monitor`; the session's address-to-NAME map. Classification by wake timing until `identify` (step 5). | 1, 4 | ✅ |
| `monitor.py` | 3 | What each connected device sends and requests: the PGN table (first, last, count, bounded), the first requests and a count of the rest, ECUs contacted, DM activity, ETP transfers with the memory-transfer flag, proprietary PGNs; `control_flag` and `known_device_new_pgn` records; `summary(conn)` gives `detect` the `connection_end` fields. Raw capture trigger in step 6. | 4, 6 | 🟡 |
| `identify.py` | 3 | What kind of device it is: the category at connection start (trailer by NAME, else wake timing) and reclassification; the library score (function gate, Jaccard minus never-PGN penalties, tie margin, SA hints for exact ties); make and model from self-reported replies, the manufacturer list, then the library; confidence from agreeing sources; the `identification` record. | 5 | ✅ |
| `address.py` | 3 | The logger's own address claim: from 247 down, skipping known, claimed and reserved addresses; always concedes; one more try, then Cannot Claim; answers Request for Address Claim, NACKs other requests to the logger, ignores Commanded Address. | 3 | ✅ |
| `requests.py` | 3 | The logger's requests: the address-claim sweep at start and every 10 min (sweep records for the first and for changes), Time/Date and VIN to the VIN address, identity requests to devices without a known NAME; 1.25 s timeout and one retry; outcomes for `identify`; failed requests not repeated. | 3 | ✅ |
| `inventory.py` | 3 | The known-good devices for this truck: training (every NAME and unclaimed address, the conditions from engine speed, vehicle speed and PTO, identity replies, timeout), the proposed inventory, next versions and entry IDs that are never reused, approvals from logged events (device, PGN sent or requested, address) and removals, with their records. | 6 | ✅ |
| `retention.py` | 3 | Keeps the card from filling: lists raw captures to free (retrieved first, then unretrieved, oldest first; never session or diagnostic files), a notice at the warning level and a high fault when only the reserve is left. | 6 | ✅ |
| `status.py` | 3 | The status file (`status-1`, written on the card at each state change) and the one status light: off while starting, fast blink for a fault, VIN mismatch, transmit off or a restart loop, slow blink for unreviewed events, training or a nearly full card, otherwise steady. | 7 | ✅ |
| `session/` | 4 | The session lifecycle and main loop: header and end records, session numbering and `state.json`, how the last session ended, key-off after 30 s and a new session on the next frame, 24 h roll-over into parts, watchdog kicks; listen-only until the bit rate is confirmed, then normal mode, the address claim and the request schedule; transmit off on bus-off or error-passive; the restart guard; the VIN check; drives `detect` and `monitor` (the first-sweep signals, timed checks, `connection_end` before `session_end`); loads the device library and runs `identify` (identification, final identification, reclassification); training and the operator calls (train, confirm or reject, approve, remove), the VIN-mismatch switch, raw captures and retention; retries a missing or downed CAN interface with backoff; guards every call into `address`, `requests` and `transmit` (NP-18); the laptop command handlers (`handle`), unreviewed events in `state.json`, the status file and light, new inventory and config versions from the next session. Status file and commands come in step 7. | 1–3, 7 | 🟡 |
|  |  | Split into parts (no change in behaviour): `core.py` (the `Session` class: lifecycle, frames, records, opening, closing), `can.py` (CAN retry, bit rate, transmitting and the NP-18 guard), `card.py` (new versions, status file and light, raw captures, retention, VIN mismatch), `commands.py` (laptop commands, operator calls), `identification.py`, `files.py` (session files, settings, card helpers) and `state.py` (`__init__` and the declarations the parts share). |  |  |
| `admin.py` | 4 | The diagnostic log (one line per event, repeats counted, rotated, restart causes) and the `reset` record for `restart` (exit code 75; the next session records a software restart) and `retrain` (the inventory archived, untrained from the next session). | 2, 7 | ✅ |
| `main.py` | 5 | Service entry point: loads the newest config and inventory from the card (seeding an empty card from `--config` and `--inventory`), runs the session with the command socket (`--socket`, `cmdserver`), and exits with 75 after an operator restart, 2 for a bad config. | 1, 7 | ✅ |
| `cmdserver.py` | 5 | The command socket inside the service: one JSON request per connection, checked (protocol version, command, arguments), queued for the main loop and answered one at a time; a second command while one waits is refused as busy. | 7 | ✅ |
| `j1939cmd.py` | 5 | The program each laptop command runs over SSH: maps the SSH key's fingerprint to an operator, forwards the request to the socket and prints the reply; when the service is down it answers `status` and the retrieve list from the card and refuses the rest with "logger not running". | 7 | ✅ |

## Tools and scripts

| Script | Purpose | Step | Status |
| --- | --- | --- | --- |
| `tools/check_verification.py` | CI coverage check (DC-2): every T requirement of a merged step names an existing test; release mode also needs results and no `errors.md` placeholders. | 1 | ✅ |
| `.github/workflows/ci.yml` | CI on every push: `vcan0`, can-utils, ruff, mypy, import-linter, pytest with coverage, the no-hardware demo, the coverage check. | 1–2 | ✅ |
| `.github/workflows/nightly.yml` | Nightly (and on demand): `tests/malformed` with a random Hypothesis seed, written to the job summary; failures are saved in `tests/malformed/regressions/`. | QC-3 | ✅ |
| `tools/verify_chain.py` | Standalone chain verifier: checks session files across parts and sessions, names changed and missing records, reports truncated lines, new cards and open sessions without failing, refuses unknown formats. | 2 | ✅ |
| `tools/step2a.py` | Runs the step 2a Beacon go/no-go checks (`docs/step-2a-procedure.md`) on both Beacons over SSH from the laptop: saves evidence, suggests results, prompts for the physical steps, writes the results sheet (DC-29). | 2a | ✅ |
| `tools/troubleshooting.py` | Generates the user manual's troubleshooting table from `docs/errors.md` (light, what happened, what the logger does, what to do); `--check` runs in CI and fails when the manual is out of date (DC-22). | 7 | ✅ |
| `demo/run_demo.sh` | No-hardware demo on `vcan0`: runs the logger, replays the session 142 capture, verifies the chain and checks the scan tool's `connection_start`; also the CI smoke test. The laptop tool joins in step 7. | 2 | ✅ |
| `src/j1939ctl/` | The operator's laptop tool (Windows, standard library, OpenSSH client): the 16 commands with one prompt pattern, plain words and exit codes; `retrieve` (VIN folder, new files only, suffix for changed content, open session cut to complete records, chain check against the kept last hash, read-only); `report` (five sections, events.csv) and `inventory show`/`export` offline. Imports only `j1939logger.config` and the chain checker. | 7 | ✅ |
| `tools/anonymize_capture.py` | Scrubs VINs and serial numbers from rig captures before they go in `tests/fixtures/rig/`. | — | ⬜ |
| `release/install.sh`, `keys.sh`, service unit | Offline install, operator keys, the systemd service. | 8–9 | ⬜ |

Test-side scripts (harness, `ecu_sim`, witness, `tools/fixtures/scenario.py`, `tools/findings/`) belong to the test-script writers (DC-4) and are not listed here.
