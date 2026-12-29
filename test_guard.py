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
