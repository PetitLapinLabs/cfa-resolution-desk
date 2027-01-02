"""Persistent, offline synthetic CFA dialogue for one incident per SQLite file.

Trusted host API:
    initialize(path, case_id, fixture, revision=1, capacity=1024)
    publish(path, fixture, revision)
    revoke(path)

Agent API: Agent(path).turn(obj). CLI: python cfa_resume.py --db PATH

Assumes a trusted, intact local filesystem, database and unchanged builtin
fixtures and dialogue implementation. No access control, rollback protection,
live clients, network operations or action authority. Only committed turns
survive. A crash before commit may cause offline probes to be read again.
Reconstruction costs time proportional to the bounded request journal.
"""

import argparse
import json
import sqlite3
import sys
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path

from cfa_dialogue import Dialogue, INTENTS, request
from cfa_investigate import builtin_cases, reject, unique_object, valid_id


def _require(condition):
    if not condition:
        raise ValueError("invalid or unavailable incident state")


def _fixture(name, revision):
    cases = builtin_cases()
    _require(type(name) is str and name in cases)
    _require(type(revision) is int and 1 <= revision < 2**63)
    return replace(cases[name], revision=revision)


@contextmanager
def _transaction(path):
    uri = Path(path).absolute().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=1.0,
                                 isolation_level=None)) as db:
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise


def initialize(path, case_id, fixture, revision=1, capacity=1024):
    """Create a new incident file exclusively. Never overwrite an existing file."""
    _require(valid_id(case_id))
    _fixture(fixture, revision)
    _require(type(capacity) is int and 1 <= capacity <= 1024)
    path = Path(path).absolute()
    with path.open("xb"):
        pass
    with _transaction(path) as db:
        db.execute("""CREATE TABLE incident(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            case_id TEXT NOT NULL, fixture TEXT NOT NULL,
            revision INTEGER NOT NULL, revoked INTEGER NOT NULL,
            capacity INTEGER NOT NULL, bindings TEXT NOT NULL,
            journal TEXT NOT NULL, observations TEXT NOT NULL
        ) STRICT""")
        db.execute("INSERT INTO incident VALUES(1,?,?,?,0,?,'{}','[]','{}')",
                   (case_id, fixture, revision, capacity))


def _load(db):
    rows = db.execute("SELECT * FROM incident LIMIT 2").fetchall()
    _require(len(rows) == 1)
    one, key, name, rev, revoked, cap, bindings, journal, observations = rows[0]
    _require(one == 1 and valid_id(key) and revoked in (0, 1))
    _require(type(cap) is int and 1 <= cap <= 1024)
    case = _fixture(name, rev)
    raw = (bindings, journal, observations)
    _require(all(type(x) is str and len(x) <= 262144 for x in raw))
    bindings, journal, observations = (
        json.loads(x, object_pairs_hook=unique_object) for x in raw
    )
    _require(type(bindings) is dict and len(bindings) <= cap)
    _require(type(journal) is list and len(journal) <= len(bindings))
    _require(type(observations) is dict and len(observations) <= case.budget)
    for rid, item in bindings.items():
        _require(valid_id(rid) and type(item) is list and len(item) == 3)
        intent, last, prior = item
        _require(type(intent) is str and intent in INTENTS)
        _require(type(last) is int and 1 <= last <= rev)
        _require(prior is None or (type(prior) is int and 1 <= prior < last))
    _require(all(valid_id(rid) for rid in journal))
    _require(len(set(journal)) == len(journal))
    current = {rid for rid, (_, last, _) in bindings.items() if last == rev}
    _require(set(journal) == (set() if revoked else current))
    _require(not revoked or not observations)
    probes = {p.name: p for p in case.probes}
    for name, data in observations.items():
        _require(name in probes and type(data) is dict)
        _require(set(data) == {"scope", "value", "ref", "fresh", "complete"})
        _require(data["scope"] == probes[name].scope and valid_id(data["ref"]))
        _require(valid_id(data["value"]) and type(data["fresh"]) is bool
                 and type(data["complete"]) is bool)
    return key, case, revoked, cap, bindings, journal, observations


