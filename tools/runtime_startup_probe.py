#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Installer entrypoint preflight using real service sources and dependencies.

No production config, lock, DB, broker, port, or service is used. Each service
runs in a separate process and a clean, hash-bound program projection. The
controller executes its real control loop in FIRST_INSTALL_SETUP and NORMAL
with disconnected MQTT. The configured scenario uses a synthetic config and
substitutes the Paho connect/loop-start and synthetic Shelly HTTP failure
boundaries; no connection or publish
success is simulated.
Uvicorn's transport boundary is replaced by in-process ASGI GETs (no listener).
This proves startup and the endpoint contract, not physical readiness.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import pwd
import site
from pathlib import Path, PurePosixPath
import re
import runpy
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time

ENTRIES = (
    ('ZendureController.py', []),
    ('tools/replay_web.py', ['--host', '127.0.0.1', '--port', '8090']),
    ('tools/status_preview.py', ['--host', '127.0.0.1', '--port', '8091']),
)


def service_python_flags(entry):
    # Controller and replay run as pi with the normal user site. The preview
    # unit has ProtectHome=true and must not rely on that dependency location.
    return ['-I' if entry == ENTRIES[2][0] else '-E', '-B',
            '-W', 'error::ResourceWarning']


def service_python_environment():
    # Match the service account's home, not an installer shell override.
    # Do not let PYTHONPATH/PYTHONHOME/PYTHONUSERBASE alter dependency resolution.
    env = {key: value for key, value in os.environ.items() if not key.startswith('PYTHON')}
    env['HOME'] = pwd.getpwuid(os.geteuid()).pw_dir
    return env


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def project_sources(root, manifest, dest):
    """Only verified manifest members; no config/log/cache/runtime extras."""
    seen = set()
    root = root.resolve()
    require(Path(manifest).name == manifest, 'PROBE_MANIFEST_NAME')
    for line in (root / manifest).read_text(encoding='utf-8').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  (?:\./)?(.+)', line)
        require(match is not None, 'PROBE_MANIFEST_FORMAT')
        digest, raw = match.groups()
        rel = PurePosixPath(raw)
        require(not rel.is_absolute() and '..' not in rel.parts and rel not in seen,
                'PROBE_MANIFEST_PATH')
        seen.add(rel)
        # The release manifest is already checked by the installer. Repeat the
        # byte check on exactly the files projected into the isolated run.
        src = root.joinpath(*rel.parts)
        require(src.resolve() == src and src.is_file(), 'PROBE_SOURCE_PATH:' + raw)
        require(not any(part in ('__pycache__', 'logs') for part in rel.parts)
                and rel.name != 'config.json' and rel.suffix not in
                ('.pyc', '.pyo', '.db', '.sqlite', '.sqlite3'), 'PROBE_RUNTIME_DATA:' + raw)
        data = src.read_bytes()
        require(hashlib.sha256(data).hexdigest() == digest, 'PROBE_SOURCE_HASH:' + raw)
        target = dest.joinpath(*rel.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(stat.S_IMODE(src.stat().st_mode))
    require(all(PurePosixPath(entry) in seen for entry, _ in ENTRIES), 'PROBE_ENTRY_MISSING')


def install_io_fence(root):
    """Fail closed at Python I/O boundaries for the trusted test process.

    This is not a security sandbox for arbitrary malicious native code.
    Only the verified program projection and installed dependencies run here.
    """
    root = root.resolve()
    violations = []
    read_roots = [root, Path(sys.base_prefix).resolve() / 'lib',
                  Path(sys.prefix).resolve() / 'lib', Path('/usr/lib'),
                  Path('/usr/local/lib'), Path('/usr/share/zoneinfo'),
                  Path('/etc/ssl'), Path('/proc/self'), Path('/sys/devices/system/cpu')]
    # Permit the selected service interpreter's installed dependencies,
    # including the controller/replay user site. Never permit writes there.
    read_roots.extend(Path(p) for p in sys.path if p and Path(p).name in
                      ('site-packages', 'dist-packages'))
    read_roots = [p.resolve() for p in read_roots]
    read_files = {Path(__file__).resolve(), Path('/etc/localtime').resolve(), Path('/etc/mime.types'),
                  Path('/etc/os-release').resolve(), Path('/etc/ld.so.cache'),
                  Path('/proc/mounts').resolve(), Path('/proc/meminfo'),
                  Path('/dev/null'), Path('/dev/urandom'), Path('/dev/random')}

    def inside(path, base):
        return path == base or base in path.parents

    def deny(event):
        violations.append(event)
        raise PermissionError('PROBE_IO_DENIED:' + event)

    def checked_path(value, event, write=False):
        if isinstance(value, int):
            # Operations on already opened local descriptors are permitted.
            return
        if value is None:
            value = '.'
        path = Path(os.fsdecode(value)).resolve()
        if inside(path, root):
            return
        if not write and (path in read_files or any(inside(path, p) for p in read_roots)):
            return
        deny(event)

    def hook(event, args):
        if event == 'open':
            path, mode, flags = args
            writing = bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
            checked_path(path, event, writing)
        elif event == 'sqlite3.connect':
            if args[0] != ':memory:':
                checked_path(args[0], event, True)
        elif event in ('os.remove', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.chown', 'os.utime', 'os.truncate'):
            checked_path(args[0], event, True)
        elif event in ('os.rename', 'os.link', 'os.symlink'):
            checked_path(args[0], event, True)
            checked_path(args[1], event, True)
        elif event in ('os.listdir', 'os.scandir', 'os.chdir'):
            checked_path(args[0], event)
        elif event == 'socket.__new__' and args[1] != socket.AF_UNIX:
            deny(event)
        elif event in ('socket.connect', 'socket.bind', 'socket.sendto', 'socket.sendmsg',
                       'socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyaddr',
                       'subprocess.Popen', 'os.system', 'os.exec', 'os.posix_spawn', 'os.fork', 'os.forkpty'):
            deny(event)
        elif event == 'os.kill' and args != (os.getpid(), signal.SIGINT):
            deny(event)

    sys.addaudithook(hook)
    return violations


async def asgi_json(app, path):
    messages = []
    async def receive():
        return {'type': 'http.request', 'body': b'', 'more_body': False}
    async def send(message):
        messages.append(message)
    await app({'type': 'http', 'asgi': {'version': '3.0'}, 'http_version': '1.1',
               'method': 'GET', 'scheme': 'http', 'path': path, 'raw_path': path.encode(),
               'root_path': '', 'query_string': b'', 'headers': [(b'host', b'127.0.0.1')],
               'client': ('127.0.0.1', 12345), 'server': ('127.0.0.1', 8080)}, receive, send)
    require(messages and messages[0]['status'] == 200, 'PROBE_HTTP_STATUS:' + path)
    return json.loads(b''.join(m.get('body', b'') for m in messages if m['type'] == 'http.response.body'))


def child(root, entry, version, build, configured=False):
    # Internal child mode must never accept an installed or arbitrary tree.
    original_root = root
    root = root.resolve()
    require(not original_root.is_symlink() and root.parent == Path('/tmp').resolve()
            and root.name.startswith('zec-entrypoint-preflight-')
            and root.is_dir() and root.stat().st_uid == os.geteuid()
            and stat.S_IMODE(root.stat().st_mode) == 0o700
            and not (root / 'config.json').exists()
            and not (root / 'probe.instance.lock').exists()
            and not (root / 'logs').exists(), 'PROBE_CHILD_REQUIRES_PRIVATE_FRESH_PROJECTION')
    os.chdir(root)
    # -E, unlike -I, adds the probe script directory. It is not the
    # program projection (in particular during the exact old-release control).
    # Remove it before any product/dependency imports, then use only projected
    # sources and the selected interpreter's normal dependency search path.
    probe_dir = Path(__file__).resolve().parent
    sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != probe_dir]
    sys.path[:0] = [str(root), str(root / 'tools')]
    preview = entry == ENTRIES[2][0]
    require(bool(sys.flags.isolated) == preview and sys.flags.ignore_environment,
            'PROBE_DEPENDENCY_CONTEXT')
    if preview:
        require(not site.ENABLE_USER_SITE, 'PROBE_PREVIEW_USER_SITE')
    print('PROBE_DEPENDENCY_CONTEXT=' + json.dumps({
        'entry': entry, 'isolated': bool(sys.flags.isolated),
        'user_site_enabled': bool(site.ENABLE_USER_SITE),
    }, sort_keys=True), flush=True)
    # This process has its own synthetic config/DB root; the older preflight
    # flag would redirect the journal outside that private root. No HTTP
    # restart or mutation route is called, and subprocess creation is denied.
    os.environ.pop('ZEC_INSTALLER_PREFLIGHT', None)
    os.environ.update(HOME=str(root), TMPDIR=str(root))
    sys.dont_write_bytecode = True
    # urllib3 normally probes IPv6 availability by binding an ephemeral
    # loopback socket at import. That capability is deliberately absent in
    # this network-isolated process; no transport is replaced by a success.
    socket.has_ipv6 = False
    violations = install_io_fence(root)
    import uvicorn
    from version import APP_VERSION, APP_BUILD_ID
    require((APP_VERSION, APP_BUILD_ID) == (version, build), 'PROBE_VERSION')
    controller = entry == ENTRIES[0][0]
    require(not configured or controller, 'PROBE_CONFIGURED_CONTROLLER_ONLY')
    mqtt_start_calls = []
    mqtt_publish_attempts = []
    unexpected_http = []
    probe_owners = []
    if controller:
        import instance_owner
        import settings_runtime
        defaults = settings_runtime.registry_defaults
        def isolated_defaults(*, new_install=False):
            cfg = defaults(new_install=new_install)
            # Keep the actual first-install configuration gate and every
            # operational setting; redirect only the persistent storage path.
            cfg['MEASUREMENT_DB_PATH'] = str(root / 'probe_measurements.sqlite3')
            return cfg
        settings_runtime.registry_defaults = isolated_defaults
        acquire = instance_owner.acquire_instance_lock
        # Real flock and real ownership semantics, but a private lock inode.
        def acquire_private(*, build_id):
            owner = acquire(str(root / 'probe.instance.lock'), build_id=build_id)
            probe_owners.append(owner)
            return owner
        instance_owner.acquire_instance_lock = acquire_private
    if configured:
        import paho.mqtt.client as paho
        import requests
        from urllib.parse import urlsplit
        # The real background sampler can attempt an HTTP read even while MQTT
        # is offline. Model a failed local sensor at the HTTP adapter boundary.
        # Never pass a request to the transport or synthesize valid telemetry.
        def disconnected_http(self, request, **kwargs):
            target = urlsplit(request.url)
            if request.method != 'GET' or target.scheme != 'http' or target.hostname != '127.0.0.1':
                unexpected_http.append('unexpected request')
                raise RuntimeError('PROBE_UNEXPECTED_HTTP_REQUEST')
            raise requests.exceptions.ConnectionError('synthetic sensor unavailable')
        requests.adapters.HTTPAdapter.send = disconnected_http
        # Real Paho client and subscriptions; simulate only an unavailable
        # broker at connect and network-loop start. Never claim connection,
        # device state or publish success. Audit fence remains active.
        def disconnected_connect(self, host, port, keepalive):
            require((host, port, keepalive) == ('127.0.0.1', 1883, 60), 'PROBE_SYNTHETIC_BROKER')
            mqtt_start_calls.append('connect')
            return paho.MQTT_ERR_NO_CONN
        def disconnected_loop(self):
            mqtt_start_calls.append('loop_start')
            return paho.MQTT_ERR_NO_CONN
        def forbidden_publish(self, *args, **kwargs):
            mqtt_publish_attempts.append('publish')
            raise RuntimeError('PROBE_UNEXPECTED_MQTT_PUBLISH')
        paho.Client.connect = disconnected_connect
        paho.Client.loop_start = disconnected_loop
        paho.Client.publish = forbidden_publish
        (root / 'config.json').write_text(json.dumps({
            'DEVICE_ID': 'TESTDEVICE', 'MQTT_BROKER': '127.0.0.1', 'MQTT_PORT': 1883,
            'GRID_METER_SOURCE': 'shelly_http', 'SHELLY_IP': '127.0.0.1',
            'MAX_CHARGE_POWER_W': 1800, 'MAX_DISCHARGE_POWER_W': 1700,
            'MIN_SOC_PERCENT': 15, 'MAX_SOC_PERCENT': 95,
            'MQTT_DISCONNECTED_SAFE_STATE': True,
            'ZENDURE_LOCAL_API_ENABLED': False,
            'SMA_ENERGY_METER_PASSIVE_ENABLED': False,
            'SECOND_BATTERY_INTEGRATION_ENABLED': False,
            'MEASUREMENT_DB_PATH': str(root / 'probe_measurements.sqlite3'),
        }), encoding='utf-8')
    results = []
    errors = []

    async def endpoints(app):
        async with app.router.lifespan_context(app):
            health = await asgi_json(app, '/health')
            if controller:
                require(health.get('alive') is True and health.get('version') == version
                        and health.get('build_id') == build and health['instance_owner']['active'], 'PROBE_CONTROLLER_HEALTH')
                deadline = time.monotonic() + 15
                while True:
                    ready = await asgi_json(app, '/ready')
                    check = ready['checks']['controller']
                    state = app.state.operational_event_journal.state
                    with state.lock:
                        completed = state.last_cycle_completed_epoch is not None
                    if completed:
                        break
                    require(time.monotonic() < deadline, 'PROBE_CONTROLLER_CYCLE_TIMEOUT')
                    await asyncio.sleep(0.1)
                # Re-read after the completed-cycle marker, not a pre-cycle
                # HTTP snapshot that merely happens to race with completion.
                ready = await asgi_json(app, '/ready')
                check = ready['checks']['controller']
                require(ready.get('version') == version and ready.get('build_id') == build
                        and ready.get('ready') is False and check.get('consecutive_errors') == 0
                        and ready['protection']['http_write_authorized'] is False,
                        'PROBE_CONTROLLER_READY_CONTRACT')
                if configured:
                    require(ready['settings_runtime']['startup_mode'] == 'NORMAL'
                            and check.get('mode') == 'SAFE_STATE'
                            and 'mqtt' in ready['failed_checks']
                            and 'controller' in ready['failed_checks']
                            and mqtt_start_calls == ['connect', 'loop_start']
                            and not mqtt_publish_attempts, 'PROBE_CONFIGURED_DISCONNECTED_CONTRACT')
                else:
                    require(ready['settings_runtime']['startup_mode'] == 'FIRST_INSTALL_SETUP'
                            and check.get('mode') == 'FIRST_INSTALL_SETUP'
                            and 'settings_runtime_control_gate' in ready['failed_checks'],
                            'PROBE_FIRST_INSTALL_CONTRACT')
            elif entry == ENTRIES[1][0]:
                require(health.get('status') == 'ok' and health.get('version') == version,
                        'PROBE_REPLAY_HEALTH')
            else:
                ready = await asgi_json(app, '/ready')
                require(health.get('status') == 'ok' and health.get('version') == 'V' + version
                        and health.get('read_only') is True and health.get('writes') is False
                        and ready.get('ready') is True and ready.get('version') == 'V' + version,
                        'PROBE_PREVIEW_HEALTH_READY')
            results.append(entry)

    def uvicorn_boundary(app, **kwargs):
        try:
            asyncio.run(endpoints(app))
        except BaseException as exc:
            errors.append(exc)
        finally:
            if controller:
                # The actual service installs the SIGINT handler before
                # launching its web thread. Exercise its real stop path.
                os.kill(os.getpid(), signal.SIGINT)

    uvicorn.run = uvicorn_boundary
    args = dict(ENTRIES)[entry]
    sys.argv = [str(root / entry)] + args
    try:
        try:
            runpy.run_path(str(root / entry), run_name='__main__')
        except SystemExit as exc:
            if exc.code not in (0, None):
                raise
    except BaseException:
        # The exact historical negative control may fail before its own
        # shutdown finally is established. Clean up only the private test lock;
        # the original exception must still propagate.
        for owner in probe_owners:
            owner.close()
        raise
    owners_closed = all(owner.fh.closed for owner in probe_owners)
    for owner in probe_owners:
        owner.close()
    require(owners_closed, 'PROBE_OWNER_NOT_CLOSED')
    require(not errors, 'PROBE_ENDPOINT_FAILURE:' + repr(errors))
    require(results == [entry], 'PROBE_ENTRY_NOT_EXECUTED:' + entry)
    require(not violations, 'PROBE_IO_VIOLATIONS:' + repr(violations))
    require(not mqtt_publish_attempts, 'PROBE_MQTT_PUBLISH_ATTEMPT')
    require(not unexpected_http, 'PROBE_UNEXPECTED_HTTP_REQUEST')
    suffix = ' CONFIGURED_DISCONNECTED' if configured else ''
    print('PRODUCTIVE_ENTRYPOINT=PASS ' + entry + suffix, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--manifest')
    parser.add_argument('--version', required=True)
    parser.add_argument('--build', required=True)
    parser.add_argument('--child', choices=[e for e, _ in ENTRIES])
    parser.add_argument('--configured', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        child(args.root, args.child, args.version, args.build, args.configured)
        return
    require(not args.configured, 'PROBE_CONFIGURED_INTERNAL_ONLY')
    require(sys.version_info >= (3, 9), 'PROBE_PYTHON_MINIMUM')
    require(args.manifest, 'PROBE_MANIFEST_REQUIRED')
    script = Path(__file__).resolve()
    scenarios = [(entry, False) for entry, _ in ENTRIES] + [(ENTRIES[0][0], True)]
    for entry, configured in scenarios:
        with tempfile.TemporaryDirectory(prefix='zec-entrypoint-preflight-', dir='/tmp') as tmp:
            isolated = Path(tmp)
            project_sources(args.root, args.manifest, isolated)
            result = subprocess.run([sys.executable, *service_python_flags(entry), str(script),
                                     '--root', str(isolated), '--child', entry,
                                     '--version', args.version, '--build', args.build]
                                    + (['--configured'] if configured else []),
                                    cwd=isolated, env=service_python_environment(),
                                    capture_output=True, text=True, timeout=40)
            print(result.stdout, end='')
            if result.stderr:
                print(result.stderr, file=sys.stderr, end='')
            # Unraisable destructor warnings can be written to stderr with
            # exit code zero even under -W error::ResourceWarning.
            if result.returncode or 'ResourceWarning:' in result.stderr:
                raise SystemExit('PRODUCTIVE_ENTRYPOINT=FAIL ' + entry)
            marker = 'PRODUCTIVE_ENTRYPOINT=PASS ' + entry + (' CONFIGURED_DISCONNECTED' if configured else '')
            require(marker in result.stdout.splitlines(), 'PROBE_PASS_MARKER_MISSING')
    print('PRODUCTIVE_START_PATH_PREFLIGHT=PASS', flush=True)


if __name__ == '__main__':
    main()
