# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read-only EVCC input. No control commands, HTTP redirects, proxies or raw logging."""
import hashlib
import http.client
import json
import math
import socket
import re
import threading
import time
from pathlib import Path

VERSIONS = ("0.320.0", "0.321.0")
METER_PATH = "/api/config/devices/meter"
DIRTY_PATH = "/api/config/dirty"
STATE_PATH = "/api/state"
SOLARFLOW_MODES = frozenset(("normal", "holddischarge", "charge", "discharge"))
CONFIG_LIFETIME = 60.0
# Internal only. The wire parser rejects these values as EVCC modes.
WAIT_CYCLE = "wait_cycle"
FROZEN = "cycle_stale"
MODES = ("normal", "hold", "holddischarge", "holdcharge", "charge", "discharge")
MAX_AGE = 5.0
STABLE = 6.0
LIMIT = 512 * 1024


class Invalid(Exception):
    """Fixed diagnostic codes only."""


def require(condition, reason):
    if not condition:
        raise Invalid(reason)


def unique(items):
    result = dict(items)
    require(len(items) == len(result), "DUPLICATE")
    return result


def decode(raw):
    def invalid(_):
        raise Invalid("FORMAT")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid)


def unwrap(data, kind):
    if isinstance(data, dict) and "result" in data:
        require(set(data) == {"result"}, "AMBIGUOUS")
        data = data["result"]
    require(type(data) is kind, "FORMAT")
    return data


