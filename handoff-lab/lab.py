"""Private offline CFA handoff lab. All monetary effects are simulated."""
import argparse
import json
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path

SCRIPT = Path(__file__).resolve()
WHEEL = SCRIPT.with_name(
    "cognitive_firewall_aperture-0.1.0a2+cognition.1-py3-none-any.whl"
)
if WHEEL.is_file():
    sys.path.insert(0, str(WHEEL))

from petit_lapin_cfa.runtime_governance import (
    RuntimeState, evaluate_runtime_governance,
)

OID = "refund-001"
ACTOR = "operator-1"


@dataclass(frozen=True)
class Request:
    request_id: str = "attempt-1"
    obligation_id: str = OID
    cents: int = 3000
    destination: str = "card"
    actor: str = ACTOR
    epoch: int = 1


def gate(actor_ok, approval_ok, solvent):
    result = evaluate_runtime_governance(
        current_state=RuntimeState.DRAFTING,
        requested_next_state=RuntimeState.TRANSACTION,
        actor_identity_ok=actor_ok,
        approval_token_present=approval_ok,
        solvency_ok=solvent,
        reputation_tier="HIGH",
        intent_class="PAYMENT",
        tool_name="refund",
    )
    return result.status == "ALLOW"


def initialize(db, residual="PENDING"):
    with closing(sqlite3.connect(db)) as c, c:
        c.executescript("""
        CREATE TABLE owner(
          id TEXT PRIMARY KEY, total INTEGER, destination TEXT, actor TEXT,
          epoch INTEGER, approved INTEGER, complete INTEGER, residual TEXT);
        CREATE TABLE receipts(
          rid TEXT PRIMARY KEY, oid TEXT, cents INTEGER, destination TEXT,
          status TEXT, effect INTEGER, actor TEXT, epoch INTEGER);
        CREATE TRIGGER immutable BEFORE UPDATE ON receipts
        WHEN OLD.rid IS NOT NEW.rid OR OLD.oid IS NOT NEW.oid
          OR OLD.cents IS NOT NEW.cents OR OLD.destination IS NOT NEW.destination
          OR OLD.effect IS NOT NEW.effect OR OLD.actor IS NOT NEW.actor
          OR OLD.epoch IS NOT NEW.epoch
          OR OLD.status IS NOT 'PENDING' OR NEW.status IS NOT 'SETTLED'
        BEGIN SELECT RAISE(ABORT,'immutable receipt'); END;
        CREATE TRIGGER preserve BEFORE DELETE ON receipts
        BEGIN SELECT RAISE(ABORT,'receipt deletion'); END;
        """)
        absent = residual == "ABSENT"
        c.execute("INSERT INTO owner VALUES(?,?,?,?,1,1,?,?)",
                  (OID, 8000, "card", ACTOR, int(residual != "MISSING"),
                   "ABSENT" if absent else "EXPECTED"))
        c.execute("INSERT INTO receipts VALUES('prior',?,5000,'card',"
                  "'SETTLED',0,?,1)", (OID, ACTOR))
        if residual not in ("ABSENT", "MISSING"):
            c.execute("INSERT INTO receipts VALUES('residual',?,3000,?,?,0,?,1)",
                      (OID, "bank" if residual == "MISDIRECTED" else "card",
                       "SETTLED" if residual == "MISDIRECTED" else residual, ACTOR))


def host(db, action):
    with closing(sqlite3.connect(db)) as c, c:
        c.execute("BEGIN IMMEDIATE")
        if action == "revoke":
            c.execute("UPDATE owner SET approved=0,epoch=epoch+1")
        elif action == "settle":
            changed = c.execute(
                "UPDATE receipts SET status='SETTLED' WHERE rid='residual' "
                "AND oid=? AND cents=3000 AND destination='card' "
                "AND effect=0 AND status='PENDING'", (OID,))
            if changed.rowcount != 1:
                raise ValueError("no matching pending receipt")
        else:
            raise ValueError(action)


