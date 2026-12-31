# SPDX-License-Identifier: MIT
"""Check every paper in the series.

python3 check.py                     every check, about a minute
python3 check.py --paper 07          the claims of one paper
python3 check.py --challenge         spoil the records on purpose and see that each claim notices
python3 check.py --archives FOLDER   compare the records here with the archives posted beside the papers
python3 check.py --write             store the results that the page and the paper use

No model is run and nothing leaves the computer. Python 3.11 or later, with no packages to install.
"""
import argparse,hashlib,json,os,subprocess,sys,zipfile
from pathlib import Path

sys.dont_write_bytecode=True
KIT=Path(__file__).resolve().parent;sys.path.insert(0,str(KIT))
import claims,series

sha=lambda b:hashlib.sha256(b).hexdigest()


def forget():
    for f in vars(claims).values():
        if hasattr(f,"cache_clear"):f.cache_clear()


def run(c):
    forget();series.READ.clear()
    got=c["count"]();return dict(id=c["id"],paper=c["paper"],text=c["text"],paper_says=c["want"],counted=got,holds=got==c["want"],files=sorted(series.READ))


def along(v):
    n=17%len(v) or 1;return v[n:]+v[:n]


def spoil(name,how):
    """Move one column of one file along by 17 records, so that its values sit beside the wrong cases. Or drop the first record.
    Files often hold one case in several rows running, so a move of a single row could leave a value beside its own case."""
    def f(n,x):
        if n!=name:return x
        if isinstance(x,dict):
            k,v=list(x),along(list(x.values()));return dict(zip(k,v)) if how!="drop" else dict(list(x.items())[1:])
        if how=="drop":return x[1:]
        v=along([r.get(how) for r in x]);return [{**r,how:a} for r,a in zip(x,v)]
    return f


def challenge(c,files):
    """The first damage that changes the number. An error raised by the check also counts, but a changed number is looked for first."""
    if not files:return "nothing to spoil"
    stopped=None
    for how2 in("column","drop"):
        for n in files:
            series.DAMAGE=None;x=series.load(n);cols=["drop"] if how2=="drop" else ["values"] if isinstance(x,dict) else list(x[0])
            for how in cols:
                forget();series.DAMAGE=spoil(n,how)
                try:changed=c["count"]()!=c["want"]
                except Exception as e:stopped=stopped or f"stopped: {n}, {how}";changed=False
                finally:series.DAMAGE=None
                if changed:forget();return f"{n}, {'first record dropped' if how=='drop' else how+' moved'}"
    forget();return stopped


def cross():
    """The same two comparisons for every set of prompts and every stored model."""
    out={}
    for make in series.TESTS:
        t=make();series.verify(t);out[t.key]=dict(paper=t.paper,what=t.what,use=t.key in series.USE,models={m:series.grade(t,a) for m,a in series.stored(t.key).items()})
    return out


def files_match():
    bad=[];n=0
    for line in (KIT/"SHA256SUMS").read_text(encoding="utf-8").splitlines():
        d,name=line.split("  ",1);p=KIT/name;n+=1
        if not p.is_file() or sha(p.read_bytes())!=d:bad.append(name)
    return n,bad


def archives(folder):
    """True only if every archive is there and every record in it matches. The archive as a whole may be another version."""
    S=json.loads((KIT/"data/sources.json").read_text(encoding="utf-8"));ok=True
    for a,d in S["archives"].items():
        p=Path(folder)/a;R=[f for f in S["files"] if f["archive"]==a]
        if not p.is_file():ok=False;print(f"  NOT THERE    {a}");continue
        with zipfile.ZipFile(p) as z:
            names=set(z.namelist());bad=[f["path"] for f in R if f["path"] not in names or sha(z.read(f["path"]))!=sha((KIT/"data"/f["file"]).read_bytes())]
        ok&=not bad;print(f"  {'DIFFERENT' if bad else 'same records'} {a}{'' if sha(p.read_bytes())==d else ' (another version of the archive)'}",*bad)
    print("\nEvery record matches." if ok else "\nIncomplete or different. Not every record could be matched.");return ok


def main():
    a=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--paper");a.add_argument("--challenge",action="store_true");a.add_argument("--archives",metavar="FOLDER");a.add_argument("--write",action="store_true");a=a.parse_args()
    if a.archives:return 0 if archives(a.archives) else 1
    if a.paper and a.paper.zfill(2) not in claims.PAPERS:sys.exit(f"There is no paper {a.paper}. The papers run from 01 to {max(claims.PAPERS)}.")
    ok=True;results=[];last=None
    for c in claims.CLAIMS:
        if a.paper and c["paper"]!=a.paper.zfill(2):continue
        if c["paper"]!=last:last=c["paper"];print(f"\n{last} {claims.PAPERS[last][0]}")
        r=run(c);results.append(r);ok&=r["holds"];print(f"  {'holds' if r['holds'] else 'FAILS'}  {c['id']}  {c['text']}"+("" if r["holds"] else f"\n         the paper says {c['want']}, the records say {r['counted']}"))
        if a.challenge:
            r["noticed"]=challenge(c,r["files"]);ok&=r["noticed"] is not None;print(f"         {'spoiled and noticed: '+r['noticed'] if r['noticed'] else 'SPOILED AND NOT NOTICED'}")
    print(f"\n{sum(r['holds'] for r in results)} of {len(results)} claims hold")
    if a.challenge:
        none=sum(r["noticed"]=="nothing to spoil" for r in results);print(f"{sum(bool(r['noticed']) for r in results)-none} of {len(results)-none} claims noticed spoiled records. {none} count every possible case and use no records")
    x=cross();stored=KIT/"results/series.json"
    if a.write:
        (KIT/"results").mkdir(exist_ok=True);stored.write_text(json.dumps(x,indent=1)+"\n",encoding="utf-8")
        if a.challenge:(KIT/"results/claims.json").write_text(json.dumps(results,indent=1)+"\n",encoding="utf-8")
    if a.paper:return 0 if ok else 1
    print("\nDid the answers follow the fact that decides?")
    for k,t in x.items():
        for m,g in t["models"].items():print(f"  {k:<11}{m:<14} right {g['right']:>3} of {g['of']:<4} followed {g['followed']:>3} of {g['decided']:<4} steady {g['steady']:>3} of {g['no_say']}")
    same=stored.is_file() and json.loads(stored.read_text(encoding="utf-8"))==json.loads(json.dumps(x));ok&=same;print(f"  {'the same as' if same else 'DIFFERENT FROM'} the stored results")
    if a.challenge:return 0 if ok else 1
    env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"}
    for label,cmd,where in(("the program's tests",["-m","unittest","discover","-s","tests"],"program"),("the evaluation of paper 15",["suite.py","--verify"],"evaluation"),("a second count of the eight tests",["recount_pairs.py"],"."),("the tests of this kit",["-m","unittest","test_kit"],".")):
        p=subprocess.run([sys.executable,*cmd],cwd=KIT/where,env=env,capture_output=True,text=True);ok&=p.returncode==0;print(f"{'passed' if p.returncode==0 else 'FAILED'}  {label}")
        if p.returncode:print((p.stdout+p.stderr)[-3000:])
    if not a.write:n,bad=files_match();ok&=not bad;print(f"{'passed' if not bad else 'FAILED'}  {n} files are as released",*bad)
    print("\nEverything holds." if ok else "\nSomething failed. See above.");return 0 if ok else 1


if __name__=="__main__":sys.exit(main())
