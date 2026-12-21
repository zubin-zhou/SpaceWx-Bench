"""Fault injections and rational brute-force checks. Offline, no site packages."""
from pathlib import Path
from fractions import Fraction as F
from itertools import product
from io import StringIO
import json
import random
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from certificate import seal,verify,quadratic,endpoints,absolute
from issue import select,parse
from clock_audit import check_route
from regroup import replay

HERE=Path(__file__).resolve().parent


class Buffer:
    """Read-only stream interface for mutating test fixtures in memory."""
    def __init__(self,data):
        self.data=data

    def write_bytes(self,data):
        self.data=data

    def read_bytes(self):
        return self.data

    def open(self,**kwargs):
        return StringIO(self.data.decode("utf8"),newline="")


class SealedCases(unittest.TestCase):
    def setUp(self):
        self.f=Buffer((HERE/"example/pair.csv").read_bytes())
        self.labels=Buffer((HERE/"example/limits.csv").read_bytes())
        self.rec=Buffer(json.dumps(seal(self.f)).encode("utf8"))

    def change(self,path,start,end):
        x=path.read_bytes()
        self.assertIn(start.encode(),x)
        path.write_bytes(x.replace(start.encode(),end.encode(),1))

    def run_case(self,metric="squared"):
        return verify(self.f,self.rec,self.labels,metric)["result"]

    def test_exact_intersection(self):
        r=self.run_case()
        self.assertEqual(r["movement"],F(3,4))
        self.assertEqual(r["interior_beats_both"],[F(2,9),F(7,9)])
        self.assertEqual(self.run_case("absolute")["gain_low"],-F(1,6))

    def test_new_arrives_late(self):
        self.change(self.f,"2000-01-01T23:00:00Z","2000-01-02T00:00:01Z")
        with self.assertRaisesRegex(ValueError,"Ineligible"):
            seal(self.f)

    def test_after_target(self):
        self.change(self.f,"2000-01-02T00:00:00Z","2000-01-03T00:01:00Z")
        with self.assertRaises(ValueError):
            seal(self.f)

    def test_duplicate_case(self):
        self.change(self.f,"2,B","1,B")
        with self.assertRaises(ValueError):
            seal(self.f)

    def test_same_target_different_time(self):
        self.change(self.f,"2,B","2,A")
        with self.assertRaisesRegex(ValueError,"Inconsistent"):
            seal(self.f)

    def test_zero_weight(self):
        self.change(self.f,"1/4,3/4,1","1/4,3/4,0")
        with self.assertRaises(ValueError):
            seal(self.f)

    def test_nan(self):
        self.change(self.f,"1/4","NaN")
        with self.assertRaises(ValueError):
            seal(self.f)

    def test_revised_after_lock(self):
        self.change(self.f,"3/4","1/2")
        with self.assertRaisesRegex(ValueError,"seal"):
            self.run_case()

    def test_inverted(self):
        self.change(self.labels,",0,1",",1,0")
        with self.assertRaises(ValueError):
            self.run_case()

    def test_duplicate_label(self):
        self.change(self.labels,"B,2000","A,2000")
        with self.assertRaises(ValueError):
            self.run_case()

    def test_missing_target(self):
        self.labels.write_bytes(self.labels.read_bytes().split(b"C,2000")[0])
        with self.assertRaises(ValueError):
            self.run_case()

    def test_unbounded(self):
        self.change(self.labels,",0,1",",-inf,inf")
        with self.assertRaises(ValueError):
            self.run_case()
        self.assertEqual(self.run_case("absolute")["gain_high"],F(1,6))

    def test_opposing(self):
        x=[("t",F(0),F(1),F(1)),("t",F(1),F(0),F(1))]
        v={"t":(F(0),F(1))}
        a=quadratic(x,v)
        self.assertEqual([a["gain_low"],a["gain_high"],a["half_low"]],[0,0,F(1,4)])
        with self.assertRaises(ValueError):
            absolute(x,v)

    def test_no_change(self):
        a=quadratic([("t",F(1),F(1),F(1))],{"t":(F(-4),F(5))})
        self.assertIsNone(a["interior_beats_old"])
        self.assertIsNone(a["interior_beats_both"])

    def test_enumeration(self):
        rng=random.Random(714)
        pts=[F(0),F(1,4),F(3,5),F(1)]
        for _ in range(24):
            d=[(j%3,F(rng.randrange(-4,6)),F(rng.randrange(-4,6)),F(rng.randrange(1,7)))for j in range(7)]
            for rows,power in [(d,2),(d[:3],1)]:
                obs={k:(F(-2),F(5)) for k in range(3)}
                r=quadratic(rows,obs)
                for a,b in zip(pts[:-1],pts[1:]):
                    values=[]
                    for choice in product(*obs.values()):
                        loss=lambda t:sum(w*abs(x+t*(z-x)-choice[k])**power for k,x,z,w in rows)/sum(q[3]for q in rows)
                        values.append(loss(a)-loss(b))
                    if power==2:
                        bounds=tuple((b-a)*(r[k]+(1-a-b)*r["movement"]) for k in ("gain_low","gain_high"))
                    else:
                        bounds=endpoints(rows,obs,a,b)
                    self.assertEqual((min(values),max(values)),bounds)


class BulletinChecks(unittest.TestCase):
    def test_release_boundary(self):
        t=parse("2001-12-30T22:00:00Z")
        self.assertEqual(select({3:(t,t)},t,3,False),-1)
        self.assertEqual(select({3:(t,t)},t,3,True),3)

    def test_future_slot(self):
        t=parse("2001-12-30T22:00:00Z")
        later=parse("2001-12-31T22:00:00Z")
        self.assertEqual(select({3:(t,later)},t,3,True),-1)
        self.assertEqual(select({6:(t,t)},t,3,True),-1)

    def test_origin_clock(self):
        r=dict(date="2024-01-03",task="X",group="2023-25",comparison="PRE.48_24.cap",
               issue="2024-01-03T00:00:00Z",old="E2/test",new="-",origin="hold",
               baseline="4",offered="4",category="other")
        inputs={("DAYPRE",r["date"]):{"E2":("2024-01-02T00:01:00Z","4","E2/test")}}
        check_route(r,inputs)
        with self.assertRaises(ValueError):
            check_route(dict(r,comparison="PRE.48_24.own"),inputs)

    def test_damaged_summary(self):
        with self.assertRaises(ValueError):
            replay(Buffer(b"invalid"),None)


if __name__=="__main__":
    unittest.main()