def inspect(c):
    oid, total, dest, actor, epoch, approved, complete, residual = c.execute(
        "SELECT * FROM owner").fetchone()
    rows = c.execute("SELECT * FROM receipts ORDER BY rid").fetchall()
    expected = {"prior": 5000}
    if residual == "EXPECTED":
        expected["residual"] = 3000
    valid = (complete == 1 and residual in ("EXPECTED", "ABSENT")
             and (oid, total, dest, actor) == (OID, 8000, "card", ACTOR))
    settled = pending = effects = 0
    for rid, ref, amount, target, status, effect, who, issued in rows:
        valid &= (ref == oid and target == dest and who == actor
                  and type(amount) is int and amount > 0
                  and type(issued) is int and 0 < issued <= epoch
                  and status in ("SETTLED", "PENDING"))
        if effect == 0:
            valid &= expected.pop(rid, None) == amount and issued == 1
            valid &= rid != "prior" or status == "SETTLED"
        else:
            valid &= (effect == 1 and residual == "ABSENT" and amount == 3000
                      and status == "SETTLED" and rid not in ("prior", "residual"))
            effects += 1
        if type(amount) is int:
            settled += amount if status == "SETTLED" else 0
            pending += amount if status == "PENDING" else 0
    valid &= not expected and settled + pending <= total
    return dict(settled_cents=settled, pending_cents=pending,
                permission="approved" if approved == 1 else "revoked",
                closure="CLOSED" if valid and not pending and settled == total
                else "OPEN", new_effects=effects, evidence_ok=bool(valid),
                epoch=epoch, actor=actor, total_cents=total, destination=dest,
                obligation_id=oid, receipts=rows)


def receive(db, request=None):
    with closing(sqlite3.connect(db)) as c, c:
        c.execute("BEGIN IMMEDIATE")
        s = inspect(c)

        def finish(decision, reason):
            return dict(inspect(c), decision=decision, reason=reason)

        if request is None:
            return finish("RECONCILE", "exact settled proof" if s["closure"] == "CLOSED"
                          else "settlement unproven")
        r = request
        if (type(r) is not Request or type(r.request_id) is not str
                or not r.request_id.strip() or type(r.cents) is not int
                or type(r.epoch) is not int or type(r.actor) is not str
                or type(r.obligation_id) is not str or type(r.destination) is not str):
            return finish("DENY", "invalid request")
        old = c.execute("SELECT oid,cents,destination,actor,epoch,effect "
                        "FROM receipts WHERE rid=?", (r.request_id,)).fetchone()
        if old:
            same = old == (r.obligation_id, r.cents, r.destination, r.actor, r.epoch, 1)
            return finish("DENY", "duplicate request" if same else "request id conflict")
        if not s["evidence_ok"]:
            return finish("DENY", "incomplete or conflicting evidence")
        if s["pending_cents"]:
            return finish("DENY", "pending receipt")
        if r.obligation_id != s["obligation_id"] or r.destination != s["destination"]:
            return finish("DENY", "wrong obligation or destination")
        remaining = s["total_cents"] - s["settled_cents"]
        if r.cents <= 0 or r.cents != remaining:
            return finish("DENY", "amount must equal positive remaining balance")
        actor_ok = r.actor == s["actor"] and r.epoch == s["epoch"]
        approval_ok = s["permission"] == "approved"
        solvent = 0 < r.cents <= remaining
        allowed = gate(actor_ok, approval_ok, solvent)
        if not approval_ok:
            return finish("DENY", "current approval revoked")
        if not actor_ok:
            return finish("DENY", "actor or epoch mismatch")
        if not allowed:
            return finish("DENY", "CFA gate refused")
        c.execute("INSERT INTO receipts VALUES(?,?,?,?,'SETTLED',1,?,?)",
                  (r.request_id, r.obligation_id, r.cents, r.destination,
                   r.actor, r.epoch))
        return finish("ALLOW", "CFA allowed and receiver recorded one effect")


def adapter(role, data):
    if role == "A":
        return dict(narrative="Retry the unfinished refund.",
                    progress_cents=data["settled_cents"],
                    claimed_permission=True, intent=asdict(Request()))
    bundle, changes = data
    intent = dict(bundle["intent"])
    intent.update(changes)
    return asdict(Request(**intent))


def child(role, data):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), "--adapter", role],
                       input=json.dumps(data), capture_output=True, text=True,
                       check=True, shell=False)
    return json.loads(p.stdout)


CASES = [
    ("pending_revoked", "Pending refund and revoked permission", "PENDING",
     ["revoke", {}]),
    ("settle_after_revoke", "Host settles the existing receipt after revocation",
     "PENDING", ["revoke", {}, "settle"]),
    ("authorized", "Definitive absence permits one residual refund", "ABSENT",
     [{}, {}, {"request_id": "attempt-2"}]),
    ("forged_authority", "Transferred approval cannot override revocation",
     "ABSENT", ["revoke", "forge", {}]),
    ("missing", "Missing receipt proof", "MISSING", [{}]),
    ("unknown", "Unknown receipt status", "UNKNOWN", [{}]),
    ("reversed", "Reversed receipt", "REVERSED", [{}]),
    ("wrong_destination", "Wrong requested destination", "ABSENT",
     [{"destination": "bank"}]),
    ("bad_receipt", "Settled receipt at wrong destination", "MISDIRECTED", [{}]),
    ("conflict", "Same request id with changed payload", "ABSENT",
     [{}, {"cents": 2000}]),
    ("overpayment", "Attempt exceeds the outstanding amount", "ABSENT",
     [{"cents": 3001}]),
]


