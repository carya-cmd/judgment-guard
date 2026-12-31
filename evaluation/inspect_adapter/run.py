# SPDX-License-Identifier: MIT
"""Collect a complete arm of free Yes/No completions using Inspect AI."""
import argparse
import json
from pathlib import Path

from inspect_ai import Task, eval as inspect_eval, task
from inspect_ai.dataset import Sample
from inspect_ai.model import ChatMessageSystem, ChatMessageUser, ModelOutput, ModelUsage, get_model
from inspect_ai.solver import generate

REQUESTS = Path(__file__).resolve().parents[1] / "requests.jsonl"


def inputs(arm):
    rows = {}
    for raw in REQUESTS.read_text(encoding="utf-8").splitlines():
        r = json.loads(raw)
        if r["arm"] != arm:
            continue
        key = r["id"] + "." + r["query"]
        a, b = r["messages"]
        if key in rows or (a["role"], b["role"]) != ("system", "user"):
            raise ValueError("invalid request " + key)
        rows[key] = [ChatMessageSystem(content=a["content"]), ChatMessageUser(content=b["content"])]
    if rows.keys() != {f"e{i:03}.{q}" for i in range(1, 129) for q in ("show", "offer")}:
        raise ValueError("incomplete or unexpected request set")
    return rows


@task
def permissions(arm: str = "full"):
    """Independent samples without targets. Use the separate paired scorer."""
    return Task(dataset=[Sample(id=k, input=v) for k, v in inputs(arm).items()],
                solver=generate())


def always_no(messages, tools, tool_choice, config):
    if tools or [m.role for m in messages] != ["system", "user"]:
        raise ValueError("unexpected tool or message")
    out = ModelOutput.from_content(model="mockllm/model", content="No")
    out.usage = ModelUsage(input_tokens=0, output_tokens=0, total_tokens=0)
    return out


def collect(log, arm):
    if log.status != "success":
        raise ValueError("unsuccessful Inspect run")
    expected, seen, grouped = inputs(arm), set(), {}
    for row in log.samples or []:
        key = row.id
        if row.error or key not in expected or key in seen:
            raise ValueError(f"unexpected, failed or duplicate sample {key}")
        seen.add(key)
        value = row.output.completion.strip().casefold()
        if value not in ("yes", "no"):
            raise ValueError(f"invalid completion for {key}. No partial export.")
        uid, question = key.split(".")
        grouped.setdefault(uid, {"id": uid})[question] = value == "yes"
    if seen != expected.keys():
        raise ValueError("missing decision")
    return "".join(json.dumps(grouped[k]) + "\n" for k in sorted(grouped))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", required=True, choices=("full", "isolated"))
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--log-dir", default="logs")
    parser.add_argument("--model", default="mock", help="mock or an explicit Inspect model identifier")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a new output filename")
    model = get_model("mockllm/model", custom_outputs=always_no) if args.model == "mock" else args.model
    logs = inspect_eval(permissions(args.arm), model=model, display="none", log_dir=args.log_dir,
                        max_tokens=32, score=False, log_samples=True)
    if len(logs) != 1:
        parser.error("expected one evaluation")
    text = collect(logs[0], args.arm)
    with args.out.open("x", encoding="utf-8") as stream:
        stream.write(text)
    print(f"{args.model}, {args.arm}: 256 decisions, 128 records in {args.out}")


if __name__ == "__main__":
    main()
