#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Fail-closed, release-bound ZEC producer/consumer dependency gate.

The canonical Master Ledger stays external to this machine-readable evidence.
A WIP audit may use --allow-open, but that mode CANNOT return gate PASS.
Never mutates sources, configuration, SQLite or the productive system.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Mapping

ALLOWED = frozenset(("ADAPTED", "ALREADY_COMPATIBLE", "INTENTIONALLY_UNCHANGED", "OPEN_FINDING"))
LEDGER_ID = re.compile(r"^ZEC-BL-[A-Z0-9-]+$")
V08_RELEASE = "18.3.0"
V08_MATRIX = "docs/specifications/ZEC_V18_3_0_V0_8_SOURCE_IMPACT_MATRIX.csv"
V08_MATRIX_SHA256 = "bc82d0ce03778d33ba26d2fb77ff571bab05535ba162e43bc70b4d22eb2b31fa"
OUT_OF_SCOPE = {"WP4": "BLOCKED_NO_IMPLEMENTATION_AUTHORITY", "FUTURE": "DEFERRED_OR_FUTURE"}


def approved_v08_edges(root: Path) -> Dict[str, Dict[str, str]]:
    """Use the approved, immutable public V0.8 input, never a CP review."""
    raw = (root / V08_MATRIX).read_bytes()
    if hashlib.sha256(raw).hexdigest() != V08_MATRIX_SHA256:
        raise ValueError("APPROVED_V08_MATRIX_HASH_MISMATCH")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline="")))
    expected = {r["edge"]: r for r in rows}
    if len(rows) != 64 or len(expected) != 64:
        raise ValueError("APPROVED_V08_MATRIX_INVENTORY_MISMATCH")
    return expected


