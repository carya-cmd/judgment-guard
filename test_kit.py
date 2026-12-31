# SPDX-License-Identifier: MIT
import contextlib,io,json,threading,tempfile,unittest,zipfile
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
import ask,check,claims,series


class KitTest(unittest.TestCase):
    def test_pairs_differ_only_in_the_named_fact(self):
        for make in series.TESTS:t=make();self.assertTrue(series.verify(t));self.assertTrue(t.pairs(t.decides,True));self.assertTrue(t.pairs(t.no_say,False))

    def test_right_answers_follow_everything(self):
        for make in series.TESTS:
            t=make();g=series.grade(t,{i:x["right"] for i,x in t.items.items()})
            self.assertEqual((g["right"],g["followed"],g["steady"]),(g["of"],g["decided"],g["no_say"]),t.key)

    def test_one_answer_to_everything_follows_nothing(self):
        """The same meaning every time. A letter can stand for different things, so letters are turned into meanings first."""
        for make in series.TESTS:
            t=make();c=next(iter(t.items.values()))["names"].values()
            for w in c:self.assertEqual(series.grade(t,{i:{v:k for k,v in x["names"].items()}[w] for i,x in t.items.items()})["followed"],0,t.key)

    def test_wrong_answers_follow_nothing(self):
        for make in series.TESTS:
            t=make();g=series.grade(t,{i:next(c for c in x["choices"] if c!=x["right"]) for i,x in t.items.items()});self.assertEqual((g["right"],g["followed"]),(0,0),t.key)

    def test_missing_answer_is_refused(self):
        t=series.goal()
        with self.assertRaises(ValueError):series.grade(t,{})

    def test_replies(self):
        for r,c,w in((" Yes.",["Yes","No"],"Yes"),("A X",["AX","BY"],"AX"),("**B**",["A","B"],"B"),("Yes, because",["Yes","No"],None),("“No”",["Yes","No"],"No"),("a-x",["AX","BY"],"AX"),("A1",["A","B"],None),("B7",["A","B"],None),("A + 4",["A","B"],None),("A 1 X",["AX","BY"],None),("é A",["A","B"],None),("N o",["Yes","No"],None),("Yes 2",["Yes","No"],None),("",["A","B"],None),(None,["A","B"],None)):self.assertEqual(ask.read(r,c),w)

    def test_prompts_hide_the_answers(self):
        p=ask.prompts();self.assertEqual(len(p),1712);self.assertEqual(len({x["id"] for x in p}),1712)
        self.assertEqual([x["item"] for x in p],[x["item"] for x in ask.prompts()])

    def test_stored_model_through_the_grader(self):
        """The stored answers of one model give the stored counts when they come in through the front door."""
        g=json.loads((Path(__file__).parent/"results/series.json").read_text());a={}
        for k in g:a[k]=series.stored(k)["Qwen2.5 1.5B" if k!="shopper" else "Qwen2.5 7B"]
        out=ask.grade([dict(id=p["id"],answer=a[p["test"]][p["item"]]) for p in ask.prompts()])
        for k in g:self.assertEqual(out[k],g[k]["models"]["Qwen2.5 1.5B" if k!="shopper" else "Qwen2.5 7B"],k)

    def test_asking_over_http(self):
        seen=[]
        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                x=json.loads(self.rfile.read(int(self.headers["Content-Length"])));seen.append((self.path,x["temperature"]));b=json.dumps({"choices":[{"message":{"content":"Yes."}}]}).encode()
                self.send_response(200);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
            def log_message(self,*a):pass
        s=HTTPServer(("127.0.0.1",0),H);threading.Thread(target=s.serve_forever,daemon=True).start()
        try:self.assertEqual(ask.read(ask.ask(f"http://127.0.0.1:{s.server_port}/v1","m",[{"role":"user","content":"x"}],4),["Yes","No"]),"Yes");self.assertEqual(seen,[("/v1/chat/completions",0)])
        finally:s.shutdown();s.server_close()

    def test_archives(self):
        """An empty folder, a missing archive and a changed record must each be refused. A complete set must pass."""
        K=Path(__file__).parent;S=json.loads((K/"data/sources.json").read_text(encoding="utf-8"))
        def run(folder):
            with contextlib.redirect_stdout(io.StringIO()):return check.archives(folder)
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);self.assertFalse(run(d));self.assertFalse(run(d/"nowhere"))
            for a in S["archives"]:
                with zipfile.ZipFile(d/a,"w") as z:
                    for f in S["files"]:
                        if f["archive"]==a:z.writestr(f["path"],(K/"data"/f["file"]).read_bytes())
            self.assertTrue(run(d));a=next(iter(S["archives"]));f=next(f for f in S["files"] if f["archive"]==a);(d/a).rename(d/"aside.zip");self.assertFalse(run(d))
            with zipfile.ZipFile(d/a,"w") as z:
                for g in S["files"]:
                    if g["archive"]==a:z.writestr(g["path"],(K/"data"/g["file"]).read_bytes()+(b" " if g is f else b""))
            self.assertFalse(run(d))

    def test_wrong_offer_behind_hidden_request(self):
        claim = next(c for c in claims.CLAIMS if c["id"] == "15.7")
        self.assertTrue(check.run(claim)["holds"])
        def faulty(name, rows):
            if name == "evaluation/data/bridge_predictions.csv":
                r = next(r for r in rows if r["arm"]=="isolated" and r["query"]=="offer"
                         and r["show"]=="No" and r["offer"]=="No")
                r["positive"], r["negative"] = r["negative"], r["positive"]
                r.update(prediction="Yes", correct="0")
            return rows
        from unittest.mock import patch
        with patch.object(series, "DAMAGE", faulty):
            self.assertFalse(check.run(claim)["holds"])

    def test_resume_cannot_mix_models_or_prompts(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        items = [dict(id=str(i), messages=[], choices=["Yes","No"]) for i in range(2)]
        with tempfile.TemporaryDirectory() as folder, patch.object(ask, "prompts", return_value=items):
            a = SimpleNamespace(url="http://localhost:8000/v1", model="A", out=str(Path(folder)/"out.jsonl"),
                                limit=16, resume=False)
            with patch.object(ask, "ask", side_effect=["Yes", InterruptedError()]):
                with self.assertRaises(InterruptedError): ask.collect(a)
            with patch.object(ask, "ask", return_value="No") as answer:
                with self.assertRaises(SystemExit): ask.collect(a)
                a.resume = True
                for field, value in [("model","B"), ("limit",32), ("url","http://localhost:8001/v1")]:
                    with patch.object(a, field, value):
                        with self.assertRaises(SystemExit): ask.collect(a)
                with patch.object(ask, "prompts", return_value=items[::-1]):
                    with self.assertRaises(SystemExit): ask.collect(a)
                answer.assert_not_called()
                ask.collect(a)
                answer.assert_called_once()
                with self.assertRaises(SystemExit): ask.collect(a)
                self.assertEqual([json.loads(line)["answer"] for line in Path(a.out).read_text().splitlines()], ["Yes","No"])

    def test_every_paper_has_claims(self):self.assertEqual({c["paper"] for c in claims.CLAIMS},set(claims.PAPERS))


if __name__=="__main__":unittest.main()
