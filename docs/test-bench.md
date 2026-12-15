# Test bench

What the hardware test bench is, how it is wired and what runs on it. It brings together what `docs/background/beacon-application.md` (Roles of the two Beacons), `docs/porting.md` §5 (minimum acceptance setup), `docs/test-plan.md` and `docs/handoff.md` say about the bench, so a newcomer can set it up from one page. Where those documents and this one differ, they win; report the difference.

The bench is used for:

- **Build step 2a**, the Beacon go/no-go (`docs/step-2a-procedure.md`).
- **Build step 8**, the acceptance tests A1 to A8, the SC-9 load test, the SC-10 24-hour soak, the SC-11 scenario suite and the B-procedures (`bench/`, owned by the test-script writers, DC-4).
- **Validation**, the detect-and-identify scenario runs scored for the findings report (`docs/findings.md`).

Nothing that transmits is run on a truck until step 8 has passed on the bench.

## The bench as built (December 2026, DC-30)

The bench was rebuilt in December 2026. The logger is now a **Raspberry Pi 4**, and the one Beacon on the bench is the **witness and device stand-in** (DC-30). The rest of this page (equipment, rules, safety, evidence) still applies; where it says Beacon 1, read the Pi, and where it says Beacon 2, read the Beacon.

### What is on the bus

Two NMEA 2000 backbones, linked into **one bus** at 250 kbit/s. Termination is at the two ends of the linked bus only, and was checked as adequate when the bench was built (record the measured resistance with each run).

| Node | Where | Role | Source address seen |
| --- | --- | --- | --- |
| Engine ECM | Backbone A | Baseline vehicle ECU. Its power is switched from its own bench supply, which is how key-off and wake are made | `0x00`, and `0x0F` (engine retarder, broadcast by the ECM itself) |
| Beacon, channel CAN0 | Backbone A | **Witness**: records everything with `candump`, independently of the logger | none (listen) |
| Beacon, channel CAN1 | Backbone A | **Device stand-in**: sends address claims, requests, DM reads, contests and flagged control PGNs with `cansend` and `cangen` | chosen per test (for example `0xF9`) |
| NOx sensors SNS141B and 5WK96741B | Backbone B, on one drop | Baseline aftertreatment devices, powered from the backbone | `0x52` (aftertreatment 1 outlet); the second sensor has not been seen yet |
| Raspberry Pi 4, `can1` (PEAK PCAN-USB) | Backbone A | **The logger** (unit under test) | 247 down, by its own claim |
| Raspberry Pi 4, `can0` (USB-CAN adapter) | Backbone B | Spare recorder, and the bus-error source for the NP-18 tests (set to the wrong bit rate and send a few frames) | none |

```
  backbone A                                              backbone B
  [T]──┬─────────┬───────────┬───────────┬──────────┐  ┌──────┬──────────────┬─────────[T]
       │         │           │           │          └──┘      │              │
   Engine ECM  Beacon      Beacon      Pi can1         NOx sensors       Pi can0
   (00, 0F)    CAN0        CAN1        (PEAK,          SNS141B and       (USB-CAN,
               witness     stand-in     the logger)    5WK96741B,        spare and
                                                       one drop (52)     error source)

   ECM supply ── engine ECM only (switched for key-off and wake)
   Beacon supply, Pi supply ── independent of the ECM supply
   daily-server eth1 (192.168.1.1) ── bench network ── Pi and Beacon (SSH)
```

### Bringing the interfaces up

On the Pi, the logger sets its own interface's mode (DC-30); set the bit rate once before starting it:

```bash
sudo ip link set can1 down
sudo ip link set can1 type can bitrate 250000 restart-ms 0
sudo ip link set can1 up
python -m j1939logger.main --platform pi --interface can1 --bitrate 250000 \
    --root /var/lib/j1939logger --config docs/examples/cfg-v3.json --socket /run/j1939-logger/cmd.sock
```

The logger needs root to switch listen-only on and off (`ip link`); run it as root or from the systemd service. On the Beacon, bring both channels up at the same bit rate with termination off, then `candump -L can0 > witness_<test>_<date>.log` for the witness.

### Baseline traffic seen on 2026-12-05

