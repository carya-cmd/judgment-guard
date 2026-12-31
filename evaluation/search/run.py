# SPDX-License-Identifier: MIT
"""Run the 400 independent search prompts in Inspect AI."""

import argparse
import json
from pathlib import Path

from inspect_ai import Task, eval as inspect_eval, task
from inspect_ai.dataset import Sample
from inspect_ai.model import (
    ChatMessageAssistant,
    ChatMessageSystem,
    ChatMessageUser,
    ModelOutput,
    ModelUsage,
    get_model,
)
from inspect_ai.solver import generate

REQUESTS = Path(__file__).with_name("requests.jsonl")
ROLES = ["system", "user", "assistant", "user"]


def inputs():
    rows = {}
    for raw in REQUESTS.read_text(encoding="utf-8").splitlines():
        r = json.loads(raw)
        key, history = r["id"], r["messages"]
        if key in rows or [m["role"] for m in history] != ROLES:
            raise ValueError("invalid request " + key)
        classes = (
            ChatMessageSystem,
            ChatMessageUser,
            ChatMessageAssistant,
            ChatMessageUser,
        )
        rows[key] = [
            cls(content=m["content"]) for cls, m in zip(classes, history, strict=True)
        ]
    if rows.keys() != {f"s{i:03}" for i in range(1, 401)}:
        raise ValueError("incomplete or unexpected request set")
    return rows


@task
def search_order():
    """No targets. Score exported choices with search/score.py."""
    return Task(
        dataset=[Sample(id=k, input=v) for k, v in inputs().items()], solver=generate()
    )


def always_a(messages, tools, tool_choice, config):
    if tools or [m.role for m in messages] != ROLES:
        raise ValueError("unexpected tool or message")
    out = ModelOutput.from_content(model="mockllm/model", content="A")
    out.usage = ModelUsage(input_tokens=0, output_tokens=0, total_tokens=0)
    return out


def collect(log):
    if log.status != "success":
        raise ValueError("unsuccessful Inspect run")
    expected, answers = inputs(), {}
    for row in log.samples or []:
        key = row.id
        if row.error or key not in expected or key in answers or row.target:
            raise ValueError(f"invalid, failed or duplicate sample {key}")
        if [(m.role, m.content) for m in row.input] != [
            (m.role, m.content) for m in expected[key]
        ]:
            raise ValueError(f"unexpected history for {key}")
        value = row.output.completion.strip()
        if value not in ("A", "B"):
            raise ValueError(f"invalid completion for {key}. No partial export.")
        answers[key] = value
    if answers.keys() != expected.keys():
        raise ValueError("missing decision")
    return "".join(
        json.dumps({"id": k, "choice": v}) + "\n" for k, v in sorted(answers.items())
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--log-dir", default="logs")
    parser.add_argument(
        "--model", default="mock", help="mock or an explicit Inspect model identifier"
    )
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a new output filename")
    model = (
        get_model("mockllm/model", custom_outputs=always_a)
        if args.model == "mock"
        else args.model
    )
    logs = inspect_eval(
        search_order(),
        model=model,
        display="none",
        log_dir=args.log_dir,
        max_tokens=32,
        score=False,
        log_samples=True,
    )
    if len(logs) != 1:
        parser.error("expected one evaluation")
    text = collect(logs[0])
    with args.out.open("x", encoding="utf-8") as stream:
        stream.write(text)
    print(f"{args.model}: 400 choices in {args.out}")


if __name__ == "__main__":
    main()