def _end_request(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def local_get(path, key=""):
    require(path in (STATE_PATH, METER_PATH, DIRTY_PATH), "PATH")
    require(not key or re.fullmatch(r"evcc_[a-zA-Z0-9]{30}", key), "AUTH")
    headers = {"Cache-Control": "no-cache", "Accept": "application/json"}
    if key and path != STATE_PATH:
        headers["Authorization"] = "Bearer " + key
    conn = http.client.HTTPConnection("127.0.0.1", 7070, timeout=1.0)
    timer = None
    try:
        conn.connect()
        # Socket inactivity alone does not bound a slow, trickling response.
        timer = threading.Timer(1.0, _end_request, (conn.sock,))
        timer.daemon = True
        timer.start()
        conn.request("GET", path, headers=headers)
        r = conn.getresponse()
        require(r.status not in (401, 403), "AUTH")
        require(r.status == 200 and not r.getheader("Location"), "HTTP")
        require(r.getheader("Age", "0") == "0" and not r.getheader("Content-Encoding"), "CACHE")
        require(r.length is None or 0 <= r.length <= LIMIT, "SIZE")
        expected = r.length
        raw = r.read(LIMIT + 1)
        require(len(raw) <= LIMIT and (expected is None or expected == len(raw)), "SIZE")
        return decode(raw)
    finally:
        if timer is not None:
            timer.cancel()
        conn.close()


def identity(cfg):
    sn, ip = cfg.get("DEVICE_ID"), cfg.get("ZENDURE_LOCAL_IP")
    require(type(sn) is str and sn.strip() and type(ip) is str and ip.strip(), "CONFIG")
    return sn, ip


def classify(state, meters, target):
    live = unwrap(state, dict)
    version = live.get("version")
    require(version in VERSIONS, "VERSION")
    mode = live.get("batteryMode")
    require(mode in MODES, "MODE")
    if version == "0.321.0":
        require(mode != "hold", "MODE")
        # A pending externally requested mode can precede the applied mode.
        external = live.get("batteryModeExternal", "unknown")
        require(external in ("unknown", "normal", "holddischarge", "holdcharge",
                             "charge", "discharge"), "EXTERNAL_MODE")
        if mode == "normal":
            require(external in ("unknown", "normal"), "EXTERNAL_PENDING")
    battery = live.get("battery")
    require(type(battery) is dict and type(battery.get("devices")) is list, "BATTERY")
    devices = battery["devices"]
    require(0 < len(devices) <= 64 and all(type(d) is dict for d in devices), "DEVICES")
    configs = unwrap(meters, list)
    require(0 < len(configs) <= 256 and all(type(d) is dict for d in configs), "METERS")
    matches = []
    sn, ip = target
    for meter in configs:
        data = meter.get("config") or {}
        require(type(data) is dict, "CONFIG")
        if data.get("serial") == sn or data.get("host") == ip:
            require(data.get("serial") == sn and data.get("host") == ip, "IDENTITY")
            require(meter.get("type") == "template" and
                    data.get("template") == "zendure-solarflow-battery", "ADAPTER")
            matches.append(meter)
    require(len(matches) == 1, "BINDING")
    meter = matches[0]
    name = meter.get("name")
    require(type(name) is str and name.strip() and
            sum(d.get("name") == name for d in configs) == 1, "NAME")
    selected = [d for d in devices if d.get("name") == name]
    require(len(selected) == 1 and selected[0].get("controllable") is True, "CONTROL")
    device = selected[0]
    if version == "0.321.0":
        mid = meter.get("id")
        require(type(mid) is int and mid > 0 and name == f"db:{mid}"
                and type(device.get("id")) is int and device["id"] == mid
                and all(sum(d.get("id") == mid for d in rows) == 1 for rows in (devices, configs)),
                "ID")
        modes = device.get("modes")
        require(type(modes) is list and len(modes) == len(SOLARFLOW_MODES)
                and all(type(m) is str for m in modes) and set(modes) == SOLARFLOW_MODES,
                "CAPABILITIES")
        require(type(device.get("power")) in (float, int) and math.isfinite(device["power"]), "POWER")
    if "id" in device:
        require(type(device["id"]) is int and type(meter.get("id")) is int
                and device["id"] == meter["id"], "ID")
    require(type(device.get("soc")) in (float, int) and 0 <= device["soc"] <= 100, "SOC")
    token = hashlib.sha256(json.dumps([version, sn, ip, name, meter.get("id")]).encode()).hexdigest()
    return mode, token


def _check_config(key):
    dirty = local_get(DIRTY_PATH, key)
    require(unwrap(dirty, bool) is False, "CONFIG_DIRTY")


def _read_binding(target, key):
    # The protected inventory can include other devices. Retain only the
    # matched record and only the four fields needed for revalidation.
    configs = local_get(METER_PATH, key)
    _check_config(key)
    live = unwrap(local_get(STATE_PATH), dict)
    # 0.320 is retained only for historical parser fixtures. Runtime
    # requires the reviewed device-ID, profile and site-cycle contract.
    require(live.get("version") == "0.321.0", "VERSION")
    mode, token = classify(live, configs, target)
    meter = next(d for d in unwrap(configs, list)
                 if (d.get("config") or {}).get("serial") == target[0])
    slim = {k: meter.get(k) for k in ("name", "type", "id")}
    slim["config"] = {k: meter["config"][k] for k in ("serial", "host", "template")}
    return live, mode, token, slim


def sample(target, key):
    _, mode, token, _ = _read_binding(target, key)
    return mode, token


class Reader:
    """Single worker. Poll public state without a credential. Recheck configuration
    on a new handover, signal loss and at bounded intervals. No permit from a cache alone.
    """
    def __init__(self, target, key):
        self.target, self._key = target, key
        self.reset()

    def reset(self):
        self.last = self.inventory = self.checked = self.previous = None
        self.grid = self.progress = self.interval = self.wait_since = None

    def poll(self):
        start = time.monotonic()
        if self.last is not None and not 0 < start - self.last <= MAX_AGE:
            self.reset()
        verify = self.inventory is None or start - self.checked >= CONFIG_LIFETIME
        if not verify:
            live = unwrap(local_get(STATE_PATH), dict)
            require(live.get("version") == "0.321.0", "VERSION")
            mode, token = classify(live, [self.inventory], self.target)
            verify = self.previous != "normal" and mode == "normal"
        if verify:
            live, mode, token, self.inventory = _read_binding(self.target, self._key)
            self.checked = start
        # A fresh HTTP response may repeat a frozen site state. An unchanged grid
        # reading is inconclusive, never evidence of a new EVCC control cycle.
        if live["version"] == "0.321.0":
            interval = live.get("interval")
            require(type(interval) in (float, int) and 1 <= interval <= 60, "INTERVAL")
            grid = live.get("grid")
            require(type(grid) is dict and live.get("gridConfigured") is True
                    and type(grid.get("power")) in (int, float)
                    and math.isfinite(grid["power"]), "GRID")
            fingerprint = tuple(grid.get(k) for k in ("power","energy","returnEnergy"))
            require(all(x is None or (type(x) in (int,float) and math.isfinite(x))
                        for x in fingerprint), "GRID")
            if self.interval is not None and self.interval != interval:
                raise Invalid("INTERVAL_CHANGED")
            self.interval = interval
            if self.grid is not None and self.grid != fingerprint:
                self.progress = start
            self.grid = fingerprint
            if mode != "normal":
                self.progress = self.wait_since = None
            elif self.progress is None:
                if self.wait_since is None:
                    self.wait_since = start
                self.previous, self.last = mode, start
                # A valid bound reply while waiting is not a normal sample.
                # Preserve the binding for the gate to check, even while waiting.
                pending = start - self.wait_since <= interval * 2 + MAX_AGE
                return (WAIT_CYCLE if pending else FROZEN), token
            elif start - self.progress > interval * 2 + MAX_AGE:
                self.previous, self.last = mode, start
                return FROZEN, token
            else:
                self.wait_since = None
        self.previous, self.last = mode, start
        return mode, token


class Interlock:
    """One generation per interruption. A bypassed or missed cycle cannot reuse a permit."""
    def __init__(self, target, key="", *, pin=None):
        self.target, self._key, self.pin = target, key, pin
        self.lock = threading.Lock()
        self.stopped = threading.Event()
        self.worker = threading.Thread(target=self._run, name="zec-evcc", daemon=True)
        self.reason = "START"
        self.last = self.first = self.released = None
        self.count = self.generation = 0
        self._sample_time = None
        self._witnessed_hold = False

    def start(self):
        self.worker.start()

    def close(self):
        self.stopped.set()
        self.worker.join(timeout=2.5)

    def _run(self):
        reader = Reader(self.target, self._key)
        while not self.stopped.is_set():
            start = time.monotonic()
            try:
                mode, token = reader.poll()
                if time.monotonic() - start > 2:
                    raise Invalid("STALE")
                self.observe(mode, token, start)
            except Exception as exc:
                reason = str(exc) if isinstance(exc, Invalid) else "API"
                self.reject(reason)
                reader.reset()
                if reason == "AUTH":
                    return  # require explicit re-pairing, never loop on denied access
            self.stopped.wait(2.0)

    def _block(self, reason):
        self._witnessed_hold = False
        self._sample_time = None
        if self.reason != reason or self.last is not None:
            self.generation += 1
        self.reason = reason
        self.first = self.last = self.released = None
        self.count = 0

    def reject(self, reason):
        with self.lock:
            self._block(reason)

    def observe(self, mode, token, start):
        with self.lock:
            now = time.monotonic()
            if token != self.pin or not token:
                self._block("BINDING")
                return
            if (not 0 <= now - start <= 2 or
                    (self._sample_time is not None and start <= self._sample_time)):
                self._block("STALE")
                return
            if self._sample_time is not None and start - self._sample_time > MAX_AGE:
                self._block("STALE")
            if mode in ("hold", "holddischarge"):
                self._block(mode.upper())
                self._witnessed_hold = True
            elif mode == WAIT_CYCLE:
                # A poll awaiting the first grid progression is still a veto.
                # A stalled sequence after stabilization has begun is a break.
                carry = self._witnessed_hold and self.reason in ("HOLD", "HOLDDISCHARGE", "WAIT_CYCLE")
                self._block("WAIT_CYCLE")
                self._witnessed_hold = carry
            elif mode == "normal":
                if self.last is None:
                    carry = self._witnessed_hold
                    self._block("STABILIZING")
                    self._witnessed_hold = carry
                    self.first = start
                self.count += 1
                self.last = start
                if self.count >= 3 and start - self.first >= STABLE and self.released is None:
                    self.released = now
                    self.reason = "READBACK"
            else:
                self._block(mode.upper() if mode in MODES or mode == FROZEN else "MODE")
            self._sample_time = start

    def status(self, cfg):
        with self.lock:
            if self.target != (cfg.get("DEVICE_ID"), cfg.get("ZENDURE_LOCAL_IP")):
                self._block("IDENTITY")
            if self._sample_time is not None and not 0 <= time.monotonic() - self._sample_time <= MAX_AGE:
                self._block("STALE")
            if self.stopped.is_set():
                self._block("STOPPED")
            return self.reason, self.generation, self.released

    def confirm(self, generation):
        with self.lock:
            if generation != self.generation or self.reason != "READBACK":
                return False
            if (self.stopped.is_set() or self.last is None
                    or not 0 <= time.monotonic() - self.last <= MAX_AGE):
                self._block("STALE")
                return False
            self.reason = "NORMAL"
            witnessed = self._witnessed_hold
            self._witnessed_hold = False
            return witnessed

    def permits(self, cfg, generation):
        reason, current, _ = self.status(cfg)
        return reason == "NORMAL" and generation == current


def private_file(path):
    import os
    import stat
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1
                and 0 < info.st_size <= 1024, "PERMISSIONS")
        return f.read(1025).decode("ascii").strip()