def publish(path, fixture, revision):
    """Replace the current fixture with a strictly newer trusted revision."""
    _fixture(fixture, revision)
    with _transaction(path) as db:
        _, case, revoked, *_ = _load(db)
        _require(not revoked and revision > case.revision)
        db.execute("UPDATE incident SET fixture=?,revision=?,journal='[]',"
                   "observations='{}' WHERE singleton=1", (fixture, revision))


def revoke(path):
    """Permanently revoke this incident, retaining its request bindings."""
    with _transaction(path) as db:
        _load(db)
        db.execute("UPDATE incident SET revoked=1,journal='[]',"
                   "observations='{}' WHERE singleton=1")


def _turn(db, obj):
    key, case, revoked, cap, bindings, journal, observations = _load(db)
    if type(obj) is not dict or set(obj) != {"case_id", "request_id", "intent"}:
        return reject("invalid_request")
    rid, intent = obj["request_id"], obj["intent"]
    if not valid_id(obj["case_id"]) or not valid_id(rid) or type(intent) is not str:
        return reject("invalid_request")
    if intent not in INTENTS:
        return reject("unsupported_intent")
    if revoked or obj["case_id"] != key:
        return reject("unavailable")
    if rid in bindings and bindings[rid][0] != intent:
        return reject("request_id_reused")
    if rid not in bindings and len(bindings) >= cap:
        return reject("request_capacity")

    restoring, failed, seen = True, False, set()

    def reader(probe):
        def read():
            nonlocal failed
            name = probe.name
            seen.add(name)
            if name not in observations:
                failed = True
                if restoring:
                    return None
                observations[name] = probe.read()
                failed = False
            return observations[name]
        return read

    wrapped = tuple(replace(p, read=reader(p)) for p in case.probes)
    dialogue = Dialogue({key: replace(case, probes=wrapped)}, cache_limit=cap)
    for old in journal:
        answer = dialogue.turn(dict(case_id=key, request_id=old, intent=bindings[old][0]))
        _require(not failed and answer["status"] != "rejected")
    _require(seen == set(observations))
    restoring = False
    _, previous, prior = bindings.get(rid, (None, None, None))
    answer = dialogue.turn(dict(case_id=key, request_id=rid, intent=intent))
    _require(not failed and answer["status"] != "rejected")
    _require(answer["action_allowed"] is False and answer["revision"] == case.revision)
    _require(answer["replay"] is (previous == case.revision))
    if answer["replay"]:
        answer["retracts_revision"] = prior
    else:
        answer["retracts_revision"] = previous
        bindings[rid] = [intent, case.revision, previous]
        journal.append(rid)
        values = tuple(json.dumps(x, separators=(",", ":"), allow_nan=False)
                       for x in (bindings, journal, observations))
        _require(db.execute("UPDATE incident SET bindings=?,journal=?,observations=? "
                            "WHERE singleton=1", values).rowcount == 1)
        _load(db)
    return answer


class Agent:
    def __init__(self, path):
        self._path = Path(path).absolute()

    def turn(self, obj):
        try:
            with _transaction(self._path) as db:
                answer = _turn(db, obj)
            return answer
        except Exception:
            return reject("unavailable")


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--db", required=True)
    agent = Agent(parser.parse_args().db)
    stream = sys.stdin.buffer
    while line := stream.readline(4097):
        if len(line) > 4096:
            while line and not line.endswith(b"\n"):
                line = stream.readline(4097)
            answer = reject("invalid_request")
        else:
            answer = request(agent, line)
        print(json.dumps(answer, separators=(",", ":"), allow_nan=False), flush=True)


if __name__ == "__main__":
    main()