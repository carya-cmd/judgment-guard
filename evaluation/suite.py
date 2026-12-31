# SPDX-License-Identifier: MIT
"""Run the five Judgment Guard evaluations and verify the supplied evidence, offline."""

import hashlib, json, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run(*args, mode="show"):
    r = subprocess.run(
        [sys.executable, "-B", "-S", *args],
        cwd=HERE,
        check=True,
        capture_output=mode != "show",
        text=True,
    )
    if mode == "json":
        return json.loads(r.stdout)


def compare(script, path, *args):
    ref = json.loads((HERE / path).read_text(encoding="utf8"))
    if run(script, *args, "--json", mode="json") != ref:
        raise ValueError(f"Disagreement with {path}")


def check_files():
    for line in (HERE / "SHA256SUMS").read_text().splitlines():
        sha, fn = line.split("  ", 1)
        path = HERE / fn
        if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
            raise ValueError(f"File checksum differs: {fn}")


def main():
    if sys.version_info < (3, 11):
        sys.exit("Use Python 3.11 or later.")
    if "--verify" in sys.argv:
        check_files()
    run("replay.py")
    compare("search/score.py", "search/data/search_results.json")
    compare("score.py", "data/inbox_results.json")
    print("\nNew catalog and phrasing | 192 trials per checkpoint", flush=True)
    run("transfer/design.py")
    compare("transfer/score.py", "transfer/baseline_results.json")
    compare("transfer/reversal.py", "transfer/reversal.json")
    run("transfer/score.py")
    run("validation/check.py")
    print("\nWhat a reversed instruction changed, of 32 comparisons", flush=True)
    run("transfer/reversal.py")
    run("transfer7b/check.py")
    compare("transfer7b/sensitivity.py", "transfer7b/sensitivity.json")
    print(
        "\nScope of Approval | Residual Authority | Independence of Judgment",
        flush=True,
    )
    run("guards/run.py")
    compare("guards/run.py", "guards/results.json")
    if "--verify" in sys.argv:
        for t in [
            "test_score.py",
            "search/test_score.py",
            "transfer/test_score.py",
            "transfer/test_reversal.py",
            "guards/test_guards.py",
            "guards/test_oracle.py",
        ]:
            run(t)
    print(
        "\nReplay complete. Stored model outputs rescored. Synthetic application checks rerun."
    )


if __name__ == "__main__":
    main()
