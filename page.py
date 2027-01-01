# SPDX-License-Identifier: MIT
"""Build index.html from results/. Run python3 check.py --challenge --write first."""
import html,json,sys
from pathlib import Path

sys.dont_write_bytecode=True
KIT=Path(__file__).resolve().parent;sys.path.insert(0,str(KIT))
import claims,series

e=html.escape
C=json.loads((KIT/"results/claims.json").read_text(encoding="utf-8"));S=json.loads((KIT/"results/series.json").read_text(encoding="utf-8"))
NAME={"command":"A command or a quotation","goal":"The earlier start or the shorter trip","conflict":"The time to be home","way_out":"The other way to do both","copy":"The use of a copy","pairing":"The file each shop accepts","idle":"The shop at risk","refusal":"The backup’s arrival","permission":"Who gave permission","revision":"The change to a rule","shopper":"The condition she dropped"}
CSS="""
:root{--paper:#faf8f3;--ink:#262320;--red:#7a1f2b;--rule:#d6cdc1;--grey:#635b54;--pale:#cfc6ba;--serif:Caslon,Georgia,serif}
*{box-sizing:border-box}html{background:var(--paper);color:var(--ink);font:16px/1.55 system-ui,sans-serif;-webkit-text-size-adjust:100%}
body{max-width:980px;margin:auto;padding:1.4rem clamp(1rem,4vw,3rem) 3rem}
header{display:flex;justify-content:space-between;gap:.4rem 1rem;flex-wrap:wrap;border-bottom:1px solid var(--red);padding-bottom:.7rem}
header strong{font-size:.72rem;letter-spacing:.11em;text-transform:uppercase;color:var(--red)}header span{font:italic 1rem var(--serif)}
h1,h2,h3{font-weight:400;font-family:var(--serif);line-height:1.15;margin:0;letter-spacing:-.02em}h1{font-size:clamp(2.2rem,6vw,3.5rem);margin:1.6rem 0 .8rem}h2{font-size:1.7rem;margin:2.8rem 0 .6rem}
p{margin:.6rem 0;max-width:72ch}p.lead{font:400 clamp(1.13rem,2.4vw,1.35rem)/1.45 var(--serif)}
.nums{display:grid;grid-template-columns:repeat(3,1fr);gap:1rem;margin:1.6rem 0 0;padding:1rem 0;border-block:1px solid var(--rule)}.nums b{display:block;font:400 clamp(1.7rem,5vw,2.5rem)/1.1 var(--serif);color:var(--red)}.nums span{font-size:.86rem;line-height:1.35;display:block;color:var(--grey);margin-top:.25rem}
.key{display:flex;gap:.3rem 1.2rem;flex-wrap:wrap;font-size:.85rem;color:var(--grey);margin:.8rem 0 1rem}.key i{display:inline-block;width:.85rem;height:.6rem;margin-right:.4rem}
.test{display:grid;grid-template-columns:15rem 1fr;gap:.2rem 1.4rem;padding:.8rem 0;border-top:1px solid var(--rule)}.test h3{font-size:1.1rem;letter-spacing:0}.test small{display:block;font:400 .8rem/1.4 system-ui,sans-serif;color:var(--grey);margin-top:.2rem}
.m{display:grid;grid-template-columns:7.2rem 1fr;gap:.6rem;align-items:center;font-size:.82rem;margin:.1rem 0 .5rem}
.bar{display:grid;grid-template-columns:1fr 8.4rem;gap:.6rem;align-items:center;line-height:1.3}.bar i{display:block;height:.6rem;background:var(--pale)}.bar.f i{background:var(--red)}.bar>span:first-child{background:#f1ede5}.bar em{font-style:normal;color:var(--grey);white-space:nowrap}
details{border-top:1px solid var(--rule)}details:last-of-type{border-bottom:1px solid var(--rule)}summary{cursor:pointer;padding:.7rem 0;display:flex;gap:.8rem;align-items:baseline;list-style:none}summary::-webkit-details-marker{display:none}summary b{font-weight:400;font-size:.8rem;color:var(--red);min-width:1.4rem}summary .t{font:400 1.08rem/1.3 var(--serif);flex:1}summary .n{font-size:.8rem;color:var(--grey);white-space:nowrap}summary:after{content:"+";color:var(--red);font-size:1.1rem;width:.8rem}details[open] summary:after{content:"–"}summary:focus-visible{outline:2px solid var(--red);outline-offset:2px}
ul{margin:0 0 1rem;padding:0 0 0 2.2rem}li{margin:.5rem 0;max-width:72ch;font-size:.94rem}li small{display:block;color:var(--grey);font-size:.8rem;overflow-wrap:anywhere}
code{font:.88em ui-monospace,Menlo,Consolas,monospace;background:#f1ede5;padding:.1em .35em;overflow-wrap:anywhere}a{color:var(--red)}
@media(max-width:700px){.test{grid-template-columns:1fr}.nums{gap:.7rem}.nums span{font-size:.76rem}.m{grid-template-columns:5.6rem 1fr}.bar{grid-template-columns:1fr 7.4rem}}
@media print{html{background:#fff}*{print-color-adjust:exact;-webkit-print-color-adjust:exact}.test,li{break-inside:avoid}}
"""


