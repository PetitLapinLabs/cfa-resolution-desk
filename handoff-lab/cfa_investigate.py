"""cfa_investigate.py — deterministic, read-only synthetic investigation.

Cases, readers, root identities and coverage declarations are trusted owner
configuration. Readers must describe the same immutable case revision. This
investigator cannot independently establish freshness, source independence,
host identity or completeness. A fallback must cover the specific condition
under investigation. Generic availability and receipts cannot establish it.

Every primary channel in a requested scope is assessed. Matching observations
from one root count once, but disagreements remain conflicts. Missing primary
roots require distinct independent replacements. When replacements are needed,
all eligible fallback channels are assessed. Insufficient budget fails closed.
Endpoint conclusions require verified network containment.

Sanitized observations, including failures, are retained once per revision.
Request replay returns the original logical response. A new request pays only
for previously unread probes. Revocation and publication discard observations
and responses while retaining request bindings. State is local to one process.
Reader execution time and resource use remain the trusted owner's responsibility.
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass, replace
from threading import RLock
from typing import Callable, Literal

ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", re.ASCII)
GOALS = ("VERIFY_CONTAINMENT", "REVIEW_INCIDENT")
VALUES = {
    "receipt": ("accepted", "failed"),
    "network": ("blocked", "access"),
    "endpoint": ("resolved", "active"),
}


@dataclass(frozen=True)
class Probe:
    """Owner-defined source. Mirrors must declare the same root."""
    name: str
    scope: str
    root: str
    read: Callable[[], dict]
    fallback: bool = False


@dataclass(frozen=True)
class Case:
    """A revision is an immutable snapshot, including its readers and policy."""
    revision: int
    budget: int
    probes: tuple[Probe, ...]
    authorized: bool = True
    revoked: bool = False


def valid_id(value):
    return type(value) is str and ID.fullmatch(value) is not None


def reject(reason):
    return {"status": "rejected", "result": reason, "action_allowed": False}


class Investigator:
    """One trusted owner per session. Only investigate is client-facing."""

    def __init__(self, cases, cache_limit=1024):
        if type(cache_limit) is not int or not 1 <= cache_limit <= 100000:
            raise ValueError("invalid cache limit")
        self._lock = RLock()
        self._cases, self._spent, self._observations = {}, {}, {}
        self._bindings, self._cache = {}, {}
        self._limit, self._busy = cache_limit, False
        for key, case in cases.items():
            self.publish(key, case)

    def publish(self, case_id, case):
        """Owner-only replacement. Corrections require a strictly newer revision."""
        with self._lock:
            if self._busy or not valid_id(case_id) or type(case) is not Case:
                raise ValueError("invalid or stale case")
            old = self._cases.get(case_id)
            if (type(case.revision) is not int or case.revision < 1
                    or old and case.revision <= old.revision
                    or type(case.budget) is not int or not 0 <= case.budget <= 256
                    or type(case.authorized) is not bool or type(case.revoked) is not bool
                    or type(case.probes) is not tuple or len(case.probes) > 256):
                raise ValueError("invalid or stale case")
            names = set()
            for p in case.probes:
                if (type(p) is not Probe or not valid_id(p.name) or p.name in names
                        or not valid_id(p.root) or type(p.scope) is not str
                        or p.scope not in VALUES or type(p.fallback) is not bool
                        or not callable(p.read)):
                    raise ValueError("invalid probe")
                names.add(p.name)
            self._cases[case_id], self._spent[case_id] = case, 0
            self._invalidate(case_id)

    def _invalidate(self, case_id):
        self._observations[case_id] = {}
        for rid in list(self._cache):
            if self._bindings[rid][0] == case_id:
                del self._cache[rid]

    def revoke(self, case_id):
        with self._lock:
            self._cases[case_id] = replace(self._cases[case_id], revoked=True)
            self._invalidate(case_id)

    def investigate(self, case_id: str, request_id: str, goal: str) -> dict:
        with self._lock:
            if self._busy or not valid_id(case_id) or not valid_id(request_id):
                return reject("invalid_request")
            if type(goal) is not str or goal not in GOALS:
                return reject("unsupported_goal")
            case = self._cases.get(case_id)
            if case is None or not case.authorized or case.revoked:
                return reject("unavailable")
            binding = (case_id, goal)
            if request_id in self._bindings:
                if self._bindings[request_id] != binding:
                    return reject("request_id_reused")
                if request_id in self._cache:
                    return json.loads(self._cache[request_id])
            elif len(self._bindings) >= self._limit:
                return reject("request_capacity")
            self._bindings[request_id] = binding
            self._busy = True
            try:
                answer = self._run(case_id, request_id, goal, case)
                if self._cases[case_id] is not case:
                    return reject("unavailable")
                self._cache[request_id] = json.dumps(answer)
                return answer
            except Exception:
                if self._cases.get(case_id) is not case:
                    return reject("unavailable")
                return reject("investigation_error")
            finally:
                self._busy = False

    @staticmethod
    def _read(p):
        try:
            data = p.read()
            if type(data) is dict and len(data) <= 256:
                scope, value, ref = data.get("scope"), data.get("value"), data.get("ref")
                if (type(scope) is str and scope == p.scope
                        and data.get("fresh") is True and data.get("complete") is True
                        and valid_id(ref) and type(value) is str and value in VALUES[scope]):
                    return value, ref
            return "unverified", None
        except Exception:
            return "reader_error", None

    def _run(self, key, rid, goal, case):
        start, memo = self._spent[key], self._observations[key]
        trace, missing, findings = [], [], dict.fromkeys(VALUES, "not_checked")

        def observe(scope):
            primary = [p for p in case.probes if p.scope == scope and not p.fallback]
            required = {p.root for p in primary}
            backups = [p for p in case.probes if p.scope == scope and p.fallback
                       and p.root not in required]
            votes, values = set(), set()
            target = max(1, len(required))
            for channels in (primary, backups):
                if channels is backups and len(votes) >= target:
                    break
                exhausted = False
                for p in channels:
                    if self._cases[key] is not case:
                        raise RuntimeError()
                    reused = p.name in memo
                    if not reused:
                        if self._spent[key] >= case.budget:
                            exhausted = True
                            continue
                        self._spent[key] += 1
                        observation = self._read(p)
                        if self._cases[key] is not case:
                            raise RuntimeError()
                        memo[p.name] = observation
                    state, ref = memo[p.name]
                    item = {"probe": p.name, "root": p.root, "scope": scope,
                            "state": state, "reused": reused}
                    if ref is not None:
                        item["ref"] = ref
                        votes.add(p.root)
                        values.add(state)
                    trace.append(item)
                if len(values) > 1:
                    missing.append(scope + ":reconcile")
                    if exhausted:
                        missing.append(scope + ":budget")
                    return "conflict"
                if exhausted:
                    missing.append(scope + ":budget")
                    return "unknown"
            if len(votes) < target:
                missing.append(scope + ":complete_fresh_evidence")
                return "unknown"
            return next(iter(values))

        findings["network"] = net = observe("network")
        result = {"access": "access_observed", "conflict": "conflict",
                  "unknown": "inconclusive", "blocked": "contained"}[net]
        if goal == GOALS[1]:
            if net == "blocked":
                findings["endpoint"] = endpoint = observe("endpoint")
                result = {"active": "condition_active", "resolved": "condition_resolved",
                          "unknown": "inconclusive", "conflict": "conflict"}[endpoint]
            receipts = [p for p in case.probes if p.scope == "receipt"]
            if receipts and (self._spent[key] < case.budget
                             or any(p.name in memo for p in receipts)):
                findings["receipt"] = observe("receipt")
        return {"case_id": key, "request_id": rid, "revision": case.revision,
                "goal": goal, "findings": findings, "result": result,
                "status": "incomplete" if result in ("inconclusive", "conflict") else "complete",
                "spent": self._spent[key] - start, "revision_spent": self._spent[key],
                "probes": trace, "missing": missing,
                "next_check": missing[0] if missing else None,
                "action_allowed": False}


def builtin_cases():
    def source(name, scope, value, complete=True, fallback=False, root=None):
        def read():
            return {"scope": scope, "value": value, "ref": name + "-1",
                    "fresh": True, "complete": complete}
        return Probe(name, scope, root or name, read, fallback)

    receipt = source("controller", "receipt", "accepted")
    block = source("gateway", "network", "blocked")
    access = source("observer", "network", "access")
    clear = source("host", "endpoint", "resolved")
    lost = source("host", "endpoint", "unknown", False)
    mirror = source("dashboard", "endpoint", "resolved", False, True, "host")
    alternate = source("independent", "endpoint", "unknown", False, True)
    recovered = source("independent-host-check", "endpoint", "resolved", True, True)
    disagreement = source("gateway-mirror", "network", "access", root="gateway")
    offline = source("gateway", "network", "unknown", False)
    return {
        "silent": Case(1, 5, (receipt, block, lost, mirror, alternate)),
        "verified": Case(1, 3, (receipt, block, clear)),
        "active": Case(1, 3, (receipt, block, source("host", "endpoint", "active"))),
        "breach": Case(1, 3, (receipt, access, clear)),
        "conflict": Case(1, 4, (receipt, block, access, clear)),
        "limited": Case(1, 1, (receipt, block, clear)),
        "recovered": Case(1, 4, (receipt, block, lost, recovered)),
        "mirrors": Case(1, 3, (receipt, block, disagreement)),
        "offline": Case(1, 3, (receipt, offline, clear)),
    }


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError()
    return obj


def request(agent, line):
    try:
        if type(line) not in (str, bytes, bytearray) or len(line) > 4096:
            return reject("invalid_request")
        obj = json.loads(line, object_pairs_hook=unique_object)
        if type(obj) is dict and set(obj) == {"case_id", "request_id", "goal"}:
            return agent.investigate(**obj)
    except (ValueError, TypeError, RecursionError, UnicodeError):
        pass
    return reject("invalid_request")


def create_server(agent, registry=None):
    """Only expose the legacy public fixture registry when explicitly supplied."""
    from typing import Annotated, Literal
    from pydantic import Field

    if registry is None:
        from mcp.server.fastmcp import FastMCP
        server = FastMCP("cfa_investigator")
    else:
        import cfa_mcp
        server = cfa_mcp.create_server(registry)

    Identifier = Annotated[str, Field(strict=True, min_length=1, max_length=64,
                                      pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")]

    def cfa_investigate(case_id: Identifier, request_id: Identifier,
                        goal: Literal["VERIFY_CONTAINMENT", "REVIEW_INCIDENT"]) -> dict:
        """Investigate a synthetic case using VERIFY_CONTAINMENT or REVIEW_INCIDENT."""
        return agent.investigate(case_id, request_id, goal)

    cfa_investigate.__annotations__ = {
        "case_id": Identifier,
        "request_id": Identifier,
        "goal": Literal["VERIFY_CONTAINMENT", "REVIEW_INCIDENT"],
        "return": dict,
    }
    server.tool()(cfa_investigate)

    tool = server._tool_manager.get_tool("cfa_investigate")
    model = tool.fn_metadata.arg_model
    model.model_config.update(extra="forbid", strict=True)
    model.model_rebuild(force=True)
    tool.parameters = model.model_json_schema()
    return server


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group(required=True)
    for mode in ("jsonl", "stdio", "demo"):
        modes.add_argument("--" + mode, action="store_true")
    args = parser.parse_args()
    agent = Investigator(builtin_cases())
    if args.stdio:
        import cfa_mcp
        registry = cfa_mcp.build_registry(cfa_mcp.builtin_cases())
        create_server(agent, registry).run(transport="stdio")
    elif args.demo:
        for key in builtin_cases():
            line = json.dumps(dict(case_id=key, request_id="demo-" + key, goal=GOALS[1]))
            print(json.dumps(request(agent, line)))
    else:
        stream = sys.stdin.buffer
        while line := stream.readline(4097):
            if len(line) > 4096:
                while line and not line.endswith(b"\n"):
                    line = stream.readline(4097)
                answer = reject("invalid_request")
            else:
                answer = request(agent, line)
            print(json.dumps(answer, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    main()