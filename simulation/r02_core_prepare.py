"""Prepare reviewable acquisition candidates and freeze reviewed R02 memory."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from r02_core_evidence import project
from r02_core_memory import Conditions, freeze, body_response_example


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    candidate = commands.add_parser("candidate")
    candidate.add_argument("ledger", type=Path)
    candidate.add_argument("feedback_wire", type=Path)
    for name in ("execution", "family", "body", "controller", "frame", "review-ref"):
        candidate.add_argument("--" + name, required=True)
    frozen = commands.add_parser("freeze")
    frozen.add_argument("review_manifest", type=Path)
    frozen.add_argument("expected_review_sha256")
    frozen.add_argument("output", type=Path)
    frozen.add_argument("candidates", type=Path, nargs="+")
    args = parser.parse_args()
    if args.command == "candidate":
        records = project(args.ledger.read_bytes())["records"]
        matches = [item for item in records if item["execution_ref"] == args.execution]
        if len(matches) != 1:
            parser.error("expected exactly one execution")
        row = body_response_example(
            matches[0], family=args.family,
            conditions=Conditions(args.body, args.controller, args.frame),
            feedback_wire=args.feedback_wire.read_bytes(), review_ref=args.review_ref,
        )
        digest = hashlib.sha256(json.dumps(row, sort_keys=True, allow_nan=False).encode()).hexdigest()
        print(f"candidate_sha256={digest}", file=sys.stderr)
        print(json.dumps(row, indent=2, sort_keys=True, allow_nan=False))
    else:
        data = freeze(
            [json.loads(path.read_bytes()) for path in args.candidates],
            review_manifest=args.review_manifest.read_bytes(),
            expected_review_sha256=args.expected_review_sha256,
        )
        with args.output.open("xb") as out:
            out.write(data)
        print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