def bar(n,of,word,cls=""):return f'<div class="bar {cls}"><span><i style="width:{100*n/of:.1f}%"></i></span><em>{n} of {of} {word}</em></div>'


def tests(keys):
    out=[]
    for k in keys:
        t=S[k];rows="".join(f'<div class="m"><span>{e(m)}</span><div>{bar(g["right"],g["of"],"right")}{bar(g["followed"],g["decided"],"followed","f")}</div></div>' for m,g in t["models"].items())
        out.append(f'<div class="test"><h3>{NAME[k]}<small>Paper {int(t["paper"])}. What should decide: {e(t["what"][0].lower()+t["what"][1:])}.</small></h3><div>{rows}</div></div>')
    return "".join(out)


def papers():
    out=[]
    for n,(title,sub) in claims.PAPERS.items():
        c=[x for x in C if x["paper"]==n];li=[]
        for x in c:
            how=x["noticed"];how="Counts every possible case, so there are no records to spoil" if how=="nothing to spoil" else "Spoiled records were noticed. "+how.split(", ")[0]+", "+how.split(", ",1)[1].replace(" moved"," moved along")
            li.append(f'<li>{"" if x["holds"] else "<strong>Fails.</strong> "}{e(x["text"].replace(chr(39),"’"))}.<small>{e(how)}</small></li>')
        out.append(f'<details><summary><b>{int(n)}</b><span class="t">{e(title)}</span><span class="n">{sum(x["holds"] for x in c)} of {len(c)} hold</span></summary><ul>{"".join(li)}</ul></details>')
    return "".join(out)


def main():
    use=[S[k]["models"] for k in series.USE];two=("OLMo 2 1B","Qwen2.5 1.5B");tot=lambda f:sum(m[x][f] for m in use for x in two)
    noticed=sum(x["noticed"] not in(None,"nothing to spoil") for x in C);used=sum(x["noticed"]!="nothing to spoil" for x in C)
    # The font's license travels with it.
    font=(KIT/"evaluation/caslon.css").read_text(encoding="utf-8")
    page=f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; font-src data:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="author" content="Alexandra Cary">
<title>Judgment Guard Series Repository · Alexandra Cary</title><meta name="description" content="Fifteen papers checked from their raw records, and one question asked of every model in them.">
<style>{font}{CSS}{(KIT/'evaluation/reading.css').read_text(encoding='utf-8')}</style></head><body>
<header class="journal"><b>On Human Modeling</b><div>Alexandra Cary</div><i>Judgment Guard</i><small>Series results</small></header>
<main><h1>Did the answer follow?</h1>
<p class="lead">Change the fact that should decide, and a system that is paying attention will change its answer. A system with a habit won’t, and it can still be right about half the time.</p>
<div class="nums"><div><b>{sum(x["holds"] for x in C)} of {len(C)}</b><span>findings hold when counted again from the records of {len(claims.PAPERS)} papers</span></div><div><b>{noticed} of {used}</b><span>checks that use records noticed at least one deliberate change to them</span></div><div><b>{tot("followed")} of {tot("decided")}</b><span>comparisons in which two small models followed the deciding fact, over eight tests</span></div></div>
<h2>Eight tests to work out</h2>
<p>Everything needed is in the prompt, and a few lines of code can work out each answer. The first bar counts right answers. The second takes pairs of prompts that differ only in the deciding fact, and counts the pairs in which both answers were right. Independent uniform guesses would get both answers right in 66 of 288 pairs on average per model. One test has four choices and the other seven have two. In the rest of the pairs the answer mostly stayed the same. That was so in 515 of 576, and in 40 more at least one answer was a tie.</p>
<div class="key"><span><i style="background:var(--pale)"></i>Right</span><span><i style="background:var(--red)"></i>Followed the deciding fact</span></div>
{tests(series.USE)}
<h2>Three other tests</h2>
<p>In the first the prompt spells out the rule for each answer. In the second the line asked about states the answer. The third is the shopping test, with vague descriptions of the two searches and three other models. The <a href="evaluation/index.html">case explorer</a> shows it one product at a time.</p>
{tests([k for k in S if k not in series.USE])}
<h2>The papers</h2>
<p>Open a paper to see what was counted. Under each finding is the damage that made its check come out differently.</p>
{papers()}
<h2>What this can’t show</h2>
<p>It shows that these numbers follow from the stored records. It can’t show that an argument is right, that a real case was read fairly, or that larger models would do the same. The people and places in the prompts are invented. The comparison across papers was made after the scores were known, and the tests share models and some of their cases, so the results aren’t independent.</p>
<h2>Check it, or test another model</h2>
<p><code>python3 check.py</code> counts everything again. <code>python3 check.py --challenge</code> spoils the records first. <code>python3 ask.py --help</code> explains how to put the 1,712 prompts to another model. README.md has the rest.</p>
</main></body></html>
"""
    (KIT/"index.html").write_text(page,encoding="utf-8");print(f"index.html written, {len(page):,} characters")


if __name__=="__main__":main()
