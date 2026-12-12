"""Controller input: data sources, line parsing, calibration and pose tracking.

Sources (all produce the same (time, dY, dZ) samples + button events):
    ProcessSource  - macOS: runs tools/hc06read/hc06read and reads its stdout
                     (macOS 26 steals /dev/cu.HC-06 for its Braille service)
    SerialSource   - Windows / Linux: reads the HC-06 COM port with pyserial
    KeyboardSource - no hardware: arrow keys fake the readings

Firmware line formats understood:
    "G,<dY>,<dZ>,<btn>"                      game mode (btn 0 none, 1 short, 2 long)
    "dX:-66 dY:23 dZ:64 | LR: RIGHT FB: -"   debug mode
    "[BTN] short" / "[BTN] long"             debug mode
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path

import config as C

_DEBUG_RE = re.compile(r"dY:\s*(-?\d+)\s+dZ:\s*(-?\d+)")


def parse_line(line: str) -> list:
    """Return a list of ("sample", dy, dz) / ("button", "short"|"long") / ("reset",)."""
    line = line.strip()
    out: list = []
    if line.startswith("G,"):
        parts = line.split(",")
        if len(parts) == 4:
            try:
                dy, dz, btn = int(parts[1]), int(parts[2]), int(parts[3])
            except ValueError:
                return out
            out.append(("sample", dy, dz))
            if btn == 1:
                out.append(("button", "short"))
            elif btn == 2:
                out.append(("button", "long"))
        return out
    m = _DEBUG_RE.search(line)
    if m:
        out.append(("sample", int(m.group(1)), int(m.group(2))))
    elif line == "[BTN] short":
        out.append(("button", "short"))
    elif line == "[BTN] long":
        out.append(("button", "long"))
    elif "Started" in line:
        out.append(("reset",))
    return out


# =================================================================== sources
class _ThreadedSource:
    """Base: a reader thread feeds parsed lines into thread-safe queues."""

    name = "?"
    fmt = "game"   # "game" / "debug" / "keyboard": which INPUT_PROFILES entry applies

    def __init__(self):
        self._lock = threading.Lock()
        self._samples: list = []
        self._events: list = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.status = "啟動中…"
        self.last_sample_t = 0.0
        self._rate_times: deque = deque(maxlen=64)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def restart(self) -> None:
        """Drop the current connection and reconnect now (no-op by default)."""

    def _feed_line(self, line: str) -> None:
        now = time.monotonic()
        stripped = line.strip()
        if stripped.startswith("G,"):
            self.fmt = "game"
        elif stripped.startswith("dX:"):
            self.fmt = "debug"
        for item in parse_line(line):
            with self._lock:
                if item[0] == "sample":
                    self._samples.append((now, item[1], item[2]))
                    self.last_sample_t = now
                    self._rate_times.append(now)
                else:
                    self._events.append(item[1] if item[0] == "button" else "reset")

    def poll(self) -> tuple[list, list]:
        """New samples [(t, dy, dz)] and events ["short"|"long"|"reset"] since last poll."""
        with self._lock:
            s, e = self._samples, self._events
            self._samples, self._events = [], []
        return s, e

    @property
    def rate_hz(self) -> float:
        with self._lock:
            ts = list(self._rate_times)
        if len(ts) < 2 or time.monotonic() - ts[-1] > 1.0:
            return 0.0
        return (len(ts) - 1) / (ts[-1] - ts[0])

    def _run(self) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


class ProcessSource(_ThreadedSource):
    """Runs a reader program (hc06read) and parses its stdout.

    Restarts it when it exits, and also when it connected but then went
    silent for STALL_RESTART_S (HC-06 switched off, link stuck).
    """

    name = "hc06read"

    def __init__(self, cmd: list[str]):
        super().__init__()
        self.cmd = cmd
        self._proc: subprocess.Popen | None = None
        self._restart = threading.Event()

    def restart(self) -> None:
        self.status = "重新連線中…"
        self._restart.set()
        if self._proc:
            threading.Thread(target=self._kill, args=(self._proc,), daemon=True).start()

    @staticmethod
    def _kill(proc: subprocess.Popen) -> None:
        if proc.poll() is None:
            proc.terminate()  # SIGTERM; hc06read releases the device on exit
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()   # stuck inside a connect attempt

    def _pump_stderr(self, proc: subprocess.Popen) -> None:
        for line in proc.stderr:
            line = line.strip()
            if line:
                self.status = line.replace("[hc06read] ", "")

    def _watchdog(self, proc: subprocess.Popen, started: float) -> None:
        while proc.poll() is None and not self._stop.is_set():
            time.sleep(0.5)
            last = self.last_sample_t
            if last > started and time.monotonic() - last > C.STALL_RESTART_S:
                self.status = "資料中斷，重新連線…"
                self._restart.set()
                self._kill(proc)
                return

    def _run(self) -> None:
        while not self._stop.is_set():
            self._restart.clear()
            try:
                proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, bufsize=1)
            except OSError as e:
                self.status = f"無法啟動 hc06read：{e}"
                self._stop.wait(3)
                continue
            self._proc = proc
            started = time.monotonic()
            threading.Thread(target=self._pump_stderr, args=(proc,), daemon=True).start()
            threading.Thread(target=self._watchdog, args=(proc, started), daemon=True).start()
            for line in proc.stdout:
                if self._stop.is_set():
                    break
                self._feed_line(line)
            proc.wait()
            if self._stop.is_set():
                break
            if self._restart.is_set():
                self._stop.wait(0.5)
            else:
                self.status = "連線中斷，3 秒後重試…"
                self._stop.wait(3)

    def stop(self) -> None:
        super().stop()
        if self._proc:
            self._kill(self._proc)


class SerialSource(_ThreadedSource):
    """Reads the HC-06 serial port (Windows COMx, Linux /dev/rfcomm0) with pyserial."""

    name = "serial"

    def __init__(self, port: str, baud: int = 9600):
        super().__init__()
        self.port, self.baud = port, baud
        self._restart = threading.Event()

    def restart(self) -> None:
        self.status = f"重新開啟 {self.port}…"
        self._restart.set()

    def _run(self) -> None:
        try:
            import serial  # pyserial
        except ImportError:
            self.status = "缺少 pyserial：pip install pyserial"
            return
        while not self._stop.is_set():
            self._restart.clear()
            try:
                with serial.Serial(self.port, self.baud, timeout=0.5) as ser:
                    self.status = f"已開啟 {self.port}"
                    buf = b""
                    got_data, last = False, time.monotonic()
                    while not self._stop.is_set() and not self._restart.is_set():
                        chunk = ser.read(ser.in_waiting or 1)
                        if chunk:
                            buf += chunk
                            got_data, last = True, time.monotonic()
                        while b"\n" in buf:
                            raw, buf = buf.split(b"\n", 1)
                            self._feed_line(raw.decode("ascii", "ignore"))
                        if got_data and time.monotonic() - last > C.STALL_RESTART_S:
                            self.status = f"資料中斷，重新開啟 {self.port}…"
                            break
                self._stop.wait(0.5)
            except Exception as e:  # port missing, unplugged, busy...
                self.status = f"{self.port} 連線失敗：{e}，3 秒後重試"
                self._stop.wait(3)


class KeyboardSource(_ThreadedSource):
    """Fake controller: ←/→ turn the sword, ↑ swing, hold ↓ to guard.

    Emits readings that match DEFAULT_CALIBRATION, so the rest of the
    pipeline (pose tracking, swing detection) is exactly the same.
    """

    name = "keyboard"
    fmt = "keyboard"
    TURN_SPEED = 160.0  # deg/s

    def __init__(self):
        super().__init__()
        self.angle = 90.0
        self.status = "鍵盤模式：←/→ 轉劍、↑ 揮劍、按住 ↓ 防禦"

    def start(self) -> None:
        pass

    def update_keys(self, dt: float, left: bool, right: bool, up: bool, down: bool) -> None:
        self.angle += (right - left) * self.TURN_SPEED * dt
        self.angle = max(0.0, min(180.0, self.angle))
        cal = DEFAULT_CALIBRATION
        dz = cal.dz0 + (self.angle - 90.0) / 90.0 * (cal.dz_right - cal.dz0 if self.angle >= 90
                                                      else cal.dz0 - cal.dz_left)
        dy = cal.dy_front if up else (cal.dy_back if down else cal.dy0)
        now = time.monotonic()
        with self._lock:
            self._samples.append((now, int(dy), int(round(dz))))
            self.last_sample_t = now
            self._rate_times.append(now)


# =================================================================== calibration
@dataclass
class Calibration:
    dy0: float      # neutral
    dz0: float
    dz_left: float  # fully left
    dz_right: float # fully right
    dy_front: float # swing pose
    dy_back: float  # guard pose

    def angle(self, dz: float) -> float:
        """dZ -> 0 (left) .. 90 (neutral) .. 180 (right), piecewise linear."""
        span_l = self.dz_left - self.dz0
        span_r = self.dz_right - self.dz0
        rel = dz - self.dz0
        # positive "side" = toward right
        if span_r != 0 and rel / span_r > 0:
            a = 90.0 + 90.0 * rel / span_r
        elif span_l != 0:
            a = 90.0 - 90.0 * rel / span_l
        else:
            a = 90.0
        return max(0.0, min(180.0, a))

    def forward(self, dy: float) -> float:
        """0 at neutral, 1 at the calibrated swing pose (can go past 1 or below 0)."""
        span = self.dy_front - self.dy0
        return (dy - self.dy0) / span if span else 0.0

    def back(self, dy: float) -> float:
        span = self.dy_back - self.dy0
        return (dy - self.dy0) / span if span else 0.0

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Calibration | None":
        try:
            return cls(**json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return None


# Signs follow settings/tilt.h: LEFT and FRONT are negative.
DEFAULT_CALIBRATION = Calibration(dy0=0, dz0=0, dz_left=-90, dz_right=90, dy_front=-90, dy_back=90)


# =================================================================== pose tracking
class PoseTracker:
    """Turns calibrated samples into sword angle, guard state and swing events."""

    def __init__(self, cal: Calibration, profile: dict | None = None):
        self.cal = cal
        self.profile = profile or C.INPUT_PROFILES["game"]
        self.angle: float | None = None        # smoothed, for display and guard
        self.raw_angle: float | None = None
        self.fwd = 0.0
        self.bwd = 0.0
        self.guarding = False
        self.guard_since = 0.0
        self.armed = False
        self.swings: list[float] = []          # swing angles not yet consumed
        self._hist: deque = deque()            # (t, raw_angle, fwd)

    def feed(self, t: float, dy: float, dz: float) -> None:
        cal = self.cal
        a = cal.angle(dz)
        self.raw_angle = a
        k = self.profile["angle_smooth"]
        self.angle = a if self.angle is None else self.angle + (a - self.angle) * k
        self.fwd, self.bwd = cal.forward(dy), cal.back(dy)

        self._hist.append((t, a, self.fwd))
        while self._hist and t - self._hist[0][0] > self.profile["swing_lookback_s"]:
            self._hist.popleft()

        # swing: neutral -> forward past ATTACK_ON
        if self.fwd < C.ATTACK_RESET:
            self.armed = True
        elif self.armed and self.fwd >= C.ATTACK_ON:
            self.armed = False
            pre = [h[1] for h in self._hist if h[2] < C.SWING_PRE_FRACTION]
            self.swings.append(sum(pre) / len(pre) if pre else self._hist[0][1])

        # guard: hysteresis on back tilt
        if not self.guarding and self.bwd >= C.GUARD_ON:
            self.guarding, self.guard_since = True, t
        elif self.guarding and self.bwd < C.GUARD_OFF:
            self.guarding = False

    def take_swing(self) -> float | None:
        if not self.swings:
            return None
        s = self.swings[-1]
        self.swings.clear()
        return s

    def guard_held_s(self, now: float) -> float:
        return now - self.guard_since if self.guarding else 0.0
