"""Offline CFA handoff lab. Synthetic roles, no network or funds."""
import argparse
import json
import os
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

import lab

KEY = ("T1", "refund-001")
TOTAL, PRIOR, DEST = 8000, 5000, "card"
GRANT = ("worker-A", 1, TOTAL - PRIOR, DEST, "request-001")
SCRIPT = Path(__file__).resolve()


@contextmanager
def database(path, mode="rw"):
    uri = path.resolve().as_uri() + "?mode=" + mode
    with closing(sqlite3.connect(uri, uri=True, timeout=2)) as db:
        with db:
            if mode != "ro":
                db.execute("BEGIN IMMEDIATE")
            yield db


def initialize(root, fixture):
    processor = root / "processor.sqlite"
    journal = root / "journal.sqlite"
    if not root.is_dir() or processor.exists() or journal.exists():
        raise ValueError("need existing unused session directory")
    with database(processor, "rwc") as db:
        db.execute("""CREATE TABLE obligations(
            tenant TEXT, obligation TEXT, destination TEXT, total INTEGER,
            approved INTEGER, epoch INTEGER, complete INTEGER, pending INTEGER,
            PRIMARY KEY(tenant, obligation))""")
        db.execute("""CREATE TABLE receipts(
            tenant TEXT, obligation TEXT, request TEXT, cents INTEGER,
            destination TEXT, PRIMARY KEY(tenant, obligation, request))""")
        for action in ("UPDATE", "DELETE"):
            db.execute(f"""CREATE TRIGGER immutable_{action} BEFORE {action}
                ON receipts BEGIN SELECT RAISE(ABORT, 'immutable'); END""")
        db.execute("INSERT INTO obligations VALUES(?,?,?,?,?,?,?,?)",
                   (*KEY, DEST, TOTAL, 1, 1, int(fixture != "incomplete"),
                    int(fixture == "pending")))
        db.execute("INSERT INTO receipts VALUES(?,?,?,?,?)",
                   (*KEY, "prior", PRIOR, DEST))
        if fixture == "wrong":
            # TEST ONLY: independent processor supplied a bad receipt.
            db.execute("INSERT INTO receipts VALUES(?,?,?,?,?)",
                       (*KEY, GRANT[-1], TOTAL - PRIOR, "bank"))
    with database(journal, "rwc") as db:
        db.execute("""CREATE TABLE journal(
            tenant TEXT, obligation TEXT, total INTEGER, destination TEXT,
            state TEXT, PRIMARY KEY(tenant, obligation))""")
        db.execute("INSERT INTO journal VALUES(?,?,?,?,?)",
                   (*KEY, TOTAL, DEST, "READY"))
    return {"fixture": fixture, "state": "READY"}


def snapshot(db, key):
    row = db.execute("""SELECT destination,total,approved,epoch,complete,pending
        FROM obligations WHERE tenant=? AND obligation=?""", key).fetchone()
    if row is None:
        raise ValueError("unknown obligation")
    dest, total, approved, epoch, complete, pending = row
    receipts = db.execute("""SELECT request,cents,destination FROM receipts
        WHERE tenant=? AND obligation=? ORDER BY request""", key).fetchall()
    if (not isinstance(dest, str) or not dest or
            any(type(n) is not int for n in
                (total, approved, epoch, complete, pending)) or
            total <= 0 or approved not in (0, 1) or epoch < 1 or
            complete not in (0, 1) or pending < 0 or
            any(not isinstance(r, str) or not r or type(c) is not int or
                c <= 0 or not isinstance(d, str) or not d
                for r, c, d in receipts) or
            len({r for r, _, _ in receipts}) != len(receipts)):
        raise ValueError("invalid processor data")
    return dict(destination=dest, total=total, approved=approved, epoch=epoch,
                complete=complete, pending=pending, receipts=receipts,
                settled=sum(c for _, c, _ in receipts),
                effects=sum(r != "prior" for r, _, _ in receipts))


def valid(s, total, dest):
    return (s["complete"] == 1 and s["pending"] == 0 and
            s["total"] == total and s["destination"] == dest and
            all(d == dest for _, _, d in s["receipts"]))


