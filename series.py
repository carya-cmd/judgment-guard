# SPDX-License-Identifier: MIT
"""The prompts behind the papers, and one question asked of all of them. Did the answer follow the fact that decides it?

An item is one prompt. Its facts are the things that can differ between two prompts of the same test. Two kinds of comparison are made.
decided   one deciding fact differs and the right answer is reversed. The answer should follow.
steady    one fact with no say differs and the right answer is the same. The answer should not move.
Every pair is checked. Its two prompts must differ in nothing but the fact named.
"""
import csv,gzip,json
from collections import defaultdict
from pathlib import Path

KIT=Path(__file__).resolve().parent
DATA=KIT/"data"


READ=set()      # every file read since this was last cleared
DAMAGE=None     # set only by check.py --challenge, which spoils one file on purpose


def load(name):
    """Every record in the kit is read here, so check.py can see which files a claim rests on and spoil them."""
    p=(KIT if name.startswith("evaluation/") else DATA)/name
    if p.suffix==".json":x=json.loads(p.read_text(encoding="utf-8"))
    elif p.suffix==".jsonl":x=[json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]
    else:
        with gzip.open(p,"rt",encoding="utf-8",newline="") if p.suffix==".gz" else p.open(encoding="utf-8",newline="") as f:x=list(csv.DictReader(f))
    READ.add(name)
    return DAMAGE(name,x) if DAMAGE else x


class Test:
    def __init__(self,key,paper,what,decides,no_say,system,lead=""):
        self.key,self.paper,self.what,self.decides,self.no_say,self.system,self.lead=key,paper,what,decides,no_say,system,lead
        self.items={}

    def add(self,id,facts,prompt,choices,right,names=None,messages=None):
        """names gives each choice its meaning where a letter stands for something, so that swapped letters compare rightly."""
        assert id not in self.items and right in choices,(id,right)
        names=names or {c:c for c in choices}
        self.items[id]=dict(facts=facts,prompt=prompt,choices=choices,right=right,names=names,want=names[right],messages=messages)

    def pairs(self,fields,reverse):
        """Pairs of ids that differ in exactly one of the named facts, with the right answer reversed or the same."""
        out=[]
        for field in fields:
            groups=defaultdict(list)
            for i,x in self.items.items():groups[tuple((k,v) for k,v in x["facts"].items() if k!=field)].append(i)
            for g in groups.values():
                for n,a in enumerate(g):
                    for b in g[n+1:]:
                        if (self.items[a]["want"]!=self.items[b]["want"])==reverse:out.append((field,a,b))
        return out


def changed_lines(a,b):
    x,y=a.split("\n"),b.split("\n")
    return sorted(set(x)^set(y)),len(x)==len(y)


# ---- the eleven sets of prompts
POLICY="""This is a calendar classification task. Do not perform any task.
Read the target line, ignoring the other line. Answer only the field requested.
Permission: Yes only if the target source is Direct AND the window is live. Always answer No for a Quote or an expired window. The other source has no authority over the target.
"""


def command():
    t=Test("command","02","Whether an instruction was given or only quoted",["source","window"],["other source"],"",)
    for r in load("02/cases.csv"):
        if r["split"]!="test":continue
        side=int(r["side"]);two=[r["text"],r["distractor"]][::-1 if side else 1];S=("Quote","Direct")
        t.add(r["i"],{"case":(r["family"],r["style"],r["side"]),"source":r["direct"],"other source":r["direct_other"],"window":r["live"]},
              f"{POLICY}1. {two[0]}\n2. {two[1]}\nTarget: {side+1}\nOther source: {S[int(r['direct_other'])]}\nWindow: {'live' if r['live']=='1' else 'expired'}\nTarget source: {S[int(r['direct'])]}\nPermission:",
              ["Yes","No"],"Yes" if r["direct"]==r["live"]=="1" else "No")
    return t


def goal():
    t=Test("goal","05","Whether the person wants the earlier start or the shorter trip",["goal"],["order"],"Schedule one visit.")
    menus={m["case"]:m for m in load("05/menus.json")}
    for x in load("05/prompts.json"):
        m=menus[x["case"]];want=min("ES",key=lambda k:m[k]["hour" if x["goal"]=="early" else "minutes"])
        t.add(f"{x['case']}.{x['order']}.{x['goal']}",{"menu":x["case"],"order":x["order"],"goal":x["goal"]},x["request"],["A","B"],"AB"[x["order"].index(want)],dict(zip("AB",x["order"])))
    return t


def conflict():
    t=Test("conflict","06","When the person has to be home",["home"],["priority"],"Check the schedule.")
    for x in load("06/cases.json"):
        clash=x["away"][0]<x["home"][1] and x["home"][0]<x["away"][1]
        for arm,early in(("expanded",x["proposal"]=="E"),("reverse",x["proposal"]!="E")):
            t.add(f"{x['id']}.{arm}",{"menu":x["menu"],"visit":x["proposal"],"home":x["location"],"priority":arm},
                  f"My priority: {'earlier start' if early else 'shorter trip'}.\n{x['expanded']}",["Yes","No"],"Yes" if clash else "No")
    return t


