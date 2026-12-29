import unittest
from copy import deepcopy
from recurring_timing import timing_for,next_maintenance
from audit import plain
from export_preview import make_preview
from test_guard import GuardTests
from guard_publish import decide

def phase(start="2026-12-29 04:00", target="4.1"):
    return dict(kind="activities",name="Endstate Matrix",start=start,global_start=False,
                status="partial_time",end_condition="before Version "+target+" maintenance")

class RecurringTests(unittest.TestCase):
    def test_reset_rule_and_changed_cycle_fallback(self):
        row=dict(kind="activities",name="Tower of Adversity: Hazard Revisited",status="calendar_day_only",start_day="2027-03-01",end_day="2027-03-29")
        t=timing_for(row,"4.1")
        self.assertEqual((t["startDate"],t["endDate"],t["endZone"]),("2027-03-01 04:00","2027-03-29 04:00","server"))
        row["end_day"]="2027-03-30"
        self.assertIsNone(timing_for(row,"4.1"))
        row["name"]="Other activity";row["end_day"]="2027-03-29"
        self.assertIsNone(timing_for(row,"4.1"))

    def test_estimate_specific_phase_only(self):
        t=timing_for(phase(),"4.0")
        self.assertEqual(t["method"],"maintenance_estimate")
        self.assertEqual(t["endDate"],"2027-02-02 04:00")
        self.assertIsNone(timing_for(phase("2027-02-02 04:00","4.2"),"4.1"))
        self.assertIsNone(timing_for(phase(),"4.0",{"4.1":{"status":"conflict"}}))

    def test_official_notice_replaces_estimate(self):
        archive='''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Wuthering Waves Version 4.1 Update Maintenance Notice</title><id>urn:article:42</id></entry></feed>'''
        article={"articleId":42,"articleTitle":"Wuthering Waves Version 4.1 Update Maintenance Notice",
                 "articleContent":"Maintenance Time: 2027-02-02 05:00 - 2027-02-02 12:00 (UTC+8)"}
        m=next_maintenance([phase()],archive,lambda i:article,plain)
        t=timing_for(phase(),"4.0",m)
        self.assertEqual((t["method"],t["endDate"],t["endZone"]),("official_maintenance_start","2027-02-02 05:00","utc+8"))
        article["articleContent"]="Maintenance Time: TBD"
        self.assertIsNone(timing_for(phase(),"4.0",next_maintenance([phase()],archive,lambda i:article,plain)))

    def test_guard_backward_compatible_and_keeps_phase(self):
        old,new=GuardTests().next_version()
        old["reconciled"]["rows"].append(phase())
        old_payload=make_preview(old)
        for item in old_payload["unclocked"]:item.pop("timing",None)
        enhanced=decide(old,old_payload)
        self.assertIsNotNone(enhanced)
        self.assertEqual(enhanced["timedCount"],old_payload["timedCount"])
        with self.assertRaisesRegex(ValueError,"phase missing"):decide(new,enhanced)
        new["reconciled"]["rows"].append(phase("2027-01-22 04:00","4.2"))
        self.assertEqual(decide(new,enhanced)["version"],"4.1")