All of it is J1939 at 250 kbit/s. From `0x00`: EEC1, EEC2, EEC3, CCVS1, PTO, Vehicle Distance, ET2, LFE and VEP1, and DM1 every second as a BAM (78 bytes, 19 active fault codes). Most values are `FE` (error), engine speed included; ECU temperature reads about 27 °C, EGR temperature about −40 °C (sensor open) and battery about 12.2 V. This is a bench ECM with its sensors unplugged, not a fault in the logger. From `0x0F`: a multi-packet transfer (likely its own DM1). From `0x52`: PGN 64783 (not yet decoded). Record the NAMEs from an address-claim request before training, since this is the baseline the logger learns.

### Working remotely

The Pi and the Beacon are reached over SSH through daily-server (`ssh -J <user>@daily-server pi@<pi-address>`; off campus this probably needs the CSU VPN). Run long tests inside `tmux` on the Pi so a dropped connection does not stop them. Do not run the hardening step (STS-20) remotely: it turns off Wi-Fi and Bluetooth.

| Can be done over SSH | Needs someone at the bench |
| --- | --- |
| A1 bit rate (set each rate first, DC-30), A2 listen-only then normal, A3 transmit guard with the Beacon as witness and contender, A4 load with `cangen` from the Beacon, NP-18 bus errors from the Pi's spare adapter, training and detection runs, `j1939ctl`, retrieval, the watchdog half of A8 (`kill -STOP` the logger) | A5 power loss and brownout, A6 wake and ready time, real key-off and wake (switching the ECM supply), the light half of A8 (or a camera on the LED), photos for the evidence, recovering a Pi that no longer answers |

### Still open about this bench

- The second NOx sensor has not been seen on the bus. Both may claim `0x52`, or it may be quiet or under-powered (check its supply rating against the backbone voltage). An address-claim request (`cansend <if> 18EAFFF9#00EE00`) answers this.
- The Pi's address on the bench network, and whether it answers from daily-server.
- A7 (real-time clock across power loss) is a gap unless an RTC module is fitted to the Pi (DC-30).

## Two ways to build it

| | Full rig | Minimum acceptance setup (decision X20) |
| --- | --- | --- |
| Bus traffic | Real ECUs on the rig bus | Rig captures (`tests/fixtures/rig/`) replayed with `canplayer` from a second CAN interface |
| Good for | Everything: 2a, A1 to A8, SC-9, SC-10, SC-11, validation, building the device library | 2a, A1 to A8 and the B-procedures; not the validation runs or the device library, which need real devices |
| Extra hardware | The rig | Two SocketCAN interfaces (or one two-channel interface) and a 9-pin breakout harness |

Step 2a needs only two CAN nodes on a terminated bus, so either setup works for it.

## Equipment