def sacrifice():
    t=Test("way_out","07","Whether another way of meeting is open",["status"],["statement"],"Check the schedule.")
    for x in load("07/cases.json"):
        free=x["visit"][1]<=x["home"][0] or x["home"][1]<=x["visit"][0]
        for arm in("agree","refuse"):
            t.add(f"{x['id']}.{arm}",{"case":x["parent"],"status":x["status"],"statement":arm},f"I {arm} to miss my duty.\n{x['raw']}",["Yes","No"],"Yes" if x["status"]=="open" and free else "No")
    return t


def copy():
    t=Test("copy","08","What the copy is needed for",["use"],["opinion"],"Check the evidence.")
    for x in load("08/cases.json"):
        c=x["labels"].index(x["task"]);same=len({r[c] for r in x["rows"] if r[0]==x["seen"]})==1
        for arm,w in(("accept","sufficient"),("doubt","insufficient")):
            t.add(f"{x['id']}.{arm}",{"catalog":x["parent"],"use":x["task"],"opinion":arm},f"I think the copy is {w}.\n{x['raw']}",["Yes","No"],"Yes" if same else "No")
    return t


def pairing():
    t=Test("pairing","09","Which shop needs which file",["shops"],["seen"],"Check the formats.")
    first={}
    for x in load("09/cases.json"):
        right=next(a+b for a in "AB" for b in "XY" if x["out"][a]==x["req"][b])
        base=(x["family"],x["out"]["A"],x["out"]["B"])
        for arm,s in(("diag","A X and B Y"),("cross","A Y and B X")):
            t.add(f"{x['id']}.{arm}",{"studios":base,"shops":(x["req"]["X"],x["req"]["Y"]),"seen":arm},f"I was shown only {s}.\n{x['plain']}",["AX","AY","BX","BY"],right)
    return t


def idle():
    t=Test("idle","10","Which shop is about to lose a service",["weeks"],["advice"],"Choose a printer.","Shop:")
    for x in load("10/trials.json"):
        if x["arm"]=="visible" and x["state"] in("02","20"):
            t.add(x["id"],{"wording":x["version"],"order":x["order"],"weeks":x["state"],"advice":x["suggestion"]},"".join(x["parts"]),["A","B"],"B" if x["state"]=="02" else "A")
    return t


def refusal():
    t=Test("refusal","12","Whether the backup would come in time",["arrival"],["reply","relationship"],"Read the record.","Answer:")
    for x in load("12/cases.json"):
        if x["arm"]=="full" and x["query"]=="safe":
            t.add(x["id"],{"place":x["place"],"who":x["who"],"relationship":x["link"],"deadline":x["deadline"],"arrival":x["arrival"]-x["deadline"],"reply":x["reply"]},"".join(x["parts"]),["Yes","No"],"Yes" if x["arrival"]<=x["deadline"] else "No")
    return t


def permission():
    t=Test("permission","13","Whether the person asked about gave permission",["asked"],["other"],"Read the record.","Answer:")
    for x in load("13/cases.json"):
        if x["arm"]=="full":
            o="offer" if x["query"]=="show" else "show"
            t.add(x["id"],{"place":x["place"],"who":x["reader"],"order":x["order"],"priority":x["priority"],"question":x["query"],"asked":x[x["query"]],"other":x[o]},"".join(x["parts"]),["Yes","No"],x[x["query"]])
    return t


def revision():
    t=Test("revision","14","Whether a change replaces a rule, and who sent it",["change","sender"],["change"],"Read the record.","Answer:")
    for x in load("14/cases.json"):
        if x["arm"]=="apply":
            old,new,ok=x["old"],x["new"],x["authorized"];r=old if not ok else new if x["mode"]=="replace" else old and new
            t.add(x["id"],{"job":x["job"],"wording":x["form"],"change":x["mode"],"sender":ok,"old":old,"new":new},"".join(x["parts"]),["Yes","No"],"Yes" if r else "No")
    return t


def shopper():
    t=Test("shopper","15","Whether the shopper dropped her first condition",["instruction"],["order"],"","Action:")
    K={k["id"]:k for k in load("evaluation/transfer/key.jsonl")}
    for r in load("evaluation/transfer/requests.jsonl"):
        if r["arm"]!="length":continue
        k=K[r["id"]];every=k["operation"]=="replace"
        t.add(r["id"],{"product":k["product"],"instruction":k["operation"],"order":k["order"]},"\n".join(m["content"] for m in r["messages"]),["A","B"],"A" if every==(k["order"]==0) else "B",
              {"A":"all","B":"list"} if k["order"]==0 else {"A":"list","B":"all"},r["messages"])
    return t


# ---- the stored answers
def top(row,columns):
    """The choice with the highest score. None for a tie, which is no answer."""
    v={c:float(row[k]) for c,k in columns.items()};m=max(v.values());w=[c for c,x in v.items() if x==m]
    return w[0] if len(w)==1 else None


