"""PiPlatform (DC-30): controller mode, bit-rate confirmation, light, watchdog, clock.

``ip`` is replaced by a fake runner that keeps the link's state, so these tests run on
any desktop; the real interface is checked on the bench (A1, A2, A8).
"""

from __future__ import annotations

import json
import os
import socket
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Optional

import pytest

from j1939logger.platform.interface import Platform
from j1939logger.platform.pi import PiPlatform
from j1939logger.types import PlatformError


class FakeIp:
    """Answers ``ip`` the way iproute2 does for one CAN interface."""

    def __init__(self, bitrate: Optional[int] = 250000, state: str = "ERROR-ACTIVE") -> None:
        self.bitrate = bitrate
        self.state = state
        self.listen_only = False
        self.up = True
        self.rx = 0
        self.rx_errors = 0
        self.bus_errors = 0
        self.calls: list[list[str]] = []
        self.fail_on: Optional[str] = None

    def __call__(self, argv: Sequence[str]) -> tuple[int, str, str]:
        args = [a for a in argv if a not in ("sudo", "-n")]
        assert args[0] == "ip"
        args = args[1:]
        self.calls.append(args)
        if self.fail_on and self.fail_on in args:
            return (2, "", "RTNETLINK answers: Operation not permitted")
        if "-json" in args:
            info: dict[str, Any] = {
                "state": self.state,
                "ctrlmode": ["LISTEN-ONLY"] if self.listen_only else [],
            }
            if self.bitrate is not None:
                info["bittiming"] = {"bitrate": self.bitrate}
            link = {
                "ifname": "can1",
                "flags": ["NOARP", "UP"] if self.up else ["NOARP"],
                "linkinfo": {"info_data": info, "info_xstats": {"bus_error": self.bus_errors}},
                "stats64": {"rx": {"packets": self.rx, "errors": self.rx_errors}},
            }
            return (0, json.dumps([link]), "")
        if args[-1] == "down":
            self.up = False
        elif args[-1] == "up":
            self.up = True
        elif "type" in args:
            self.bitrate = int(args[args.index("bitrate") + 1])
            self.listen_only = args[args.index("listen-only") + 1] == "on"
        return (0, "", "")


def _pi(tmp_path: Path, ip: FakeIp, **kw: Any) -> PiPlatform:
    kw.setdefault("led_dirs", ())
    kw.setdefault("rtc_device", tmp_path / "no-rtc")
    kw.setdefault("timesync_flag", tmp_path / "no-sync")
    kw.setdefault("sample_s", 0.0)
    kw.setdefault("min_frames", 10)
    return PiPlatform(interface="can1", root=tmp_path / "root", run=ip, **kw)


def _no_af_can(monkeypatch: pytest.MonkeyPatch) -> None:
    # Stop at the socket so the mode change is tested without a CAN interface.
    monkeypatch.delattr(socket, "AF_CAN", raising=False)


def test_SC_6_pi_platform_conforms_to_platform_protocol(tmp_path: Path) -> None:
    platform: Platform = _pi(tmp_path, FakeIp())
    assert isinstance(platform, Platform)


def test_NP_1_pi_open_listen_only_sets_controller_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ip = FakeIp()
    pi = _pi(tmp_path, ip)
    _no_af_can(monkeypatch)
    with pytest.raises(PlatformError):
        pi.open_can(listen_only=True)
    assert ip.listen_only and ip.up and ip.bitrate == 250000
    set_cmd = next(c for c in ip.calls if "type" in c)
    assert set_cmd[set_cmd.index("restart-ms") + 1] == "0"  # X41: no automatic bus-off recovery
    assert pi.mode_changes == 1


