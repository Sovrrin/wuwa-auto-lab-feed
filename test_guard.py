import unittest
from test_export import ExportTests
from export_preview import make_preview
from guard_publish import decide
class GuardTests(unittest.TestCase):
    def fixture(self):
        r=ExportTests().base()
        r["reconciled"]["rows"] += [
            {"kind":"activities","name":"Tower of Adversity","start_day":"2027-01-01","end_day":"2027-01-29","status":"calendar_day_only"},
            {"kind":"activities","name":"Whimpering Wastes","start_day":"2027-01-15","end_day":"2027-02-12","status":"calendar_day_only"}]
        r["reconciled"].update(stats={"banner_identities_unresolved":0,"tentative":0},unresolved_evidence=[])
        return r
    def test_unchanged_skip(self):
        r=self.fixture()
        self.assertIsNone(decide(r,make_preview(r)))
    def test_new_version_missing_rotation_preserves_previous(self):
        r=self.fixture();old=make_preview(r);r["version"]="4.1";r["reconciled"]["rows"].pop()
        with self.assertRaises(ValueError):decide(r,old)
    def test_same_version_missing_event(self):
        r=self.fixture();old=make_preview(r);r["reconciled"]["rows"][0]["name"]="New title"
        with self.assertRaises(ValueError):decide(r,old)

    def next_version(self):
        from copy import deepcopy
        old=self.fixture()
        new=deepcopy(old)
        new["version"]="4.1"
        new["planned_launch"]="2027-01-21 11:00"
        new["time_utc"]="2027-01-21T12:00:00+00:00"
        for r in new["reconciled"]["rows"]:
            if r.get("status")=="official_text_time":
                r["name"]="New "+r["name"]
                r["start"]="2027-01-21 11:00"
                r["end"]="2027-02-10 03:59"
        # The previous incomplete start marker ended at maintenance; it is
        # not silently copied into the next-version schedule.
        new["reconciled"]["rows"]=[r for r in new["reconciled"]["rows"] if r.get("status")!="partial_time"]
        return old,new

    def test_new_version_replaces_expired_events_and_keeps_overlapping_cycles(self):
        old,new=self.next_version()
        result=decide(new,make_preview(old))
        self.assertEqual(result["version"],"4.1")
        self.assertEqual(result["raw"]["activities"][0]["name"],"New Activity")
        self.assertEqual(len(result["unclocked"]),2)
        self.assertFalse(any(x["name"]=="Partial" for x in result["unclocked"]))

    def test_early_rollover_rejected(self):
        old,new=self.next_version()
        new["time_utc"]="2027-01-20T12:00:00+00:00"
        with self.assertRaisesRegex(ValueError,"not yet launched"):
            decide(new,make_preview(old))

    def test_missing_active_cycle_rejected_even_if_mode_present(self):
        old,new=self.next_version()
        for r in new["reconciled"]["rows"]:
            if r["name"]=="Whimpering Wastes":
                r["start_day"]="2027-02-12";r["end_day"]="2027-03-12"
        with self.assertRaisesRegex(ValueError,"Still-active recurring"):
            decide(new,make_preview(old))

    def test_missing_active_timed_event_rejected(self):
        old,new=self.next_version()
        old["reconciled"]["rows"][0]["end"]="2027-02-05 03:59"
        with self.assertRaisesRegex(ValueError,"Still-active timed"):
            decide(new,make_preview(old))

    def test_expired_old_event_not_reintroduced(self):
        old,new=self.next_version()
        new["reconciled"]["rows"].append(old["reconciled"]["rows"][0])
        with self.assertRaisesRegex(ValueError,"expired before"):
            decide(new,make_preview(old))

    def test_version_rollback_rejected_even_if_newer_timestamp(self):
        old,new=self.next_version()
        current=decide(new,make_preview(old))
        old["time_utc"]="2027-01-22T12:00:00+00:00"
        with self.assertRaisesRegex(ValueError,"version regressed"):
            decide(old,current)

    def test_missing_explicit_official_event_rejected(self):
        old,new=self.next_version()
        new["text_facts"]=[dict(kind="activities",name="Unrecovered explicit event",start="2027-01-22 04:00",end="2027-02-04 03:59",global_start=False)]
        with self.assertRaisesRegex(ValueError,"explicitly timed official notice"):
            decide(new,make_preview(old))

    def test_same_version_rotation_swap_not_hidden_by_equal_count(self):
        old=self.fixture();new=self.fixture()
        for r in new["reconciled"]["rows"]:
            if r["name"]=="Whimpering Wastes":r["start_day"]="2027-02-12";r["end_day"]="2027-03-12"
        with self.assertRaisesRegex(ValueError,"Same-version recurring"):
            decide(new,make_preview(old))

    def test_historical_replay_and_test_fixtures_never_publish(self):
        old,new=self.next_version()
        for flag in ("test_only","replay_only"):
            with self.subTest(flag=flag):
                new[flag]=True
                with self.assertRaisesRegex(ValueError,"never be published"):
                    decide(new,make_preview(old))
                del new[flag]
