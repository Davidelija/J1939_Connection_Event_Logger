"""Raspberry Pi platform: the bench logger on a real SocketCAN interface (DC-30).

``PiPlatform`` is the backup-platform implementation named in
docs/porting.md (decision X21), used as the logger on the bench from
DC-30: a Raspberry Pi 4 with a USB-CAN adapter that has a mainline SocketCAN
driver (PEAK PCAN-USB on the bench). It reuses ``DesktopPlatform`` for the raw
socket, the paths and the host clocks, and changes what ``vcan0`` cannot do:

* ``open_can(listen_only)`` sets the controller mode with ``ip link``
  (down, ``type can bitrate <rate> listen-only on|off restart-ms 0``, up)
  before opening the socket, so listen-only is applied by the CAN
  controller, not only recorded (NP-1, NP-2, PLT-2). ``capture`` changes mode
  by closing and reopening the socket (DC-6), so the link is only toggled
  while no socket is open. ``restart-ms 0`` keeps the controller from
  recovering from bus-off by itself (X41). Changing the mode needs root;
  without it (or if ``ip`` fails) ``open_can`` raises ``PlatformError("can_down")``
  and ``capture`` retries with backoff.
* ``bitrate_check()`` confirms the interface's configured bit rate from clean
  received frames: the bit rate is 250000 or 500000, the controller is
  error-active, at least ``min_frames`` frames arrived since the first sample
  and no receive or bus error was counted in between. It samples ``ip -details
  -statistics -json`` at most every ``sample_s`` seconds and never blocks.
  The bit rate is set by the operator (or the service's ExecStartPre); it is
  not searched for (DC-30, known limitation).
* ``set_light`` drives the board's activity LED through sysfs (STS-1).
  A failed write is counted, never raised (status failures never crash the
  logger, CLAUDE.md rule 14).
* ``watchdog_kick`` and the first ``on_wake`` notify systemd through
  ``NOTIFY_SOCKET`` (``WATCHDOG=1``, ``READY=1``) when the service sets it
  (STS-18).
* ``rtc_ok()`` is True when the board has a real-time clock (``/dev/rtc0``) or
  systemd-timesyncd reports the system clock synchronized. The Pi 4 has no RTC
  of its own, so on the bench a synchronized clock stands in for one and is
  reported with source ``rtc`` (DC-30, recorded gap for HW-7, PLT-3 and A7).
* ``fault(op)`` does nothing (no fault plan on hardware).
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Optional

from j1939logger.platform.desktop import DesktopPlatform
from j1939logger.platform.interface import FAULT_OPS, LIGHT_PATTERNS
from j1939logger.types import PlatformError

__all__ = ["PiPlatform", "Runner", "DEFAULT_ROOT", "LED_DIRS", "BLINK_MS"]

# run(argv) -> (returncode, stdout, stderr); injected by tests.
Runner = Callable[[Sequence[str]], tuple[int, str, str]]

DEFAULT_ROOT = Path("/var/lib/j1939logger")
LED_DIRS = (Path("/sys/class/leds/ACT"), Path("/sys/class/leds/led0"))
RTC_DEVICE = Path("/dev/rtc0")
TIMESYNC_FLAG = Path("/run/systemd/timesync/synchronized")
BITRATES = (250000, 500000)
# set_light patterns as (delay_on_ms, delay_off_ms) for the sysfs timer trigger.
BLINK_MS = {"slow": (500, 500), "fast": (100, 100)}


def _run(argv: Sequence[str]) -> tuple[int, str, str]:
    try:
        done = subprocess.run(list(argv), capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return (127, "", str(exc))
    return (done.returncode, done.stdout, done.stderr)


class PiPlatform(DesktopPlatform):
    """The Raspberry Pi implementation of ``Platform`` (DC-30)."""

    def __init__(
        self,
        *,
        interface: str = "can1",
        bitrate: int = 250000,
        root: Optional[Path] = None,
        run: Optional[Runner] = None,
        led_dirs: Sequence[Path] = LED_DIRS,
        rtc_device: Path = RTC_DEVICE,
        timesync_flag: Path = TIMESYNC_FLAG,
        min_frames: int = 10,
        sample_s: float = 0.5,
        notify_socket: Optional[str] = None,
    ) -> None:
        super().__init__(interface=interface, bitrate=bitrate, root=root or DEFAULT_ROOT)
        self._run: Runner = run or _run
        self._led = next((d for d in led_dirs if d.is_dir()), None)
        self._rtc_device = rtc_device
        self._timesync_flag = timesync_flag
        self._min_frames = int(min_frames)
        self._sample_s = float(sample_s)
        self._notify = (
            notify_socket if notify_socket is not None else os.environ.get("NOTIFY_SOCKET")
        )
        self._first_sample: Optional[tuple[int, int]] = None  # (rx frames, errors)
        self._last_sample_mono: Optional[float] = None
        self._ready_sent = False
        self.light_errors = 0  # failed LED writes (for status and tests)
        self.mode_changes = 0  # ip link mode changes applied (for tests)

    # -- CAN --------------------------------------------------------------

    def _ip(self, *args: str) -> tuple[int, str, str]:
        argv = ["ip", *args]
        if hasattr(os, "geteuid") and os.geteuid() != 0:
            argv = ["sudo", "-n", *argv]
        return self._run(argv)

    def _link(self) -> Optional[dict[str, Any]]:
        code, out, _ = self._ip(
            "-details", "-statistics", "-json", "link", "show", "dev", self._interface
        )
        if code != 0:
            return None
        try:
            data = json.loads(out)
        except ValueError:
            return None
        if isinstance(data, list) and data and isinstance(data[0], dict):
            return data[0]
        return None

    @staticmethod
    def _can_info(link: dict[str, Any]) -> dict[str, Any]:
        info = link.get("linkinfo", {}).get("info_data", {})
        return info if isinstance(info, dict) else {}

    def open_can(self, listen_only: bool) -> socket.socket:
        link = self._link()
        if link is None:
            raise PlatformError("can_missing", f"{self._interface}: not found by ip link")
        info = self._can_info(link)
        rate = info.get("bittiming", {}).get("bitrate") or self._bitrate
        ctrl = info.get("ctrlmode", [])
        is_listen = isinstance(ctrl, list) and "LISTEN-ONLY" in ctrl
        is_up = "UP" in link.get("flags", [])
        if is_listen != listen_only or not is_up:
            mode = "on" if listen_only else "off"
            steps = (
                ("link", "set", "dev", self._interface, "down"),
                ("link", "set", "dev", self._interface, "type", "can", "bitrate", str(rate),
                 "listen-only", mode, "restart-ms", "0"),
                ("link", "set", "dev", self._interface, "up"),
            )  # fmt: skip
            for step in steps:
                code, _, err = self._ip(*step)
                if code != 0:
                    raise PlatformError(
                        "can_down", f"{self._interface}: ip {' '.join(step)}: {err.strip()}"
                    )
            self.mode_changes += 1
            self._first_sample = None  # counters may restart with the link
        sock = super().open_can(listen_only)
        self.listen_only = listen_only
        return sock

    def bitrate_check(self) -> Optional[int]:
        mono = self._clock.mono()
        if self._last_sample_mono is not None and mono - self._last_sample_mono < self._sample_s:
            return None
        self._last_sample_mono = mono
        link = self._link()
        if link is None:
            return None
        info = self._can_info(link)
        rate = info.get("bittiming", {}).get("bitrate")
        if rate not in BITRATES or info.get("state") != "ERROR-ACTIVE":
            self._first_sample = None
            return None
        rx = link.get("stats64", {}).get("rx", {})
        xstats = link.get("linkinfo", {}).get("info_xstats", {})
        frames = int(rx.get("packets", 0))
        errors = int(rx.get("errors", 0)) + int(xstats.get("bus_error", 0))
        if self._first_sample is None:
            self._first_sample = (frames, errors)
            return None
        first_frames, first_errors = self._first_sample
        if errors != first_errors:
            self._first_sample = (frames, errors)  # not clean: start counting again
            return None
        if frames - first_frames >= self._min_frames:
            return int(rate)
        return None

    # -- status light, watchdog, clock -------------------------------------

    def _led_write(self, name: str, value: str) -> None:
        if self._led is None:
            raise OSError("no LED found")
        (self._led / name).write_text(value, encoding="ascii")

    def set_light(self, pattern: str) -> None:
        super().set_light(pattern)  # validates and records the pattern
        try:
            if pattern in BLINK_MS:
                on_ms, off_ms = BLINK_MS[pattern]
                self._led_write("trigger", "timer")
                self._led_write("delay_on", str(on_ms))
                self._led_write("delay_off", str(off_ms))
            else:
                self._led_write("trigger", "none")
                self._led_write("brightness", "1" if pattern == "steady" else "0")
        except OSError:
            self.light_errors += 1  # never raised (rule 14)

    def _sd_notify(self, message: str) -> None:
        if not self._notify:
            return
        addr = "\0" + self._notify[1:] if self._notify.startswith("@") else self._notify
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
                s.connect(addr)
                s.sendall(message.encode("ascii"))
        except OSError:
            pass  # a missed notification is caught by the systemd watchdog itself

    def watchdog_kick(self) -> None:
        super().watchdog_kick()
        self._sd_notify("WATCHDOG=1")

    def on_wake(self) -> tuple[float, float]:
        times = super().on_wake()
        if not self._ready_sent:
            self._ready_sent = True
            self._sd_notify("READY=1")
        return times

    def rtc_ok(self) -> bool:
        return self._rtc_device.exists() or self._timesync_flag.exists()

    def fault(self, op: str) -> None:
        if op not in FAULT_OPS:
            raise ValueError(f"operation must be one of {FAULT_OPS}: {op!r}")


assert set(BLINK_MS) | {"steady", "off"} == set(LIGHT_PATTERNS)
