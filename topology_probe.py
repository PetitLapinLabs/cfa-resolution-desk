"""Enumerate dependency maps and check the installed ecology evaluator."""

import json
from itertools import combinations, product

from ecology import evaluate


ROOTS = ("r1", "r2", "r3")
SOURCES = ("A", "B", "C")
SUBSETS = tuple(
    frozenset(group)
    for size in range(1, len(ROOTS) + 1)
    for group in combinations(ROOTS, size)
)
PAIRS = tuple(combinations(SOURCES, 2))


def manifest_for(roots):
    return {
        "tenant": "probe",
        "work_id": "topology",
        "domain": "refund",
        "channels": {source: source for source in SOURCES},
        "dependencies": {
            **{root: [] for root in ROOTS},
            **{source: sorted(roots[source]) for source in SOURCES},
        },
        "facts": [
            {"id": "eligible", "expected": True, "sources": list(SOURCES)}
        ],
        "max_age": 60,
        "authority": {"epoch": 1, "granted": True},
    }


def observations_for(manifest):
    return [
        {
            "channel": source,
            "payload": {
                "tenant": manifest["tenant"],
                "work_id": manifest["work_id"],
                "fact": "eligible",
                "value": True,
                "revision": 1,
                "observed_at": 100,
            },
        }
        for source in SOURCES
    ]


def independent_pairs(roots, unavailable):
    return [
        (left, right)
        for left, right in PAIRS
        if roots[left].isdisjoint(roots[right])
        and roots[left].isdisjoint(unavailable)
        and roots[right].isdisjoint(unavailable)
    ]


def check(roots, outage=None):
    unavailable = [] if outage is None else [outage]
    pairs = independent_pairs(roots, unavailable)
    expected = bool(pairs)
    manifest = manifest_for(roots)
    context = {
        "as_of": 100,
        "unavailable": unavailable,
        "proposal_epoch": 1,
    }
    report = evaluate(manifest, observations_for(manifest), context)
    actual = (
        report["evidence_ready"],
        report["authority_current"],
        report["action_ready"],
    )
    if actual != (expected, True, expected):
        raise AssertionError(
            {
                "roots": {key: sorted(group) for key, group in roots.items()},
                "outage": outage,
                "expected_pairs": pairs,
                "actual": actual,
                "report": report,
            }
        )
    return expected


def main():
    maps = independent = misses = survivors = 0
    for assignment in product(SUBSETS, repeat=len(SOURCES)):
        roots = dict(zip(SOURCES, assignment))
        maps += 1
        has_pair = check(roots)
        independent += int(has_pair)

        greedy = [SOURCES[0]]
        used = set(roots[greedy[0]])
        for source in SOURCES[1:]:
            if used.isdisjoint(roots[source]):
                greedy.append(source)
                used.update(roots[source])
        misses += int(has_pair and len(greedy) < 2)

        # Materialize all checks so a failed outage never skips later calls.
        outage_results = [check(roots, root) for root in ROOTS]
        survivors += int(all(outage_results))

    counts = (maps, independent, misses, survivors)
    expected_counts = (343, 168, 30, 6)
    if counts != expected_counts:
        raise AssertionError((counts, expected_counts))

    summary = {
        "maps": maps,
        "independent_pair": independent,
        "greedy_a_misses": misses,
        "survive_any_root_loss": survivors,
        "verified": True,
    }
    print(json.dumps(summary, separators=(",", ":")))


if __name__ == "__main__":
    main()
