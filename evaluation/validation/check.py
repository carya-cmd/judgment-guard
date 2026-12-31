# SPDX-License-Identifier: MIT
"""Recompute both transfer results from archived logits. Standard library only."""

import csv
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "transfer"
MODELS = {
    "smol": (
        "48ab3034d0dd401fbc721eb1df3217902fee7dab9078992d66431f09b7750201",
        [330, 389],
    ),
    "qwen": (
        "74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db",
        [362, 425],
    ),
}


def require(valid, message):
    if not valid:
        raise ValueError(message)


def replay(name):
    run = ROOT / (name + "-transfer")
    meta = json.loads((run / "run.json").read_bytes())
    weight, tokens = MODELS[name]
    require(
        meta["model_sha256"] == weight and meta["labels"] == tokens,
        "wrong model or target token IDs",
    )
    inputs = (DATA / "requests.jsonl").read_bytes()
    require(
        hashlib.sha256(inputs).hexdigest() == meta["requests_sha256"],
        "input hash mismatch",
    )
    requests = {json.loads(s)["id"]: json.loads(s)["arm"] for s in inputs.splitlines()}
    require(len(requests) == meta["paths"] == 192, "missing questions")
    counts = {k: [0, 0, 0] for k in sorted(set(requests.values()))}
    seen = set()
    with (
        (run / "logits.csv").open(newline="") as f,
        (run / "answers.jsonl").open() as g,
    ):
        for row, answer in zip(csv.DictReader(f), map(json.loads, g), strict=True):
            k = row["id"]
            require(k in requests and k not in seen, "duplicate or unknown id")
            seen.add(k)
            a, b = float(row["A"]), float(row["B"])
            require(
                math.isfinite(a) and math.isfinite(b) and a != b, "tie or invalid score"
            )
            require(
                answer == {"id": k, "choice": "A" if a > b else "B"},
                "wrong selected token",
            )
            top = int(row["top"])
            require(0 <= top < meta["vocabulary"], "top token out of range")
            require(
                top not in tokens or top == tokens[int(b > a)], "top token conflict"
            )
            stats = counts[requests[k]]
            stats[0] += int(top in tokens)
            stats[1] += int(a > b)
            stats[2] += 1
    require(seen == requests.keys(), "incomplete predictions")
    job = subprocess.run(
        [
            sys.executable,
            "-B",
            "-S",
            str(DATA / "score.py"),
            "--check",
            str(run / "answers.jsonl"),
            "--json",
        ],
        check=False,
        text=True,
        capture_output=True,
    )
    require(job.returncode in (0, 1), job.stderr)
    report = json.loads(job.stdout)
    require(
        report == json.loads((run / "report.json").read_bytes()),
        "reported scores disagree",
    )
    for arm, s in report.items():
        top, a, n = counts[arm]
        require(
            n == 64 and s["invalid_or_abstained"] == 0, "missing or invalid decisions"
        )
        print(
            f"{name:6} {arm:9} {s['hits']:2}/64 {s['stable_right']:3} {s['stable_wrong']:3} "
            f"{s['changed']:3} {s['all_four_right']:3} {top:4} {a:4}"
        )


if __name__ == "__main__":
    print("Model  Menu       Hits  R2  W2  Sw  4/4 TopAB PickA")
    for name in MODELS:
        replay(name)
