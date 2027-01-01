"""Read-only advisory checks over trusted, fixed ecology v2 snapshots."""

import argparse
import json
from collections.abc import Mapping
from copy import deepcopy
from types import MappingProxyType

from ecology import InvalidInput, evaluate
from ecology.campaign import run


_CASES = {
    "clear": "normal",
    "cascade": "cascade_one",
    "blocked_contradiction": "blocked_contradiction",
    "revoked": "revoked",
}
_KEYS = {"manifest", "observations", "context"}


def _valid_id(value):
    return (
        type(value) is str
        and 0 < len(value) <= 80
        and value.isascii()
        and all(c.isalnum() or c in "_-" for c in value)
    )


def _unknown():
    return {
        "status": "UNKNOWN_CASE",
        "evaluated_as_of": None,
        "evidence_ready": False,
        "authority_current": False,
        "action_ready": False,
        "next_checks": [{"code": "REVIEW"}],
    }


def _flag(report, key):
    value = report.get(key)
    if type(value) is not bool:
        raise ValueError("Invalid ecology readiness result")
    return value


def _required_ids(manifest):
    required = manifest.get("required_facts", manifest.get("required"))
    if required is None:
        required = manifest.get("facts")
    if isinstance(required, Mapping):
        required = list(required)
    if not isinstance(required, (list, tuple)):
        raise ValueError("Invalid required facts")
    ids = []
    for item in required:
        if isinstance(item, Mapping):
            if item.get("required") is False:
                continue
            item = item.get("id", item.get("fact_id", item.get("fact")))
        if not _valid_id(item) or item in ids:
            raise ValueError("Invalid required fact identifier")
        ids.append(item)
    return ids


def _fact_rows(report):
    for key in ("facts", "fact_reports", "fact_results", "by_fact"):
        rows = report.get(key)
        if isinstance(rows, Mapping):
            return rows
        if isinstance(rows, list):
            return {
                row.get("fact_id", row.get("fact", row.get("id"))): row
                for row in rows
                if isinstance(row, Mapping)
            }
    return {}


def _contains(items, fact):
    if isinstance(items, Mapping):
        return fact in items and bool(items[fact])
    if isinstance(items, (list, tuple)):
        return any(
            item == fact
            or (
                isinstance(item, Mapping)
                and item.get("fact_id", item.get("fact", item.get("id"))) == fact
            )
            for item in items
        )
    return False


def _reasons(report, fact, row):
    if isinstance(row, str):
        row = {"status": row}
    if not isinstance(row, Mapping):
        row = {}

    def marked(*keys):
        return any(
            bool(row.get(key)) or _contains(report.get(key), fact)
            for key in keys
        )

    labels = []
    for key in ("status", "state", "reason", "reasons", "codes"):
        value = row.get(key)
        labels.extend(value if isinstance(value, list) else [value])
    labels = {
        label.upper().replace("-", "_")
        for label in labels
        if isinstance(label, str)
    }
    conflict = marked(
        "conflict", "conflicts", "conflicted", "conflicting_facts",
        "conflict_facts", "contradictions", "fresh_contradictions",
    ) or any(
        label in {"CONFLICT", "CONFLICTED", "CONTRADICTION", "CONTRADICTED"}
        or "FRESH_CONTRADICTION" in label
        for label in labels
    )
    blocked = marked(
        "blocked", "blocked_facts", "blocked_paths", "unavailable_paths",
        "path_blocked",
    ) or any(
        "BLOCKED" in label or "UNAVAILABLE_PATH" in label
        or "PATH_UNAVAILABLE" in label
        for label in labels
    )
    missing = marked(
        "missing", "missing_facts", "missing_required", "unsupported",
    ) or bool(labels & {"MISSING", "UNSUPPORTED", "STALE", "INSUFFICIENT"})

    if conflict:
        yield "RESOLVE_FRESH_CONTRADICTION_DESPITE_UNAVAILABLE_PATH" if (
            blocked
        ) else "RESOLVE_CONFLICT"
    if blocked:
        yield "RESTORE_BLOCKED_PATH"
    if missing and not conflict and not blocked:
        yield "OBTAIN_MISSING_EVIDENCE"