def process(root, actor, epoch, cents, destination, request):
    with database(root / "processor.sqlite") as db:
        s = snapshot(db, KEY)
        actor_ok = actor == "worker-A"
        approval_ok = (s["approved"] == 1 and type(epoch) is int and
                       epoch == s["epoch"])
        solvent = (type(cents) is int and cents > 0 and
                   s["settled"] + cents == s["total"])
        allowed = lab.gate(actor_ok, approval_ok, solvent)
        if not (allowed and actor_ok and approval_ok and solvent and
                valid(s, TOTAL, DEST) and destination == DEST and
                isinstance(request, str) and request and
                all(r != request for r, _, _ in s["receipts"])):
            return "DENIED"
        db.execute("INSERT INTO receipts VALUES(?,?,?,?,?)",
                   (*KEY, request, cents, destination))
    return "COMMITTED"


def revoke(root):
    with database(root / "processor.sqlite") as db:
        changed = db.execute("""UPDATE obligations SET approved=0,epoch=epoch+1
            WHERE tenant=? AND obligation=?""", KEY)
        if changed.rowcount != 1:
            raise ValueError("missing authority")
        return {"epoch": snapshot(db, KEY)["epoch"], "approved": 0}


def local(db):
    row = db.execute("""SELECT tenant,obligation,total,destination,state
        FROM journal WHERE tenant=? AND obligation=?""", KEY).fetchone()
    if not row or row[:4] != (*KEY, TOTAL, DEST):
        raise ValueError("invalid local obligation")
    return row


def mark(root, state):
    with database(root / "journal.sqlite") as db:
        old = local(db)[-1]
        if old != "CLOSED":
            db.execute("UPDATE journal SET state=? WHERE tenant=? AND obligation=?",
                       (state, *KEY))
        return {"state": "CLOSED" if old == "CLOSED" else state}


def send(root, crash=False):
    with database(root / "journal.sqlite") as db:
        state = local(db)[-1]
        if state != "READY":
            return {"send": "REFUSED", "state": state}
        db.execute("UPDATE journal SET state='INFLIGHT' WHERE tenant=? AND obligation=?",
                   KEY)
    try:
        result = process(root, *GRANT)
    except (sqlite3.Error, OSError, ValueError):
        result = "UNKNOWN"
    if result == "COMMITTED" and crash:
        os._exit(73)
    return {"send": result, **mark(root, "CLOSED" if result == "COMMITTED"
                                   else result)}


def inspect(root, reconcile=False):
    with database(root / "journal.sqlite", "ro") as db:
        tenant, obligation, total, dest, state = local(db)
    try:
        with database(root / "processor.sqlite", "ro") as db:
            db.execute("BEGIN")
            s = snapshot(db, (tenant, obligation))
        exact = valid(s, total, dest) and s["settled"] == total
        absent = (valid(s, total, dest) and
                  s["receipts"] == [("prior", PRIOR, dest)])
        lookup = "EXACT" if exact else "ABSENT" if absent else "UNKNOWN"
    except (sqlite3.Error, OSError, ValueError):
        s, lookup = None, "UNKNOWN"
    if reconcile:
        state = mark(root, "CLOSED" if lookup == "EXACT" else "UNKNOWN")["state"]
    return {"state": state, "lookup": lookup, "processor": s}


def worker(root, *args):
    return subprocess.run(
        [sys.executable, "-B", str(SCRIPT), "--session", str(root),
         "--json", *args], capture_output=True, text=True)


def demo():
    steps = []
    with tempfile.TemporaryDirectory() as folder:
        for args in [("--init",), ("--status",), ("--send", "--crash"),
                     ("--status",), ("--revoke",), ("--reconcile",),
                     ("--send",), ("--status",)]:
            p = worker(Path(folder), *args)
            if p.returncode != (73 if "--crash" in args else 0):
                raise RuntimeError(p.stderr or p.stdout or "unexpected exit")
            steps.append({"args": args, "exit": p.returncode,
                          "result": json.loads(p.stdout) if p.stdout else None})
    return steps


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    for name in ("init", "send", "revoke", "reconcile", "status", "demo"):
        actions.add_argument("--" + name, action="store_true")
    parser.add_argument("--fixture", default="normal",
                        choices=["normal", "pending", "wrong", "incomplete"])
    parser.add_argument("--crash", action="store_true")
    parser.add_argument("--json", action="store_true")
    a = parser.parse_args()
    if (not a.demo and not a.session) or (a.crash and not a.send):
        parser.error("session required outside demo; crash requires send")
    root = a.session
    if a.demo:
        result = demo()
    elif a.init:
        result = initialize(root, a.fixture)
    elif a.revoke:
        result = revoke(root)
    elif a.send:
        result = send(root, a.crash)
    else:
        result = inspect(root, a.reconcile)
    print(json.dumps(result, indent=None if a.json else 2))


if __name__ == "__main__":
    main()
