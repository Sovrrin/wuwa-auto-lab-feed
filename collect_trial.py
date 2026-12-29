"""GitHub-runner dry run. Public official notices and images, no schedule publishing."""
import argparse,json,re,subprocess
from datetime import datetime,timezone
from pathlib import Path
import tempfile
from urllib.parse import urlparse
from PIL import Image
from preview import collect,read_url,BASE
from audit import plain,MAINTENANCE,official_candidates,activity_candidates,key
from image_download import Images
from adaptive_ocr import catalogue,scan_image,extract
from banner_history import archive_identities,current_identities
from reconcile import schedule
from rotation_calendar import calendar_days
from recurring_timing import next_maintenance
from ocr_cache import OcrCache

MAX_IMAGE_BYTES=32*1024*1024
MAX_TOTAL_BYTES=120*1024*1024

def planned_launch(articles,version):
    dates={m.group(1) for a in articles if re.search(r"\bVersion\s+"+re.escape(version)+r"(?![\d.])",a["articleTitle"],re.I)
           if (m:=MAINTENANCE.search(plain(a["articleContent"])))}
    if len(dates)!=1:raise ValueError("Missing/conflicting official planned maintenance end")
    return dates.pop()

def image_manifest(articles,version):
    selected=[]
    for a in articles:
        t=a["articleTitle"]
        if not re.search(r"\bVersion\s+"+re.escape(version)+r"(?![\d.])",t,re.I):continue
        if not re.search(r"update content|upcoming events",t,re.I):continue
        p=Images();p.feed(a["articleContent"])
        for url in p.urls:
            if url not in {x["url"] for x in selected}:
                selected.append({"articleId":a["articleId"],"url":url})
    if not selected:raise ValueError("No current-version official poster images discovered")
    if len(selected)>16:raise ValueError("Unexpected poster count")
    return selected

def validation_summary(text, images, secondary):
    # A diagnostic, not a completeness assertion. Repeated names may represent
    # legitimate recurring cycles; report timing discrepancies for review.
    groups={}
    for origin,items in (("official text",text),("poster OCR",images),("secondary feed",secondary)):
        for r in items:
            if not r.get("name") or not r.get("start") or not r.get("end"):continue
            ident=(r.get("kind",r.get("category")),key(r["name"]))
            groups.setdefault(ident,[]).append((origin,r))
    conflicts=[]
    for (kind,name),items in groups.items():
        clocks={(r["start"],r["end"]) for _,r in items}
        zones={r["global_start"] for _,r in items if r.get("global_start") is not None}
        if len(clocks)>1 or len(zones)>1:
            conflicts.append({"kind":kind,"name":name,"sources":sorted({src for src,_ in items}),
                              "clock_ranges":[list(c) for c in sorted(clocks)],
                              "zone_conflict":len(zones)>1})
    img_names={(r["category"],key(r["name"])) for r in images if r.get("name")}
    not_seen=sorted({(r["kind"],r["name"]) for r in text
                     if r.get("name") and r.get("start") and r.get("end")
                     and (r["kind"],key(r["name"])) not in img_names})
    return {"publication_allowed":False,"completeness_proven":False,
            "unresolved_or_uncertain_image_headings":sum(not r.get("name") or r.get("association") in ("unverified visual heading","tentative typed banner heading") for r in images),
            "partial_image_times":sum(not r.get("end") for r in images),
            "potential_timing_conflicts":conflicts,
            "timed_text_titles_not_detected_in_posters":[{"kind":k,"name":n} for k,n in not_seen],
            "note":"Name comparisons are diagnostic only; repeated names can describe distinct rotations."}

