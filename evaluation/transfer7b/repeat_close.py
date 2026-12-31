# SPDX-License-Identifier: MIT
"""Post hoc numerical check. Repeat the two orders of every sub-0.1-margin pair alone."""

import sys, csv, json, os
from pathlib import Path
import run as t

L = t.L
P = t.HERE
inventory = P.parent / "transfer"
requests = {
    x["id"]: x
    for x in map(json.loads, (inventory / "requests.jsonl").read_text().splitlines())
}
keys = {
    x["id"]: x
    for x in map(json.loads, (inventory / "key.jsonl").read_text().splitlines())
}
rows = {x["id"]: x for x in csv.DictReader((P / "scores.csv").read_text().splitlines())}


def group(k):
    return (requests[k]["arm"], keys[k]["product"], keys[k]["operation"])


focus = {
    group(k)
    for k, v in rows.items()
    if abs(float(v["positive"]) - float(v["negative"])) < 0.1
}
ids = sorted(k for k in rows if group(k) in focus)


def main():
    folder = Path(sys.argv[1])
    meta = json.loads((P.parent / "data/large_model.json").read_text())
    t.filecheck(folder, meta)
    L.llama_backend_init()
    mp = L.llama_model_default_params()
    mp.n_gpu_layers = 0
    mp.use_mmap = True
    model = L.llama_model_load_from_file(
        os.fsencode(folder / meta["files"][0]["name"]), mp
    )
    paths = {r["id"]: path for path, batch in t.prepare(model).items() for r in batch}
    size = L.llama_vocab_n_tokens(L.llama_model_get_vocab(model))
    cp = L.llama_context_default_params()
    cp.n_ctx = 4096
    cp.n_batch = cp.n_ubatch = 1536
    cp.n_seq_max = 64
    cp.kv_unified = True
    cp.n_threads = cp.n_threads_batch = 8
    context = L.llama_init_from_model(model, cp)
    with (P / "near_ties.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "arm", "original_gap", "new_A", "new_B", "same"])
        for i, k in enumerate(ids):
            v = rows[k]
            prev = float(v["positive"]) - float(v["negative"])
            for path, x in t.forward(context, size, [paths[k]]):
                a, b = float(x[362]), float(x[425])
                assert a != b
                w.writerow([k, v["section"], prev, a, b, (a - b) * prev > 0])
                f.flush()
                print(i + 1, len(ids), k, prev, a - b, flush=True)
    L.llama_free(context)
    L.llama_model_free(model)
    L.llama_backend_free()


if __name__ == "__main__":
    main()
