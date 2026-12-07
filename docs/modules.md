# Module contracts

Design guidance for each module: what it is for, what goes in and comes out, what it owns, how it fails, and where tests attach. Developers build to these contracts; test-script writers write tests against them without needing to know how a module works inside.

- **Authority:** the requirements win over this file, and `docs/log-format.md` wins on any record or field detail (`CLAUDE.md`). This file adds the boundaries between modules.
- **Versions:** every contract starts at v1 (DC-0). A change to a module's inputs, outputs, errors or config keys raises its version and needs an entry in `docs/design-changes.md`.
- **Freeze:** before a build step starts, the contracts it touches are frozen for that step (table below). Tests for the step are written against the frozen version.
- **Names in code:** types below are written as Python dataclasses; field names are the contract. Internal helpers are free.

## 1. Shared types (`src/j1939logger/types.py`) — frozen for step 1

Defined once, in build step 1, and imported everywhere. Tests build fixtures from these.

**Python 3.9 (DC-1, DC-6):** `types.py` starts with `from __future__ import annotations` and writes optional fields as `Optional[X]`, because the shared types are evaluated at run time (`typing.get_type_hints`, Hypothesis strategies). Never use `X | None` in code evaluated at run time (`isinstance` checks, casts, `typing.get_type_hints`).

```python
from __future__ import annotations

@dataclass(frozen=True)
class Frame:              # one raw CAN frame from capture
    ts_kernel: float      # kernel receive time, seconds (SO_TIMESTAMP, wall clock at receipt)
    ts_mono: float        # ts_kernel converted to monotonic time: ts_kernel - (wall - mono), sampled at read time;
                          # not the time the batch was read (valid because the clock is never stepped, X27)
    can_id: int           # 29-bit or 11-bit identifier
    extended: bool        # True for 29-bit
    remote: bool
    error: bool           # error frame (flags in data)
    data: bytes           # 0 to 8 bytes
    own: bool             # sent by this logger (loopback)

@dataclass(frozen=True)
class J1939Msg:           # one J1939 message after decode (single frame or reassembled transfer)
    ts_mono: float        # time of the first frame (for transfers: the RTS or BAM)
    ts_kernel: float
    priority: int
    pgn: int
    sa: int
    da: int               # 255 for broadcast
    data: bytes           # full payload, up to 1785 bytes
    via_tp: bool
    own: bool             # sent by this logger
    reply_to_logger: bool # addressed to the logger's own address

@dataclass(frozen=True)
class Name:               # the 64-bit NAME and its decoded fields (raw numbers, IDN-1)
    value: int
    aac: int; industry_group: int; vs_instance: int; vehicle_system: int
    function: int; function_instance: int; ecu_instance: int
    mfr_code: int; identity: int

@dataclass(frozen=True)
class ClockReading:
    wall_utc: Optional[datetime]   # None when no valid source
    mono: float
    source: str                 # "rtc" | "vehicle" | "elapsed" (requirements enum)
    valid: bool

@dataclass
class Record:             # a log record before eventlog adds written, prev and hash
    type: str             # record type from docs/log-format.md
    sev: str              # "info" | "notice" | "high"
    utc: Optional[datetime]  # event time
    veh_time: Optional[datetime]
    fields: dict          # the type-specific fields, exactly as in docs/log-format.md
    conn: Optional[int] = None
    event_id: Optional[str] = None   # "<session>-<n>", assigned by eventlog for events
# eventlog adds rec, written, prev and hash, and assigns event_id. Every utc comes from clock.to_utc(ts_mono), never from Frame.ts_kernel directly (X27).

@dataclass
class Connection:         # one external device's connection, owned by detect
    conn: int
    key: tuple            # ("name", value) or ("sa", address) for a device that never claims
    sa: int
    name: Optional[Name]
    start_mono: float
    last_mono: float
    category: str         # Category enum in the requirements (vehicle ECU not in baseline, trailer device, external device ...)

@dataclass(frozen=True)
class TxRequest:          # a frame the logger asks transmit to send (DC-8); only transmit sends
    pgn: int
    da: int               # destination address, 255 for global
    data: bytes
    kind: str             # "protocol" (claim, NACK, ACK, CTS, EOMA, Abort) or "request"

class PlatformError(Exception):   # the only exception type platform raises
    kind: str             # a value from the Kind column of docs/errors.md (the single list of fault kinds)
```

**Diagnostic log conventions** (`admin`, LOG-20): one line per event, `<utc> <level> <module> <message>`, levels `error`, `warning`, `info`, `debug`; a repeated error is logged once with a count; no evidence data (NAMEs, VINs, frames) goes in the diagnostic log, only references such as `conn` or `event_id`.

Further enumerations (categories, severities, clock sources, make sources, approval kinds, end reasons) come from the requirements' Enumerated values table. Put them in `types.py` as string constants with those exact spellings.

## 2. Layering

Modules may only call modules in the same layer or below. Nothing imports `main`. CI checks this with an import-linter rule.

| Layer | Modules | Rule |
|---|---|---|
| 5. Entry points | `main` (with `cmdserver`), `j1939cmd`, `j1939ctl` (laptop), `verify_chain` (tool) | Wire everything together; no logic of their own beyond parsing and dispatch |
| 4. Orchestration | `session`, `admin` | Own the session lifecycle and the main loop |
| 3. Logic | `detect`, `monitor`, `identify`, `address`, `requests`, `inventory`, `retention`, `status` | No I/O except through layer 1 or 2 interfaces; testable with fakes. The one exception: `status` may call `platform.set_light()`, a hardware call that touches no file |
| 2. Pure | `decode`, `config` (validation of config, inventory and library files) | No I/O, no clock, no threads |
| 1. Services | `capture`, `transmit`, `eventlog`, `store`, `rawcap`, `clock` | The only modules that touch sockets or files, apart from `platform` |
| 0. Hardware | `platform` | The only hardware- or Beacon-specific code (rule 12) |

Safety-critical paths need a review by Vaughan Lynn or Elijah Umaru on every change (`.github/CODEOWNERS`), not only CI: `transmit.py`; allow-list validation in `config.py`; hashing in `eventlog.py`; `platform/`; the transmit decisions in `session/can.py` and `session/core.py` (bit rate and normal mode, turning transmit on, the NP-18 guard, NP-3, the NP-19 restart guard); `capture.py` (listen-only mode and the send handle); `tests/contract/` (the rule 4 checks); and `.github/CODEOWNERS` itself (DC-25). Paths under `src/j1939logger/` are given relative to it. A contract test checks that CODEOWNERS covers every path named here.

