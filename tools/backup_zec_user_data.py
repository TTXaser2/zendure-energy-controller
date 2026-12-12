#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Create a local restore-oriented ZEC user-data archive.

Unlike a support bundle this archive is allowed to contain real configuration
secrets. It is created locally, mode 0600, and is never the default artifact for
third-party support sharing.
"""
from __future__ import annotations
import argparse, hashlib, io, json, os, stat, tarfile, time, sys, sqlite3, tempfile
from contextlib import closing
from pathlib import Path
from typing import Iterable

try:
    from tools.deployment_contract import read_identity
except Exception:
    read_identity = None

DEFAULT_TARGET = Path('/opt/zendure-controller')
# Exact private runtime names; keep in sync with command_continuity.py.
COMMAND_MARKERS = ('.zec_command_continuity.json', '.zec_command_continuity.json.session')
COMMAND_MARKER_MAX_BYTES = 4096
PROTECTION_MARKER = ".zec_protection_history.json"
PROTECTION_MARKER_MAX_BYTES = 512 * 1024
PRIVATE_MARKERS = COMMAND_MARKERS + ('.zec_command_continuity.json.recovery_budget', PROTECTION_MARKER, PROTECTION_MARKER + ".session")

def marker_limit(name):
    return PROTECTION_MARKER_MAX_BYTES if name == PROTECTION_MARKER else COMMAND_MARKER_MAX_BYTES


def marker_stat(st, name=None):
    if (not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode) != 0o600
            or st.st_size > marker_limit(name)):
        raise ValueError('Unsafe command continuity marker in restore backup')


def snapshot_command_marker(path: Path, tar: tarfile.TarFile, arcname: str) -> dict:
    # The marker is atomically replaced by the owner. Hash and archive the same
    # bounded descriptor snapshot, never follow a link or silently omit evidence.
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as src:
        st = os.fstat(src.fileno())
        marker_stat(st, path.name)
        raw = src.read(marker_limit(path.name) + 1)
        end = os.fstat(src.fileno())
        if len(raw) != st.st_size or (end.st_size, end.st_mtime_ns) != (st.st_size, st.st_mtime_ns):
            raise ValueError('Command continuity marker changed during backup')
    meta = tarfile.TarInfo(arcname)
    meta.mode, meta.uid, meta.gid, meta.mtime, meta.size = 0o600, st.st_uid, st.st_gid, st.st_mtime, len(raw)
    tar.addfile(meta, io.BytesIO(raw))
    return {'source': str(path), 'archive_path': arcname, 'mode': oct(meta.mode),
            'uid': st.st_uid, 'gid': st.st_gid, 'mtime_ns': st.st_mtime_ns,
            'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
            'backup_method': 'command_marker_descriptor_snapshot'}



def sha256_file(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def operational_database_path(target: Path) -> Path | None:
    """Resolve exactly the runtime operational DB, including external targets."""
    cfg_path = target / 'config.json'
    if not cfg_path.is_file():
        return None
    config = json.loads(cfg_path.read_text(encoding='utf-8'))
    if not isinstance(config, dict):
        raise ValueError('Config is not a JSON object: cannot verify operational DB backup')
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from operational_events import OperationalEventJournal
    # The live systemd unit resolves relative storage paths below the ZEC
    # installation root. This standalone backup CLI may run from Downloads:
    # never resolve a relative DB against the caller's unrelated cwd.
    original_cwd = os.getcwd()
    try:
        os.chdir(target)
        return Path(OperationalEventJournal(lambda: config, None).path())
    finally:
        os.chdir(original_cwd)


def measurement_database_path(target: Path) -> Path | None:
    """Resolve the exact configured graph DB; no external tree traversal."""
    cfg_path = target / 'config.json'
    if not cfg_path.is_file():
        return None
    config = json.loads(cfg_path.read_text(encoding='utf-8'))
    if not isinstance(config, dict):
        raise ValueError('Config is not a JSON object: cannot verify measurement DB backup')
    root = str(Path(__file__).resolve().parents[1])
    if root not in sys.path:
        sys.path.insert(0, root)
    from measurement_db import resolve_measurement_db_path
    original_cwd = os.getcwd()
    try:
        os.chdir(target)
        return Path(resolve_measurement_db_path(config))
    finally:
        os.chdir(original_cwd)


def snapshot_operational_db(path: Path, dest: Path) -> None:
    """Online-consistent SQLite image while the source database is alive."""
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=3)) as src, \
         closing(sqlite3.connect(dest, timeout=3)) as dst:
        src.backup(dst, pages=256, sleep=0.05)
        integrity = dst.execute('PRAGMA integrity_check').fetchone()
        if not integrity or integrity[0] != 'ok':
            raise sqlite3.DatabaseError('SQLite backup failed integrity check')


def candidates(target: Path, include_measurement: bool) -> list[Path]:
    result: list[Path] = []
    for name in PRIVATE_MARKERS:
        p = target / name
        try:
            st = p.lstat()
        except FileNotFoundError:
            continue
        marker_stat(st, name)
        result.append(p)
    for name in ('config.json', '.zec_first_install_bootstrap.json', 'zec_config_snapshots.json'):
        p=target/name
        if p.is_file(): result.append(p)
    result.extend(sorted(p for p in target.glob('config.json.last-good*') if p.is_file()))
    result.extend(sorted(p for p in target.glob('zec_runtime_events.jsonl*') if p.is_file()))
    states=target/'config-states'
    if states.is_dir(): result.extend(sorted(p for p in states.rglob('*') if p.is_file()))
    # Runtime SQLite stores are restore-relevant and normally compact enough to include.
    result.extend(sorted(p for p in target.rglob('*.sqlite3') if p.is_file() and 'tests' not in p.parts))
    # B01: the device-bound last-full-SOC cursor lives in the existing
    # operational-events DB, which can reside next to an *external* measurement
    # DB. Include that exact configured/resolved DB in a restore backup even
    # when --include-measurement-data is off. Never glob external mount trees.
    operational_db = operational_database_path(target)
    if operational_db is not None and operational_db.is_file():
        result.append(operational_db)
    measurement_db = measurement_database_path(target)
    if measurement_db is not None and measurement_db.is_file():
        # Internal graph DB was already restore-relevant. External graph data
        # remains opt-in, but an explicit DB path may differ from the CSV dir.
        if include_measurement or measurement_db.resolve().is_relative_to(target.resolve()):
            result.append(measurement_db)
    if include_measurement:
        logs=target/'logs'
        if logs.is_dir(): result.extend(sorted(p for p in logs.rglob('*') if p.is_file()))
        # If configured Measurement V4 points to an external location, include it only
        # when explicitly requested.
        cfg=target/'config.json'
        if cfg.is_file():
            try:
                data=json.loads(cfg.read_text(encoding='utf-8'))
                mdir=str(data.get('MEASUREMENT_LOG_DIR') or 'logs')
                mtarget=str(data.get('MEASUREMENT_LOG_STORAGE_TARGET') or 'internal_sd')
                if os.path.isabs(mdir): ext=Path(mdir)
                elif mtarget == 'external_mount': ext=Path(str(data.get('MEASUREMENT_LOG_MOUNTPOINT') or ''))/mdir
                else: ext=None
                if ext and ext.is_dir(): result.extend(sorted(p for p in ext.rglob('*') if p.is_file()))
            except Exception:
                pass
    seen=[]; keys=set()
    for p in result:
        rp=str(p.resolve())
        if rp not in keys:
            keys.add(rp); seen.append(p)
    return seen


def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument('--target', default=str(DEFAULT_TARGET))
    ap.add_argument('--output-dir', default='/home/pi/Downloads')
    ap.add_argument('--include-measurement-data', action='store_true')
    ap.add_argument('--label', default='uninstall')
    args=ap.parse_args()
    target=Path(args.target).resolve()
    out=Path(args.output_dir).resolve()
    try:
        out.relative_to(target)
    except ValueError:
        pass
    else:
        raise SystemExit('FEHLER: --output-dir darf nicht innerhalb des zu entfernenden ZEC-Zielverzeichnisses liegen.')
    out.mkdir(parents=True, exist_ok=True)
    stamp=time.strftime('%Y%m%d_%H%M%S')
    base=f'zec_user_data_backup_{args.label}_{stamp}'
    archive=out/f'{base}.tar.gz'
    manifest_path=out/f'{base}.manifest.json'
    files=candidates(target,args.include_measurement_data) if target.exists() else []
    operational_db=operational_database_path(target) if target.exists() else None
    operational_real=operational_db.resolve() if operational_db is not None and operational_db.is_file() else None
    measurement_db=measurement_database_path(target) if target.exists() else None
    measurement_real=measurement_db.resolve() if measurement_db is not None and measurement_db.is_file() else None
    snapshot_paths={p for p in (operational_real,measurement_real) if p is not None and any(f.resolve()==p for f in files)}
    sidecars={Path(str(p)+suffix) for p in snapshot_paths for suffix in ('-wal','-shm')}
    files=[f for f in files if f.resolve() not in sidecars]
    entries=[]
    with tempfile.TemporaryDirectory(prefix='zec-userdata-sqlite-') as snapshot_dir:
        with os.fdopen(os.open(archive, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as archive_file, \
                tarfile.open(fileobj=archive_file, mode='w:gz') as tar:
            for path in files:
                try:
                    rel=path.relative_to(target)
                    arcname=Path('install-root')/rel
                except ValueError:
                    arcname=Path('external')/str(path).lstrip('/')
                if path.parent == target and path.name in PRIVATE_MARKERS:
                    entries.append(snapshot_command_marker(path, tar, str(arcname)))
                    continue
                st=path.stat()
                item={'source':str(path),'archive_path':str(arcname),
                      'mode':oct(st.st_mode & 0o7777),'uid':st.st_uid,
                      'gid':st.st_gid,'mtime_ns':st.st_mtime_ns}
                if path.resolve() in snapshot_paths:
                    # The standalone backup can also run while services are live.
                    # Even after shutdown a raw WAL-mode DB copy could omit
                    # committed events (B01) or graph history (A5).
                    # Use sqlite3.backup() for a coherent DB image.
                    snapshot=Path(snapshot_dir)/f'snapshot_{len(entries)}.sqlite3'
                    snapshot_operational_db(path,snapshot)
                    meta=tar.gettarinfo(str(path),arcname=str(arcname))
                    meta.size=snapshot.stat().st_size
                    with snapshot.open('rb') as source:
                        tar.addfile(meta,source)
                    item.update(size=meta.size,sha256=sha256_file(snapshot),
                                backup_method='sqlite3_online_backup')
                else:
                    tar.add(path,arcname=str(arcname),recursive=False)
                    item.update(size=st.st_size,sha256=sha256_file(path))
                entries.append(item)
    os.chmod(archive,0o600)
    identity = read_identity(target/'version.py') if read_identity is not None else {'version':'','build_id':'','label':''}
    manifest={'format':'ZEC_USER_DATA_BACKUP_V1','target':str(target),'installed_identity':identity,'include_measurement_data':args.include_measurement_data,'files':entries,'archive':str(archive),'archive_sha256':sha256_file(archive),'archive_size':archive.stat().st_size}
    with os.fdopen(os.open(manifest_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as manifest_file:
        manifest_file.write(json.dumps(manifest,indent=2,sort_keys=True)+'\n')
    os.chmod(manifest_path,0o600)
    print(json.dumps(manifest,indent=2,sort_keys=True))
    return 0
if __name__=='__main__': raise SystemExit(main())
