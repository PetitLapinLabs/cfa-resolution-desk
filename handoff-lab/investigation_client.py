import asyncio
import json
import logging
import os
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def host():
    from cfa_investigate import Investigator, builtin_cases, create_server, Case, Probe

    fixtures = builtin_cases()
    names = ("silent", "recovered", "active", "breach")
    cases = {f"C{i}": fixtures[name] for i, name in enumerate(names, 1)}
    agent = Investigator(cases)
    create_server(agent).run(transport="stdio")


def require(condition):
    if not condition:
        raise ValueError("Invalid investigation response")


async def request(client, case_id, goal, request_id):
    args = {"case_id": case_id, "goal": goal, "request_id": request_id}
    res = await client.call_tool("cfa_investigate", args)
    require(not res.isError)
    data = res.structuredContent or json.loads(res.content[0].text)
    require(type(data) is dict and data.get("action_allowed") is False)
    require(all(data.get(k) == v for k, v in args.items()))
    require(data["status"] in ("complete", "incomplete"))
    require(type(data["revision"]) is int and data["revision"] > 0)
    require(all(type(data[k]) is int and 0 <= data[k] <= 256
                for k in ("spent", "revision_spent")))
    require(type(data["probes"]) is list)
    findings = data["findings"]
    require(type(findings) is dict and set(findings) == {"network", "endpoint", "receipt"})
    require(findings["network"] in ("blocked", "access", "conflict", "unknown"))
    require(findings["endpoint"] in ("resolved", "active", "conflict", "unknown", "not_checked"))
    require(findings["receipt"] in ("accepted", "failed", "conflict", "unknown", "not_checked"))
    require(data["next_check"] is None or data["next_check"] in {
        f"{scope}:{reason}" for scope in findings
        for reason in ("reconcile", "budget", "complete_fresh_evidence")
    })
    return data


def route(data):
    findings = data["findings"]
    if findings["network"] == "access" and data["result"] == "access_observed":
        return "INVESTIGATE_ACCESS"
    if findings["network"] != "blocked" or data["status"] != "complete":
        return "VERIFY_HOST"
    if findings["endpoint"] == "active" and data["result"] == "condition_active":
        return "REFER_ACTIVE"
    if findings["endpoint"] == "resolved" and data["result"] == "condition_resolved":
        return "RECORD_SCOPED_RESULT"
    return "VERIFY_HOST"


async def investigate(client, case_id):
    calls = 0
    cost = None
    try:
        calls += 1
        first = await request(client, case_id, "VERIFY_CONTAINMENT", case_id + "-verify")
        require(first["spent"] == first["revision_spent"] == 1)
        cost = first["revision_spent"]
        require(first["findings"]["endpoint"] == first["findings"]["receipt"] == "not_checked")
        probe, = first["probes"]
        require(probe["scope"] == "network" and probe["reused"] is False)
        data = first
        if (first["findings"]["network"] == "blocked"
                and first["result"] == "contained" and first["status"] == "complete"):
            require(probe["state"] == "blocked")
            args = (client, case_id, "REVIEW_INCIDENT", case_id + "-review")
            calls += 1
            data = await request(*args)
            require(data["revision"] == first["revision"])
            require(data["revision_spent"] == cost + data["spent"])
            cost = data["revision_spent"]
            network, = [p for p in data["probes"] if p["scope"] == "network"]
            require(network == {**probe, "reused": True})
            require(data["findings"]["network"] == "blocked")
            calls += 1
            replay = await request(*args)
            require(replay == data)
        return {"case_id": case_id, "status": data["status"], "findings": data["findings"],
                "route": route(data), "revision_spent": cost, "api_calls": calls,
                "next_check": data["next_check"], "action_allowed": False}
    except Exception:
        return {"case_id": case_id, "status": "rejected",
                "findings": dict.fromkeys(("network", "endpoint", "receipt"), "unknown"),
                "route": "VERIFY_HOST", "revision_spent": cost, "api_calls": calls,
                "next_check": "network:complete_fresh_evidence", "action_allowed": False}


async def main():
    env = {}
    if os.name == "nt" and os.environ.get("PYTHONPATH"):
        env["PYTHONPATH"] = os.environ["PYTHONPATH"]
    params = StdioServerParameters(command=sys.executable,
                                    args=["-B", str(Path(__file__).resolve()), "--host"],
                                    env=env)
    async with asyncio.timeout(30):
        async with stdio_client(params) as (reader, writer):
            async with ClientSession(reader, writer) as client:
                await client.initialize()
                rows = [await investigate(client, f"C{i}") for i in range(1, 5)]
    for row in rows:
        print(json.dumps(row, separators=(",", ":")))
    assert all(row["status"] != "rejected" for row in rows)
    assert [row["route"] for row in rows] == [
        "VERIFY_HOST", "RECORD_SCOPED_RESULT", "REFER_ACTIVE", "INVESTIGATE_ACCESS"
    ]


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        if sys.argv[1:] == ["--host"]:
            host()
        elif not sys.argv[1:]:
            asyncio.run(main())
        else:
            sys.exit(2)
    except Exception:
        sys.exit(1)