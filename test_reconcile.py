import unittest
from datetime import datetime,timezone
from banner_history import archive_identities,current_identities,identities
from reconcile import schedule,attach_pairs
from adaptive_ocr import catalogue
from rotation_calendar import calendar_days,row_facts,generic_calendar
from PIL import Image

class ReconcileTests(unittest.TestCase):
    def test_old_notice_supplies_identity_not_clock(self):
        xml=b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>urn:article:1</id><title>[Ancient Light] Featured Resonator Convene</title><published>2026-10-01T00:00:00Z</published><content type="html">During the event, 5-Star Resonator: Example, 4-Star Resonators: Extra. 2026-10-01 10:00 - 2026-10-21 11:59 (server time)</content></entry></feed>'''
        hist=archive_identities(xml,datetime(2026,12,29,tzinfo=timezone.utc))
        self.assertEqual(len(hist),1)
        self.assertNotIn("start",hist[0])
        self.assertIn("Ancient Light",catalogue([],"4.0",hist)["banners"])
        self.assertEqual(schedule([],[],[],hist)["stats"]["timed"],0)
        self.assertEqual(archive_identities(xml,datetime(2026,9,29,tzinfo=timezone.utc)),[])
    def test_explicit_current_identity(self):
        articles=[{"articleId":1,"articleContent":"5-Star Resonator: Example (Spectro/Pistols) Obtainable through the [Ancient Light] Featured Resonator Convene. 5-Star Weapon: Star (Pistols) Obtainable through the [Star] Featured Weapon Convene."}]
        h=current_identities(articles)
        self.assertEqual([(r["name"],r["featured"]) for r in h],[("Ancient Light","Example"),("Star","Star")])
    def test_consolidate_current_text_and_poster_without_duplicating(self):
        t={"kind":"banners","name":"Example Banner","start":"2026-12-22 11:00","end":"2027-01-14 09:59","global_start":True}
        p={**t,"category":"banners","association":"catalogue+OCR within phase section","score":1}
        h=[{"name":"Example Banner","banner_type":"resonator","featured":"Example","source_article_id":"1"}]
        r=schedule([t],[p],[],h)
        self.assertEqual(r["stats"]["banners"],1)
        self.assertEqual(r["rows"][0]["featured"],"Example")
        self.assertFalse(r["publication_allowed"])
    def test_conflicting_exact_sources_unresolved(self):
        t={"kind":"activities","name":"Example","start":"2026-12-22 11:00","end":"2027-01-14 09:59","global_start":True}
        p={**t,"global_start":False,"category":"activities","association":"catalogue+OCR preceding heading"}
        r=schedule([t],[p],[],[])
        self.assertFalse(r["rows"])
        self.assertEqual(r["unresolved_evidence"][0]["reason"],"multiple official clock ranges")
    def test_partial_not_upgraded_from_naive_secondary(self):
        p={"category":"activities","name":"Endstate Matrix","start":"2026-12-29 04:00","global_start":False,"end_condition":"before maintenance","association":"catalogue+OCR preceding heading"}
        sec={"kind":"activities","name":"Endstate Matrix (Cycle 3)","start":"2026-12-29 04:00","end":"2027-02-01 03:59","global_start":None}
        r=schedule([], [p],[sec],[])
        self.assertIsNone(r["rows"][0]["end"])
    def test_calendar_wrong_aspect_and_non_contiguous_dates(self):
        self.assertEqual(generic_calendar(Image.new("RGB",(200,900)),6015,"2027-02-02 11:00"),[])
        self.assertEqual(row_facts("12.07~01.04 01.18~02.15","Tower of Adversity","2026-12-22 11:00"),[])
        self.assertEqual(len(row_facts("12.07~01.04 01.04~02.01","Tower of Adversity","2026-12-22 11:00")),2)
    def test_unknown_heading_not_promoted_by_matching_clocks(self):
        p={"category":"activities","name":"Unknown heading","start":"2027-01-01 04:00","end":"2027-01-14 03:59","global_start":False,"association":"unverified visual heading"}
        s={"kind":"activities","name":"Known event","start":p["start"],"end":p["end"],"global_start":None}
        self.assertFalse(schedule([], [p],[s],[])["rows"])

    def test_pairings_require_complete_alternating_notice_and_current_clock(self):
        title="[Version 4.1 Featured Resonator/Weapon Convene: Phase I]"
        r="[Morning Light] Featured Resonator Convene During the event, 5-Star Resonator: Example, 4-Star Resonators: Extra."
        w="[Bright Star] Featured Weapon Convene During the event, 5-Star Weapon: Bright Star, 4-Star Weapons: Extra."
        h=identities("5",title,r+" "+w)
        self.assertEqual(h[1]["paired_resonator"],"Example")
        self.assertEqual(h[1]["pair_method"],"official_alternating_notice")
        # A grouped notice and a standalone weapon notice cannot establish a pair.
        grouped=identities("5",title,r+" "+r.replace("Morning Light","Different Light").replace("Example","Other")+" "+w+" "+w.replace("Bright Star","Distant Star"))
        self.assertFalse(any(x.get("pair_method") for x in grouped))
        standalone=identities("6","[Bright Star] Featured Weapon Convene",w)
        self.assertFalse(any(x.get("pair_method") for x in standalone))
        a={"name":"Morning Light","banner_type":"resonator","featured":"Example","start":"2027-02-01 10:00","end":"2027-02-15 09:59","global_start":False}
        b={**a,"name":"Bright Star","banner_type":"weapon","featured":"Bright Star"}
        rows=[dict(a),dict(b)]
        attach_pairs(rows,h)
        self.assertEqual(rows[0]["pair"]["role"],"resonator")
        self.assertEqual(rows[1]["pair"]["character"],"Example")
        rows=[dict(a),dict(b,end="2027-02-16 09:59")]
        attach_pairs(rows,h)
        self.assertFalse(any("pair" in x for x in rows))
        other=dict(h[1],paired_resonator="Other",paired_banner="Different Light")
        rows=[dict(a),dict(b)]
        attach_pairs(rows,h+[other])
        self.assertFalse(any("pair" in x for x in rows))
