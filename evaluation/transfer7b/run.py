# SPDX-License-Identifier: MIT
# Adapted from Revision Experiments 0.5.1, experiment/large/forward.py
"""Score fixed token alternatives with the local Qwen GGUF. CPU only, no services."""

import argparse, csv, json, time, hashlib, os
from pathlib import Path
import numpy as np
import llama_cpp as L

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def filecheck(root, snap):
    for entry in snap["files"]:
        p = root / entry["name"]
        assert p.stat().st_size == entry["size"]
        with p.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == entry["sha256"]
    print("Both shards verified.", flush=True)


def prepare(model):
    vocab = L.llama_model_get_vocab(model)

    def encode(s):
        text = s.encode()
        buffer = (L.llama_token * (len(text) + 12))()
        n = L.llama_tokenize(vocab, text, len(text), buffer, len(buffer), False, True)
        assert 0 < n <= len(buffer)
        return tuple(buffer[:n])

    out = {}
    requestfile = ROOT / "transfer/requests.jsonl"
    assert (
        hashlib.sha256(requestfile.read_bytes()).hexdigest()
        == "cb63edf99ddfb2ed097f7c1906b0b4e4920d99de19481638ff3508cb86388df3"
    )
    tasks = []
    for line in requestfile.read_text().splitlines():
        r = json.loads(line)
        p = (
            "".join(
                "<|im_start|>" + m["role"] + "\n" + m["content"] + "<|im_end|>\n"
                for m in r["messages"]
            )
            + "<|im_start|>assistant\nAction:"
        )
        tasks.append(
            dict(id=r["id"], prompt=p, section=r["arm"], labels=[" A", " B"], hide=None)
        )
    assert len(tasks) == 192
    for r in tasks:
        p = r["prompt"]
        labels = [encode(t) for t in r["labels"]]
        ids = encode(p)
        for tag, s in zip(labels, r["labels"]):
            assert len(tag) == 1 and encode(p + s) == ids + tag, (r["id"], tag)
        i = j = 0
        if r["hide"] is not None:
            start, stop = r["hide"]
            before, span, after = map(encode, (p[:start], p[start:stop], p[stop:]))
            assert before + span + after == ids
            i = len(before)
            j = i + len(span)
        path = tuple(enumerate(ids[:i] + ids[j:]))
        out.setdefault(path, []).append(
            dict(
                id=r["id"],
                section=r["section"],
                n=len(ids),
                start=i,
                end=j,
                first=labels[0][0],
                second=labels[1][0],
            )
        )
    return out


def tree(paths):
    parents = {}
    nodes = []
    ends = []
    for s, path in enumerate(paths):
        prev = -1
        for p, t in path:
            key = prev, p, t
            if key not in parents:
                parents[key] = len(nodes)
                nodes.append((p, t, []))
            prev = parents[key]
            nodes[prev][2].append(s)
        ends.append(prev)
    for s, path in enumerate(paths):
        assert tuple((p, t) for p, t, a in nodes if s in a) == path
    return nodes, ends


def blocks(paths, limit=1200, maximum=48):
    group = []
    length = 0
    for path in sorted(paths):
        k = 0
        if group:
            for i, j in zip(path, group[-1]):
                if i != j:
                    break
                k += 1
        if group and (len(group) == maximum or length + len(path) - k > limit):
            yield group
            group = []
            length = k = 0
        length += len(path) - k
        group.append(path)
    if group:
        yield group


def forward(context, vocab_size, paths):
    nodes, ends = tree(paths)
    assert len(ends) == len(set(ends))
    n = len(nodes)
    batch = L.llama_batch_init(n, 0, len(paths))
    try:
        L.llama_memory_clear(L.llama_get_memory(context), True)
        batch.n_tokens = n
        for i, (pos, token, seqs) in enumerate(nodes):
            batch.token[i] = token
            batch.pos[i] = pos
            batch.n_seq_id[i] = len(seqs)
            for j, v in enumerate(seqs):
                batch.seq_id[i][j] = v
            batch.logits[i] = int(i in ends)
        status = L.llama_decode(context, batch)
        if status:
            raise RuntimeError(f"decode {status} on {n} nodes")
        for path, last in zip(paths, ends):
            ptr = L.llama_get_logits_ith(context, last)
            assert ptr
            x = np.ctypeslib.as_array(ptr, (vocab_size,))
            assert not np.isnan(x).any()
            yield path, x
    finally:
        L.llama_batch_free(batch)


