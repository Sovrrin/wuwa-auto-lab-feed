"""Conservative multi-source fusion for the diagnostic lab.

Each current name/date record remains evidence, not a production feed. Old
announcements are used solely for banner identity, never current timings.
"""
from collections import defaultdict
from datetime import datetime
from audit import key

def canonical(kind,name):
    # Known generic cycle labels, without injecting an event or a date.
    s=key(name)
    if kind=="activities" and s.startswith("endstate matrix cycle "):return "endstate matrix"
    return s

def attach_pairs(rows,history):
    """Pair a currently scheduled weapon only when the official ordered
    phase-notice evidence is unique and both members share its current clock.
    Never infer a pair merely from identical timing, nor reuse old dates."""
    by_weapon=defaultdict(list)
    for h in history:
        if h.get("pair_method")=="official_alternating_notice" and h.get("paired_resonator") and h.get("paired_banner"):
            by_weapon[key(h["name"])].append(h)
    proposals=[]
    for w in rows:
        if w.get("banner_type")!="weapon":continue
        evidence=by_weapon.get(key(w["name"]),[])
        targets={(key(h["paired_banner"]),key(h["paired_resonator"])) for h in evidence}
        if len(targets)!=1:continue
        partner,character=next(iter(targets))
        matches=[c for c in rows if c.get("banner_type")=="resonator" and key(c["name"])==partner
                 and key(c.get("featured",""))==character and all(c.get(k)==w.get(k) for k in ("start","end","global_start"))]
        if len(matches)==1:
            proposals.append((matches[0],w,sorted({h["source_article_id"] for h in evidence})))
    for c,w,ids in proposals:
        if sum(x is c for x,_,_ in proposals)!=1:continue
        pair={"character":c["featured"],"method":"official_alternating_notice","article_ids":ids}
        c["pair"]=dict(pair,role="resonator",partner=w["name"])
        w["pair"]=dict(pair,role="weapon",partner=c["name"])

def schedule(text,images,secondary,history,rotation=()):
    groups=defaultdict(list)
    identities=defaultdict(list)
    for r in history:
        identities[key(r["name"])].append(r)
    for r in text:
        if r.get("featured"):
            identities[key(r["name"])].append({"name":r["name"],"featured":r["featured"],
                "banner_type":"weapon" if key(r["featured"])==key(r["name"]) else "resonator",
                "source":r.get("source")})
    # Text and image records are only matched by canonical name, never solely by
    # identical clocks. A generic/unrecognised image label remains unresolved.
    unresolved=[]
    for src,items in (("official_text",text),("official_poster",images),("secondary_feed",secondary)):
        for r in items:
            kind=r.get("kind",r.get("category"));name=r.get("name")
            if kind not in ("banners","activities"):continue
            if not name or (src=="official_poster" and r.get("association") in ("unverified visual heading","time found; title unresolved","phase duration only")):
                unresolved.append({"source":src,"name":name,"start":r.get("start"),"end":r.get("end")})
                continue
            groups[(kind,canonical(kind,name))].append((src,r))
    result=[]
    for (kind,k),items in sorted(groups.items()):
        clock_records=[(src,r) for src,r in items if src!="secondary_feed" and r.get("start") and r.get("end") and isinstance(r.get("global_start"),bool)]
        official={ (r["start"],r["end"],r["global_start"]) for src,r in clock_records }
        partial=[(src,r) for src,r in items if src=="official_poster" and r.get("start") and not r.get("end")]
        if not official and not partial:
            # Bare names in patch notes include permanent content. Do not
            # invent a schedule; preserve them as unresolved evidence instead.
            unresolved.append({"name":items[0][1]["name"],"kind":kind,"reason":"no current official clock"})
            continue
        if len(official)>1:
            # Reused names may represent multiple cycles; do not collapse
            # distinct windows silently or guess which is the intended one.
            unresolved.append({"name":items[0][1]["name"],"kind":kind,"reason":"multiple official clock ranges",
                               "clock_ranges":[list(r) for r in sorted(official)]})
            continue
        if not official:
            for src,r in partial:
                result.append({"kind":kind,"name":r["name"],"start":r["start"],"end":None,
                    "global_start":r["global_start"],"end_condition":r.get("end_condition"),
                    "status":"partial_time","sources":[src],"publication_allowed":False})
            continue
        start,end,zone=next(iter(official))
        if partial and any(r["start"]!=start or r["global_start"]!=zone for _,r in partial):
            unresolved.append({"name":items[0][1]["name"],"kind":kind,"reason":"partial official timing conflicts with exact record"})
            continue
        # Prefer the text spelling when it actually has timing; otherwise
        # use the canonical OCR dictionary match. Secondary names are never
        # promoted into authoritative dates by this function.
        src,r=next(((s,r) for s,r in clock_records if s=="official_text"),clock_records[0])
        sources=sorted({s for s,_ in clock_records})
        row={"kind":kind,"name":r["name"],"start":start,"end":end,"global_start":zone,
             "status":"official_text_time" if "official_text" in sources else "poster_time_candidate",
             "sources":sources,"publication_allowed":False,
             "evidence":[{"source":s,"article_id":v.get("articleId"),"source_label":v.get("source"),"association":v.get("association"),"score":v.get("score")} for s,v in clock_records]}
        # The secondary feed uses naive local timestamps. Flag agreement or
        # disagreement, without treating it as independent timezone proof.
        secondary_clocks={(v["start"],v["end"]) for s,v in items if s=="secondary_feed"}
        if secondary_clocks:row["secondary_clock_agreement"]=(start,end) in secondary_clocks and len(secondary_clocks)==1
        if "official_text" not in sources and all(v.get("association")=="tentative typed banner heading" for s,v in clock_records):
            row["status"]="tentative_poster_time"
        if kind=="banners":
            ids=identities.get(k,[])
            types={(v["banner_type"],v["featured"]) for v in ids}
            if len(types)==1:
                row["banner_type"],row["featured"]=next(iter(types))
                row["identity_sources"]=sorted({str(v.get("source_article_id") or v.get("source")) for v in ids})
            else:row["identity_unresolved"]=True
        result.append(row)
    attach_pairs(result,history)
    result.extend(dict(r,publication_allowed=False) for r in rotation)
    result.sort(key=lambda r:(r.get("start") or r.get("start_day") or "",r["kind"],r["name"]))
    return {"publication_allowed":False,"completeness_proven":False,
            "rows":result,"unresolved_evidence":unresolved,
            "stats":{"timed":sum(bool(r.get("start") and r.get("end")) for r in result),
                     "partial":sum(r["status"]=="partial_time" for r in result),
                     "day_only":sum(r["status"]=="calendar_day_only" for r in result),
                     "tentative":sum(r["status"]=="tentative_poster_time" for r in result),
                     "banners":sum(r["kind"]=="banners" for r in result),
                     "activities":sum(r["kind"]=="activities" for r in result),
                     "banner_identities_unresolved":sum(r.get("identity_unresolved",False) for r in result)}}
