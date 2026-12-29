"""Convert a successful diagnostic result to an explicitly incomplete LAB feed.

No tracker reference, artwork, original descriptions, or credentials included.
Never writes to a production path. Missing exact times stay unclocked.
"""
import argparse,hashlib,json,re
from datetime import datetime,timezone
from pathlib import Path
from recurring_timing import timing_for

PALETTE=("#B881D4","#EE9673","#69B8A4","#7B9CE6","#D3B765","#D58099","#91C4DE","#9EACC4")

def color_for(label):
    return PALETTE[int.from_bytes(hashlib.sha256(label.encode()).digest()[:2],"big")%len(PALETTE)]

def minute(s):
    if not isinstance(s,str) or not re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d",s):raise ValueError("Expected minute clock")
    return datetime.strptime(s,"%Y-%m-%d %H:%M")

def lane_pack(rows,banner):
    offsets=(-5,1,8)
    ends=[]
    units=[]
    used=set()
    for e in sorted(rows,key=lambda r:(r["startDate"],r["endDate"],r["name"])):
        if id(e) in used:continue
        unit=[e]
        if banner and e.get("pair"):
            p=e["pair"]
            partners=[v for v in rows if v is not e and id(v) not in used
                and v.get("pair",{}).get("character")==p["character"]
                and v.get("pair",{}).get("role")!=p["role"]
                and all(v[k]==e[k] for k in ("startDate","endDate","isCstStart"))]
            if len(partners)==1:
                unit=sorted([e,partners[0]],key=lambda v:0 if v["pair"]["role"]=="resonator" else 1)
        used.update(map(id,unit));units.append(unit)
    units.sort(key=lambda u:(u[0]["startDate"],u[0]["endDate"],0 if len(u)==2 else 1,u[0]["name"]))
    for unit in units:
        e=unit[0]
        s=minute(e["startDate"]).replace(tzinfo=timezone.utc).timestamp()
        t=minute(e["endDate"]).replace(tzinfo=timezone.utc).timestamp()+60
        starts=[s-3600*(8 if e["isCstStart"] else zone) for zone in offsets]
        stops=[t-3600*zone for zone in offsets]
        # Place paired banners together in adjacent lanes, only when they
        # fit for every server offset. Unpaired banners retain normal packing.
        slot=next(i for i in range(len(ends)+1) if all(
            j>=len(ends) or all(a<=b for a,b in zip(ends[j],starts))
            for j in range(i,i+len(unit))))
        while len(ends)<slot+len(unit):ends.append([float("-inf")]*len(offsets))
        for j,v in enumerate(unit,slot):
            ends[j]=stops
            if banner:v["banner"]={"group":j+1}
            else:v["group"]=j+1

def make_preview(report):
    if report.get("status")!="CANDIDATES_ONLY" or report.get("publication_allowed") is not False or report.get("reconciled",{}).get("completeness_proven") is not False:
        raise ValueError("Not a successful diagnostic report")
    version=report["version"]
    if not re.fullmatch(r"\d+\.\d+",version):raise ValueError("Invalid version")
    stamp=datetime.fromisoformat(report["time_utc"])
    if stamp.tzinfo is None:raise ValueError("Missing source retrieval timezone")
    rows=report["reconciled"]["rows"]
    if not 1<=len(rows)<=250:raise ValueError("Unexpected row count")
    raw={"banners":[],"activities":[]};unclocked=[];seen=set();tentative=0
    for r in rows:
        kind=r["kind"];name=r["name"]
        if kind not in raw or not isinstance(name,str) or not 1<=len(name)<=180:raise ValueError("Invalid event identity")
        if r.get("status")=="calendar_day_only":
            start=datetime.strptime(r["start_day"],"%Y-%m-%d").date()
            end=datetime.strptime(r["end_day"],"%Y-%m-%d").date()
            if start>=end:raise ValueError("Invalid rotation range")
            entry={"name":name,"startDay":str(start),"endDay":str(end),"reason":"Official calendar days only; exact reset clock not printed."}
            if timing:=timing_for(r,version,report.get("next_maintenance")):entry["timing"]=timing
            unclocked.append(entry)
            continue
        if r.get("status")=="partial_time":
            minute(r["start"])
            entry={"name":name,"startDate":r["start"],"reason":r.get("end_condition") or "No confirmed end time."}
            if timing:=timing_for(r,version,report.get("next_maintenance")):entry["timing"]=timing
            unclocked.append(entry)
            continue
        s,e=minute(r["start"]),minute(r["end"])
        if not isinstance(r.get("global_start"),bool) or e<=s:raise ValueError("Invalid event range")
        identity=(kind,name,r["start"],r["end"],r["global_start"])
        if identity in seen:raise ValueError("Duplicate timed event")
        seen.add(identity)
        confidence=r.get("status")
        if confidence not in ("official_text_time","poster_time_candidate","tentative_poster_time"):raise ValueError("Unsupported evidence state")
        if confidence=="tentative_poster_time":tentative+=1
        label=name
        if kind=="banners":
            ty=r.get("banner_type")
            if ty=="resonator" and r.get("featured"):label+=f" — {r['featured']}"
            elif ty=="weapon":label+=" — Weapon"
            else:label+=" — Banner (identity not confirmed)"
        if confidence=="tentative_poster_time":label+=" [?]"
        desc=("Dates from current official notice." if confidence=="official_text_time" else
              "Dates and title from the official poster (candidate)." if confidence=="poster_time_candidate" else
              "Tentative poster match; do not rely on this countdown.")
        ent={"name":label,"startDate":r["start"],"endDate":r["end"],"isCstStart":r["global_start"],
             "color":color_for(name),"description":desc,"evidence":confidence}
        if kind=="banners" and r.get("pair"):
            # Stable event identity/name and timestamps remain unchanged.
            # Display clients can opt into the conservative pairing metadata.
            ent["pair"]=r["pair"]
        raw[kind].append(ent)
    if not raw["banners"] or not raw["activities"]:raise ValueError("Missing entire event category")
    lane_pack(raw["banners"],True);lane_pack(raw["activities"],False)
    return {"schema":"wuwa-auto-lab/1","lab":True,"complete":False,"version":version,
            "t":int(stamp.timestamp()*1000),"raw":raw,"unclocked":unclocked,
            "tentativeCount":tentative,"timedCount":sum(map(len,raw.values())),
            "notes":"Experimental data; not approved for production countdowns. Unclocked entries are excluded from timer lanes."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--diagnostics",required=True);p.add_argument("--output",required=True)
    a=p.parse_args()
    r=make_preview(json.loads(Path(a.diagnostics).read_text()))
    out=Path(a.output)
    if out.name=="events.json":raise ValueError("Must not use production feed filename")
    with out.open("x",encoding="utf8") as f:json.dump(r,f,ensure_ascii=False,indent=2)
    print("Lab",r["version"],r["timedCount"],"timed;",len(r["unclocked"]),"unclocked;",r["tentativeCount"],"tentative")
if __name__=="__main__":main()