def test_NP_2_pi_normal_mode_turns_listen_only_off(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ip = FakeIp()
    ip.listen_only = True
    pi = _pi(tmp_path, ip)
    _no_af_can(monkeypatch)
    with pytest.raises(PlatformError):
        pi.open_can(listen_only=False)
    assert not ip.listen_only and ip.up


def test_NP_1_pi_mode_already_set_leaves_link_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ip = FakeIp()
    ip.listen_only = True
    pi = _pi(tmp_path, ip)
    _no_af_can(monkeypatch)
    with pytest.raises(PlatformError):
        pi.open_can(listen_only=True)
    assert pi.mode_changes == 0
    assert not any(c[-1] == "down" for c in ip.calls)


def test_NP_1_pi_mode_change_refused_raises_can_down(tmp_path: Path) -> None:
    ip = FakeIp()
    ip.fail_on = "type"
    pi = _pi(tmp_path, ip)
    with pytest.raises(PlatformError) as err:
        pi.open_can(listen_only=True)
    assert err.value.kind == "can_down"


def test_PLT_1_pi_missing_interface_raises_can_missing(tmp_path: Path) -> None:
    ip = FakeIp()
    ip.fail_on = "-json"
    pi = _pi(tmp_path, ip)
    with pytest.raises(PlatformError) as err:
        pi.open_can(listen_only=True)
    assert err.value.kind == "can_missing"


def test_SC_2_pi_bitrate_confirmed_after_clean_frames(tmp_path: Path) -> None:
    ip = FakeIp(bitrate=250000)
    pi = _pi(tmp_path, ip)
    assert pi.bitrate_check() is None  # first sample
    ip.rx += 5
    assert pi.bitrate_check() is None
    ip.rx += 5
    assert pi.bitrate_check() == 250000


def test_SC_2_pi_bitrate_errors_restart_the_count(tmp_path: Path) -> None:
    ip = FakeIp(bitrate=500000)
    pi = _pi(tmp_path, ip)
    pi.bitrate_check()
    ip.rx += 20
    ip.bus_errors += 1
    assert pi.bitrate_check() is None
    ip.rx += 10
    assert pi.bitrate_check() == 500000


@pytest.mark.parametrize(
    "bitrate,state", [(None, "ERROR-ACTIVE"), (125000, "ERROR-ACTIVE"), (250000, "ERROR-PASSIVE")]
)
def test_SC_2_pi_bitrate_not_confirmed(tmp_path: Path, bitrate: Optional[int], state: str) -> None:
    ip = FakeIp(bitrate=bitrate, state=state)
    pi = _pi(tmp_path, ip)
    for _ in range(3):
        ip.rx += 50
        assert pi.bitrate_check() is None


def test_SC_2_pi_bitrate_check_is_throttled(tmp_path: Path) -> None:
    ip = FakeIp()
    pi = _pi(tmp_path, ip, sample_s=60.0)
    pi.bitrate_check()
    ip.rx += 100
    assert pi.bitrate_check() is None
    assert sum(1 for c in ip.calls if "-json" in c) == 1


def test_STS_1_pi_light_patterns_drive_the_led(tmp_path: Path) -> None:
    led = tmp_path / "ACT"
    led.mkdir()
    pi = _pi(tmp_path, FakeIp(), led_dirs=(led,))
    pi.set_light("fast")
    assert (led / "trigger").read_text() == "timer"
    assert (led / "delay_on").read_text() == "100"
    pi.set_light("slow")
    assert (led / "delay_off").read_text() == "500"
    pi.set_light("steady")
    assert (led / "trigger").read_text() == "none"
    assert (led / "brightness").read_text() == "1"
    pi.set_light("off")
    assert (led / "brightness").read_text() == "0"
    assert pi.light_errors == 0


def test_STS_1_pi_light_failure_is_counted_not_raised(tmp_path: Path) -> None:
    pi = _pi(tmp_path, FakeIp(), led_dirs=())
    pi.set_light("fast")
    assert pi.light_errors == 1
    with pytest.raises(ValueError):
        pi.set_light("purple")


def test_STS_18_pi_watchdog_and_ready_notify_systemd(tmp_path: Path) -> None:
    path = os.path.join(tempfile.mkdtemp(prefix="sd"), "n.sock")  # AF_UNIX paths are short
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as srv:
        srv.bind(path)
        srv.settimeout(2)
        pi = _pi(tmp_path, FakeIp(), notify_socket=path)
        pi.on_wake()
        assert srv.recv(64) == b"READY=1"
        pi.on_wake()  # READY only once
        pi.watchdog_kick()
        assert srv.recv(64) == b"WATCHDOG=1"
    assert pi.watchdog_kicks == 1


def test_HW_7_pi_clock_valid_with_rtc_or_synchronized_clock(tmp_path: Path) -> None:
    flag = tmp_path / "synchronized"
    pi = _pi(tmp_path, FakeIp(), timesync_flag=flag)
    assert not pi.rtc_ok()
    assert pi.now().source == "elapsed" and pi.now().wall_utc is None
    flag.write_text("")
    assert pi.rtc_ok()
    reading = pi.now()
    assert reading.source == "rtc" and reading.valid and reading.wall_utc is not None


def test_LOG_22_pi_fault_does_nothing_on_hardware(tmp_path: Path) -> None:
    pi = _pi(tmp_path, FakeIp())
    for op in ("can_recv", "can_send", "card_write", "card_sync", "flash_write"):
        pi.fault(op)
    with pytest.raises(ValueError):
        pi.fault("reboot")


def test_DC_30_main_selects_pi_platform(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import j1939logger.main as main_mod

    made: list[str] = []

    class Stop(Exception):
        pass

    def fake_pi(**kw: Any) -> Any:
        made.append(kw["interface"])
        raise Stop

    monkeypatch.setattr(main_mod, "PiPlatform", fake_pi)
    with pytest.raises(Stop):
        main_mod.main(["--platform", "pi", "--interface", "can1", "--root", os.fspath(tmp_path)])
    assert made == ["can1"]