def trial(feed,articles,fetch=read_url,scan=scan_image,archive=None,calendar=calendar_days,ocr_cache=None):
    version=feed["version"];launch=planned_launch(articles,version)
    text=official_candidates(articles,version);secondary=activity_candidates(feed)
    history=archive_identities(archive)+current_identities(articles)
    cat=catalogue(articles,version,history,secondary)
    candidates=[];rotation=[];manifest=image_manifest(articles,version);total=0
    with tempfile.TemporaryDirectory() as tmp:
        for i,m in enumerate(manifest):
            data=fetch(m["url"],accept="image/jpeg,image/png",limit=MAX_IMAGE_BYTES)
            total+=len(data)
            if total>MAX_TOTAL_BYTES:raise ValueError("Total image byte limit exceeded")
            if not(data.startswith(b"\xff\xd8\xff") or data.startswith(b"\x89PNG\r\n\x1a\n")):raise ValueError("Expected official poster image")
            path=Path(tmp)/f"poster-{i}.img";path.write_bytes(data)
            with Image.open(path) as im:
                w,h=im.size
                if w*h>50_000_000:raise ValueError("Poster has too many pixels")
            m["dimensions"]=[w,h]
            if h/w<2.5:
                day_rows=calendar(path,m["articleId"],version,launch)
                rotation.extend(day_rows)
                m["status"]="calibrated day-only rotation evidence" if day_rows else "landscape or short poster; adaptive tall-poster reader not applicable"
                continue
            lines=ocr_cache.scan(data,path,scan) if ocr_cache is not None else scan(path)
            found=extract(lines,cat,version,launch)
            for c in found:
                c.pop("ocr_title",None)
                candidates.append({**c,"articleId":m["articleId"],"image_index":i})
            m["status"]="candidate extraction complete"
            m["candidate_count"]=len(found)
    combined=schedule(text,candidates,secondary,history,rotation)
    maintenance=next_maintenance(combined["rows"],archive,
        lambda id_:json.loads(fetch(BASE+"articles/"+id_+".json",accept="application/json")),plain)
    return {"version":version,"time_utc":datetime.now(timezone.utc).isoformat(),
            "status":"CANDIDATES_ONLY","publication_allowed":False,"planned_launch":launch,
            "source_article_ids":[a["articleId"] for a in articles],"images":manifest,"next_maintenance":maintenance,
            "text_facts":text,
            "secondary_candidates":secondary,
            "rotation_days":rotation,
            "banner_identity_count":len(history),
            "reconciled":combined,
            "validation":validation_summary(text,candidates,secondary),
            "image_candidates":candidates,
            "ocr_cache":{"hits":ocr_cache.hits,"misses":ocr_cache.misses} if ocr_cache is not None else None,
            "limitations":["No completeness proof; image title/phase association may be ambiguous.",
               "Future landscape layouts use an unproven adaptive row detector; absence of date evidence blocks feed replacement. Exact rotation clocks and complete coverage remain unverified.",
               "No events.json output, repository writes, or widget modifications."]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,help="New diagnostic report file")
    p.add_argument("--ocr-cache-dir",help="Optional raw OCR observation cache")
    args=p.parse_args()
    out=Path(args.output)
    if out.exists():raise FileExistsError(out)
    try:
        feed,articles,archive=collect(include_archive=True)
        cache=None
        if args.ocr_cache_dir:
            try:cache=OcrCache(args.ocr_cache_dir)
            except (OSError,subprocess.SubprocessError):print("Optional OCR cache unavailable; scanning normally.")
        r=trial(feed,articles,archive=archive,ocr_cache=cache)
    except Exception as e:
        # Keep evidence of the failure in the runner artifact; never create a
        # replacement schedule. No credentials or response bodies are logged.
        r={"status":"SOURCE_OR_PROCESSING_FAILURE","publication_allowed":False,
           "error_type":type(e).__name__}
        with out.open("x",encoding="utf8") as f:json.dump(r,f,indent=2)
        raise
    with out.open("x",encoding="utf8") as f:json.dump(r,f,indent=2,ensure_ascii=False)
    print("Collected",len(r["image_candidates"]),"image candidates; publication disabled.")
    print("Reconciliation statistics:",json.dumps(r["reconciled"]["stats"],sort_keys=True))
if __name__=="__main__": main()
