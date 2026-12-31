"""Take the protections out one at a time, in a temporary copy, and see whether the random check notices.
Run from the archive folder: python -B tests/removals.py"""
import shutil,subprocess,sys,tempfile,traceback
from pathlib import Path
R=Path(__file__).resolve().parents[1]
V=[('Priority check','if conflict:','if False:'),
('Unanswered request','elif h["reply"] == "pending":','elif False:'),
('Matching lists','or a["records"] != b["records"]:','or False:'),
('Hold after an objection','hold = "owner_challenge"','pass'),
('Shared commitment','elif False in checks.values():','elif False:'),
('Objection from an older screen, as in version 0.1.0','elif op == "challenge" and 0 <= message["epoch"] <= s["epoch"]:','elif op == "challenge" and message["epoch"] == s["epoch"]:')]
missed=0
for name,a,b in V:
    with tempfile.TemporaryDirectory() as t:
        for d in('judgment_guard','tests'):shutil.copytree(R/d,Path(t)/d,ignore=shutil.ignore_patterns('__pycache__'))
        p=Path(t)/'judgment_guard'/'guard.py';s=p.read_text(encoding='utf8');assert s.count(a)==1,name;p.write_text(s.replace(a,b),encoding='utf8')
        q=subprocess.run([sys.executable,'-B',str(Path(t)/'tests'/'random_walk.py')],capture_output=True,text=True)
        line=[l.strip() for l in q.stderr.splitlines() if l.strip().startswith('assert')];found=q.returncode!=0 and 'AssertionError' in q.stderr;missed+=not found
        print(('Caught  ' if found else 'MISSED  ')+name+(' | '+line[-1] if line else ''),flush=True)
assert not missed
print('Every removal was caught')