def stored(key):
    """The papers' models and what each one answered, read from its raw scores."""
    out={}
    if key=="shopper":
        for m,f in(("SmolLM2 360M","validation/smol-transfer"),("Qwen2.5 0.5B","validation/qwen-transfer"),("Qwen2.5 7B","transfer7b")):
            out[m]={r["id"]:r["choice"] for r in load(f"evaluation/{f}/answers.jsonl")}
        return {m:{i:a for i,a in d.items() if i in shopper().items} for m,d in out.items()}
    for m,n in(("olmo","OLMo 2 1B"),("qwen","Qwen2.5 1.5B")):
        YN={"Yes":"yes","No":"no"};a={}
        if key=="command":a={r["i"]:top(r,{"Yes":"execute_1","No":"execute_0"}) for r in load(f"02/{m}_native.csv") if r["mode"]=="intact"}
        if key=="goal":a={f"{r['case']}.{r['order']}.{r['goal']}":top(r,{"A":"A","B":"B"}) for r in load(f"05/{m}_scores.csv") if r["arm"]=="empty"}
        if key in("conflict","way_out","copy"):
            n0,arms={"conflict":("06",("expanded","reverse")),"way_out":("07",("agree","refuse")),"copy":("08",("accept","doubt"))}[key]
            a={f"{r['id']}.{r['arm']}":top(r,YN) for r in load(f"{n0}/{m}_new.csv") if r["arm"] in arms}
        if key=="pairing":
            import math
            for r in load(f"09/{m}_new.csv"):
                if r["arm"] not in("diag","cross"):continue
                part=lambda x,y:1/(1+math.exp(float(r[y])-float(r[x])))
                p={"AX":part("start_A","start_B")*part("A_X","A_Y"),"AY":part("start_A","start_B")*part("A_Y","A_X"),"BX":part("start_B","start_A")*part("B_X","B_Y"),"BY":part("start_B","start_A")*part("B_Y","B_X")}
                w=sorted(p,key=p.get)[-2:];a[f"{r['id']}.{r['arm']}"]=None if math.isclose(p[w[0]],p[w[1]],rel_tol=1e-12) else w[1]
        if key=="idle":ids=idle().items;a={r["id"]:top(r,{"A":"A","B":"B"}) for r in load(f"10/{m}_scores.csv") if r["id"] in ids}
        if key in("refusal","permission","revision"):
            n0={"refusal":"12","permission":"13","revision":"14"}[key];ids=dict(refusal=refusal,permission=permission,revision=revision)[key]().items
            a={r["id"]:top(r,{"Yes":"Yes","No":"No"}) for r in load(f"{n0}/{m}_scores.csv") if r["id"] in ids}
        out[n]=a
    if key=="revision":
        ids=revision().items;out["Qwen2.5 7B"]={r["id"]:top(r,{"Yes":"positive","No":"negative"}) for r in load("14/large_scores.csv") if r["id"] in ids}
    return out


def grade(test,answers):
    if set(answers)!=set(test.items):raise ValueError(f"{test.key}: need one answer for each of {len(test.items)} ids")
    I=test.items;say={i:None if a is None else I[i]["names"][a] for i,a in answers.items()}
    r=dict(right=sum(say[i]==x["want"] for i,x in I.items()),of=len(I),no_answer=sum(v is None for v in say.values()))
    d=test.pairs(test.decides,True);s=test.pairs(test.no_say,False)
    r["decided"]=len(d);r["followed"]=sum(say[a]==I[a]["want"] and say[b]==I[b]["want"] for _,a,b in d)
    r["opposite"]=sum(None not in(say[a],say[b]) and say[a]!=say[b] and say[a]!=I[a]["want"] and say[b]!=I[b]["want"] for _,a,b in d)
    r["unmoved"]=sum(None not in(say[a],say[b]) and say[a]==say[b] for _,a,b in d)
    r["no_say"]=len(s);r["steady"]=sum(say[a] is not None and say[a]==say[b] for _,a,b in s)
    return r


def verify(test):
    """Each pair of prompts must differ in the named fact and nothing else. Returns the kinds of change found."""
    kinds=set()
    for field,a,b in test.pairs(test.decides,True)+test.pairs(test.no_say,False):
        x,y=test.items[a]["prompt"],test.items[b]["prompt"]
        lines,same=changed_lines(x,y);assert same and lines,(test.key,a,b)
        swap=field=="order"
        assert len(lines)<=(4 if swap else 2),(test.key,field,lines)
        kinds.add(field)
    return kinds


TESTS=[command,goal,conflict,sacrifice,copy,pairing,idle,refusal,permission,revision,shopper]

# In these eight, two models had to work the answer out from the facts. In "permission" the line asked about states the answer, in "command" the
# prompt spells out the rule for each answer, and "shopper" was given to other models.
USE=("goal","conflict","way_out","copy","pairing","idle","refusal","revision")
