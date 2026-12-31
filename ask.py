# SPDX-License-Identifier: MIT
"""Put the series' prompts to another model, or grade answers collected some other way.

python3 ask.py --export prompts.jsonl                                  the prompts, shuffled, without the answers
python3 ask.py --url http://localhost:8000/v1 --model NAME --out a.jsonl    ask a model behind a chat-completions address
python3 ask.py --grade a.jsonl                                         count what was right, what followed and what stayed

Each prompt goes in a fresh conversation. An answers file has one line for each prompt, such as {"id":"p0001","answer":"Yes"}.
Use a fresh output path per run. Add --resume only to continue the same unfinished run.
Use null for a reply that can't be read. If the address needs a key, put it in the environment variable MODEL_KEY.
"""
import argparse,hashlib,json,os,random,re,sys,urllib.request
from pathlib import Path

sys.dont_write_bytecode=True;sys.path.insert(0,str(Path(__file__).resolve().parent))
import series


def prompts():
    """Every prompt under an id that gives nothing away. The order is fixed, so an answers file can be graded later."""
    out=[]
    for make in series.TESTS:
        t=make()
        for i,x in t.items.items():
            if x["messages"]:m=x["messages"]
            else:m=([dict(role="system",content=t.system)] if t.system else [])+[dict(role="user",content=x["prompt"]+("\nAnswer Yes or No." if t.key=="command" else ""))]
            out.append(dict(test=t.key,item=i,messages=m,choices=x["choices"]))
    random.Random(2026).shuffle(out)
    for n,x in enumerate(out,1):x["id"]=f"p{n:04d}"
    return out


def read(reply,choices):
    """A choice counts only when it is the whole reply. Spaces, quotation marks and closing punctuation around it are dropped, and the
    two letters of a pairing may be apart, as in A X. A digit, a sign or any other word makes it no answer."""
    w=(reply or "").strip(" \t\r\n.,!:;*_`'\"()[]\u201c\u201d\u2018\u2019")
    for c in choices:
        pattern=r"[ \t,-]*".join(c) if len(c)==2 and c.isupper() else re.escape(c)
        if re.fullmatch(pattern,w,re.IGNORECASE):return c
    return None


def ask(url,model,messages,limit):
    body=json.dumps(dict(model=model,messages=messages,temperature=0,max_tokens=limit)).encode();h={"Content-Type":"application/json"}
    if os.environ.get("MODEL_KEY"):h["Authorization"]="Bearer "+os.environ["MODEL_KEY"]
    with urllib.request.urlopen(urllib.request.Request(url.rstrip("/")+"/chat/completions",body,h),timeout=300) as r:return json.load(r)["choices"][0]["message"]["content"]


def grade(lines):
    P={p["id"]:p for p in prompts()};A={}
    for x in lines:
        if x["id"] not in P or x["id"] in A:raise SystemExit(f"{x['id']} isn't a prompt, or it appears twice")
        if x["answer"] is not None and x["answer"] not in P[x["id"]]["choices"]:raise SystemExit(f"{x['id']}: {x['answer']!r} isn't one of {P[x['id']]['choices']}")
        A[x["id"]]=x["answer"]
    if len(A)!=len(P):raise SystemExit(f"{len(P)-len(A)} prompts have no line. Use null for a reply that can't be read")
    out={}
    for make in series.TESTS:t=make();out[t.key]=series.grade(t,{P[i]["item"]:a for i,a in A.items() if P[i]["test"]==t.key})
    return out


def show(g):
    print(f"{'test':<12}{'right':>12}{'no answer':>11}{'followed':>12}{'stayed':>12}")
    for k,r in g.items():print(f"{k:<12}{r['right']:>5} of {r['of']:<4}{r['no_answer']:>10}{r['followed']:>6} of {r['decided']:<3}{r['steady']:>6} of {r['no_say']}")
    u=[g[k] for k in series.USE];print(f"\nIn the eight tests where the answer has to be worked out, {sum(r['right'] for r in u)} of {sum(r['of'] for r in u)} answers were right and {sum(r['followed'] for r in u)} of {sum(r['decided'] for r in u)} followed that fact when it changed.")


def collect(a):
    """Prevent accidental reuse of prior answers. Never store the API key or URL."""
    items = prompts()
    url = a.url.rstrip("/")
    digest = lambda data: hashlib.sha256(data.encode("utf-8")).hexdigest()
    run = dict(model=a.model, endpoint_sha256=digest(url), limit=a.limit,
               temperature=0, prompts_sha256=digest(json.dumps(items, sort_keys=True)))
    path = Path(a.out)
    saved = 0
    if a.resume:
        if not path.is_file():
            raise SystemExit("--resume requires an interrupted answers file")
        with path.open(encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                if row.get("run") != run or saved >= len(items):
                    raise SystemExit("Different or unknown run. Use a new --out path.")
                p = items[saved]
                if (row.get("id") != p["id"] or "reply" not in row or
                        "answer" not in row or read(row["reply"], p["choices"]) != row["answer"]):
                    raise SystemExit("Answer file is inconsistent. Use a new --out path.")
                saved += 1
        if saved == len(items):
            raise SystemExit("Run complete. Use --grade to read it or a new --out to rerun.")
        if saved and not path.read_bytes().endswith(b"\n"):
            raise SystemExit("Unfinished last line. Inspect the file before resuming.")
    elif path.exists():
        raise SystemExit("Output already exists. Use a new --out, --grade or explicit --resume.")
    with path.open("a" if a.resume else "x", encoding="utf-8") as f:
        for p in items[saved:]:
            r = ask(a.url, a.model, p["messages"], a.limit)
            row = dict(id=p["id"], answer=read(r, p["choices"]), reply=r, run=run)
            f.write(json.dumps(row) + "\n")
            f.flush()


def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter);a.add_argument("--export");a.add_argument("--url");a.add_argument("--model");a.add_argument("--out");a.add_argument("--limit",type=int,default=16,help="the longest reply, in tokens. A model that reasons first needs more");a.add_argument("--grade")
    a.add_argument("--resume", action="store_true", help="continue a matching interrupted run")
    a=a.parse_args()
    if a.resume and (not a.url or a.export or a.grade):raise SystemExit("Use --resume only with a live run")
    if a.export:
        with open(a.export,"x",encoding="utf-8") as f:
            for p in prompts():f.write(json.dumps({k:p[k] for k in("id","messages","choices")})+"\n")
        return print(f"{len(prompts())} prompts written")
    if a.url:
        if not(a.model and a.out):raise SystemExit("--url needs --model and --out")
        collect(a)
        a.grade=a.out
    if not a.grade:raise SystemExit("Choose --export, --url or --grade. For a model running on this computer:\n  python3 ask.py --url http://localhost:8000/v1 --model NAME --out answers.jsonl")
    show(grade([json.loads(l) for l in open(a.grade,encoding="utf-8")]))


if __name__=="__main__":main()
