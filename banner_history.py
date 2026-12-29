"""Official public announcement archive: names/identity only, never reuse old dates.

The Atom archive includes article HTML. Use recent, already-published notices
as a vocabulary for OCR reruns, with source article IDs retained. No game
client or third-party tracker access.
"""
from datetime import datetime,timedelta,timezone
from xml.etree import ElementTree as ET
import re
from audit import plain,BANNER,key

NS={"a":"http://www.w3.org/2005/Atom"}
NOTICE=re.compile(r"(?:Version\s+\d+\.\d+\s+Featured Resonator/Weapon Convene|^\[[^\]]+\]\s+(?:Featured|Collab) (?:Resonator|Weapon) Convene)",re.I)
FEATURED=re.compile(r"5-Star (Resonator|Weapon):\s*([^,]+),\s*4-Star",re.I)
MAX_NOTICES=160

def identities(article_id,title,html):
    t=plain(html)
    records=[]
    # Individual notices sometimes omit the title in their HTML body; it is
    # supplied as the article's title, with the featured identity in the body.
    standalone=BANNER.match(title)
    parts=[(m.group(1),m.group(2),re.split(r"\s\[[^\]]+\]",t[m.end():],maxsplit=1)[0]) for m in BANNER.finditer(t)]
    if standalone:
        parts.insert(0,(standalone.group(1),standalone.group(2),t[:1500]))
    for label,kind,section in parts:
        f=FEATURED.search(section)
        if not f:continue
        name=label.strip()
        category="weapon" if "weapon" in kind.lower() else "resonator"
        if category!=f.group(1).lower():continue
        featured=f.group(2).strip()
        if category=="weapon":
            # Generic Absolute Pulsation is not an identifying title; the
            # featured weapon is the stable identity in these older notices.
            if key(name)=="absolute pulsation":name=featured
            if key(name)!=key(featured):continue
        records.append({"name":name,"banner_type":category,"featured":featured,"source_article_id":str(article_id)})
    # Combined official phase announcements regularly present a character
    # immediately followed by its weapon. Only accept a complete, explicitly
    # typed alternating sequence; grouped/partial notices are not pairing proof.
    if (re.search(r"Version\s+\d+\.\d+\s+Featured Resonator/Weapon Convene",title,re.I)
        and len(records)>=2 and len(records)%2==0
        and len(records)==len(list(FEATURED.finditer(t)))
        and len({(r["banner_type"],key(r["name"])) for r in records})==len(records)
        and all(r["banner_type"]==("resonator" if i%2==0 else "weapon") for i,r in enumerate(records))):
        for c,w in zip(records[::2],records[1::2]):
            w.update(paired_resonator=c["featured"],paired_banner=c["name"],
                     pair_method="official_alternating_notice")
    return records

def current_identities(articles):
    """Extract explicitly named current resonator/weapon identities from
    maintenance and patch notes (not their old schedule)."""
    out=[]
    entity=re.compile(r"5-Star (Resonator|Weapon):\s*([^()]{1,90}?)\s*\([^()]{1,100}\)",re.I)
    link=re.compile(r"Obtainable through the\s*\[([^\]]+)\]\s*((?:Featured|Collab) (?:Resonator|Weapon) Convene)",re.I)
    for a in articles:
        # Include explicit present-version phase notices even if the separate
        # history archive has not yet picked them up.
        out.extend(identities(a["articleId"],a.get("articleTitle",""),a.get("articleContent","")))
        t=plain(a.get("articleContent",""))
        ms=list(entity.finditer(t))
        for i,m in enumerate(ms):
            hi=min(len(t),m.end()+1800,ms[i+1].start() if i+1<len(ms) else len(t))
            match=link.search(t[m.end():hi])
            if not match:continue
            category=m.group(1).lower()
            if category not in match.group(2).lower():continue
            featured=m.group(2).strip();name=match.group(1).strip()
            if category=="weapon" and key(featured)!=key(name):continue
            out.append({"name":name,"banner_type":category,"featured":featured,"source_article_id":str(a["articleId"])})
    return out

def archive_identities(xml,cutoff=None):
    if xml is None:return []
    cutoff=cutoff or datetime.now(timezone.utc)
    if cutoff.tzinfo is None:raise ValueError("History cutoff must be timezone-aware")
    earliest=cutoff-timedelta(days=400)
    root=ET.fromstring(xml)
    if root.tag!="{http://www.w3.org/2005/Atom}feed":raise ValueError("Expected Atom archive")
    notices=[]
    for e in root.findall("a:entry",NS):
        title=e.findtext("a:title",default="",namespaces=NS)
        if not NOTICE.search(title):continue
        ident=e.findtext("a:id",default="",namespaces=NS)
        id_=re.fullmatch(r"urn:article:(\d+)",ident)
        if not id_:continue
        try:published=datetime.fromisoformat(e.findtext("a:published",default="",namespaces=NS))
        except ValueError:continue
        if published.tzinfo is None or not earliest<=published<=cutoff:continue
        notices.append((published,id_.group(1),title,e.findtext("a:content",default="",namespaces=NS)))
    result=[]
    for _,i,t,html in sorted(notices,reverse=True)[:MAX_NOTICES]:
        result.extend(identities(i,t,html))
    # Keep evidence of identity ambiguity, but deduplicate identical pairs.
    seen=set();out=[]
    for r in result:
        ident=(key(r["name"]),r["banner_type"],key(r["featured"]),r.get("paired_resonator"),r.get("paired_banner"))
        if ident not in seen:out.append(r);seen.add(ident)
    return out
