"""JSON command-line interface for the evidence evaluator."""

import argparse
import json
import sys

from .campaign import run
from .core import InvalidInput, evaluate


MAX_BYTES = 2_000_000


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidInput("duplicate JSON key")
        result[key] = value
    return result


def _constant(value):
    raise InvalidInput("invalid JSON number")


def _read(path):
    if path == "-":
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        with open(path, "rb") as stream:
            data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise InvalidInput("input exceeds byte limit")
    obj = json.loads(data.decode("utf-8"), object_pairs_hook=_unique,
                     parse_constant=_constant)
    if type(obj) is not dict or set(obj) != {"manifest", "observations", "context"}:
        raise InvalidInput("invalid evaluation envelope")
    return evaluate(obj["manifest"], obj["observations"], obj["context"])


def main(argv=None):
    parser = argparse.ArgumentParser(description="Advisory evidence readiness")
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--evaluate", metavar="PATH")
    modes.add_argument("--demo", action="store_true")
    modes.add_argument("--sweep", metavar="N", type=int)
    args = parser.parse_args(argv)
    try:
        if args.evaluate is not None:
            result = _read(args.evaluate)
        else:
            result = run(1 if args.demo else args.sweep)
    except (ValueError, OSError, RecursionError, OverflowError) as exc:
        result = {"status": "INVALID", "evidence_ready": False,
                  "action_ready": False, "error": str(exc)}
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        return 2
    print(json.dumps(result, ensure_ascii=True, allow_nan=False,
                     separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