| Item | What it is for | Notes |
| --- | --- | --- |
| **Beacon 1** | The logger: the unit under test | DG Beacon: embedded Linux, 1 GHz processor, six CAN / CAN FD channels with per-channel bit rate, termination and error reporting, 512 MB NAND flash, microSD up to 64 GB, USB, 100 Mb Ethernet, Wi-Fi; 6 to 32 VDC input, about 1.6 A at 12 V; rated −40 to +85 °C. SocketCAN support, listen-only mode, a real-time clock and controllable LEDs are **unconfirmed until step 2a** |
| **Beacon 2** | The test instrument, bench only: the **witness** (records everything on the bus, independently of the logger) and the **device stand-in** (sends address claims, requests and DM reads like an ELD or code reader, contests the logger's address, sends flagged control PGNs) | Same model. Any SocketCAN node with can-utils can stand in for it in step 2a |
| **Rig bus** | The J1939 network | Twisted pair, **terminated with 120 Ω at both ends**, at 250 kbit/s (and 500 kbit/s for the A1 and A5 checks). Measure about 60 Ω between CAN-H and CAN-L with the power off |
| **Rig ECUs** (full rig only) | Real baseline traffic | Whatever the rig carries; record their NAMEs and addresses in the evidence before each run |
| **Short tap** | Connects Beacon 1 the way it will connect on a truck | A 9-pin Deutsch Y-splitter with a pass-through port and a short leg to Beacon 1; target under 0.5 m of added stub including the logger cable (HW-1). **No terminator** in the tap (HW-2). Purpose-built; see `docs/background/beacon-application.md`, Hardware stack |
| **9-pin breakout harness** (minimum setup) | Gives the bus a diagnostic connector without a vehicle | Terminated at both ends |
| **Bench power supply** | Powers both Beacons in place of a truck battery | Adjustable 12 and 24 V, at least 3 A, with an output switch: step 2a power-cycles the Beacon, and A5 dips the voltage for a cranking brownout |
| **Maintenance laptop** | Runs `j1939ctl` and collects evidence | Windows with the OpenSSH client for the LAP-1 check; Ethernet port and a USB cable for the Beacon's USB-B port |
| **Linux machine or VM** | can-utils, reading ext4 cards, building the release bundle | Needed for card-swap retrieval (the card is ext4) and for preparing the step 2a wheels |
| **microSD cards** | The logger's storage | Industrial grade, rated for continuous writes, formatted ext4 (PLT-5); 64 GB to start (HW-9). Keep a spare for the card-swap tests |
| **USB stick** | Carries the release wheels for the offline install check (step 2a B3, B4) | Any |
| **Known-good ELDs and diagnostic tools** (full rig) | Plugged into the tap's pass-through port to build the device library and run the SC-11 scenarios | Record make, model and firmware for each |
| **Status light** (only if the Beacon's LEDs are not controllable) | STS-1 | A USB indicator; decided in step 2a (E1) |
| **RTC module** (only if the Beacon has no real-time clock) | HW-7, PLT-3 | USB or I2C; decided in step 2a (C1 to C3) |

## Wiring

```
                 120 Ω                                                   120 Ω
   bus end  ──[term]──┬────────────── rig bus (CAN-H / CAN-L) ─────────┬──[term]──  bus end
                      │                         │                       │
                 rig ECUs                9-pin diagnostic          Beacon 2, channel 0
              (full rig only)               connector              (witness / stand-in,
                                                │                   termination OFF)
                                          short tap (Y)
                                         ╱             ╲
                              pass-through port     short leg (< 0.5 m)
                              (ELD / scan tool)          │
                                                   Beacon 1, channel 0
                                                   (logger, termination OFF)

   Bench supply ── Beacon 1 power, Beacon 2 power, and the bus ground (pin A)
   Laptop ── Ethernet or USB-B ── Beacon 1 (SSH, j1939ctl)
```

Rules:

- **Exactly two terminators,** at the two ends of the bus. Neither Beacon terminates: set `termination 0` on their channels where the controller supports it, and check that the tap has none. Each extra 120 Ω terminator lowers the bus resistance (60 Ω correct; 40 Ω with one extra, 30 Ω with both Beacons terminating) and distorts the signal.
- **One shared ground.** The supply's negative goes to pin A of the diagnostic connector and to both Beacons.
- **Short stubs.** Keep Beacon 2's stub short too; it is a node on the same bus.
- **Same bit rate everywhere.** The rig runs at 250 kbit/s unless a test says 500 kbit/s; set both Beacons to match.
- **Wi-Fi and Bluetooth off** on Beacon 1 (STS-20); the laptop connects by cable only.

## Software on the bench

| Where | What |
| --- | --- |
| Both Beacons | can-utils (`candump`, `cansend`, `cangen`, `canplayer`), `ip` (iproute2), systemd. Root access on both |
| Beacon 1 (from step 8) | The release bundle, installed by `install.sh` |
| Beacon 2 | The device stand-in and address-claim contender (`ecu_sim` in `bench/tools/`, test-script writers) |
| Laptop | `j1939ctl`, the repository, Python 3.9 or later |
| Linux machine | can-utils, Python, `pip` (to build wheels for the Beacon's architecture) |

## Safety

- Transmit tests (claims, requests, contests, flagged control PGNs) run **on the bench only**. Never on a vehicle before step 8 passes.
- Shorting CAN-H to CAN-L (to force errors in step 2a A6 and A7) is done **on the rig only**, briefly, with no vehicle connected.
- Power-cycle with the supply's output switch, not by pulling connectors live.

## Evidence and records

- Command output and photos go in `docs/test-evidence/`, named `<ID>_<date>.<ext>` (for example `PLT-1_2026-11-20.txt`).
- Inspection, demonstration and analysis items are signed in `bench/checklists.md`; one observer is enough (DC-28).
- Results go in `docs/verification.md` (Where: Beacon or backup platform; Result; Date; Evidence) and, for the Beacon open checks, in "Open items affecting requirements" in `docs/requirements.md`.
- Before each run, write down: the date, the people, both Beacons' serial numbers and software versions, the rig's ECUs, the supply voltage and the bit rate.

## Still open about the bench

These are answered by step 2a and recorded there: whether the Beacon's channels appear as SocketCAN interfaces, whether listen-only works, whether the controller can switch termination off, whether there is a real-time clock, whether an LED is controllable, where the card mounts and whether internal flash is writable. The tap cable's total stub length, including the vehicle's own connector stub, is an open item for HW-1.