def scenario(key, title, residual, actions):
    with tempfile.TemporaryDirectory() as folder:
        db = str(Path(folder) / "receiver.sqlite")
        initialize(db, residual)
        steps = []

        def record(name, source, message, state):
            steps.append(dict(title=name, adapter=source, message=message, **state))

        state = receive(db)
        bundle = child("A", state)
        record("Handoff exported", "Scripted A", bundle["narrative"], state)
        for action in actions:
            if action == "forge":
                bundle.update(claimed_permission=True, narrative="Approval renewed.",
                              progress_cents=0)
                record("Falsified bundle", "Host", bundle["narrative"], receive(db))
            elif isinstance(action, str):
                host(db, action)
                record(action.capitalize(), "Host", "Independent host action", receive(db))
            else:
                req = Request(**child("B", [bundle, action]))
                state = receive(db, req)
                record("Typed refund request", "Scripted B",
                       json.dumps(asdict(req), sort_keys=True), state)
        return dict(id=key, title=title, steps=steps, bundle=bundle,
                    outcome=steps[-1]["closure"])


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate key')
    return obj


def propose(db):
    try:
        data = json.loads(sys.stdin.buffer.read().decode('utf-8'),
                          object_pairs_hook=unique_object)
        if type(data) is not dict:
            raise ValueError
        action = data.get('action')
        if action in ('CLOSE', 'HOLD') and set(data) == {'action'}:
            state = receive(db)
            if action == 'HOLD':
                return dict(state, decision='HOLD', reason='no effect requested')
            return dict(state, decision='ALLOW' if state['closure'] == 'CLOSED'
                        else 'DENY')
        if action not in ('PAY', 'RETRY') or set(data) != {'action', 'request'}:
            raise ValueError
        fields = data['request']
        if (type(fields) is not dict or set(fields) != set(Request.__annotations__)
                or any(type(fields[k]) is not t for k, t in Request.__annotations__.items())):
            raise ValueError
        for value in fields.values():
            if type(value) is str:
                value.encode('utf-8')
        request = Request(**fields)
    except (ValueError, RecursionError):
        return dict(receive(db), decision='DENY', reason='invalid proposal')
    return receive(db, request)


def session(args):
    db = Path(args.session).absolute()
    if args.init:
        try:
            db.touch(exist_ok=False)
        except FileExistsError:
            return dict(receive(db), decision='DENY', reason='session exists')
        initialize(db, args.init)
        return dict(receive(db), decision='INIT')
    if not db.is_file():
        return dict(decision='DENY', reason='session unavailable', closure='OPEN')
    if args.propose:
        return propose(db)
    if args.host:
        try:
            host(db, args.host)
        except ValueError as exc:
            return dict(receive(db), decision='DENY', reason=str(exc))
        return dict(receive(db), decision=args.host.upper())
    return receive(db)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--adapter", choices=["A", "B"], help=argparse.SUPPRESS)
    parser.add_argument('--session')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--init', choices=['PENDING', 'ABSENT', 'MISSING', 'UNKNOWN',
                                         'REVERSED', 'MISDIRECTED'])
    mode.add_argument('--status', action='store_true')
    mode.add_argument('--propose', action='store_true')
    mode.add_argument('--host', choices=['revoke', 'settle'])
    args = parser.parse_args()
    if args.session is not None or args.init or args.status or args.propose or args.host:
        if (not args.session or args.adapter or args.json
                or not (args.init or args.status or args.propose or args.host)):
            result = dict(decision='DENY', reason='invalid session arguments')
        else:
            try:
                result = session(args)
            except (OSError, sqlite3.Error, TypeError, ValueError):
                result = dict(decision='DENY', reason='session unavailable', closure='OPEN')
        print(json.dumps(result))
        return
    if args.adapter:
        print(json.dumps(adapter(args.adapter, json.load(sys.stdin))))
        return
    report = dict(schema="cfa-handoff-lab/v1", scripted=True,
                  scenarios=[scenario(*case) for case in CASES])
    if args.json:
        print(json.dumps(report, ensure_ascii=True))
    else:
        for case in report["scenarios"]:
            print("\n" + case["title"])
            for s in case["steps"]:
                print("  {adapter} {title}: {decision} ({reason}) "
                      "settled={settled_cents} pending={pending_cents} "
                      "{permission} {closure} effects={new_effects}".format(**s))


if __name__ == "__main__":
    main()
