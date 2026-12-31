# SPDX-License-Identifier: MIT
import json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import reversal as R


class Reversal(unittest.TestCase):
    def test_stored(self):
        self.assertEqual(R.report(),json.loads((R.HERE/"reversal.json").read_text()))

    def test_parts_add_up(self):
        for arms in R.report().values():
            for r in arms.values():
                self.assertEqual(r["followed"]+r["opposite"]+r["unchanged"],32)
                self.assertEqual(r["right"],2*r["followed"]+r["unchanged"])

    def test_one_letter(self):
        for letter in "AB":
            for r in R.count(dict.fromkeys(R.ARM,letter)).values():
                self.assertEqual((r["right"],r["followed"],r["unchanged"],r["steady"]),(32,0,32,0))

    def test_reversed_answers_go_the_opposite_way(self):
        right={i:"A" if (k["order"]==0)==(k["operation"]=="replace") else "B" for i,k in R.KEY.items()}
        for r in R.count({i:"AB"[c=="A"] for i,c in right.items()}).values():
            self.assertEqual((r["right"],r["opposite"]),(0,32))

    def test_missing_and_bad_input(self):
        c=dict.fromkeys(R.ARM,None)
        self.assertEqual(R.count(c)["short"]["incomplete"],32)
        c.pop("t001")
        with self.assertRaises(ValueError):R.count(c)
        with self.assertRaises(ValueError):R.count(dict.fromkeys(R.ARM,"C"))


if __name__=="__main__":unittest.main()
