# SPDX-License-Identifier: AGPL-3.0-or-later
"""One explicitly selected local zenSDK writer. No network retries or redirects."""
import http.client
import ipaddress
import json
import os
from pathlib import Path
import stat
import time

SELECTOR = ".zec-command-channel.json"
MODES = {"Input mode": 1, "Output mode": 2}
LIMITS = {"input_limit": "inputLimit", "output_limit": "outputLimit"}


class ReportRejected(ValueError):
    """Only predefined codes cross the diagnostic boundary."""


def precheck_reason(exc):
    if isinstance(exc, ReportRejected):
        return str(exc).upper().replace(" ", "_")
    if isinstance(exc, (KeyError, TypeError, json.JSONDecodeError)):
        return "REPORT_FORMAT"
    if isinstance(exc, OSError):
        return "REPORT_UNREACHABLE"
    return "INVALID_REPORT"


def check(condition, reason):
    if not condition:
        raise ReportRejected(reason)


def binding(cfg):
    ip = ipaddress.IPv4Address(cfg["ZENDURE_LOCAL_IP"])
    check(any(ip in ipaddress.ip_network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"))
          and ip.packed[-1] not in (0, 255), "private Geräte-IP erforderlich")
    check(cfg["ZENDURE_LOCAL_API_ENABLED"] is True and cfg["ZENDURE_LOCAL_API_USE_FOR_TELEMETRY"] is True
          and isinstance(cfg["DEVICE_ID"], str) and cfg["DEVICE_ID"].strip(), "lokale API und Telemetrie erforderlich")
    return dict(channel="HTTP", sn=cfg["DEVICE_ID"], ip=str(ip), broker=str(cfg["MQTT_BROKER"]),
                port=int(cfg.get("MQTT_PORT", 1883)))


def selected(cfg, home):
    path = Path(home)/SELECTOR
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.getuid()
          and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= 1024, "ungültige Kanaldatei")
    expected = binding(cfg)
    check(json.loads(path.read_bytes()) == expected, "HTTP-Bindung geändert")
    return LocalWriter(expected)


def _unique(items):
    result = dict(items)
    check(len(result) == len(items), "duplicate key")
    return result


def command_stamp(row, sn):
    """Validate original JSON types before admitting fields to the command timeline."""
    check(row["sn"] == sn and row["product"] == "solarFlow2400AC+", "device identity")
    ts, mid = row["timestamp"], row["messageId"]
    check(type(ts) is int and type(mid) is int and mid >= 0, "report format")
    p = row["properties"]
    for key in ("smartMode","dataReady","gridState","faultLevel","is_error","acMode",
                "inputLimit","outputLimit","outputHomePower","gridInputPower","electricLevel"):
        check(type(p[key]) is int, "invalid field")
    check(p["dataReady"] == 1, "data not ready")
    check(p["smartMode"] in (0,1), "smart mode")
    check(p["acMode"] in (1, 2), "ac mode")
    check(0 <= p["electricLevel"] <= 100, "invalid soc")
    check(0 <= p["inputLimit"] <= 2400 and 0 <= p["outputLimit"] <= 2400, "invalid limit")
    check(min(p["outputHomePower"], p["gridInputPower"]) >= 0, "invalid power")
    for key in ("inverseMaxPower", "chargeMaxLimit"):
        if key in p:
            check(type(p[key]) is int and p[key] >= 0, "invalid cap")
    neutral = p["faultLevel"] == 0 and zero_observation(p)
    return ts, mid, neutral


def zero_observation(p):
    # An observation of zero power is not an authorization to change SmartMode.
    return (p["gridState"] == 1 and p["is_error"] == 0 and
            all(type(p.get(k)) is int and p[k] == 0 for k in (
                "inputLimit", "outputLimit", "outputHomePower", "gridInputPower",
                "gridOffPower", "outputPackPower", "packInputPower")))


def device_issue(p):
    """Call only after command_stamp validated the original JSON types."""
    if p["gridState"] != 1 or p["is_error"] != 0:
        return "DEVICE_FAULT"
    if p["faultLevel"] == 2:
        if (zero_observation(p) and type(p.get("gridOffMode")) is int
                and p["gridOffMode"] in (0, 2)):
            return "FAULT_2_IDLE"
        return "DEVICE_FAULT"
    return "DEVICE_FAULT" if p["faultLevel"] else ""