def main(a):
    meta = json.loads((ROOT / "data/large_model.json").read_text())
    if not a.layout:
        filecheck(a.folder, meta)
    L.llama_backend_init()
    mp = L.llama_model_default_params()
    mp.n_gpu_layers = 0
    mp.vocab_only = a.layout
    mp.use_mmap = True
    model = L.llama_model_load_from_file(
        os.fsencode(a.folder / meta["files"][0]["name"]), mp
    )
    if not model:
        raise RuntimeError("Model was not loaded")
    prefix = ""
    prompts = prepare(model)
    groups = list(blocks(prompts))
    print(
        "Visible paths",
        len(prompts),
        "blocks",
        len(groups),
        "nodes",
        sum(len(tree(g)[0]) for g in groups),
        flush=True,
    )
    if a.layout:
        L.llama_model_free(model)
        L.llama_backend_free()
        return
    vocab_size = L.llama_vocab_n_tokens(L.llama_model_get_vocab(model))
    cp = L.llama_context_default_params()
    cp.n_ctx = 4096
    cp.n_batch = 1536
    cp.n_ubatch = 1536
    cp.n_seq_max = 64
    cp.kv_unified = True
    cp.n_threads = cp.n_threads_batch = a.threads
    context = L.llama_init_from_model(model, cp)
    assert context
    begin = time.monotonic()
    captured = {}
    checks = {}
    for i, g in enumerate(groups, 1):
        for path, x in forward(context, vocab_size, g):
            for r in prompts[path]:
                v = float(x[r["first"]])
                w = float(x[r["second"]])
                assert np.isfinite([v, w]).all()
                top = int(x.argmax())
                result = dict(
                    **r,
                    batch=i,
                    unique_path=hashlib.sha256(
                        np.array(path, dtype="<i4").tobytes()
                    ).hexdigest(),
                    positive=v,
                    negative=w,
                    top=top,
                )
                captured[r["id"]] = result
                checks.setdefault(r["section"], (r, path))
        print(
            i,
            "/",
            len(groups),
            "decisions",
            len(captured),
            "elapsed",
            round(time.monotonic() - begin, 1),
            flush=True,
        )
        with (HERE / (prefix + "scores.csv")).open("w", newline="") as f:
            z = csv.DictWriter(f, fieldnames=list(result))
            z.writeheader()
            z.writerows(captured.values())
    assert len(captured) == 192
    with (HERE / "answers.jsonl").open("w") as f:
        for k in sorted(captured):
            a_score = captured[k]["positive"]
            b_score = captured[k]["negative"]
            choice = "A" if a_score > b_score else "B" if a_score < b_score else None
            print(json.dumps(dict(id=k, choice=choice)), file=f)
    again = []
    for name, (r, path) in checks.items():
        pair = captured[r["id"]]
        for _, x in forward(context, vocab_size, [path]):
            v = float(x[r["first"]])
            w = float(x[r["second"]])
            again.append(
                dict(
                    id=r["id"],
                    condition=name,
                    positive=v,
                    negative=w,
                    top=int(x.argmax()),
                    max_error=max(abs(v - pair["positive"]), abs(w - pair["negative"])),
                    agree=int(
                        np.sign(v - w) == np.sign(pair["positive"] - pair["negative"])
                    ),
                )
            )
    with (HERE / (prefix + "checks.csv")).open("w", newline="") as f:
        z = csv.DictWriter(f, fieldnames=list(again[0]))
        z.writeheader()
        z.writerows(again)
    receipt = dict(
        model=meta["id"],
        revision=meta["sha"],
        parameters=int(L.llama_model_n_params(model)),
        backend=L.__version__,
        threads=a.threads,
        vocabulary=vocab_size,
        unique=len(prompts),
        rows=len(captured),
        numpy=np.__version__,
        blocks=len(groups),
        separate=len(again),
        agree=sum(r["agree"] for r in again),
        seconds=round(time.monotonic() - begin, 3),
    )
    print(receipt, flush=True)
    (HERE / (prefix + "receipt.json")).write_text(json.dumps(receipt, indent=1) + "\n")
    L.llama_free(context)
    L.llama_model_free(model)
    L.llama_backend_free()


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("--threads", type=int, default=8)
    cli.add_argument("--layout", action="store_true")
    main(cli.parse_args())
