"""Read-only synthetic evidence bridge. Source identities are owner-assigned.

The examples assume trusted logical source assignments. They do not establish
authenticity or independence of any real feeds.
"""

import json

import biodiversity
import recovery


FACTS = [
    "confirmed_cents",
    "pending_cents",
    "pending_count",
    "excess_cents",
    "known_outstanding_cents",
    "conflicts",
    "wrong_scope",
    "proof_ok",
    "eligible",
]

SCOPE = [
    "tenant",
    "obligation_id",
    "currency",
    "destination",
    "promise_cents",
]

NOW = 140


def commitment_of(doc):
    return doc["cases"][0]["commitment"]


def sql_facts(doc):
    stage = biodiversity.project(doc)["cases"][0]["stages"][0]
    return {key: stage[key] for key in FACTS}


def recovery_facts(doc):
    commitment = commitment_of(doc)
    stage = recovery.analyze(doc["cases"][0])["stages"][0]
    pending_count = sum(
        receipt.get("status") == "PENDING"
        and receipt.get("currency") == commitment["currency"]
        and receipt.get("destination") == commitment["destination"]
        for receipt in stage["receipts"]
    )
    confirmed = stage["confirmed_cents"]
    proof_ok = stage["proof_ok"]
    return {
        "confirmed_cents": confirmed,
        "pending_cents": stage["pending_cents"],
        "pending_count": pending_count,
        "excess_cents": stage["excess_cents"],
        "known_outstanding_cents": stage["known_outstanding_cents"],
        "conflicts": len(stage["conflicts"]),
        "wrong_scope": len(stage["wrong_scope"]),
        "proof_ok": proof_ok,
        "eligible": (
            proof_ok
            and confirmed == commitment["promise_cents"]
            and pending_count == 0
        ),
    }


def observation(doc, source_id, implementation_id, projection):
    case = doc["cases"][0]
    commitment = commitment_of(doc)
    stage = case["stages"][0]

    def metadata(key):
        return next(
            record[key] for record in (doc, case, stage) if key in record
        )

    return {
        "source_id": source_id,
        "implementation_id": implementation_id,
        "scope": {key: commitment[key] for key in SCOPE},
        "as_of": metadata("as_of"),
        "snapshot": metadata("snapshot"),
        "projection": projection,
    }


def ledger_observations(doc):
    primary = recovery_facts(doc)
    sql = sql_facts(doc)
    if primary != sql:
        raise AssertionError({"recovery": primary, "sql": sql})
    return [
        observation(doc, "ledger", "recovery", primary),
        observation(doc, "ledger", "sql", sql),
    ]


def scenario(ledger_reversed=False, processor_reversed=None):
    ledger = biodiversity.feed(reversed_receipt=ledger_reversed)
    commitment = commitment_of(ledger)
    observations = ledger_observations(ledger)

    if processor_reversed is not None:
        processor = biodiversity.feed(reversed_receipt=processor_reversed)
        observations.append(
            observation(processor, "processor", "sql", sql_facts(processor))
        )

    return {
        "observations": observations,
        "result": biodiversity.corroborate(observations, commitment, NOW),
    }


def demo():
    return {
        "synthetic": True,
        "now": NOW,
        "scenarios": {
            "shared_ledger_only": scenario(),
            "processor_reversal": scenario(False, True),
            "independent_matching": scenario(False, False),
            "independent_reversed": scenario(True, True),
        },
    }


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2, sort_keys=True))
