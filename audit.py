"""Read-only Wuthering Waves schedule coverage audit. Python 3.10+, no dependencies."""
import argparse
from collections import Counter
from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import unicodedata

STAMP = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}"
BANNER = re.compile(r"\[([^\]]+)\]\s+((?:Featured|Collab) (?:Resonator|Weapon) Convene?)\b", re.I)
ACTIVITY = re.compile(r"\[([^\]]+)\]\s+((?:Leisure|Area Exploration|Photo Collection|Combat|Featured Exploration|7-Day Login|Limited-Time Login|Story|Exploration|Limited-Time Material Double Drop|Limited-Time Echo Double Drop) Event)\b", re.I)
DURATION = re.compile(r"✦\s*Duration\s*[:✦]?\s*(Version\s+([\d.]+)\s+update|"+STAMP+r")\s*[-–—]\s*("+STAMP+r")\s*\(server time\)", re.I)
MAINTENANCE = re.compile(r"Maintenance Time:\s*"+STAMP+r"\s*[-–—]\s*("+STAMP+r")\s*\(UTC\+8\)", re.I)

class Plain(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts = []
    def handle_data(self, data):
        self.parts.append(data)

def plain(html):
    p = Plain(); p.feed(html); p.close()
    return " ".join(" ".join(p.parts).split())

def minute(s):
    return datetime.fromisoformat(s).strftime("%Y-%m-%d %H:%M")

def key(s):
    s = unicodedata.normalize("NFKD", s.casefold())
    return " ".join(re.sub(r"[^\w\s]", " ", s).split())

def official_candidates(articles, version):
    current = [a for a in articles if re.search(r"\bVersion\s+"+re.escape(version)+r"(?![\d.])", a["articleTitle"], re.I)]
    launch_dates = {m.group(1) for a in current if (m:=MAINTENANCE.search(plain(a["articleContent"])))}
    launch = next(iter(launch_dates)) if len(launch_dates)==1 else None
    records = []
    for a in current:
        t = plain(a["articleContent"])
        for kind, pattern in (("banners", BANNER), ("activities", ACTIVITY)):
            # The next bracket heading bounds the section, preventing dates from
            # a neighbouring event being assigned to an undated banner.
            for m in pattern.finditer(t):
                section = re.split(r"\s\[[^\]]+\]", t[m.end():], maxsplit=1)[0]
                d = DURATION.search(section)
                start=end=zone=None
                if d:
                    if d.group(2):
                        if d.group(2)==version and launch:
                            start,zone=launch,True
                    else:
                        start,zone=d.group(1),False
                    end=d.group(3)
                featured = re.search(r"5-Star (?:Resonator|Weapon):\s*([^,]+),\s*4-Star", section, re.I) if kind=="banners" else None
                records.append(dict(kind=kind, name=m.group(1).strip(), start=start, end=end,
                    featured=featured.group(1).strip() if featured else None,
                    global_start=zone, source=f"Kuro announcement {a['articleId']}",
                    timing="official text" if start and end else "title only"))
        # This is an explicitly named mail item, but its exact end minute is
        # not in the notice, so it remains title-only.
        m=re.search(r"\[Special Mail\]\s*([^!]+!)",t)
        if m:
            records.append(dict(kind="activities", name=m.group(1), start=None, end=None,
                global_start=None,source=f"Kuro announcement {a['articleId']}",timing="title only"))
    return records

def activity_candidates(feed):
    # The secondary API uses timezone-naive strings. Match displayed wall clocks
    # only; never claim independently confirmed timezone semantics from it.
    return [dict(kind="activities", name=a["name"],start=minute(a["startTime"]),
        end=minute(a["endTime"]),global_start=None,
        source="StarRailAssistant English activity feed",
        timing="naive clock; zone not supplied") for a in feed["activities"]]


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
