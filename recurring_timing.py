"""Supplement official calendar evidence without altering its original precision.

Four AM is the fixed server clock, not a daylight-saving local clock.
A phase maintenance deadline is China time, irrespective of selected server.
Only one version-specific estimate is calibrated from a live countdown.
"""
import re
from datetime import datetime, timedelta
from xml.etree import ElementTree as ET

ROTATIONS = ("Tower of Adversity: Hazard Revisited", "Whimpering Wastes")
MINUTE = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}"
MAINT_START = re.compile(r"Maintenance Time:\s*("+MINUTE+r")\s*[-–—]\s*("+MINUTE+r")\s*\(UTC\+8\)", re.I)
PHASE = re.compile(r"before Version (\d+\.\d+) maintenance", re.I)

def timing_for(row, version, maintenance=None):
    if row.get("kind") != "activities": return None
    if row["name"] in ROTATIONS and row.get("status") == "calendar_day_only":
        s, e = (datetime.fromisoformat(row[k]) for k in ("start_day", "end_day"))
        if e-s == timedelta(days=28):
            return {"method":"recurring_reset_rule", "startDate":row["start_day"]+" 04:00",
                    "endDate":row["end_day"]+" 04:00", "endZone":"server",
                    "note":"Official calendar dates, 28-day cycle, and established 04:00 server reset rule. Future reset hours are inferred, not printed in the calendar."}
    if row["name"] != "Endstate Matrix" or row.get("status") != "partial_time" or row.get("global_start") is not False:
        return None
    m=PHASE.fullmatch(row.get("end_condition") or "")
    if not m:return None
    target=m.group(1)
    rec=(maintenance or {}).get(target, {})
    if rec.get("status")=="conflict":return None
    if rec.get("status")=="confirmed":
        end=rec["start"]
        # End must follow the phase start on even the latest supported server.
        if datetime.fromisoformat(end)-timedelta(hours=8) <= datetime.fromisoformat(row["start"])+timedelta(hours=5):return None
        # A distant or malformed match should stay partial.
        if datetime.fromisoformat(end)-datetime.fromisoformat(row["start"])>timedelta(days=90):return None
        return {"method":"official_maintenance_start","startDate":row["start"],"endDate":end,
                "endZone":"utc+8","articleIds":rec["articleIds"],
                "note":"Phase ends when next-version maintenance begins (official UTC+8 start)."}
    if version=="4.0" and target=="4.1" and row["start"]=="2026-12-29 04:00":
        return {"method":"maintenance_estimate","startDate":row["start"],"endDate":"2027-02-02 04:00","endZone":"utc+8",
                "note":"Estimated phase deadline from the observed 4.0 in-game America-server countdown; not an official maintenance announcement."}
    return None

def next_maintenance(rows, archive, fetch_article, plain):
    """Read only specifically named public maintenance notices for phase targets."""
    if not archive:return {}
    targets={m.group(1) for r in rows if r.get("name")=="Endstate Matrix" and r.get("status")=="partial_time"
             if (m:=PHASE.fullmatch(r.get("end_condition") or ""))}
    ns={"a":"http://www.w3.org/2005/Atom"}
    root=ET.fromstring(archive)
    result={}
    for target in targets:
        pat=re.compile(r"\bVersion\s+"+re.escape(target)+r"(?![\d.])",re.I)
        ids=set()
        for entry in root.findall("a:entry",ns):
            title=entry.findtext("a:title",default="",namespaces=ns)
            identifier=entry.findtext("a:id",default="",namespaces=ns)
            if pat.search(title) and re.search(r"maintenance notice",title,re.I) and (m:=re.fullmatch(r"urn:article:(\d+)",identifier)):
                ids.add(m.group(1))
        if not ids:continue
        if len(ids)>5:
            result[target]={"status":"conflict"};continue
        found=set()
        for id_ in sorted(ids):
            # A listed notice that cannot be read is not confirmation.
            a=fetch_article(id_)
            if str(a["articleId"])!=id_ or not pat.search(a["articleTitle"]):
                result[target]={"status":"conflict"};break
            matches=MAINT_START.findall(plain(a["articleContent"]))
            if len(matches)!=1:
                result[target]={"status":"conflict"};break
            s,e=matches[0]
            if not timedelta(0)<datetime.fromisoformat(e)-datetime.fromisoformat(s)<=timedelta(days=2):
                result[target]={"status":"conflict"};break
            found.add(s)
        if target in result:continue
        result[target]=({"status":"confirmed","start":next(iter(found)),"articleIds":sorted(ids)}
                        if len(found)==1 else {"status":"conflict"})
    return result
