"""Take the register's protections out one at a time, in a temporary copy, and see whether the random check notices.
Run from the archive folder: python -B tests/register_removals.py"""
import shutil,subprocess,sys,tempfile
from pathlib import Path
R=Path(__file__).resolve().parents[1]
V=[('A place before an invitation','            if not s["protected"]:\n                return dict(s, rejected="no_cover")\n            if s["state"] != "covered":','            if s["state"] != "covered" and s["protected"]:'),
('On time','elif ready > s["deadline"]:','elif False:'),
('Agreement of everyone involved','elif not all(facts.values()):','elif False:'),
('A provider other than the volunteer','elif provider in (s["volunteer"], s["beneficiary"]):','elif False:'),
('A yes retired when the place is lost','if s["answer"] == "yes":','if False:'),
('A refusal from an older screen','(epoch != s["epoch"] and not negative)','epoch != s["epoch"]'),
('A refusal that stays final','            if s["answer"] in ("no", "withdraw"):\n                return dict(s, rejected="already_answered")\n','')]
missed=0
for name,a,b in V:
    with tempfile.TemporaryDirectory() as t:
        for d in('judgment_guard','tests'):shutil.copytree(R/d,Path(t)/d,ignore=shutil.ignore_patterns('__pycache__'))
        p=Path(t)/'judgment_guard'/'refusal.py';s=p.read_text(encoding='utf8');assert s.count(a)==1,name;p.write_text(s.replace(a,b),encoding='utf8')
        q=subprocess.run([sys.executable,'-B',str(Path(t)/'tests'/'register_walk.py')],capture_output=True,text=True)
        line=[l.strip() for l in q.stderr.splitlines() if 'assert ' in l];found=q.returncode!=0 and 'AssertionError' in q.stderr;missed+=not found
        print(('Caught  ' if found else 'MISSED  ')+name+(' | '+line[-1][line[-1].index('assert'):][:110] if line else ' | '+q.stderr[-200:]),flush=True)
assert not missed
print('Every removal was caught')