def _advisory(manifest, context, report):
    if not isinstance(report, Mapping):
        raise ValueError("Invalid ecology report")
    evidence = _flag(report, "evidence_ready")
    authority = _flag(report, "authority_current")
    action = _flag(report, "action_ready")
    as_of = context.get("as_of", report.get("evaluated_as_of"))
    if type(as_of) not in (str, int, float) or as_of == "":
        raise ValueError("Invalid evaluation time")

    rows = _fact_rows(report)
    checks = []
    conflict = False
    for fact in _required_ids(manifest):
        for code in _reasons(report, fact, rows.get(fact)):
            checks.append({"fact_id": fact, "code": code})
            if code.startswith("RESOLVE_"):
                conflict = True

    if not evidence and not checks:
        checks.append({"code": "REVIEW_REQUIRED_EVIDENCE"})
    if not authority:
        checks.append({"code": "REQUEST_OWNER_REVALIDATION"})

    if conflict:
        status = "CONFLICT"
    elif not authority:
        status = "AUTHORITY_NOT_CURRENT"
    elif not evidence or not action:
        status = "INSUFFICIENT_EVIDENCE"
        if not checks:
            checks.append({"code": "REVIEW"})
    else:
        status = "READY_FOR_HOST_RECHECK"
        checks = [{"code": "CHECK_AT_EFFECT_BOUNDARY"}]

    return {
        "status": status,
        "evaluated_as_of": as_of,
        "evidence_ready": evidence,
        "authority_current": authority,
        "action_ready": action and evidence and authority and not conflict,
        "next_checks": checks,
    }


class _Registry:
    __slots__ = ("_verdicts",)

    def __init__(self, verdicts):
        self._verdicts = MappingProxyType(dict(verdicts))

    def check(self, case_id: str) -> dict:
        if not _valid_id(case_id):
            return _unknown()
        encoded = self._verdicts.get(case_id)
        return json.loads(encoded) if encoded is not None else _unknown()


def build_registry(cases):
    """Validate trusted host inputs and retain only serialized advisories."""
    if not isinstance(cases, Mapping) or not cases:
        raise ValueError("Expected a nonempty case mapping")
    verdicts = {}
    for case_id, original in cases.items():
        if not _valid_id(case_id):
            raise ValueError("Invalid case identifier")
        if not isinstance(original, Mapping) or set(original) != _KEYS:
            raise ValueError("Invalid case shape")
        try:
            case = deepcopy(dict(original))
            manifest = case["manifest"]
            context = case["context"]
            if not isinstance(manifest, Mapping) or not isinstance(context, Mapping):
                raise ValueError("Invalid case input")
            report = evaluate(manifest, case["observations"], context)
            verdict = _advisory(manifest, context, report)
            verdicts[case_id] = json.dumps(
                verdict, ensure_ascii=True, allow_nan=False
            )
        except (InvalidInput, KeyError, TypeError, ValueError, OverflowError):
            raise ValueError("Invalid advisory snapshot") from None
    return _Registry(verdicts)


def builtin_cases():
    """Prepare trusted examples from the installed ecology v2 campaign."""
    campaign = run()["campaigns"][0]
    steps = {step["id"]: step for step in campaign["steps"]}
    cases = {}
    for case_id, step_id in _CASES.items():
        step = steps[step_id]
        manifest = deepcopy(campaign["manifest"])
        manifest["authority"] = deepcopy(step["authority"])
        cases[case_id] = {
            "manifest": manifest,
            "observations": deepcopy(step["observations"]),
            "context": deepcopy(step["context"]),
        }
    return cases


def create_server(registry):
    """Load the optional SDK only when the host requests an MCP server."""
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("cfa-advisory")

    @server.tool()
    def cfa_check(case_id: str) -> dict:
        """Read-only fixed snapshot advisory. Never grants authority or acts."""
        return registry.check(case_id)

    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--demo", action="store_true")
    modes.add_argument("--stdio", action="store_true")
    args = parser.parse_args()
    registry = build_registry(builtin_cases())
    if args.demo:
        print(json.dumps(
            {key: registry.check(key) for key in _CASES},
            ensure_ascii=True, sort_keys=True, allow_nan=False,
        ))
    else:
        create_server(registry).run(transport="stdio")


if __name__ == "__main__":
    main()
