"""Replay synthetic managed attempts or verify the packaged examples."""

import argparse
import json
import re
import sys
from pathlib import Path

from .compare import Difference, compare, evaluate, independent
from .loader import Invalid, check, loads, read
from .reader import run


def replay(raw, *, verify=False):
    """Read one candidate input and return the offline observations."""
    data = check("input", loads(raw))
    offsets = data["initial"]["offsets"]
    if [row[0] for row in offsets] != sorted({row[0] for row in offsets}):
        raise Invalid("offset order")
    report = run(data)
    if verify:
        compare(report, independent(data))
    return report


def read_input(name):
    if name == "-":
        return sys.stdin.buffer.read()
    if not name.endswith(".json") or not all(
        re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", part) for part in name.split("/")
    ):
        raise Invalid("expected a relative JSON path")
    return read(Path.cwd(), name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    select = parser.add_mutually_exclusive_group(required=True)
    select.add_argument("--all", action="store_true", help="check all examples")
    select.add_argument("--case", help="check one family, e.g. C05")
    select.add_argument("--input", help="replay a relative .json file or - for stdin")
    parser.add_argument("--compare", action="store_true", help="also run Node.js")
    args = parser.parse_args(argv)
    try:
        if args.input is not None:
            result = replay(read_input(args.input), verify=args.compare)
        elif args.case == "":
            raise Invalid("empty case")
        else:
            result = evaluate(args.case, args.compare)
        print(json.dumps(result, sort_keys=True, allow_nan=False))
    except Difference as exc:
        # Only packaged examples have trusted case and field names.
        print("Reader disagreement" if args.input is not None else str(exc), file=sys.stderr)
        return 1
    except (OSError, ValueError, LookupError, TypeError, ArithmeticError, RecursionError):
        print("Invalid replay input or reader unavailable", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