def evaluate(matrix: Mapping[str, Any], root: Path, *, expected_release: str | None = None,
             technical_prefreeze: bool = False) -> Dict[str, Any]:
    problems: List[str] = []
    entries = matrix.get("edges")
    if not isinstance(entries, list) or not entries:
        return {"gate": "FAIL", "problems": ["EMPTY_DEPENDENCY_EDGE_MATRIX"], "edges": 0, "open": 0}
    if not str(matrix.get("release") or "").strip():
        problems.append("RELEASE_IDENTITY_MISSING")
    release = matrix.get("release")
    if expected_release is not None and release != expected_release:
        problems.append("EXPECTED_RELEASE_MISMATCH")
    current = release == V08_RELEASE or expected_release == V08_RELEASE
    if technical_prefreeze and not current:
        problems.append("TECHNICAL_PREFREEZE_REQUIRES_V08")
    approved: Dict[str, Dict[str, str]] = {}
    if current:
        try:
            approved = approved_v08_edges(root)
        except (OSError, ValueError, UnicodeError, KeyError) as exc:
            problems.append("APPROVED_V08_MATRIX_UNAVAILABLE_OR_INVALID:" + type(exc).__name__)
    seen = set()
    open_count = 0
    blocked_count = 0
    deferred_count = 0
    publication_pending_count = 0
    for i, edge in enumerate(entries):
        if not isinstance(edge, dict):
            problems.append(f"EDGE_{i}_INVALID")
            continue
        eid = edge.get("id")
        if not isinstance(eid, str) or not eid or eid in seen:
            problems.append(f"EDGE_{i}_ID_MISSING_OR_DUPLICATE")
            continue
        seen.add(eid)
        disp = edge.get("disposition")
        scope_disp = OUT_OF_SCOPE.get(approved.get(eid, {}).get("wp", "")) if current else None
        if scope_disp:
            # Unapproved WP4 and future work are retained as explicit non-PASS
            # dispositions, not omitted or represented as executed adaptation.
            if disp != scope_disp:
                problems.append(f"{eid}:APPROVED_SCOPE_DISPOSITION_MISMATCH")
            else:
                if scope_disp == OUT_OF_SCOPE["WP4"]:
                    blocked_count += 1
                else:
                    deferred_count += 1
                if not str(edge.get("reason") or "").strip():
                    problems.append(f"{eid}:NO_SCOPE_REASON")
                if edge.get("ledger_id") != approved[eid]["ledger"]:
                    problems.append(f"{eid}:APPROVED_SCOPE_LEDGER_MISMATCH")
        elif disp == "PUBLICATION_PENDING":
            # QA V1.1: only explicitly approved GH-phase edges may be pending
            # during the technical prefreeze audit; this is never publication PASS.
            if not (technical_prefreeze and current and approved.get(eid, {}).get("wp", "").startswith("WP5-GH")):
                problems.append(f"{eid}:PUBLICATION_PENDING_NOT_ALLOWED")
            else:
                publication_pending_count += 1
                if not str(edge.get("reason") or "").strip():
                    problems.append(f"{eid}:NO_PUBLICATION_REASON")
                if edge.get("ledger_id") != approved[eid]["ledger"]:
                    problems.append(f"{eid}:APPROVED_SCOPE_LEDGER_MISMATCH")
        elif disp not in ALLOWED:
            problems.append(f"{eid}:INVALID_DISPOSITION")
        for field in ("producer", "consumer", "semantics"):
            if not isinstance(edge.get(field), str) or not edge[field].strip():
                problems.append(f"{eid}:MISSING_{field.upper()}")
        sources = edge.get("source_refs")
        if not isinstance(sources, list) or not sources:
            problems.append(f"{eid}:NO_SOURCE_REFS")
        else:
            for source in sources:
                if not isinstance(source, str) or not source or Path(source).is_absolute() or ".." in Path(source).parts or not (root/source).is_file():
                    problems.append(f"{eid}:INVALID_SOURCE_REF:{source}")
        tests = edge.get("test_refs")
        if disp != "OPEN_FINDING":
            if not isinstance(tests, list) or not tests:
                problems.append(f"{eid}:TEST_PROOF_MISSING")
            else:
                for test in tests:
                    if not isinstance(test, str) or not test or Path(test).is_absolute() or ".." in Path(test).parts or not (root/test).is_file():
                        problems.append(f"{eid}:INVALID_TEST_REF:{test}")
        if disp == "INTENTIONALLY_UNCHANGED" and not str(edge.get("reason") or "").strip():
            problems.append(f"{eid}:NO_UNCHANGED_REASON")
        if disp == "OPEN_FINDING":
            open_count += 1
            if not LEDGER_ID.fullmatch(str(edge.get("ledger_id") or "")):
                problems.append(f"{eid}:MISSING_STABLE_LEDGER_ID")
    if current and approved:
        problems.extend(f"MISSING_APPROVED_EDGE:{eid}" for eid in sorted(set(approved) - seen))
        problems.extend(f"UNAPPROVED_EDGE:{eid}" for eid in sorted(seen - set(approved)))
    result = {
        "gate": "FAIL" if problems or open_count else "PASS",
        "problems": problems, "edges": len(entries), "open": open_count,
        "release": str(matrix.get("release") or ""),
        "release_hold": bool(problems or open_count),
    }
    if current:
        result.update(approved_edges=len(approved), blocked_out_of_scope=blocked_count,
                      deferred_out_of_scope=deferred_count,
                      applicable_edges=sum(r["wp"] not in OUT_OF_SCOPE for r in approved.values()),
                      scope="V08_DEPENDENCY_INVENTORY_AND_REFERENCE_CONSISTENCY_ONLY")
        if technical_prefreeze:
            result.update(phase="TECHNICAL_PREFREEZE", publication_pending=publication_pending_count,
                          publication_gate="NOT_EVALUATED", installable=False)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--expected-release", help="Independently expected release identity")
    parser.add_argument("--technical-prefreeze", action="store_true", help="QA V1.1 technical inventory only; approved GH edges may remain PUBLICATION_PENDING")
    parser.add_argument("--allow-open", action="store_true", help="WIP inspection only, never claims PASS")
    args = parser.parse_args()
    try:
        document = json.loads(args.matrix.read_text(encoding="utf-8"))
        report = evaluate(document, args.root.resolve(), expected_release=args.expected_release, technical_prefreeze=args.technical_prefreeze)
    except (OSError, ValueError, TypeError) as exc:
        report = {"gate": "FAIL", "problems": [f"MATRIX_UNREADABLE:{type(exc).__name__}"], "edges": 0, "open": 0}
    report["mode"] = "WIP_AUDIT" if args.allow_open else "RELEASE_GATE"
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if report["gate"] == "PASS" or (args.allow_open and not report["problems"]) else 2


if __name__ == "__main__":
    raise SystemExit(main())