Ownership rules that the layering enforces:
- Only `transmit` sends on the bus (rule 4).
- Only `capture` receives from the bus (rule 6).
- Only `eventlog` writes session files; only `store` writes supporting files (status, inventory and config versions, library (which holds the manufacturer list, IDN-2), `state.json`); only `rawcap` writes raw captures. Only the service process writes logger state (STS-23, rule 15).
- Only `clock` (through `platform`) gives time; no module calls `time.time()` or `datetime.now()` directly (rule 14).

## 3. Threads and data flow

- **Capture thread** (`capture`): reads frames into the ring buffer. Never blocks on anything else.
- **Main loop** (`session`): takes frame batches from the ring, runs `decode`, then `address`, `detect`, `monitor`, `identify` and `requests` in that order for each message, and hands records to `eventlog` and supporting-file writes to `store`. Applies one command from `cmdserver` between batches.
- **Sync thread** (`eventlog`): syncs files every `logging.sync_interval_s`, and at once when asked (connection\_start).
- **Command thread** (`cmdserver`): accepts socket connections and queues requests for the main loop; never touches state itself.

```
platform → capture ──Frame ring──▶ session main loop ──▶ decode ──J1939Msg──▶ address · detect · monitor · identify · requests
                                        │                                          │ Records                 │ TxRequest
                                        │◀──── cmdserver queue                      ▼                         ▼
                                        └──────────────────────────────────▶ eventlog (+ sync thread)    transmit → platform
                                                                              rawcap (reads the ring)
```

## 4. Module contracts

