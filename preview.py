"""Experimental read-only candidate collection; deliberately never publishes schedules."""
import argparse
from datetime import datetime, timezone
import json
import re
from pathlib import Path
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.parse import urlparse
from xml.etree import ElementTree as ET
from audit import official_candidates, activity_candidates

BASE="https://raw.githubusercontent.com/TheLovinator1/wutheringwaves/refs/heads/master/"
ATOM=BASE+"articles_all.xml"
ACTIVITY="https://starrailassistant.top/api/v1/activity/ww-en-US.json"
UA="WuWaTimelineCoverageExperiment/0.1 (read-only calendar research)"
LIMIT=16*1024*1024

class SameOriginRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old,new=urlparse(req.full_url),urlparse(newurl)
        if (old.scheme,old.netloc)!=(new.scheme,new.netloc):
            raise ValueError("Unexpected redirect origin")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def read_url(url,accept="application/json, application/atom+xml",limit=LIMIT):
    # Fixed public feed endpoints, no browser emulation or site scraping.
    # Do not retry blocked requests, or follow a redirect to a different origin.
    with build_opener(SameOriginRedirect()).open(Request(url,headers={"User-Agent":UA,"Accept":accept}),timeout=30) as r:
        if urlparse(r.geturl()).hostname != urlparse(url).hostname:
            raise ValueError("Unexpected redirect origin")
        data=r.read(limit+1)
        if len(data)>limit: raise ValueError("Feed exceeds size limit")
        return data

def article_ids(xml,version):
    ns={"a":"http://www.w3.org/2005/Atom"}
    root=ET.fromstring(xml)
    if not re.fullmatch(r"\d+\.\d+(?:\.\d+)?",version): raise ValueError("Invalid version")
    pattern=re.compile(r"\bVersion\s+"+re.escape(version)+r"(?![\d.])",re.I)
    ids=[]
    for entry in root.findall("a:entry",ns):
        title=entry.findtext("a:title",default="",namespaces=ns)
        id_=entry.findtext("a:id",default="",namespaces=ns)
        if pattern.search(title) and re.search("maintenance|patch notes|convene|upcoming events|update content|version preview",title,re.I):
            m=re.fullmatch(r"urn:article:(\d+)",id_)
            if m and m.group(1) not in ids: ids.append(m.group(1))
    if not ids: raise ValueError("No current-version announcements found")
    if len(ids)>40: raise ValueError("Unexpected announcement count")
    return ids

def collect(fetch=read_url,include_archive=False):
    feed=json.loads(fetch(ACTIVITY))
    version=feed["version"]
    archive=fetch(ATOM)
    ids=article_ids(archive,version)
    articles=[]
    for id_ in ids:
        a=json.loads(fetch(BASE+"articles/"+id_+".json"))
        if str(a["articleId"])!=id_: raise ValueError("Article ID mismatch")
        articles.append(a)
    return (feed,articles,archive) if include_archive else (feed,articles)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",required=True,help="New candidate-preview JSON file")
    args=parser.parse_args()
    feed,articles=collect()
    items=official_candidates(articles,feed["version"])+activity_candidates(feed)
    out={"version":feed["version"],"retrieved_utc":datetime.now(timezone.utc).isoformat(),
         "publication_allowed":False,"status":"INCOMPLETE_UNVERIFIED",
         "source_article_ids":[a["articleId"] for a in articles],
         "candidates":items,
         "limitations":["Images not parsed; exact regional schedules and completeness not proved.",
                        "Some notices lack explicit version in title and are not selected.",
                        "Title-only candidates, permanent events and duplicates may appear.",
                        "Never use this output as events.json."]}
    with Path(args.output).open("x",encoding="utf-8") as f: json.dump(out,f,indent=2,ensure_ascii=False)
    print(f"Collected {len(items)} candidate records for {feed['version']}; publication disabled.")
if __name__=="__main__": main()
