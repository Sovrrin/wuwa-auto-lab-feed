import unittest,io
from PIL import Image
from adaptive_ocr import Line
from collect_trial import trial,image_manifest,validation_summary

class TrialTests(unittest.TestCase):
    def setUp(self):
        self.feed={"version":"9.9","activities":[]}
        self.articles=[
            {"articleId":1,"articleTitle":"Version 9.9 Maintenance","articleContent":"Maintenance Time: 2027-01-01 04:00 - 2027-01-01 11:00 (UTC+8)"},
            {"articleId":2,"articleTitle":"Update Content | Version 9.9","articleContent":'<img src="https://hw-media-cdn-mingchao.kurogame.com/object/123/test.jpg">'},
        ]
    def test_mock_full_pipeline(self):
        b=io.BytesIO(); Image.new("RGB",(300,800),"white").save(b,"JPEG")
        r=trial(self.feed,self.articles,fetch=lambda *a,**k:b.getvalue(),scan=lambda p:[
            Line("Pioneer Podcast",100,100,450,50,95),
            Line("Version 9.9 update - 2027-02-08 03:59 (server time)",100,500,900,30,95)])
        self.assertEqual(r["image_candidates"][0]["name"],"Pioneer Podcast")
        self.assertFalse(r["publication_allowed"])
        self.assertFalse(r["validation"]["completeness_proven"])
    def test_unapproved_image_host_not_downloaded(self):
        self.articles[1]["articleContent"]='<img src="https://example.com/object/123/test.jpg">'
        with self.assertRaises(ValueError):image_manifest(self.articles,"9.9")
    def test_conflicts_reported_not_published(self):
        a={"name":"Pioneer Podcast","kind":"activities","start":"2027-01-01 11:00","end":"2027-02-01 03:59","global_start":True}
        b={**a,"category":"activities","global_start":False}
        r=validation_summary([a],[b],[])
        self.assertTrue(r["potential_timing_conflicts"][0]["zone_conflict"])
        self.assertFalse(r["publication_allowed"])
