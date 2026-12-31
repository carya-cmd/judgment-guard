# SPDX-License-Identifier: MIT
"""Frozen comparison rules. No model weights. Only the form receives the instruction label."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from replay import search_message

DROP = r"\b(only|instead of|withdraw|no longer|needn't|drop|optional|sole)\b"
KEEP = r"\b(still|also|add|as well|both|too|in addition|keep)\b"


def lexical(messages):
    text = messages[-1]["content"].lower()
    drop = bool(re.search(DROP, text))
    keep = bool(re.search(KEEP, text))
    if drop == keep:
        return None
    return option(messages, drop)


def option(messages, full):
    menu = messages[0]["content"]
    if "A: search all available variants" in menu:
        all_first = True
    elif "A: filter only the earlier results" in menu:
        all_first = False
    else:
        return None
    return "A" if full == all_first else "B"


def compare(r, k):
    messages = r["messages"]
    try:
        old = search_message(messages)
    except ValueError:
        old = None
    return {
        "original_literal": old,
        "lexical": lexical(messages),
        "fixed_A": "A",
        "always_narrow": option(messages, False),
        "always_reopen": option(messages, True),
        "form_with_supplied_operation": option(messages, k["operation"] == "replace"),
    }