def active_register(p):
    """Identify a coherent on-grid limit. This is not proof of ownership."""
    off = p.get("gridOffMode")
    if (device_issue(p) or p["smartMode"] != 1 or type(off) is not int or off not in (0, 2)
            or type(p.get("gridOffPower")) is not int or p["gridOffPower"] != 0):
        return None
    if p["acMode"] == 1 and p["inputLimit"] and not (p["outputLimit"] or p["outputHomePower"]):
        return ("input_limit", p["inputLimit"], off)
    if p["acMode"] == 2 and p["outputLimit"] and not (p["inputLimit"] or p["gridInputPower"]):
        return ("output_limit", p["outputLimit"], off)
    return None


class LocalWriter:
    def __init__(self, identity):
        self.identity = identity
        self.stop_pending = False
        self.withdrawal = None
        self.owned_limit = None
        # Only a stop may use this volatile record, never another power request.
        self.unconfirmed_limit = None
        self._prepared_limit = None
        self.last_worker_start = self.last_worker_end = None
        self.last = self.candidate = self.last_direct_end = None

    def request(self, payload=None):
        conn = http.client.HTTPConnection(self.identity["ip"], 80, timeout=0.8)
        try:
            if payload is None:
                conn.request("GET", "/properties/report")
            else:
                body = json.dumps(dict(sn=self.identity["sn"], properties=payload)).encode("ascii")
                conn.request("POST", "/properties/write", body, {"Content-Type": "application/json"})
            res = conn.getresponse()
            check(res.status == 200 and not res.getheader("Location"), "HTTP response")
            data = res.read(32769)
            check(len(data) <= 32768, "HTTP length")
            if payload is None:
                return json.loads(data, object_pairs_hook=_unique)
            # A 200 is never used as proof. Some firmware responds with plain text.
            if data.strip().startswith(b"{"):
                ack = json.loads(data, object_pairs_hook=_unique)
                check(not ack.get("error") and ack.get("success") is not False
                      and ack.get("sn",self.identity["sn"]) == self.identity["sn"], "HTTP rejection")
        finally:
            conn.close()

    def _accept(self, stamp):
        ts, mid = stamp
        check(abs(time.time()-ts) < 30, "report clock")
        if self.last is not None:
            if mid < self.last[1]:
                self.stop_pending = True
                self.withdrawal = None
            check(ts >= self.last[0], "report time reversed")
            check(mid > self.last[1], "duplicate id" if mid == self.last[1] else "id reversed")
        self.last = stamp

    def observe_worker(self, data, started, finished):
        """Rebuild the observation clock without granting a new active command."""
        check(data.device_sn == self.identity["sn"], "device identity")
        if data.command_stamp is None:
            raise ReportRejected(data.command_stamp_error or "report format")
        ts, mid, neutral = data.command_stamp
        check(started is not None and finished is not None
              and started <= finished <= time.monotonic(), "report time reversed")
        check(self.last_direct_end is None or started > self.last_direct_end, "overlap")
        check(self.last_worker_end is None or started > self.last_worker_end, "overlap")
        self.last_worker_start, self.last_worker_end = started, finished
        check(abs(time.time()-ts) < 30, "report clock")
        active = data.http_active_register
        if self.unconfirmed_limit and not neutral:
            self.stop_pending = True
            if active and active not in (self.owned_limit, self.unconfirmed_limit):
                self.unconfirmed_limit = None  # a different setting superseded us
        if self.owned_limit is not None and active != self.owned_limit:
            self.owned_limit = None
        if not self.stop_pending and (self.last is None or mid >= self.last[1]):
            self._accept((ts, mid))
            return

        self.stop_pending = True
        self.withdrawal = None
        check(self.last is None or (ts > self.last[0] and mid != self.last[1]), "id reversed")
        idle = data.http_device_issue == "FAULT_2_IDLE"
        check(neutral or idle or active is not None, "id reversed")
        # A normal advancing worker read plus the independent dispatch GET
        # suffices. A restarted counter still needs the existing new sequence.
        if (active and self.unconfirmed_limit and self.candidate is None
                and self.last and mid > self.last[1] and active in (self.owned_limit, self.unconfirmed_limit)):
            self._accept((ts, mid))
            self.withdrawal = (active, finished)
            return
        context = (idle, data.smart_mode, data.ac_mode, data.grid_off_mode, active)
        c = self.candidate
        if c and (ts <= c[0] or mid <= c[1]):
            self.candidate = None
            raise ReportRejected("id reversed")
        if not c or c[5] != context or finished - c[2] > 15:
            c = (ts, mid, finished, finished, 1, context)
        else:
            c = (ts, mid, finished, c[3], c[4]+1, context)
        self.candidate = c
        check(c[4] >= 3 and finished - c[3] >= 6, "sequence pending")
        self.last = ts, mid
        self.candidate = None
        if active is None:
            self.stop_pending = False
            self.owned_limit = None
            self.unconfirmed_limit = None
        elif active in (self.owned_limit, self.unconfirmed_limit):
            self.withdrawal = (active, finished)
        else:
            self.owned_limit = None

    def require_owned_stop(self):
        """EVCC takeover without a counter restart. Existing order is still
        valid, but the next preflight GET must independently match the owner.
        """
        self.stop_pending = True
        self.withdrawal = None
        if self.owned_limit is not None and self.last_worker_end is not None and self.candidate is None:
            self.withdrawal = (self.owned_limit, self.last_worker_end)

    def stop_field(self):
        if self.withdrawal and 0 <= time.monotonic() - self.withdrawal[1] <= 3:
            return self.withdrawal[0][0]
        return None

    def report(self, *, activation=False, confirming_activation=False, confirming=None):
        try:
            row = self.request()
            try:
                ts, mid, neutral = command_stamp(row, self.identity["sn"])
            except KeyError as exc:
                # A partial response is never evidence. Only a coherent live
                # limit matching this POST may wait for a complete report.
                if exc.args == ("electricLevel",) and confirming:
                    active = active_register(row["properties"])
                    if active and confirming == {LIMITS[active[0]]: active[1]}:
                        raise ReportRejected("missing soc") from exc
                raise
            props = row["properties"]
            if activation or confirming_activation:
                if activation:
                    check(props["smartMode"] == 0, "smart already active")
                check(neutral and type(props.get("gridOffMode")) is int and props["gridOffMode"] in (0, 2),
                      "smart not neutral")
                if confirming_activation:
                    check(props["gridOffMode"] == self._activation_off_mode, "smart readback conflict")
            else:
                check(props["smartMode"] == 1, "smart mode")
            check(self.candidate is None, "sequence pending")
            if confirming:
                for key, mode, opposite in (("inputLimit", 1, "outputLimit"), ("outputLimit", 2, "inputLimit")):
                    if confirming.get(key, 0) > 0:
                        check(props["acMode"] == mode and props[opposite] == 0, "readback conflict")
                        check(props["gridState"] == 1 and props["faultLevel"] == props["is_error"] == 0, "device fault")
                if "acMode" in confirming:
                    check(props["inputLimit"] == props["outputLimit"] == 0, "readback conflict")
            self._accept((ts, mid))
            return row["properties"]
        finally:
            self.last_direct_end = time.monotonic()

    def prepare(self, cfg, field, value, *, soc_boundary=None):
        check(binding(cfg) == self.identity, "device binding")
        check(self.candidate is None, "sequence pending")
        zero = field in LIMITS and type(value) is int and value == 0
        if self.stop_pending:
            check(zero and self.stop_field() == field, "stop unconfirmed")
        p = self.report(activation=field == "smart_mode")
        # A first lost request with an unchanged neutral device still follows
        # the established 0/0 path. Any live register requires reconciliation.
        if self.unconfirmed_limit and not self.stop_pending:
            if not zero or not zero_observation(p) or device_issue(p):
                self.stop_pending = True
                raise ReportRejected("stop unconfirmed")
        if self.stop_pending:
            if self.withdrawal is None or active_register(p) != self.withdrawal[0]:
                self.owned_limit = self.withdrawal = self.unconfirmed_limit = None
            check(self.stop_field() == field, "stop unconfirmed")
        if not zero:
            check(p["gridState"] == 1 and p["faultLevel"] == p["is_error"] == 0, "device fault")
        if field == "ac_mode":
            check(p["inputLimit"] == p["outputLimit"] == p["outputHomePower"] == p["gridInputPower"] == 0,
                  "not neutral")
            return {"acMode": MODES[value]}
        if field == "smart_mode":
            check(value == "ON", "smart mode")
            self._activation_off_mode = p["gridOffMode"]
            return {"smartMode": 1}
        key = LIMITS[field]
        check(type(value) is int and 0 <= value <= 2400, "watts")
        self._prepared_limit = None
        if value:
            if active_register(p) != self.owned_limit:
                self.owned_limit = None
            off = p.get("gridOffMode")
            if type(off) is int and off in (0, 2) and p.get("gridOffPower") == 0:
                self._prepared_limit = (field, value, off)
            charge = field == "input_limit"
            check(p["acMode"] == (1 if charge else 2), "wrong ac mode")
            check(p["outputLimit" if charge else "inputLimit"] == 0, "opposite limit")
            check(p["outputHomePower" if charge else "gridInputPower"] == 0, "opposite power")
            cap = p.get("chargeMaxLimit" if charge else "inverseMaxPower", 2400)
            check(value <= cap, "device cap")
            stop = int(cfg["MAX_SOC_PERCENT" if charge else "MIN_SOC_PERCENT"])
            if soc_boundary is not None:
                stop = min(stop, soc_boundary) if charge else max(stop, soc_boundary)
            check((p["electricLevel"] < stop if charge else p["electricLevel"] > stop), "SOC")
            check(value <= int(cfg["MAX_CHARGE_POWER_W" if charge else "MAX_DISCHARGE_POWER_W"]), "cap")
        return {key: value}

    def write(self, payload):
        previous = self.owned_limit
        prepared, self._prepared_limit = self._prepared_limit, None
        self.owned_limit = self.withdrawal = self.unconfirmed_limit = None
        try:
            self._write_once(payload)
        except Exception:
            if prepared and payload == {LIMITS[prepared[0]]: prepared[1]}:
                self.stop_pending = self.stop_pending or previous is not None
                self.unconfirmed_limit = prepared
                self.owned_limit = previous
            raise

    def _write_once(self, payload):
        self.request(payload)
        # One POST. Only fresh, advancing reports can confirm a register.
        # 0 is an intermediate state during SmartMode activation only.
        started = time.monotonic()
        for delay in (0.12, 0.30, 0.55, 0.55):
            if time.monotonic() - started + delay > 1.9:
                break
            time.sleep(delay)
            try:
                p = self.report(confirming_activation="smartMode" in payload, confirming=payload)
            except ReportRejected as exc:
                if str(exc) not in ("duplicate id", "data not ready", "missing soc"):
                    raise
                continue
            except (TimeoutError, ConnectionError, http.client.IncompleteRead):
                # The POST is never retried. Reuse the remaining read budget.
                continue
            if all(p[k] == v for k,v in payload.items()):
                if any(payload.get(key, 0) > 0 for key in LIMITS.values()):
                    self.owned_limit = active_register(p)
                return
        raise ReportRejected("readback mismatch")


def save_channel(cfg, home, target, freeze):
    """Reuse the offline selector format. No hot swap, no probe POST, no fallback."""
    import tempfile
    identity = binding(cfg)
    dst = home / SELECTOR
    check(target in ("HTTP", "MQTT") and (selected(cfg, home) is None) == (target == "HTTP"),
          "unexpected source")
    with tempfile.TemporaryDirectory(dir=home) as tmp:
        if target == "HTTP":
            src = Path(tmp) / "selector"
            with src.open("xb") as f:
                os.fchmod(f.fileno(), 0o600)
                f.write(json.dumps(identity).encode())
                f.flush()
                os.fsync(f.fileno())
        previous = Path(tmp) / "previous"
        freeze()
        fd = os.open(home, os.O_DIRECTORY | os.O_RDONLY)
        try:
            if target == "HTTP":
                os.replace(src, dst)
            else:
                os.replace(dst, previous)
            try:
                os.fsync(fd)
                check(bool(selected(cfg, home)) == (target == "HTTP"), "channel not confirmed")
            except Exception:
                if target == "HTTP":
                    dst.unlink()
                else:
                    os.replace(previous, dst)
                os.fsync(fd)
                raise
        finally:
            os.close(fd)
