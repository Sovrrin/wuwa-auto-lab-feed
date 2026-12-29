import unittest
from export_preview import make_preview
class ExportTests(unittest.TestCase):
    def base(self):
        a={"kind":"activities","name":"Activity","start":"2027-01-01 04:00","end":"2027-01-20 03:59","global_start":False,"status":"official_text_time"}
        b={**a,"kind":"banners","name":"Example","featured":"Character","banner_type":"resonator"}
        c={"kind":"activities","name":"Partial","start":a["start"],"status":"partial_time","end_condition":"before maintenance"}
        return {"version":"4.0","time_utc":"2026-12-29T12:00:00+00:00","status":"CANDIDATES_ONLY","publication_allowed":False,"reconciled":{"completeness_proven":False,"rows":[a,b,c]}}
    def test_unclocked_not_in_countdown_rows(self):
        p=make_preview(self.base())
        self.assertEqual(p["timedCount"],2);self.assertEqual(len(p["unclocked"]),1)
        self.assertFalse(p["complete"]);self.assertTrue(p["lab"])
        self.assertIn("Character",p["raw"]["banners"][0]["name"])
    def test_failure_and_bad_date(self):
        d=self.base();d["status"]="SOURCE_OR_PROCESSING_FAILURE"
        with self.assertRaises(ValueError):make_preview(d)
        d=self.base();d["reconciled"]["rows"][0]["start"]="2027-02-30 04:00"
        with self.assertRaises(ValueError):make_preview(d)
    def test_duplicate_rejected(self):
        d=self.base();d["reconciled"]["rows"].append(d["reconciled"]["rows"][0])
        with self.assertRaises(ValueError):make_preview(d)

    def test_paired_rows_are_adjacent_and_input_names_stable(self):
        d=self.base()
        a,b,c=d["reconciled"]["rows"]
        b["pair"]={"character":"Character","partner":"Bright Star","role":"resonator","method":"official_alternating_notice","article_ids":["1"]}
        w={**b,"name":"Bright Star","featured":"Bright Star","banner_type":"weapon","pair":dict(b["pair"],partner="Example",role="weapon")}
        d["reconciled"]["rows"].append(w)
        p=make_preview(d)
        r,q=p["raw"]["banners"]
        self.assertEqual(r["name"],"Example — Character")
        self.assertEqual(q["name"],"Bright Star — Weapon")
        self.assertEqual(q["banner"]["group"],r["banner"]["group"]+1)
        self.assertEqual(q["pair"]["character"],"Character")
