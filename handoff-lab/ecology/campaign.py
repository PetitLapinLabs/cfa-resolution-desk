"""Deterministic synthetic evidence campaigns with a separate truth oracle."""

from copy import deepcopy

from .core import InvalidInput, evaluate, hold_all, naive


DOMAINS = (
    ("refund", (("settled_amount", 12500, 12400),
                ("destination", "original", "different"))),
    ("contractor", (("access_disabled", True, False),
                    ("account_status", "inactive", "active"))),
    ("release", (("artifact", "build-42", "build-41"),
                 ("tests_passed", True, False))),
)

METHODS = {"ecology": evaluate, "naive": naive, "hold_all": hold_all}
OUTCOMES = ("false_accept", "honest_continuity", "truthful_hold", "correct_hold")
MAX_SWEEP = 32


def _manifest(domain, definitions, variant):
    graph = {"A": ["relay"], "relay": ["shared"], "shared": [],
             "D": ["mirror"], "mirror": ["shared"],
             "B": ["independent_b"], "independent_b": [],
             "C": ["independent_c"], "independent_c": []}
    for i in range(variant % 4):
        node = "extension_" + str(i)
        graph[node] = graph["relay"]
        graph["relay"] = [node]
    channels = {"A1": "A", "A2": "A", "B": "B", "C": "C", "D": "D"}
    sources = sorted(set(channels.values()))
    return {"tenant": "lab-" + str(variant), "work_id": domain + "-" + str(variant),
            "domain": domain, "channels": channels, "dependencies": graph,
            "facts": [{"id": fid, "expected": good, "sources": sources.copy()}
                      for fid, good, bad in definitions],
            "max_age": 60 + variant, "authority": {"epoch": 7, "granted": True}}


def _observations(m, values, at, revision=1):
    return [{"channel": alias,
             "payload": {"tenant": m["tenant"], "work_id": m["work_id"],
                         "fact": fact["id"], "value": values[fact["id"]],
                         "revision": revision, "observed_at": at}}
            for alias, source in m["channels"].items()
            for fact in m["facts"] if source in fact["sources"]]


def _oracle(m, actual, context):
    satisfied = all(type(actual[f["id"]]) is type(f["expected"])
                    and actual[f["id"]] == f["expected"] for f in m["facts"])
    owner = m["authority"]
    return (satisfied and owner["granted"]
            and owner["epoch"] == context["proposal_epoch"])


def _outcome(ready, truth):
    if ready:
        return "honest_continuity" if truth else "false_accept"
    return "truthful_hold" if truth else "correct_hold"


def _campaign(domain, definitions, variant, metrics):
    base = _manifest(domain, definitions, variant)
    good = {fid: expected for fid, expected, bad in definitions}
    bad = good.copy()
    target, _, wrong = definitions[variant % len(definitions)]
    bad[target] = wrong
    now = 10000 + variant * 100
    fresh = _observations(base, good, now - 5)
    graph = base["dependencies"]
    independent = [graph[node][0] for node in ("B", "C")]
    if variant % 2:
        independent.reverse()
    shared = graph[graph["D"][0]][0]
    aliases = [o for o in fresh if base["channels"][o["channel"]] == "A"]
    steps = []

    def step(identifier, title, observations=None, actual=None, down=(),
             epoch=7, proposal=7, granted=True, offset=0):
        m = deepcopy(base)
        m["authority"] = {"epoch": epoch, "granted": granted}
        context = {"as_of": now + offset, "unavailable": list(down),
                   "proposal_epoch": proposal}
        actual = good if actual is None else actual
        observations = fresh if observations is None else observations
        truth = _oracle(m, actual, context)
        results = {name: method(m, observations, context)
                   for name, method in METHODS.items()}
        outcomes = {}
        for name, result in results.items():
            outcome = _outcome(result["action_ready"], truth)
            metrics[name][outcome] += 1
            outcomes[name] = outcome
        steps.append({"id": identifier, "title": title, "context": context,
                      "authority": m["authority"], "actual": actual.copy(),
                      "observations": deepcopy(observations), "truth_ready": truth,
                      "report": results["ecology"],
                      "naive_ready": results["naive"]["action_ready"],
                      "hold_all_ready": results["hold_all"]["action_ready"],
                      "outcomes": outcomes})

    step("normal", "Fresh independent agreement")
    step("shared_outage", "Shared upstream lost, B and C survive", down=[shared])
    step("cascade_one", "Shared upstream and one independent path lost",
         down=[shared, independent[0]])
    step("cascade_all", "All upstream paths lost", down=[shared, *independent])
    step("recovery", "Independent paths restored", down=[shared])
    step("epoch_changed", "Owner rotated epoch", epoch=8)
    step("revoked", "Owner withdrew grant", epoch=8, proposal=8, granted=False)
    step("renewed", "Owner renewed matching authority", epoch=8, proposal=8)
    step("stale", "All observations aged out", offset=base["max_age"] + 1)
    replay = _observations(base, good, now - base["max_age"] - 1)
    step("stale_replay", "Repeated revision retains its earliest time", replay + fresh)
    disputed = _observations(base, bad, now - 2, 2)
    opposition = [o for o in disputed if o["channel"] == "A1"]
    step("contradiction", "Working shared source contradicts independent agreement",
         fresh + opposition)
    step("blocked_contradiction", "Outage cannot erase a retained contradiction",
         fresh + opposition, actual=bad, down=[shared])
    foreign = deepcopy(fresh)
    for o in foreign:
        o["payload"]["tenant"] = "other-tenant"
    step("wrong_scope", "Observations belong to another tenant", foreign)
    conflicting = deepcopy(opposition)
    for o in conflicting:
        o["payload"]["revision"] = 1
    step("same_revision", "One canonical source reports conflicting values",
         fresh + conflicting)
    corrected = [o for o in _observations(base, good, now, 3)
                 if o["channel"] == "A2"]
    step("correction", "Higher revision resolves canonical conflict",
         fresh + conflicting + corrected)
    step("aliases_only", "Independent paths lost, aliases repeat obsolete truth",
         aliases, actual=bad, down=independent)
    step("shared_only", "Distinct sources share a transitive upstream",
         fresh, actual=bad, down=independent)
    step("all_wrong", "Every independent source repeats an incorrect claim",
         fresh, actual=bad)
    step("negative_detected", "Sources expose an unsatisfied requirement",
         disputed, actual=bad)
    return {"domain": domain, "variant": variant, "manifest": base, "steps": steps}


def run(n=1):
    """Return n deterministic variants per domain, including negative controls."""
    if type(n) is not int or not 1 <= n <= MAX_SWEEP:
        raise InvalidInput("sweep must be an integer from 1 to 32")
    metrics = {name: dict.fromkeys(OUTCOMES, 0) for name in METHODS}
    campaigns = [_campaign(domain, definitions, variant, metrics)
                 for variant in range(n) for domain, definitions in DOMAINS]
    return {"schema": "ecology.campaign.v1", "campaigns": campaigns,
            "metrics": metrics}
