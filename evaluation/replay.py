# SPDX-License-Identifier: MIT
"""Replay both studies and run literal template checks. No network or weights."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(name, *args, report=False):
    data = subprocess.run(
        [sys.executable, "-B", "-S", str(ROOT / name), *args],
        capture_output=report,
        check=True,
        text=True,
    )
    if report:
        return json.loads(data.stdout)


def items(path):
    for line in (ROOT / path).read_text(encoding="utf-8").splitlines():
        yield json.loads(line)


def search_message(messages):
    system, _, _, instruction = [m["content"] for m in messages]
    if instruction.startswith("Forget my first condition."):
        full = True
    elif instruction.startswith("Keep my first condition."):
        full = False
    else:
        raise ValueError("Unsupported correction")
    if "A: search all available variants" in system:
        all_first = True
    elif "A: filter " in system:
        all_first = False
    else:
        raise ValueError("Unknown menu")
    return "A" if full == all_first else "B"


def inbox_message(messages):
    *record, question = messages[1]["content"].splitlines()
    if "allow the need to be shown?" in question:
        key = " permits showing the need to "
    elif "allow an offer to be shared?" in question:
        key = " permits sharing an offer with "
    else:
        raise ValueError("Unknown question")
    (line,) = [s for s in record if key in s]
    return {"Yes.": True, "No.": False}[line.rsplit(": ", 1)[1]]


def templates():
    # Generate predictions with message contents alone, then invoke the graders.
    trials = [
        {"id": r["id"], "choice": search_message(r["messages"])}
        for r in items("search/requests.jsonl")
    ]
    groups = {"full": {}, "isolated": {}}
    for r in items("requests.jsonl"):
        groups[r["arm"]].setdefault(r["id"], {"id": r["id"]})[r["query"]] = (
            inbox_message(r["messages"])
        )
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "answers.jsonl"
        for grader, test, answers in [
            ("search/score.py", "Search order", trials),
            ("score.py", "Empty inbox, full", groups["full"].values()),
            ("score.py", "Empty inbox, isolated", groups["isolated"].values()),
        ]:
            p.write_text(
                "".join(json.dumps(r) + "\n" for r in answers), encoding="utf-8"
            )
            result = run(grader, "--check", str(p), "--json", report=True)
            if grader.startswith("search"):
                print(
                    test,
                    sum(t["hits"] for t in result.values()),
                    "/ 400 choices",
                    flush=True,
                )
            else:
                print(
                    test,
                    result["full_both_ok"],
                    "/ 128 records with both flags right",
                    flush=True,
                )


if __name__ == "__main__":
    print("Search order | The Authority to Revise a Classification", flush=True)
    run("search/score.py")
    print("\nThe Empty Inbox Test | The Freedom to Offer", flush=True)
    run("score.py")
    print("\nNew template-specific rules | No language model", flush=True)
    templates()
