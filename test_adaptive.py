import unittest
from adaptive_ocr import Line,ranges,extract,load_cache
from audit import read

def line(t,y,h=32,x=30,mask=False):
    return Line(t,x,y,890,h,95,mask)

class AdaptiveTests(unittest.TestCase):
    def test_explicit_server_clock(self):
        rows=[line("Bountiful Crescendo",100,48),line("2027-01-07 04:00 - 2027-01-14 03:59 (server time)",500)]
        r=extract(rows,{"activities":["Bountiful Crescendo"],"banners":[]},"4.0","2026-12-22 11:00")
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["name"],"Bountiful Crescendo")
        self.assertFalse(r[0]["global_start"])
        self.assertFalse(r[0]["eligible"])
    def test_region_missing_zone_and_mask(self):
        rows=[line("[America] 2027-01-01 04:00 - 2027-01-08 03:59 (server time)",100),
              line("2027-01-01 04:00 - 2027-01-08 03:59",400),
              line("2027-01-01 04:00 - 2027-01-08 03:59 (server time)",900,mask=True)]
        self.assertFalse(ranges(rows,"4.0","2026-12-22 11:00"))
    def test_wrong_version_and_partial(self):
        rows=[line("Version 3.8 update - 2027-01-08 03:59 (server time)",100),
              line("2027-01-01 04:00 (server time) - before Version 4.1 update maintenance",400)]
        r=ranges(rows,"4.0","2026-12-22 11:00")
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]["precision"],"partial")
        self.assertNotIn("end",r[0])
    def test_phase_boundary(self):
        rows=[line("Resonator Weapon Convene",100,45),
              line("Version 4.0 update - 2027-01-14 09:59 (server time)",250),
              line("First Banner",350,40),line("Resonator Weapon Convene",1000,45),
              line("2027-01-14 10:00 - 2027-02-01 11:59 (server time)",1300),
              line("Second Banner",1450,40)]
        r=extract(rows,{"activities":[],"banners":["First Banner","Second Banner"]},"4.0","2026-12-22 11:00")
        self.assertEqual([(x["name"],x["global_start"]) for x in r],[("First Banner",True),("Second Banner",False)])