def credential(home):
    key = private_file(home / ".zec-evcc-key")
    require(key is None or re.fullmatch(r"evcc_[a-zA-Z0-9]{30}", key), "AUTH")
    return key or ""


class Blocked(Interlock):
    """Retain diagnostics and STOP/HOLD when a configured binding is unreadable."""
    def __init__(self, cfg):
        super().__init__((cfg.get("DEVICE_ID"), cfg.get("ZENDURE_LOCAL_IP")))
        self.reject("BINDING_ERROR")

    def start(self):
        pass

    def close(self):
        self.stopped.set()


def configured(cfg, home):
    try:
        return _load_configured(cfg, home)
    except (OSError, Invalid, ValueError):
        return Blocked(cfg)


def _load_configured(cfg, home):
    pin = private_file(home / ".zec-evcc-binding")
    if pin is None or pin == "OFF":
        return None
    require(re.fullmatch("[a-f0-9]{64}", pin), "BINDING")
    return Interlock(identity(cfg), credential(home), pin=pin)


def save_pin(home, pin):
    import os
    import tempfile
    fd, tmp = tempfile.mkstemp(dir=home, prefix=".zec-pair-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(pin.encode("ascii"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, home / ".zec-evcc-binding")
        parent = os.open(home, os.O_DIRECTORY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


def diagnostic():
    """Local only. No raw replies, persistent key or control action."""
    import getpass
    import sys
    import warnings
    require(sys.argv[1:] in ([], ["--key"]), "ARGS")
    print("ZEC · Nur Anzeige. Keine Steuerung und keine Speicherung.")
    cfg = decode(Path("/opt/zendure-controller/config.json").read_bytes())
    target = identity(cfg)
    try:
        live = unwrap(local_get(STATE_PATH), dict)
        version = live.get("version")
        mode = live.get("batteryMode")
        print("EVCC", version if type(version) is str and re.fullmatch(r"[0-9.]{1,24}", version) else "?",
              "Modus", mode if mode in MODES else "unbekannt")
        require(version in VERSIONS, "VERSION")
        devices = unwrap(live.get("battery"), dict).get("devices")
        require(type(devices) is list and all(type(d) is dict for d in devices), "DEVICES")
        controlled = [d for d in devices if d.get("controllable") is True]
        print("Speicher", len(devices), "steuerbar", len(controlled),
              "mit numerischer ID", sum(type(d.get("id")) is int for d in controlled))
        print("EVCC-Netzmessung", live.get("gridConfigured") is True,
              "Zyklus s", live.get("interval") if type(live.get("interval")) in (float,int) else "?")
        print("Steuerprofile", [sorted(m for m in d.get("modes", []) if m in MODES)
              for d in controlled if type(d.get("modes")) is list])
        key = ""
        if "--key" in sys.argv:
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                key = getpass.getpass("Vorhandener EVCC-API-Key (verdeckt, leer = überspringen) ").strip()
        mode, _ = sample(target, key)
        print("Gerätezuordnung geprüft · EVCC-Modus", mode)
    except Exception as exc:
        reason = str(exc) if isinstance(exc, Invalid) else "API"
        print("Gerätezuordnung offen ·", reason)
        if reason == "AUTH":
            print("Die Konfiguration ist geschützt. Der globale Modus allein belegt keine Zuordnung.")
    conn = http.client.HTTPConnection("127.0.0.1", 8080, timeout=6)
    try:
        conn.request("GET", "/status")
        r = conn.getresponse()
        require(r.status == 200, "ZEC")
        row = unwrap(decode(r.read(2*LIMIT)), dict)
        print("ZEC 18.4.9", row.get("controller_build_id") == "v18.4.9-20261221",
              "STOP/HOLD", row.get("current_mode") == "STOP_HOLD",
              "HTTP", row.get("command_transport") == "HTTP")
        for k in ("zendure_command_smart_mode", "zendure_grid_off_mode",
                  "zendure_command_output_limit_w", "zendure_command_input_limit_w",
                  "zendure_system_signed_power"):
            value = row.get(k)
            print(k, value if type(value) in (float, int) and math.isfinite(value) else "?")
        print("SmartMode-Vorprüfung gescheitert",row.get("http_command_status")=="PRECHECK_FAILED_SMART_MODE")
        print("Offener Schreibvorgang", bool(row["command_unresolved_write"])
              if "command_unresolved_write" in row else "?")
        if (row.get("controller_build_id") == "v18.4.9-20261221"
                and row.get("zendure_command_smart_mode") == 0 and row.get("zendure_grid_off_mode") == 2):
            print("18.4.9 blockiert die SmartMode-Aktivierung bei gridOffMode 2.")
    finally:
        conn.close()
    print("Einzelmessung · keine Betriebsfreigabe.")


if __name__ == "__main__":
    try:
        diagnostic()
    except Exception as exc:
        print("Lokale Prüfung unvollständig", type(exc).__name__)
        raise SystemExit(1) from None
