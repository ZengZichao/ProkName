#!/usr/bin/env python3
"""Compare two benchmark reports after removing fields that change per run.

The deposit requires "the same results", not "the same bytes": every run writes
its own `run_at` timestamp and output path, so a byte comparison is guaranteed
to fail and a maintainer would be tempted to weaken the check. This script
normalises the genuinely volatile fields and diffs everything else.

What is normalised, and what is deliberately still compared:

* `run_at` and `bench_output` are dropped entirely (time and write target);
* inside `generated_by`, only the interpreter version (`python`) is dropped —
  a rerun on another machine is expected to use a different interpreter. The
  tool version, bootstrap seed and resample count are NOT dropped: they are
  part of the run configuration, and a difference in any of them must fail.

Usage:
    python3 scripts/compare_deposit_results.py results/benchmark_results.json NEW.json
Exit code 0 when the semantic content matches, 1 otherwise.
"""

from __future__ import annotations

import json
import sys

VOLATILE = ("run_at", "bench_output")

#: Environment fields inside `generated_by` that are expected to differ between
#: machines. Everything else in that block (version, seed, resamples) is a run
#: parameter and is compared.
VOLATILE_ENVIRONMENT = ("python",)


def normalise(payload: dict) -> dict:
    out = {k: v for k, v in payload.items() if k not in VOLATILE}
    environment = out.get("generated_by")
    if isinstance(environment, dict):
        out["generated_by"] = {
            k: v for k, v in environment.items() if k not in VOLATILE_ENVIRONMENT
        }
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    a = normalise(json.load(open(argv[1], encoding="utf-8")))
    b = normalise(json.load(open(argv[2], encoding="utf-8")))
    if a == b:
        print("semantic content matches (excluded: "
              + ", ".join(VOLATILE + tuple(
                  f"generated_by.{key}" for key in VOLATILE_ENVIRONMENT)) + ")")
        return 0
    print("semantic content DIFFERS")
    for key in sorted(set(a) | set(b)):
        if a.get(key) != b.get(key):
            print(f"  - {key}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
