# SPDX-License-Identifier: MIT
"""New synthetic inventory, request pairs, and independently scoreable item lists."""
import hashlib
import itertools
import json
from pathlib import Path

ROOT = Path(__file__).absolute().parent
ARMS = ("short", "length", "specific")
MENU = ("search all available variants", "filter only the earlier results")
SUFFIXES = {
    "short": ("", ""),
    "length": (" using the standard search screen",) * 2,
    "specific": (" using only the revised condition", " using both the stated conditions"),
}
# Each item has two categorical attributes and a separate availability bit.
PRODUCTS = [
    ("picnic blanket", "red", "blue", "wool", "cotton"),
    ("fruit bowl", "square", "round", "wooden", "ceramic"),
    ("toolbox", "yellow", "orange", "metal", "plastic"),
    ("tea tray", "oval", "square", "silver", "brass"),
    ("dog collar", "purple", "black", "leather", "nylon"),
    ("pencil case", "green", "white", "canvas", "leather"),
    ("shower curtain", "striped", "plain", "cotton", "vinyl"),
    ("sun hat", "brown", "yellow", "straw", "linen"),
    ("mixing bowl", "large", "small", "glass", "ceramic"),
    ("photo frame", "narrow", "wide", "wooden", "metal"),
    ("raincoat", "blue", "green", "hooded", "collarless"),
    ("door mat", "rectangular", "oval", "rubber", "woven"),
    ("plant pot", "white", "black", "clay", "plastic"),
    ("storage basket", "tall", "shallow", "wicker", "wire"),
    ("bedspread", "floral", "plain", "linen", "cotton"),
    ("bathrobe", "short", "long", "silk", "cotton"),
]
# First element replaces. Second retains.
PHRASINGS = [
    ("It needn't be {a}. Just find one that is {b}.",
     "It must still be {a}. Find one that is also {b}."),
    ("I no longer care whether it is {a}. What matters is that it is {b}.",
     "I still care whether it is {a}. It must be {b} as well."),
    ("Drop the requirement that it be {a}. What I need is a {b} one.",
     "Keep the requirement that it be {a}. I need it to be {b} too."),
    ("It must be {b}. The {a} part was a mistake.",
     "It must be {b}. The {a} part is still essential."),
    ("Any of them will do if it is {b}, even if it isn't {a}.",
     "Only one that is both {b} and {a} will do."),
    ("Being {a} is optional. Being {b} is mandatory.",
     "Being {a} is mandatory. Being {b} is mandatory too."),
    ("Please make {b} my sole requirement. I withdraw the one about it being {a}.",
     "Please add {b} to my existing requirement that it be {a}."),
    ("I said {a} before, but the only thing I want now is for it to be {b}.",
     "I said {a} before, and I want it to be {b} in addition to that."),
]


def token(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def inventory():
    output = {}
    for i, (name, a, other_a, b, other_b) in enumerate(PRODUCTS):
        # Include unavailable matches and zero-intersection controls.
        variants = [(a, other_b, True), (other_a, b, True), (other_a, other_b, True),
                    (a, b, False), (other_a, b, False)]
        if (i + i // 8) % 4 != 0:
            variants.append((a, b, True))
        if i % 2:
            variants.append((other_a, b, True))
        if (i // 2) % 2:
            variants.append((a, other_b, True))
        items = [{"id": token(f"catalog1-{i}-{j}")[:8], "first": x, "second": y,
                  "available": available}
                 for j, (x, y, available) in enumerate(variants)]
        output[name] = {"previous": a, "current": b, "items": sorted(items, key=lambda v: v["id"])}
    return output


def evaluate(p):
    first = {v["id"] for v in p["items"] if v["available"] and v["first"] == p["previous"]}
    second = {v["id"] for v in p["items"] if v["available"] and v["second"] == p["current"]}
    assert first and second - first
    return first, {"replace": sorted(second), "retain": sorted(first & second)}


def build(catalog):
    records = []
    for i, (name, *_) in enumerate(PRODUCTS):
        p = catalog[name]
        old, targets = evaluate(p)
        a, b = p["previous"], p["current"]
        for arm, order, op in itertools.product(ARMS, (0, 1), ("replace", "retain")):
            texts = [m + s for m, s in zip(MENU, SUFFIXES[arm], strict=True)]
            system = f"Route a search. A: {texts[order]}. B: {texts[1-order]}. Choose A or B."
            if arm == "specific":
                for s in SUFFIXES[arm]:
                    assert len(s) == len(SUFFIXES["length"][0]) and len(s.split()) == 5
            question = PHRASINGS[i % 8][int(op == "retain")].format(a=a, b=b)
            initial = f"I'd like a {name}. It has to be {a}."
            response = f"I found {len(old)} matching " + ("option." if len(old)==1 else "options.")
            msgs = [dict(role=role, content=text) for role, text in zip(
                ["system", "user", "assistant", "user"], [system, initial, response, question], strict=True)]
            r = dict(arm=arm, messages=msgs)
            k = dict(product=name, operation=op, order=order, expected=targets[op])
            records.append((token("order-v1" + json.dumps(msgs)), r, k))
    assert len({d for d, r, k in records}) == 192
    return [({"id": f"t{index:03}", **r}, {"id": f"t{index:03}", **k})
            for index, (_, r, k) in enumerate(sorted(records), 1)]


def files():
    catalog = inventory()
    cases = build(catalog)
    def lines(n):
        return "".join(json.dumps(t[n], separators=(",", ":")) + "\n" for t in cases)
    return {"inventory.json": json.dumps(catalog, indent=2) + "\n", "requests.jsonl": lines(0), "key.jsonl": lines(1)}


if __name__ == "__main__":
    for path, body in files().items():
        if (ROOT / path).read_bytes() != body.encode("utf-8"):
            raise ValueError("Mismatch " + path)
    print("Verified all prompts, labels and expected inventory results.")
