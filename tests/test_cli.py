import copy
from fractions import Fraction
import importlib.util
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/".claude/skills/crosstab-reconciliation-audit/scripts/audit.py"
BASE=json.loads((ROOT/"examples/pass.json").read_text())
CSV=(ROOT/"examples/observations.csv").read_text()


class TestAudit(unittest.TestCase):
    def invoke(self,m,c):
        p=subprocess.run([sys.executable,str(CLI),str(m),str(c)],capture_output=True,text=True,timeout=5)
        self.assertFalse(p.stderr,p.stderr)
        result=json.loads(p.stdout)
        self.assertEqual(p.returncode,{"PASS":0,"REVIEW":1,"FAIL":2}[result["status"]])
        return result

    def run_data(self,d=None,raw=CSV):
        if d is None:d=copy.deepcopy(BASE)
        with tempfile.TemporaryDirectory() as t:
            m=Path(t)/"m.json";c=Path(t)/"o.csv"
            m.write_text(d if isinstance(d,str) else json.dumps(d));c.write_text(raw)
            return self.invoke(m,c)

    def invalid(self,d=None,raw=CSV):
        r=self.run_data(d,raw)
        self.assertEqual(r["status"],"FAIL");self.assertEqual(r["findings"][0]["code"],"INVALID_INPUT")

    def test_examples(self):
        for status in ("pass","review","fail"):
            self.assertEqual(self.invoke(ROOT/f"examples/{status}.json",ROOT/"examples/observations.csv")["status"],status.upper())

    def test_exact_signed(self):
        r=self.run_data()
        self.assertEqual(r["observed_grand_total"],"4.5")
        self.assertEqual(r["observation_count"],5)
        self.assertEqual(len(r["entries"]),9)
        self.assertTrue(all(e["status"]=="PASS" for e in r["entries"]))

    def test_missing_claim(self):
        d=copy.deepcopy(BASE); d["claims"]["cells"].pop()
        self.assertEqual(self.run_data(d)["status"],"REVIEW")

    def test_null_claim(self):
        d=copy.deepcopy(BASE);d["claims"]["grand_total"]=None
        self.assertEqual(self.run_data(d)["status"],"REVIEW")

    def test_complete_missing_observations(self):
        self.assertEqual(self.run_data(raw="row,column,value\n")["status"],"FAIL")

    def test_incomplete_signed(self):
        d=copy.deepcopy(BASE);d["evidence"]="incomplete"
        self.assertEqual(self.run_data(d,"row,column,value\nA,X,100\n")["status"],"REVIEW")

    def test_internal_conflict_incomplete(self):
        d=copy.deepcopy(BASE);d["evidence"]="unknown";d["claims"]["row_totals"][0]["value"]="9"
        self.assertEqual(self.run_data(d)["status"],"FAIL")

    def test_cells_vs_grand_without_margins(self):
        d=copy.deepcopy(BASE);d["evidence"]="unknown"
        d["claims"].update(row_totals=[],column_totals=[],grand_total="9")
        r=self.run_data(d)
        self.assertEqual(r["status"],"FAIL")
        self.assertIn("grand_from_cells",[e["kind"] for e in r["findings"]])

    def test_rows_vs_columns_without_grand(self):
        d=copy.deepcopy(BASE);d["evidence"]="incomplete"
        d["claims"].update(cells=[],grand_total=None)
        d["claims"]["row_totals"][0]["value"]="9"
        r=self.run_data(d)
        self.assertEqual(r["status"],"FAIL")
        self.assertIn("row_column_totals",[e["kind"] for e in r["findings"]])

    def test_duplicate_claim(self):
        d=copy.deepcopy(BASE);d["claims"]["cells"][1]=d["claims"]["cells"][0]
        self.invalid(d)

    def test_unknown_categories(self):
        self.invalid(raw="row,column,value\nunknown,X,2\n")
        d=copy.deepcopy(BASE);d["claims"]["cells"][0]["row"]="other"
        self.invalid(d)

    def test_duplicates_categories(self):
        d=copy.deepcopy(BASE);d["rows"]=["A","A"];self.invalid(d)

    def test_bad_csv_shape(self):
        for raw in ("row,row,value\n","row,column,value\nA,X\n","row,column,value\nA,X,1,2\n",
                    "row,column,value\n\n",'row,column,value\n"A,X,1\n'):
            with self.subTest(raw=raw): self.invalid(raw=raw)

    def test_bad_numeric(self):
        for x in ("NaN","inf","1e3","+1","01"," 1","1.0000001","1000000000001",""):
            with self.subTest(x=x):self.invalid(raw=f"row,column,value\nA,X,{x}\n")
        for x in (1.5,True,1,"50000000000000001"):
            d=copy.deepcopy(BASE);d["claims"]["grand_total"]=x
            with self.subTest(x=x):self.invalid(d)

    def test_bad_json(self):
        for raw in ('{"a":1,"a":2}','{"a":NaN}','{"a":Infinity}','{"a":1e0}','{}','[1]'):
            with self.subTest(raw=raw):self.invalid(raw)
        d=copy.deepcopy(BASE);d["extra"]=1;self.invalid(d)

    def test_large_aggregate(self):
        d=dict(schema_version=1,rows=["A"],columns=["X"],evidence="complete",
               claims=dict(cells=[dict(row="A",column="X",value="2000000000000")],
                           row_totals=[dict(row="A",value="2000000000000")],
                           column_totals=[dict(column="X",value="2000000000000")],
                           grand_total="2000000000000"))
        self.assertEqual(self.run_data(d,"row,column,value\nA,X,1000000000000\nA,X,1000000000000\n")["status"],"PASS")

    @unittest.skipUnless(os.name=="posix","POSIX required")
    def test_invalid_paths(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t);p=d/"link";p.symlink_to(ROOT/"examples/pass.json")
            fifo=d/"fifo";os.mkfifo(fifo)
            big=d/"big";big.write_bytes(b" "*(2*1024*1024+1))
            for f in (d,p,fifo,big,d/"missing"):
                with self.subTest(f=f):
                    r=self.invoke(f,ROOT/"examples/observations.csv")
                    self.assertEqual(r["findings"][0]["code"],"INVALID_INPUT")
                    self.assertNotIn(str(f),json.dumps(r))
                    r=self.invoke(ROOT/"examples/pass.json",f)
                    self.assertEqual(r["findings"][0]["code"],"INVALID_INPUT")

    @unittest.skipUnless(os.name=="posix","POSIX required")
    def test_replacement_detected(self):
        spec=importlib.util.spec_from_file_location("helper",CLI)
        helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/"a";q=Path(t)/"b";p.write_text("one");q.write_text("one")
            original=os.read;swapped=False
            def replace(fd,count):
                nonlocal swapped
                data=original(fd,count)
                if not swapped:os.replace(q,p);swapped=True
                return data
            with mock.patch.object(helper.os,"read",replace):
                with self.assertRaises(helper.Invalid):helper.read_regular(p)

    def test_oracle_seeded(self):
        rng=random.Random(8128)
        for i in range(64):
            rows=[f"r{k}" for k in range(rng.randint(1,5))]
            cols=[f"c{k}" for k in range(rng.randint(1,5))]
            records=[]
            for _ in range(rng.randrange(40)):
                records.append((rng.choice(rows),rng.choice(cols),str(rng.randint(-10000,10000)/100)))
            # Fraction computes exact sums directly from raw decimal strings.
            def sum_matching(row=None,col=None):
                return sum((Fraction(v) for r,c,v in records
                            if (row is None or r==row) and (col is None or c==col)),Fraction(0))
            def decimal(f):
                q=f*100;assert q.denominator==1
                return ("-" if q<0 else "")+f"{abs(q.numerator)//100}.{abs(q.numerator)%100:02d}"
            claims=dict(cells=[dict(row=r,column=c,value=decimal(sum_matching(r,c))) for r in rows for c in cols],
                        row_totals=[dict(row=r,value=decimal(sum_matching(r))) for r in rows],
                        column_totals=[dict(column=c,value=decimal(sum_matching(col=c))) for c in cols],
                        grand_total=decimal(sum_matching()))
            d=dict(schema_version=1,rows=rows,columns=cols,evidence="complete",claims=claims)
            raw="row,column,value\n"+"".join(",".join(rec)+"\n" for rec in records)
            r=self.run_data(d,raw)
            self.assertEqual(r["status"],"PASS",i)
            self.assertEqual(Fraction(r["observed_grand_total"]),sum_matching())
            d["claims"]["grand_total"]=decimal(sum_matching()+1)
            self.assertEqual(self.run_data(d,raw)["status"],"FAIL",i)


if __name__=="__main__":unittest.main()
