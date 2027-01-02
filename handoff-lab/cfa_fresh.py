# SPDX-License-Identifier: MIT
"""Offline freshness-bound assessment. Only the trusted host supplies time."""
import argparse
import json
import time

import cfa_resume as resume
import cfa_review as consumer


def _now():
    return time.time_ns() // 1_000_000_000


def _seconds(value):
    return type(value) is int and 0 <= value < 2**63


def _hold(reason="unavailable", check="ask_host_to_verify_incident_and_clock"):
    return dict(status="hold", reason=reason, next_check=check,
                action_allowed=False, turns=0, fresh_turns=0,
                replay_turns=0, total_charged=0)


def _state(db):
    db.execute("""CREATE TABLE IF NOT EXISTS cfa_fresh(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),
        revision INTEGER NOT NULL, valid_from INTEGER NOT NULL,
        valid_until INTEGER NOT NULL, high_water INTEGER NOT NULL
    ) STRICT""")
    db.execute("INSERT OR IGNORE INTO cfa_fresh VALUES(1,0,0,0,-1)")
    return db.execute("SELECT revision,valid_from,valid_until,high_water "
                      "FROM cfa_fresh WHERE singleton=1").fetchone()


def bind(path, case_id, revision, valid_from, valid_until):
    """Trusted host only. Invalid or duplicate bindings raise ValueError."""
    with resume._transaction(path) as db:
        key, case, revoked, *_ = resume._load(db)
        if not (type(case_id) is str and case_id == key and not revoked
                and type(revision) is int and revision == case.revision
                and _seconds(valid_from) and _seconds(valid_until)
                and valid_from < valid_until and revision > _state(db)[0]):
            raise ValueError("invalid freshness binding")
        db.execute("UPDATE cfa_fresh SET revision=?,valid_from=?,valid_until=? "
                   "WHERE singleton=1", (revision, valid_from, valid_until))


def fresh_review(path, case_id, *, clock=_now):
    """Assess under one writer lock. Clock injection is a host capability."""
    try:
        with resume._transaction(path) as db:
            key, case, revoked, *_ = resume._load(db)
            if type(case_id) is not str or key != case_id or revoked:
                return _hold()
            revision, start, end, high = _state(db)
            failure = None

            def guard():
                nonlocal high, failure
                if failure is not None:
                    raise ValueError
                try:
                    now = clock()
                    if not _seconds(now) or now < high:
                        raise ValueError
                except Exception:
                    failure = _hold("clock", "ask_host_to_verify_clock")
                    raise
                high = now
                if revision != case.revision:
                    failure = _hold("unbound", "ask_host_to_bind_current_evidence")
                elif now < start:
                    failure = _hold("future", "ask_host_to_verify_valid_from")
                elif now >= end:
                    failure = _hold("expired", "ask_host_for_newer_evidence")
                if failure is not None:
                    raise ValueError

            def turn(obj):
                nonlocal failure
                guard()
                try:
                    return resume._turn(db, obj)
                except Exception:
                    failure = _hold()
                    raise

            db.execute("SAVEPOINT assessment")
            try:
                guard()
                result = consumer.review(turn, key)
                guard()
                if (result["status"] != "reviewed"
                        or result["action_allowed"] is not False
                        or result["revision"] != revision):
                    raise ValueError
            except Exception:
                db.execute("ROLLBACK TO assessment")
                result = failure or _hold()
            db.execute("RELEASE assessment")
            db.execute("UPDATE cfa_fresh SET high_water=? WHERE singleton=1",
                       (high,))
        return result
    except Exception:
        return _hold()


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--db", required=True)
    parser.add_argument("--case-id", required=True)
    args = parser.parse_args()
    print(json.dumps(fresh_review(args.db, args.case_id),
                     separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    main()
