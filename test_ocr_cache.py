import io,json,tempfile,unittest
from PIL import Image
from collect_trial import trial
from pathlib import Path
from adaptive_ocr import Line
from ocr_cache import OcrCache
from feed_health import health_record

class CacheHealthTests(unittest.TestCase):
    def test_same_image_reuses_raw_lines_and_changed_image_rescans(self):
        with tempfile.TemporaryDirectory() as d:
            calls=[]
            def scan(p):
                calls.append(p)
                return [Line("Banner title",10,20,30,40,98)]
            c=OcrCache(d,"test-engine-1")
            a=c.scan(b"one","poster",scan)
            b=c.scan(b"one","different-path",scan)
            self.assertEqual(a,b);self.assertEqual(len(calls),1)
            c.scan(b"two","poster",scan)
            self.assertEqual(len(calls),2)
            c=OcrCache(d,"test-engine-2");c.scan(b"one","poster",scan)
            self.assertEqual(len(calls),3)
    def test_corrupt_record_and_empty_results_not_reused(self):
        with tempfile.TemporaryDirectory() as d:
            c=OcrCache(d,"test")
            c.scan(b"one","poster",lambda p:[Line("Old",0,0,1,1,90)])
            next(Path(d).glob("*.json")).write_text('{"lines":"corrupt"}')
            lines=c.scan(b"one","poster",lambda p:[Line("New",0,0,1,1,90)])
            self.assertEqual(lines[0].text,"New")
            c.scan(b"two","poster",lambda p:[])
            c.scan(b"two","poster",lambda p:[])
            self.assertEqual(c.hits,0)
    def test_collection_resolves_fresh_schedule_on_cache_hit(self):
        with tempfile.TemporaryDirectory() as d:
            b=io.BytesIO();Image.new("RGB",(300,800),"white").save(b,"JPEG")
            articles=[{"articleId":1,"articleTitle":"Version 9.9 Maintenance","articleContent":"Maintenance Time: 2027-01-01 04:00 - 2027-01-01 11:00 (UTC+8)"},
                      {"articleId":2,"articleTitle":"Update Content | Version 9.9","articleContent":'<img src="https://hw-media-cdn-mingchao.kurogame.com/object/123/test.jpg">'}]
            calls=[]
            def scan(p):
                calls.append(p)
                return [Line("Pioneer Podcast",100,100,450,50,95),Line("Version 9.9 update - 2027-02-08 03:59 (server time)",100,500,900,30,95)]
            def run():
                return trial({"version":"9.9","activities":[]},articles,fetch=lambda *a,**k:b.getvalue(),scan=scan,ocr_cache=OcrCache(d,"fixture"))
            first,second=run(),run()
            self.assertEqual(first["reconciled"],second["reconciled"])
            self.assertEqual(first["ocr_cache"],{"hits":0,"misses":1})
            self.assertEqual(second["ocr_cache"],{"hits":1,"misses":0})
            self.assertEqual(len(calls),1)
    def test_status_is_independent_from_schedule(self):
        feed={"schema":"wuwa-auto-lab/1","version":"4.0","t":1000}
        old=dict(feed)
        for collect,guard,expected in [("success","success","ok"),("success","failure","blocked"),("failure","skipped","failed")]:
            h=health_record(feed,collect,guard,2000)
            self.assertEqual(h["status"],expected);self.assertEqual(h["dataT"],1000)
            self.assertEqual(h["version"],"4.0");self.assertEqual(h["checkedAt"],2000)
        self.assertEqual(feed,old)
        with self.assertRaises(ValueError):health_record({"schema":"wrong"}, "success","success",2000)
