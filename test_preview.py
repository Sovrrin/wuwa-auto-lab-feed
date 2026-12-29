from pathlib import Path
import unittest
import json
import preview

class PreviewTests(unittest.TestCase):
    def test_select_current_version(self):
        xml=b"""<feed xmlns="http://www.w3.org/2005/Atom">
        <entry><title>Version 4.0 Update Maintenance Notice</title><id>urn:article:5930</id></entry>
        <entry><title>Version 4.0 Featured Convene</title><id>urn:article:6027</id></entry>
        <entry><title>Version 3.8 Featured Convene</title><id>urn:article:5830</id></entry>
        </feed>"""
        self.assertEqual(preview.article_ids(xml,"4.0"),["5930","6027"])
        with self.assertRaises(ValueError):preview.article_ids(xml,"4.1")
        def fetch(url):
            if url==preview.ACTIVITY:return b'{"version":"4.0","activities":[]}'
            if url==preview.ATOM:return xml
            return json.dumps({"articleId":int(Path(url).stem)}).encode()
        feed,articles=preview.collect(fetch)
        self.assertEqual(feed["version"],"4.0")
        self.assertEqual([a["articleId"] for a in articles],[5930,6027])
    def test_bad_id_rejected(self):
        with self.assertRaises(ValueError):preview.article_ids(b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Version 4.0 Featured Convene</title><id>https://example.invalid</id></entry></feed>',"4.0")
if __name__=="__main__":unittest.main()