### platform  (v3, layer 0) — frozen for step 1; v3 (DC-27, desktop test seam only)
- **Purpose:** the hardware boundary. Desktop (`vcan0`), Raspberry Pi (`pi.py`, the bench logger from DC-30) and Beacon implementations; tests use the desktop one with a fault plan.
- **Interface:** `open_can(listen_only: bool) -> socket`; `bitrate_check() -> int | None`; `set_light(pattern: str)` ("steady" | "slow" | "fast" | "off"); `now() -> ClockReading`; `rtc_ok() -> bool`; `on_wake() -> (wake_mono, ready_mono)`; `watchdog_kick()`; `paths() -> Paths` (card, flash, keys; `Paths` is defined in `platform/interface.py`, DC-6); `fault(op: str)` (v2, DC-5), called by layer 1 modules just before each operation in `FAULT_OPS` (`can_recv`, `can_send`, `card_write`, `card_sync`, `flash_write`); it raises a planned fault on the desktop and does nothing on hardware.
- **Time:** `now()` reports `rtc` when the real-time clock is valid, otherwise `elapsed` with no wall time; only `clock` reports `vehicle`, from its own offset (DC-6).
- **CAN input:** raw SocketCAN by default; `python-can` only as an optional extra inside this layer (X22).
- **Errors:** raises only `PlatformError` with a `kind` from `docs/errors.md`; a bad argument (an unknown light pattern or operation) is a programming error and raises `ValueError` (DC-6).
- **Frame feed (DC-27):** `DesktopPlatform(..., feed=True)` makes `open_can()` return an in-memory socket; `feed(frames, drops=None)` delivers `Frame`s to `capture` through `recvmsg` with a kernel timestamp (giving back each frame's `ts_mono`), the SO_RXQ_OVFL count and MSG_CONFIRM for `own`, and returns once `capture` has taken them in; `sent_frames` lists what the logger sends (mono time, CAN ID, data). Socket faults (`can_missing`, `can_down`, `enobufs`) apply as to a real socket. Desktop implementation only.
- **Test seam:** `DesktopPlatform(fault_plan=[(at_mono, kind, args), ...], clock=FakeClock())` controls time and injects the platform's faults (DC-5): `can_missing`, `no_bitrate`, `rtc_invalid`, `clock_jump`, and through `fault(op)` `can_down`, `enobufs`, `enospc`, `erofs`, `eio`, `card_removed`, `state_unwritable` and `slow_sync`. A fault is active from `at_mono` for `args["for_s"]` seconds, or for the rest of the run. Other kinds are injected by traffic, the harness or test setup (DC-5).
- **Requirements:** PLT-1 to PLT-8, HW-7, HW-8, STS-1, STS-18. **Not responsible for:** any J1939 logic.

### clock  (v2, layer 1) — frozen for step 1; v2 (DC-10)
- **Purpose:** one source of time and its validity.
- **Inputs:** `platform.now()`; Time/Date replies (`J1939Msg`, PGN 65254) from the main loop.
- **Outputs:** `now() -> ClockReading`; `mono() -> float`; `to_utc(ts_mono) -> datetime | None` (the only way any module turns a frame or event time into a record's `utc`; None while the source is `elapsed`, when `eventlog` writes `elapsed_s` instead, DC-10); `veh_time(ts_mono) -> datetime | None` (vehicle time for an event from the Time/Date offset, whole seconds, None before the first reply; v2, DC-10); `elapsed_s(ts_mono) -> float` (seconds since wake, DC-10); a `time_sync` or `fault` `Record` when the source changes or vehicle time disagrees by more than `clock.max_skew_min`.
- **State:** vehicle-time offset; never sets the system clock (LOG-16). The kernel sets the system clock from the RTC at boot (`hctosys`, checked in step 2a), so kernel frame timestamps are right from the first frame. The logger checks `rtc_ok()` itself and records `clock_source`; it never waits for the clock.
- **Config:** `clock.max_skew_min`. **Requirements:** LOG-16. **Test seam:** `FakeClock` with `advance(s)` and `jump(s)`.

### config  (v1, layer 2) — frozen for step 2
- **Purpose:** validate and version the config; also validates the inventory and library files.
- **Inputs:** a config file (JSON) and the previous active version, loaded by `store`; inventory (`inv-1`) and library (`lib-1`) contents from `store`.
- **Outputs:** `Config` (typed, read-only) or `ConfigError(reasons)`; `validate_inventory(data) -> Inventory | InventoryError`; `validate_library(data) -> Library | LibraryError`; `config_change` / `config_rejected` `Record` with changed fields and whether the change weakens detection.
- **Rules:** unknown or missing keys rejected; additions to `requests.allow_list` or `transmit.allow_list` rejected; `detection.move_grace_s` over 5 s rejected; `transmit.max_frames_per_s` over 10 or `transmit.max_outstanding_per_dest` over 1, or either zero or negative, rejected (DC-23); detection-weakening changes need `--confirm` (STS-9).
- **Config:** all keys in the requirements' Configuration table. **Requirements:** LOG-13, STS-9. **Test seam:** pure functions `validate(new, old) -> Config | ConfigError`, `validate_inventory` and `validate_library`.

### capture  (v2, layer 1) — frozen for step 1; v2 (DC-12)
- **Purpose:** frames in, timestamped records out (rule 6).
- **Inputs:** `platform.open_can()`; mode changes from `session` (listen-only, normal): `capture` closes the socket and calls `open_can(listen_only=False)` (DC-6).
- **Rules:** sets the receive buffer from `can.rx_buffer_bytes` (`SO_RCVBUFFORCE`) and reads it back (DC-6); calls `platform.fault("can_recv")` before each receive (DC-5).
- **Outputs:** `read_batch(max_n) -> list[Frame]`, which never waits: it returns the frames already in the ring, up to `max_n`, oldest first (DC-8); `window(start_mono, end_mono) -> list[Frame]` for `rawcap`, including frames at both ends (DC-8); `stats() -> CaptureStats` with `kernel_drops: int` (from SO\_RXQ\_OVFL), `rx_buffer_bytes: int` (size read back) and `frames: dict[str, int]` (counts by type, keys `extended`, `standard`, `remote`, `error`) (DC-8); `transmit_handle()` (v2, DC-12): a send-only handle on capture's own socket, for `transmit` alone, so the logger's frames come back marked `own` (`MSG_CONFIRM`); capture itself never sends.
- **Errors:** `PlatformError` from the socket goes to `session`; capture never raises on frame content and never syncs files.
- **Ring length:** `logging.raw_before_s` + 2 s, so the main loop can catch up after a sync stall without losing the pre-event window.
- **Performance budget:** frames/s at 100% load at 500 kbit/s with no kernel drops, and µs per frame: to be measured in SC-9 (build step 8) and recorded here.
- **Config:** `can.*`, `logging.raw_before_s`. **Requirements:** SC-2, NP-1 to NP-3, NP-17, LOG-15. **Test seam:** `DesktopPlatform` plus a candump replay on `vcan0`; the ring can be filled directly in unit tests.

### decode  (v3, layer 2) — frozen for step 1; v2 (DC-12); v3 (DC-16)
- **Purpose:** raw frames to J1939 messages.
- **Inputs:** `list[Frame]`; the logger's current address.
- **Outputs:** `list[J1939Msg]`; `DecodeStats` with `non_j1939: dict[str, int]` (frames by type, keys `standard`, `remote`, `error`), `tp_closed: dict[str, int]` (transport sessions closed, by reason), `malformed: dict[str, int]` (by reason) and `etp_seen: int` (DC-8); `TxRequest`s for transfers addressed to the logger: CTS when an RTS is accepted and for each further window, EOMA when it completes, Connection Abort when it is rejected (v2, DC-12); `bus_state(frame) -> str | None` (v2, DC-12), a pure helper giving "bus_off" or "error_passive" (TX error-passive) from an error frame's controller state.
- **Replies to the logger (v3, DC-16):** `J1939Msg.reply_to_logger` is true for a message addressed to the logger's address, and for an Acknowledgment (59392) whose address byte (byte 5) is the logger's, which J1939 sends to global.
- **State:** a `DecodeState` that only `decode` reads or changes; callers pass it back unchanged (DC-8). It holds the open TP sessions, at most `limits.tp_sessions`; ETP is recognized, not reassembled.
- **Errors:** never raises on input (SC-12a).
- **Performance budget:** µs per frame at 100% load: to be measured in SC-9 and recorded here.
- **Config:** `limits.tp_sessions`. **Requirements:** NP-9, NP-15, IDN-1, DET-10, DET-19, SC-12a. **Test seam:** pure `decode(frames, state) -> (msgs, stats, tx, state)`; property tests with Hypothesis.

### transmit  (v1, layer 1) — frozen for step 3
- **Purpose:** the only path to the bus.
- **Inputs:** `TxRequest(pgn, da, data, kind)` (shared types, §1; DC-8) from `address`, `requests` and `decode`; `kind` is "protocol" (claim, NACK, ACK, CTS, EOMA, Abort) or "request".
- **Outputs:** frames to `platform`; `TxResult` per request (sent, refused with reason); a `fault` `Record` and `enabled = False` for the rest of the session on any breach or unexpected error; counts for `logger_tx` in `session_end`.
- **Rules:** allow-list (`transmit.allow_list`, `requests.allow_list`), 10 frames/s, one outstanding request per destination, protocol responses jump the queue; nothing sent before a bit rate is confirmed or while the restart guard holds; calls `platform.fault("can_send")` before each send (DC-5). Sends only through `capture.transmit_handle()` (DC-12).
- **Release limits (DC-23):** `RELEASE_MAX_FPS` (10) and `RELEASE_MAX_OUTSTANDING` (1) in `transmit.py` are the most the logger ever uses; `Transmit` clamps the configured values to them with `min()`, and `config` refuses a config that asks for more.
- **Rate cap (DC-12):** at most `transmit.max_frames_per_s` frames in any sliding 1 s window, counting every frame sent, protocol frames included. Protocol frames (claim, NACK, CTS, EOMA, Abort) go ahead of queued requests. A frame that would exceed the cap waits in the queue; it is not a breach.
- **Outstanding requests (DC-12):** a second request to a destination is held until `requests` calls `release(da)` on a reply, NACK or timeout; a global request counts as destination 255.
- **Breach (DC-12, NP-9, NP-18):** any of these is refused, never sent, and turns transmit off for the session with a high `fault` (`tx_breach`): a PGN outside `transmit.allow_list`; a Request (59904) for a PGN outside `requests.allow_list`; an Address Claim (60928) with any NAME but the logger's; an Acknowledgment (59392) that is not a NACK; a TP.CM (60416) that is not CTS, EOMA or Abort; a `TxRequest.kind` that does not match its PGN. `disable(reason)` turns transmit off for the session on bus-off, error-passive (NP-3) or an `ENOBUFS` send error (NP-18); it never turns back on in that session (rule 4).
- **Config:** `transmit.*`, `requests.allow_list`. **Requirements:** NP-3, NP-9, NP-16 to NP-19. **Test seam:** a recording socket from `DesktopPlatform`; the A3 witness test on hardware.

### address  (v1, layer 3) — frozen for step 3
- **Purpose:** the logger's own address claim (it always concedes).
- **Inputs:** `J1939Msg` (Address Claim, Request for Address Claim, requests addressed to the logger); the inventory's addresses; the session's claimed addresses (from `detect`).
- **Outputs:** `TxRequest`s (claim, Cannot Claim, answer to Request for Address Claim, NACK); the logger's current address or None; `address_conflict` `Record` when it loses its claim.
- **Rules:** a Commanded Address (65240) directed at the logger's NAME is ignored (NP-8). Address choice (DC-12): from `address.claim_from` down to `address.claim_down_to`, skipping inventory addresses, addresses claimed this session and `address.reserved`. The lower NAME wins a contest; the logger's NAME is the highest possible, so it always concedes. `address.claim_wait_ms` after a claim before other traffic (NP-6). After `address.claim_retries` + 1 losses, Cannot Claim from the null address (254) and receive-only for the session (NP-7). Answers Request for Address Claim; NACKs any other request addressed to the logger.
- **Config:** `address.*`. **Requirements:** NP-4 to NP-8, DET-4. **Test seam:** feed messages and a `FakeClock`; check the `TxRequest` sequence.

### requests  (v2, layer 3) — frozen for step 3; v2 (DC-26)
- **Purpose:** the logger's scheduled and identity requests.
- **Inputs:** session start; new connections from `detect`; training start with the addresses present (`training_start(present)`, v2, DC-26); replies and NACKs (`J1939Msg`); `FakeClock` time.
- **Outputs:** `TxRequest`s (sweep, Time/Date, VIN to `requests.vin_sa`, Component, Software and ECU ID); `RequestOutcome(conn, pgn, outcome, value)` to `identify`; `sweep` `Record`s; "first sweep complete" signal to `detect`.
- **Rules:** 1.25 s timeout, one retry; addresses already held by a known NAME are not asked again. A failed request is not repeated in the session, except once at a training start (DC-26): `training_start(present)` asks VIN and each device's identity again, skipping any (PGN, destination) that replied or is still in flight, and asks a failed one once more, never again in the session.
- **Config:** `requests.*`. **Requirements:** NP-11 to NP-14, DET-14. **Test seam:** messages plus clock in, `TxRequest`s and outcomes out.

### detect  (v1.3, layer 3) — frozen for step 4; v1.1 (DC-16); v1.2 (DC-17); v1.3 (DC-20)
- **Purpose:** decide when a device connects, moves or ends.
- **Inputs:** `J1939Msg`; the inventory; the first-sweep signal from `requests`; `FakeClock` time.
- **Outputs:** `Connection` objects (opened, updated, closed); `Record`s: `connection_start` (flagged for immediate sync), `connection_end`, `address_change`, `address_conflict` (including same NAME at two addresses); the session's address-to-NAME map for other modules.
- **Rules:** keyed by NAME, or by SA for a device that never claims; first-sweep wait (`detection.first_sweep_wait_s` when no sweep can be sent); move grace; 60 s silence end.
- **Step 4 rules (DC-13):** `detect` writes `connection_end`, taking the activity fields from `monitor.summary(conn)`. A destination-specific message to an address no claimed NAME holds (not 254, 255, the logger's address or a never-claiming inventory address) opens a connection keyed by that SA, trigger "replies sent to SA N" (DET-3). DET-5's evidence is the `sweep` record from `requests`; `detect` uses the sweep only to end the first-sweep wait. A connection ends with reason "silence" after `detection.silence_end_s` without frames from it while other frames arrive; key-off ends every open connection with reason "key-off" and the last frame as the end time (DET-6). A known NAME at a new, uncontested address gives `address_change` once the old address has been silent for `detection.move_grace_s` (info, or notice if the address belongs to another known ECU), once per NAME and address per session; the old address still sending, a later frame from it before another NAME claims it, or both answering a sweep with the same NAME gives `address_conflict` "same NAME at two addresses", high (DET-4). Inputs: `config.Inventory` (addresses, PGNs sent, approved PGNs, trained requests).
- **Interface (v1.1, DC-16):** `Detect(clock, settings, inventory, summary=None, ready_mono=None, classify=None)`, where `summary` is `monitor.end` and `classify` (v1.2, DC-17) is `identify.classify`, injected by `session`; without it, wake timing as in step 4. `on_message(msg, logger_sa)` gives `connection_start`, `address_conflict` and, after the wait, DET-2 and DET-3 starts. `poll(now_mono)` gives confirmed moves (`address_change`), the end of the no-sweep wait and silence ends. `sweep_complete(mono)` ends the first-sweep wait; `no_sweep()` says no sweep can be sent this session; `waiting` is true until the wait ends. `end_all(reason, now_mono=None)` ends every open connection. For `monitor` and `session`: `connections`, `connection_for(sa)`, `entry_for(sa)` and `name_at(sa)` (the address-to-NAME map). `drop_inventory()` (v1.3, DC-20): after a VIN mismatch the session runs untrained, with no inventory matches and severities capped at notice.
- **Config:** `detection.silence_end_s`, `detection.move_grace_s`, `detection.first_sweep_wait_s`, `limits.*`. **Requirements:** DET-1 to DET-6, DET-15 to DET-17. **Test seam:** message list plus inventory plus clock in, records out; the X42 fixtures.

### monitor  (v1.3, layer 3) — frozen for step 4; v1.1 (DC-16); v1.2 (DC-17); v1.3 (DC-20)
- **Purpose:** what each connected device does.
- **Inputs:** `J1939Msg` with its `Connection`; the inventory's PGNs per NAME.
- **Outputs:** per-connection PGN table, first `detection.requests_kept` requests, DM activity, ETP transfers (fields for `connection_end`); `control_flag` and `known_device_new_pgn` `Record`s; a raw-capture trigger to `rawcap`.
- **Step 4 rules (DC-13):** `summary(conn)` gives `detect` the `connection_end` fields. ETP transfers are followed from ETP.CM messages (RTS, CTS, EOMA, Abort) per sender and destination: sender, destination, PGN, bytes, completed or aborted, and a memory-transfer flag when DM14 to DM16 come from the same connection (DET-10). A `control_flag` is written at the first occurrence per connection and PGN, with "how it was sent" one of "single frame", "transport (BAM)", "transport (RTS/CTS)" or "requested", `target_sa` the destination or null for global; the running count is in `connection_end` (DET-9). `known_device_new_pgn` is written once per session per NAME (or SA for a never-claiming entry), PGN and direction, with count 1 (DET-12). After `limits.pgns_per_conn` distinct PGNs, new PGNs are counted in `pgns_dropped`; after `detection.requests_kept` requests, the rest are counted in `requests_dropped` (DET-8, DET-19). Own frames and replies to the logger are not monitored (NP-15).
- **Interface (v1.1, DC-16):** `Monitor(clock, settings, inventory=None)`. `on_message(msg, conn, entry=None)` gives `control_flag` and `known_device_new_pgn` records for a message from `conn` (or a known device, `entry`). `summary(conn)` gives the `connection_end` activity fields; `end(conn)` gives the summary and then forgets the connection (its open transfers too), keeping memory bounded over a long session. `requested_pgns(conn)` (v1.2, DC-17) is the set of distinct PGNs the connection has requested, bounded by `limits.pgns_per_conn`, for `identify`. `drop_inventory()` (v1.3, DC-20): after a VIN mismatch no inventory entry is known for the rest of the session. Test seams for the DET-19 bounds: `open_transfers` (open ETP transfers) and `table_sizes()` (distinct PGNs per connection). An address claim (60928) is never a new PGN for DET-12, because training saw the claim that gave the entry its NAME.
- **Config:** `detection.control_pgns`, `detection.requests_kept`, `detection.known_device_new_pgn`, `limits.pgns_per_conn`. **Requirements:** DET-7 to DET-12. **Test seam:** messages for one connection in, table and records out.

### identify  (v1, layer 3) — frozen for step 5
- **Purpose:** what kind of device it is.
- **Inputs:** `Connection` with its NAME; `RequestOutcome`s; the monitor's requested-PGN set as it stands when identification completes, and again at connection end; the device library and manufacturer list (validated by `config`).
- **Outputs:** an `identification` `Record` (category, type guess, make, model, make\_source, confidence, source, candidates on a type tie); the severity for the connection; at connection end, a recalculated `Identification`, which `detect` puts in `connection_end` as `final_identification` only if the type, make or model changed (IDN-4).
- **Rules:** rules first (DET-13, DET-18), then the IDN-4 score (function-code gate, Jaccard minus never-PGN penalties, tie margin); make and model precedence (IDN-3).
- **Step 5 rules (DC-17):** confidence is high, medium or low for three, two or one agreeing sources (NAME, self-reported reply, request pattern), then the IDN-3 and IDN-4 one-step reductions, never below low. Self-reported make and model: Component ID (65259) fields 1 and 2, ECU ID (64965) field 5; Software ID (65242) gives neither; each request's `value` is the reply text without its trailing `*` (Software ID without its field-count byte). With no source, `make` is "unknown (mfr code N; no manufacturer list loaded)" or "unknown (mfr code N not in the list)" and `make_source` "none". A library-only make or model fills `make` and `model`, `make_source` "library" and `profile_match` "matches <make> <model> profile". Disagreeing sources keep the first by precedence and list every value in `disagreements`. On a type tie the category is the tied types' common part before the first comma, else "external device", with the types in `candidates`; no type is guessed unless the best entry scores above 0; source-address hints break an exact tie only. `classify(name, since_first_frame_s)` gives the category at connection start (trailer device by NAME when industry group 1 and vehicle system `classify.trailer_vehicle_system`, else wake timing); `session` injects it into `detect`. Reclassification to "external device (unrecognized)", high (DET-13, DET-18(c)): a diagnostic request (any Request other than for Address Claim), a control PGN or DM14 to DM18 from a not-in-baseline or trailer device; a trailer claiming an address held by a known NAME or an inventory ECU's address; a not-in-baseline ECU whose connection ends before the session. The change and reason go in `identification` (`category`, `classification_rule`, `reclassified`) or in `final_identification` when later; `connection_end` takes the final severity. `session` calls `identify` when all three identity requests for a connection have an outcome (NP-13), with `monitor.requested_pgns(conn)`, and again at connection end.
- **Config:** `classify.*`, `identify.tie_margin`. **Requirements:** DET-13, DET-18, IDN-2 to IDN-6 (IDN-7 is Deferred). **Test seam:** pure `identify(conn, outcomes, pgns, library) -> Identification`; table-driven tests.

### inventory  (v1, layer 3) — frozen for step 6
- **Purpose:** the known-good devices for this truck.
- **Inputs:** the active inventory (loaded by `store`, validated by `config`); training observations; operator commands (train finish, approve, remove, reject) from `session`.
- **Outputs:** `Inventory` (read-only view: entries by NAME and by never-claiming SA, PGNs per entry); new inventory versions, handed to `store`; `approval`, `rejection`, `inventory_remove` `Record`s.
- **Errors:** a corrupt file gives `InventoryError` from validation; `session` then runs untrained (STS-19).
- **Step 6 rules (DC-20):** training observes every NAME and every address that sends without claiming (addresses, PGNs sent, conditions seen, identity replies) between `train_start` and `train_finish`, or until `training.timeout_min`; the proposal is held in memory until `confirm_inventory`. Conditions from EEC1 engine speed, CCVS vehicle speed and PTO1 PTO speed against `training.engine_running_rpm` and `training.driving_kmh`, labelled from `training.states`; PTO may be declared at `train_finish`. Proposed entries are "vehicle ECU in baseline"; the vehicle configuration is copied from the previous inventory. New entry IDs continue from the highest ID in any stored version. Each confirmed training, approval or removal is the next version (`previous`, `change`, `operator`, `source_session`, `created_utc`) and applies from the next session. Approvals from a logged event: `connection_start` (kind "device", with the connection's sent and requested PGNs), `known_device_new_pgn` ("PGN sent" or "PGN requested"), a notice `address_change` ("address"); other records are refused. Removals of an entry or one PGN write `inventory_remove`.
- **Config:** `training.*`. **Requirements:** TRN-2 to TRN-7, TRN-10 to TRN-15. **Test seam:** pure operations on an `Inventory` value (file round-trip tests belong to `store`).

### eventlog  (v1, layer 1) — frozen for step 1 (append only); frozen for step 2
- **Frozen for step 1 (append only, DC-8):** appending a `Record` (adds `rec`, `written`, `prev` and `hash`; assigns `event_id`), the hash rule in `docs/log-format.md`, one `write()` per record to an `O_APPEND` file, `sync_now()` and the last hash. Session parts, roll-over and rebuilding the last hash after a crash freeze with the rest of `eventlog` in step 2.
- **Purpose:** append records to the session file and keep the hash chain (session files only).
- **Inputs:** `Record`s from any layer 3 or 4 module via `session`; `sync_now()` requests; the starting `prev` from `session`.
- **Outputs:** lines in the session file (adds `written`, `prev`, `hash`, assigns `event_id`); the last hash.
- **Rules:** one `write()` per record to an `O_APPEND` file; directory synced after each rename; sync on its own thread; after a crash, the last hash is rebuilt from the last complete line of the newest session file, which wins over `state.json`; `state.json` gives the last hash only for the LOG-5 cases without session files (DC-10); records with `clock_source` `elapsed` carry `elapsed_s` and null `utc` and `written` (DC-10); calls `platform.fault("card_write")` and `platform.fault("card_sync")` before each write and sync (DC-5).
- **Errors:** storage errors become a `fault` `Record` and a fast blink (LOG-22); logging never crashes the logger.
- **Config:** `logging.*`, `storage.*`. **Requirements:** LOG-3 to LOG-5, LOG-7 to LOG-9, LOG-23. **Test seam:** a temporary directory; `verify_chain` over the result.

### store  (v1, layer 1) — frozen for step 2
- **Purpose:** load and write every supporting file.
- **Inputs:** `platform.paths()`; contents to write from `session` (status, new inventory and config versions, `state.json`); the free list from `retention`.
- **Outputs:** `load(kind, version=None) -> bytes | None` for status, inventory, config, library and state (the manufacturer list is part of the library, IDN-2; DC-10); `write_atomic(kind, name, data)` (temporary file, sync, rename, directory sync); `versions(kind)`; `usage() -> CardUsage`; `free(files)`.
- **Rules:** the only writer of supporting files; never writes session files or raw captures; frees only what `retention` lists; `state.json` is on internal flash, everything else on the card; calls `platform.fault()` before each write and sync (`card_write`, `card_sync`, `flash_write`, DC-5).
- **Errors:** storage errors become a `fault` `Record` (LOG-22); a missing file loads as None; leftover temporary files are ignored (LOG-23).
- **Config:** `storage.*`. **Requirements:** LOG-5 (state file), LOG-13, LOG-23, TRN-6, STS-3. **Test seam:** a temporary directory; file round-trip tests; write errors from the fault plan.

### rawcap  (v1, layer 1) — frozen for step 6
- **Purpose:** raw candump windows around events.
- **Inputs:** triggers (connection start, control flag) with `conn`, `event_id` and `ts_mono`; `capture.window()`.
- **Outputs:** `s<session>_c<conn>_e<event>.log` covering −`logging.raw_before_s` to +`logging.raw_after_s`; the file name for the record's `raw_capture` field.
- **Rules:** calls `platform.fault("card_write")` before each write (DC-5).
- **Step 6 rules (DC-20):** a capture starts at each `connection_start` and `control_flag` with the ring's frames from `logging.raw_before_s` before; `session` passes later frames until `logging.raw_after_s` after; the file is written once the window closes, or at session end with what it has. Name `raw/s<session 6 digits>_c<conn>_e<n>.log`, `n` counting that connection's captures; candump log format (`(seconds.micros) can0 ID#DATA`). No capture starts once `limits.raw_mb_per_session` is used or only the reserve is left; `raw_capture` is then null.
- **Config:** `logging.raw_before_s`, `logging.raw_after_s`, `limits.raw_mb_per_session`. **Requirements:** LOG-10. **Test seam:** check every window contains its record's `utc`.

### retention  (v1, layer 3) — frozen for step 6
- **Purpose:** keep the card from filling.
- **Inputs:** card usage from `store.usage()`; the retrieved list; `storage.*`.
- **Outputs:** which files to free, in the agreed order (raw captures only, retrieved first, then unretrieved, oldest first in each; never session files, rule 9, or diagnostic files, which rotate themselves; LOG-11, DC-20), carried out by `store.free()`; `fault` `Record`s (card nearly full: notice; card full: high).
- **Step 6 rules (DC-20):** runs at session start and after each raw capture; frees while free space is below `storage.event_reserve_mb` plus `limits.raw_mb_per_session`; a notice fault at `storage.warn_pct` once per session; a high fault "card full; raw captures stopped" when only the reserve is left. The retrieved list is empty until step 7.
- **Requirements:** LOG-11, LOG-22. **Test seam:** a temporary directory with a fake size limit.

### status  (v1, layer 3) — frozen for step 7
- **Purpose:** the status file and the light.
- **Inputs:** state from `session` (unreviewed events, training needed or running, faults, card nearly full, transmit off, restart loop, VIN mismatch).
- **Outputs:** the status file contents (`status-1`), written by `store`; `platform.set_light()` with the priority fast > slow > steady (the layer 3 exception in section 2).
- **Step 7 rules (DC-21):** the `status-1` fields of `docs/examples/status.json` plus `training_coverage` while training, `transmit` and `vin_status`; written through `store` at each state change and at most every `logging.sync_interval_s`. Light: off while starting and detecting the bit rate; fast blink for a high fault, a VIN mismatch, transmit off or a restart loop; slow blink for unreviewed high events, needs training, training running or card nearly full; otherwise steady. Each light change is a diagnostic-log line.
- **Requirements:** STS-1 to STS-3. **Test seam:** state in, file contents and light pattern out (table-driven).

### session  (v1, layer 4) — frozen for step 2
- **Layout:** a package, `j1939logger/session/`, split by concern (core, can, card, commands, identification, files, state) before step 8; `j1939logger.session` exports the same names as before. No contract change.
- **Purpose:** the session lifecycle and the main loop.
- **Inputs:** wake from `platform`; frames from `capture`; commands from `cmdserver`; the restart guard state; `state.json` from `store` (logger ID, last session number, last hash).
- **Outputs:** `session_start` and `session_end` `Record`s; session files and parts; calls into every layer 3 module in order; watchdog kicks.
- **Performance budget:** main-loop latency from frame receipt to record, against DET-16's 2 s: to be measured in SC-9 and recorded here.
- **Rules:** `state.json` is written at session start and after each session part; the next session number is one more than the higher of `state.json` and the newest session file on the card; a blank card with a state file is a new card (`new_card: true`, first `prev` 64 zeros); a card with sessions and no (or a corrupt) state file continues numbering and the chain from the card; a blank card with no state file is a new logger (LOG-5); 30 s silence key-off (`session.end_silence_s`); after `session_end` the logger waits listen-only and starts a new session (wake cause "CAN activity") on the next frame (DC-10); roll-over (`logging.session_rollover_h`): `session_end` with reason "session roll-over", then a new part starting with a repeated `session_start` (`part` + 1, same session number) (DC-10); start-up self-check (STS-19); restart guard (NP-19, DC-12): `state.json` keeps `unclean_starts`, the wall times (UTC, or null without a valid clock) of recent unclean starts; the guard holds when `restart_guard.count` of them fall within `restart_guard.window_min` (null times count as inside), and clears after a clean session end or an operator `restart`. Bit rate (NP-1, NP-17, DC-12): listen-only until `platform.bitrate_check()` confirms 250000 or 500000, retried, with a fault after `can.bitrate_fault_s`; then `capture.set_mode(listen_only=False)` (NP-2). VIN (NP-12, DC-12): `session_start` is written at ready with `vin` null and `vin_status` "pending"; a `vin_check` record follows the reply, NACK or timeout.
- **Previous session end (LOG-12, LOG-18, STS-18; DC-10):** clean if the newest session file ends with `session_end`; otherwise the cause in the diagnostic log's last entry (software restart, watchdog restart); otherwise power loss, with the bytes cut off equal to the length of any incomplete last line.
- **Operator calls and training (DC-20):** in-process `train_start(operator)`, `train_finish(operator, pto_declared=False)`, `confirm_inventory(operator, apply)`, `approve(event_id, operator, reason, warning_shown=False)` and `remove(entry_id, operator, reason, pgn=None, direction=None, warning_shown=False)`, which step 7's `cmdserver` calls. A VIN mismatch writes a high `vin_mismatch` and runs the rest of the session untrained (`detect.drop_inventory`, `monitor.drop_inventory`, identity requests to every new device). `session` passes frames to `rawcap` and runs `retention`. Operator changes made in one session build on the newest saved version, so they chain; each still applies from the next session.
- **Identification (DC-17, DC-19):** `session` loads the newest device library at power-on (a corrupt one is a high fault and identification continues without it); passes `identify.classify` to `detect`; calls `identify` when a connection's three identity requests have outcomes, with `monitor.requested_pgns` and the sent PGNs from `monitor.summary`; and recalculates at connection end, adding `final_identification` when the type, make, model or category changed and giving `connection_end` the final severity. Approved devices are not identified (NP-13).
- **Frames that aren't J1939 (DC-10):** `session_end.frames_not_j1939` uses the log-format keys; `session` maps `DecodeStats.non_j1939["standard"]` to `std_11bit`.
- **Requirements:** LOG-1, LOG-2, LOG-6, LOG-12, LOG-17, LOG-18, TRN-9, NP-19, STS-18, STS-19. **Test seam:** run in-process with `DesktopPlatform` and `FakeClock`; this is the component-test entry point.

### admin  (v1, layer 4) — frozen for step 7
- **Purpose:** restart, retrain and the diagnostic log. The diagnostic-log writer is built in step 2 in minimal form (`diag/logger.log`, rotated by `diag.max_bytes` and `diag.files`, the conventions in §1), before `admin` freezes in step 7 (DC-10).
- **Inputs:** commands from `session`.
- **Outputs:** `reset` `Record`s; the diagnostic log (separate from evidence, `diag.*`).
- **Step 7 rules (DC-21):** `restart` writes `reset` (mode "restart", reason), the diagnostic restart cause "software restart", clears the restart guard and ends the process with exit code 75 for systemd to restart it. `retrain` writes `reset` (mode "retrain", the archived inventory version) and sets `inventory_active: false` in `state.json`; the next session runs untrained until a training is confirmed; nothing is deleted.
- **Requirements:** STS-11, STS-12, LOG-20. **Not built:** move, wipe, library push, update, rollback, roles (Deferred).

### cmdserver  (v1, layer 5, inside `main`) — frozen for step 7
- **Purpose:** the command socket (STS-23).
- **Inputs:** JSON lines on `/run/j1939-logger/cmd.sock`: `{"proto":1,"cmd":...,"args":{...},"operator":...,"reason":...}`.
- **Outputs:** `{"proto":1,"ok":true,"result":{...}}` or `{"proto":1,"ok":false,"error":"...","next":"..."}`; requests queued for the main loop, one at a time.
- **Errors:** an unknown protocol version, unknown command or bad arguments is refused with a reason; never changes state itself.
- **Commands (DC-21):** `status`, `login`, `logout`, `train_start`, `train_status`, `train_finish`, `train_confirm` (`apply`), `events` (`all`), `approve` (`event`, `warning_shown`), `remove` (`entry`, `pgn`, `direction`, `warning_shown`), `clear` (`events`, `disposition`), `config_show`, `config_push` (`config`, `confirm`), `inventory_show`, `retrieve_list`, `retrieved` (`files`, `chain`, `last_hash`), `restart`, `retrain`. A refusal carries `error` and `next` (LAP-15). The socket is `/run/j1939-logger/cmd.sock` on the Beacon and `main --socket PATH` elsewhere. Unreviewed high events are kept in `state.json` across sessions; `clear` accepts only those, and `approve` clears its source event in the same step.
- **Test seam:** a socket client in tests; the protocol is the contract.

### j1939cmd  (v1, layer 5, logger side) — frozen for step 7
- **Purpose:** the program SSH runs for each laptop command.
- **Inputs:** command line from `j1939ctl`; the SSH key fingerprint (`ExposeAuthInfo`); the fingerprint-to-name file.
- **Outputs:** the `cmdserver` reply on standard output (JSON) with an exit code; when the service is down, `status` from the status file and `retrieve` file lists, and "logger not running" for anything that changes state.
- **Step 7 rules (DC-21):** the fingerprint comes from the file named by `SSH_USER_AUTH` and maps to a name through `/etc/j1939-logger/operators` (`--operators PATH` in tests); an unknown or missing fingerprint is refused for every changing command. `retrieve_list` is answered from the card, with each session file, raw capture and diagnostic file's size and SHA-256, even when the service is down.
- **Requirements:** STS-5, STS-23, LAP-15.

### j1939ctl  (v1, laptop) — frozen for step 7
- **Purpose:** the operator tool on Windows.
- **Inputs:** the 16 commands in the hand-off command table.
- **Outputs:** plain-word screens, the one prompt pattern (what will change, reason, y/N), exit codes (LAP-15); retrieved folders made read-only; the last hash per logger; the summary report.
- **Step 7 rules (DC-21):** its own package `src/j1939ctl/`, standard library only, `subprocess` for `ssh` and `scp`; it may import only `j1939logger.config` and the chain checker. Each run sends `login` first and `logout` last. `retrieve` copies new or changed files into `<folder>/<VIN>/`, skips files already held with the same hash, re-copies partial ones, keeps a same-name file with different content under a `.N` suffix, cuts the open session at its last complete line, runs the chain check against the last hash it keeps per logger, makes the folder read-only and sends `retrieved`. `config push` validates with `config.validate(new, old)` first. `report` writes the five sections to the screen and to `report-<UTC>.txt`, plus `events.csv`, grouping events by NAME (or SA) across sessions.
- **Requirements:** LAP-1 to LAP-15, LAP-17, STS-7, STS-9. **Test seam:** against a local logger on `vcan0` through `j1939cmd`, as in `demo/run_demo.sh`; in unit tests `ssh` is replaced by a runner that calls `j1939cmd` directly.

### verify_chain  (v1, tool) — frozen for step 2
- **Purpose:** check a set of session files.
- **Inputs:** a folder of session files; optionally the last hash kept by the laptop.
- **Outputs:** pass, or the first broken or missing record with its line; a replacement card's first record (64 zeros, `session_start` noting "new card") reported as a declared chain break, not a failure; format-version check; a truncated last line reported as truncated, not broken. Exit code 0 on pass.
- **Requirements:** LOG-14, LOG-19, LAP-5, LAP-9. **Test seam:** pure function over files; the session 142 example must pass.

## 5. Test integration contract

Test scripts plug in at four levels. Each level uses only what is listed here, so tests do not depend on how a module is built inside.

| Level | Entry point | What a test supplies | What it checks |
|---|---|---|---|
| 1. Unit | A module's public functions in section 4 | Shared types, `FakeClock`, small in-memory values | Return values and `Record`s |
| 2. Component | `session` run in-process | A fixture folder (below), `DesktopPlatform(fault_plan)`, `FakeClock` | Records written, status file, `TxRequest`s |
| 3. Replay (end to end) | The service on `vcan0`, commands through `j1939cmd` | The same fixture folder, played with `canplayer` | Session file (chain verified), raw captures, inventory, status, command replies |
| 4. Acceptance | `bench/` procedures A1 to A8 | Hardware and the minimum acceptance setup | Results lines in `docs/verification.md` |

**Fixture folder** (`tests/fixtures/<scenario>/`):
- `traffic.log`: candump `-L` format (`(1793975500.118) vcan0 18EEFFF9#...`), the bus as the logger would see it.
- `manifest.json`:

```json
{
  "scenario": "x42-copied-name",
  "requirements": ["DET-4"],
  "config": "cfg-v3.json",
  "config_overrides": {"detection.move_grace_s": 1},
  "inventory": "inv-v2.json",
  "library": "lib-v1.json",
  "clock_start_utc": "2026-11-06T14:02:11.000Z",
  "faults": [{"at_s": 30.0, "kind": "card_removed"}],
  "expect": [
    {"type": "address_conflict", "sev": "high", "fields": {"cause": "same NAME at two addresses"}, "within_s": 2.0},
    {"type": "connection_start", "count": 0}
  ],
  "expect_no_other": ["high"]
}
```

**Matching rules:**
- An expected record matches on `type`, `sev` and the listed fields only; other fields are not compared, so internal changes don't break tests.
- `within_s` is measured from the triggering frame in `traffic.log`.
- `count: 0` means the record type must not appear; `expect_no_other` lists severities that must not appear except as expected.
- `written`, `prev` and `hash` are never compared directly; every test that writes a session file also runs `verify_chain` over it.
- Golden files (`expected/*.jsonl`) are used only for format tests, compared after removing `written`, `prev` and `hash`.

**Injection points** (the only ways a test reaches inside):
- Time: `FakeClock` (`advance`, `jump`), passed to `platform` and `clock`.
- Faults: the `DesktopPlatform` fault plan, using the kinds in the Kind column of `docs/errors.md`; socket and storage errors reach the modules through `platform.fault(op)` (DC-5). Kinds the plan does not deliver are injected by traffic, the harness or test setup.
- Commands: the `cmdserver` socket, or `j1939cmd` at level 3.

**Who owns what:** test-script writers own `tests/fixtures/`, the fixture manifests, `tools/fixtures/` (including `scenario.py`, which writes each fixture folder and its findings ground-truth file, `docs/findings-data/scenarios/<scenario>.json`, from one description), `tests/harness/`, `tests/component/` (level 2, including its fixture runner), `tests/replay/` (level 3), the `bench/` procedures and `bench/checklists.md`, and `tools/findings/`; developers own `src/`, the unit tests and the contract tests (`tests/contract/`). Either side changes the other's area only through a DC entry (DC-4).

**Contract tests:** mypy checks each implementation against its `Protocol` (for example `platform/interface.py`), and one test per module imports only the public names in section 4, so a hidden dependency fails CI.

**Naming:** every test name starts with the requirement ID it verifies (`test_DET_4_copied_name_raises_conflict`); tests of project tooling start with the DC ID that defines the tool (`test_DC_2_...`, DC-6). A fixture's `requirements` list ties it to the verification matrix.

## 6. Contract freeze by build step

| Build step | Contracts frozen before it starts |
|---|---|
| 1. Thin slice | `types`, `platform`, `capture`, `decode`, `eventlog` (append only), `clock` — **frozen 2026-11-13** |
| 2. Sessions and chain | `session`, `eventlog`, `store`, `verify_chain`, `config` — **frozen 2026-11-13** |
| 2a. Beacon go/no-go | none (no code) |
| 3. Transmit | `transmit`, `address`, `requests` — **frozen 2026-11-13** |
| 4. Detection | `detect`, `monitor` — **frozen 2026-11-14** |
| 5. Identification | `identify` — **frozen 2026-11-14** |
| 6. Training and inventory | `inventory`, `rawcap`, `retention` — **frozen 2026-11-14** |
| 7. Laptop tool | `cmdserver`, `j1939cmd`, `j1939ctl`, `admin`, `status` — **frozen 2026-11-14** |
| 8. Beacon | `platform` (Beacon implementation) |
| 9. Documentation | none |

Freezing is a pull request that marks the step's contracts "frozen for step N" in this file, approved by Vaughan Lynn or Elijah Umaru. Step 1's freeze also requires the interface code to be merged first: `types.py`, `platform/interface.py`, `FakeClock` and `DesktopPlatform`. A frozen contract changes only through an accepted entry in `docs/design-changes.md`, which raises its version.
