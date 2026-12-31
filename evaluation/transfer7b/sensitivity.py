# SPDX-License-Identifier: MIT
"""Regrade the original 192 rows after substituting only the flagged pairs."""

import csv, json, subprocess, sys, tempfile
from pathlib import Path

P = Path(__file__).resolve().parent
K = P.parent / "transfer"


def lines(f):
    return [json.loads(x) for x in f.read_text().splitlines()]


def sensitivity():
    scores = {x["id"]: x for x in csv.DictReader((P / "scores.csv").open())}
    answers = {r["id"]: r["choice"] for r in lines(P / "answers.jsonl")}
    keys = {r["id"]: r for r in lines(K / "key.jsonl")}

    def group(i):
        return scores[i]["section"], keys[i]["product"], keys[i]["operation"]

    diff = {i: float(s["positive"]) - float(s["negative"]) for i, s in scores.items()}
    focus = {group(i) for i, v in diff.items() if abs(v) < 0.1}
    expected = {i for i in diff if group(i) in focus}
    repeats = list(csv.DictReader((P / "near_ties.csv").open()))
    assert len(repeats) == len(expected) and {x["id"] for x in repeats} == expected
    flips = []
    for r in repeats:
        i = r["id"]
        assert float(r["original_gap"]) == diff[i]
        a, b = float(r["new_A"]), float(r["new_B"])
        assert a != b
        choice = "A" if a > b else "B"
        assert str(choice == answers[i]) == r["same"]
        if choice != answers[i]:
            flips.append(i)
        answers[i] = choice
    with tempfile.TemporaryDirectory() as td:
        fn = Path(td) / "regraded.jsonl"
        fn.write_text(
            "".join(
                json.dumps({"id": i, "choice": v}) + "\n" for i, v in answers.items()
            )
        )
        r = subprocess.run(
            [
                sys.executable,
                "-B",
                "-S",
                str(K / "score.py"),
                "--check",
                str(fn),
                "--json",
            ],
            capture_output=True,
            text=True,
        )
        assert r.returncode in [0, 1], r.stderr
    return {
        "post_hoc_threshold": 0.1,
        "pairs": len(focus),
        "trials": len(expected),
        "flips": flips,
        "replacement_scores": json.loads(r.stdout),
    }


if __name__ == "__main__":
    print(json.dumps(sensitivity(), indent=2))
