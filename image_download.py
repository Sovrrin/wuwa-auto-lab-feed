"""Download original public Kuro poster files for the 4.0 experimental profile."""
import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import urlparse
from preview import BASE, read_url

CDN="hw-media-cdn-mingchao.kurogame.com"

class Images(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls=[]
    def handle_starttag(self,tag,attrs):
        if tag!="img": return
        url=dict(attrs).get("src","")
        u=urlparse(url)
        if (u.scheme=="https" and u.netloc==CDN and
            re.fullmatch(r"/object/\d+/[a-zA-Z0-9-]+\.(?:jpg|png|jpeg)",u.path)
            and not u.query and not u.fragment):
            self.urls.append(url)
