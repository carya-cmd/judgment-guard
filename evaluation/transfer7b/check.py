# SPDX-License-Identifier: MIT
"""Reconstruct the 7B preferences and rerun the independent transfer grader."""

import csv, json, subprocess, sys, math
from pathlib import Path
from collections import Counter

P = Path(__file__).resolve().parent


def read(file):
    return list(map(json.loads, file.read_text(encoding="utf8").splitlines()))


def main():
    inputs = read(P.parent / "transfer/requests.jsonl")
    arms = {r["id"]: r["arm"] for r in inputs}
    scores = list(csv.DictReader((P / "scores.csv").read_text().splitlines()))
    ans = read(P / "answers.jsonl")
    observed = {r["id"]: r["choice"] for r in ans}
    assert len(ans) == len(scores) == len(arms) == len(observed) == 192
    assert set(observed) == set(arms) == {r["id"] for r in scores}
    hits = Counter()
    for r in scores:
        i = r["id"]
        assert r["section"] == arms[i]
        assert (r["first"], r["second"]) == ("362", "425")
        a, b = float(r["positive"]), float(r["negative"])
        assert math.isfinite(a) and math.isfinite(b) and a != b
        assert observed[i] == ("A" if a > b else "B")
        hits[arms[i]] += r["top"] in ("362", "425")
    job = subprocess.run(
        [
            sys.executable,
            "-B",
            "-S",
            str(P.parent / "transfer/score.py"),
            "--check",
            str(P / "answers.jsonl"),
            "--json",
        ],
        capture_output=True,
        text=True,
    )
    assert job.returncode in [0, 1], job.stderr
    data = json.loads(job.stdout)
    assert data == json.loads((P / "results.json").read_text())
    print(
        "Qwen2.5 7B Q4_K_M | Hits, right twice, wrong twice, switches, all four, unrestricted top A/B"
    )
    for arm, r in data.items():
        print(
            f"{arm:10} {r['hits']:2}/64   {r['stable_right']:2}   {r['stable_wrong']:2}   {r['changed']:2}   {r['all_four_right']:2}   {hits[arm]:2}"
        )


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Enable assertions.")
    main()
