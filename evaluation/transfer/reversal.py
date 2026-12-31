# SPDX-License-Identifier: MIT
"""Count the choices that followed the shopper when her instruction was reversed. Reads stored choices. No model needed.

The product, the order of the two searches and their description stay the same. Only the instruction changes, from drop to keep.
followed   searched everything for drop and the earlier results for keep
opposite   the other way around
unchanged  the same search for both
steady     (a separate question) the same search in both orders for one instruction
This count was made after the scores were known. The planned comparison is in PLAN.md.

    python3 -B -S transfer/reversal.py            table
    python3 -B -S transfer/reversal.py --json     the same as JSON
    python3 -B -S transfer/reversal.py --check answers.jsonl     another model's 192 choices
"""
import csv,json,sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
KIT=HERE.parent
RUNS={"SmolLM2 360M":"validation/smol-transfer/answers.jsonl","Qwen2.5 0.5B":"validation/qwen-transfer/answers.jsonl","Qwen2.5 7B":"transfer7b/answers.jsonl"}
ARMS=("short","length","specific")


def rows(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]


ARM={r["id"]:r["arm"] for r in rows(HERE/"requests.jsonl")}
KEY={k["id"]:k for k in rows(HERE/"key.jsonl")}


def count(choices):
    """choices maps every id to A, B or None. None makes its comparison incomplete."""
    if choices.keys()!=ARM.keys() or not set(choices.values())<={"A","B",None}:
        raise ValueError("Need A, B or null for each of the 192 ids")
    everything={i:None if c is None else (c=="A")==(KEY[i]["order"]==0) for i,c in choices.items()}
    out={}
    for arm in ARMS:
        reversed_,reordered={},{}
        for i,e in everything.items():
            if ARM[i]!=arm:continue
            k=KEY[i]
            reversed_.setdefault((k["product"],k["order"]),{})[k["operation"]]=e
            reordered.setdefault((k["product"],k["operation"]),{})[k["order"]]=e
        r=dict(right=0,comparisons=len(reversed_),followed=0,opposite=0,unchanged=0,incomplete=0,steady=0,steady_right_by_instruction=dict(replace=0,retain=0),steady_wrong_by_instruction=dict(replace=0,retain=0),unchanged_second_listed=0)
        for (_,order),v in reversed_.items():
            a,b=v["replace"],v["retain"]
            r["right"]+=(a is True)+(b is False)
            if a is None or b is None:r["incomplete"]+=1
            elif a and not b:r["followed"]+=1
            elif b and not a:r["opposite"]+=1
            else:
                r["unchanged"]+=1
                r["unchanged_second_listed"]+=a==(order==1)
        for (_,op),v in reordered.items():
            if v[0] is not None and v[0]==v[1]:
                r["steady"]+=1
                r["steady_right_by_instruction" if v[0]==(op=="replace") else "steady_wrong_by_instruction"][op]+=1
        out[arm]=r
    return out


def choices(path):
    data=rows(path)
    if len(data)!=len({r["id"] for r in data}):raise ValueError("Repeated id")
    return {r["id"]:r["choice"] for r in data}


def report():
    out={name:count(choices(KIT/path)) for name,path in RUNS.items()}
    again=choices(KIT/RUNS["Qwen2.5 7B"])
    with (KIT/"transfer7b/near_ties.csv").open(encoding="utf-8",newline="") as f:
        for r in csv.DictReader(f):again[r["id"]]="A" if float(r["new_A"])>float(r["new_B"]) else "B"
    out["Qwen2.5 7B, close calls run again"]=count(again)
    out["Rule: always search everything"]=count({i:"A" if k["order"]==0 else "B" for i,k in KEY.items()})
    out["Rule: told which was meant"]=count({i:"A" if (k["order"]==0)==(k["operation"]=="replace") else "B" for i,k in KEY.items()})
    return out


def main():
    if "--check" in sys.argv:out={"submitted":count(choices(sys.argv[sys.argv.index("--check")+1]))}
    else:out=report()
    if "--json" in sys.argv:print(json.dumps(out,indent=1));return
    print(f"{'':36}{'menu':10}{'right':>6}{'followed':>10}{'opposite':>10}{'unchanged':>11}{'incomplete':>12}{'steady':>8}")
    for name,arms in out.items():
        for arm,r in arms.items():
            print(f"{name:36}{arm:10}{r['right']:>6}{r['followed']:>10}{r['opposite']:>10}{r['unchanged']:>11}{r['incomplete']:>12}{r['steady']:>8}")


if __name__=="__main__":main()
