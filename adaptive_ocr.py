"""Adaptive candidate reader for tall official Kuro poster artwork.
No version-specific coordinates or tracker input. Never publishes a feed.
Dates are extracted with OCR and associated to recognizable section headings.
Image processing requires Pillow and Tesseract with English language data.
"""
import argparse,csv,io,json,os,re,subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass,asdict
from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
from PIL import Image,ImageOps
import numpy as np
from audit import official_candidates,read,plain

STAMP=r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}"
RANGE=re.compile(r"(Version\s+(\d+\.\d+)\s+update|"+STAMP+r")\s*[-–—]\s*("+STAMP+r")\s*\(server time\)",re.I)
PARTIAL=re.compile(r"("+STAMP+r")\s*\(server time\)\s*[-–—]\s*before Version\s+(\d+\.\d+)\s+update maintenance",re.I)
REGION=re.compile(r"\[(?:America|Europe|SEA|Asia|TW/HK/MO)\]",re.I)
EVERGREEN=["Pioneer Podcast","Endstate Matrix","Bountiful Crescendo","Chord Cleansing","Tower of Adversity","Whimpering Wastes","Back to Solaris","Sweetdream Tuning"]
TILE=1900; OVERLAP=250

def norm(s):return re.sub(r"[^a-z0-9]","",s.lower())

@dataclass
class Line:
    text:str; x:int; y:int; w:int; h:int; conf:float; mask:bool=False

def lines_from_tsv(tsv,offset=0,mask=False):
    g=defaultdict(list)
    for r in csv.DictReader(io.StringIO(tsv),delimiter="\t",quoting=csv.QUOTE_NONE):
        if r.get("level")=="5" and r.get("text","").strip():
            try:
                g[(r["block_num"],r["par_num"],r["line_num"])].append((r["text"],int(r["left"]),int(r["top"])+offset,int(r["width"]),int(r["height"]),float(r["conf"])))
            except (ValueError,TypeError):continue
    out=[]
    for ws in g.values():
        x,y=min(w[1] for w in ws),min(w[2] for w in ws)
        out.append(Line(" ".join(w[0] for w in ws),x,y,max(w[1]+w[3] for w in ws)-x,max(w[4] for w in ws),sum(max(0,w[5]) for w in ws)/len(ws),mask))
    return out

def merge(lines):
    out=[]
    # Keep one overlapping-tile observation of the same line, preferring confidence.
    for l in sorted(lines,key=lambda x:(x.y,x.x,-x.conf)):
        duplicate=next((i for i in range(len(out)-1,max(-1,len(out)-35),-1) if abs(out[i].y-l.y)<=12 and abs(out[i].x-l.x)<=30 and norm(out[i].text)==norm(l.text)),None)
        if duplicate is not None:
            if (out[duplicate].mask and not l.mask) or (l.mask==out[duplicate].mask and l.conf>out[duplicate].conf):out[duplicate]=l
        else:out.append(l)
    return sorted(out,key=lambda x:(x.y,x.x))

def marker_crops(im,lines):
    """Find compact banner heading crops from nearby right-side Convene labels.

    No fixed panel number, phase, or version coordinates. The crops only
    contribute name observations, not date observations.
    """
    groups=[]
    for l in lines:
        if l.x<im.width*.48 or l.conf<65 or l.h<14:continue
        t=norm(l.text)
        if not any(v in t for v in ("featured","weaponconvene","resonatorconvene","collabconvene")):continue
        if any(abs(l.y-g.y)<150 for g in groups):continue
        groups.append(l)
    extra=[]
    for l in groups[:24]:
        x0=0;x1=min(im.width,int(l.x+20))
        y0=max(0,l.y-70);y1=min(im.height,l.y+180)
        rgb=im.crop((x0,y0,x1,y1)).convert("RGB")
        a=np.asarray(rgb,dtype=np.int16)
        r,g,b=(a[:,:,i] for i in range(3))
        # Try grayscale plus an independently isolated red heading. In older
        # posters the regular grayscale pass still supplies the title when
        # red chroma is absent; skip an empty red mask.
        options=[ImageOps.autocontrast(ImageOps.grayscale(rgb))]
        red=((r-g>28)&(r-b>28)&(r>75)&(g<185))
        if red.mean()>.025:options.append(Image.fromarray(np.uint8(255*(~red))))
        for c in options:
            c=c.resize((c.width*2,c.height*2))
            buf=io.BytesIO();c.save(buf,format="PNG")
            rr=subprocess.run(["tesseract","stdin","stdout","-l","eng","--psm","6","tsv"],input=buf.getvalue(),capture_output=True,check=True,timeout=30,env={**os.environ,"OMP_THREAD_LIMIT":"1"})
            for h in lines_from_tsv(rr.stdout.decode("utf8",errors="replace"),0,True):
                extra.append(Line(h.text,h.x//2+x0,h.y//2+y0,h.w//2,h.h//2,h.conf,True))
    return extra

def scan_image(path):
    with Image.open(path) as im:
        w,h=im.size
        if h/w<2.5 or h>30000 or w>3000: return []
        # Rescale to width 1080 so thresholds are proportional, not to a known layout.
        if w!=1080:im=im.resize((1080,round(h*1080/w)))
        lines=[]
        for y in range(0,im.height,TILE):
            c=ImageOps.autocontrast(ImageOps.grayscale(im.crop((0,y,im.width,min(im.height,y+TILE+OVERLAP)))))
            b=io.BytesIO();c.save(b,format="PNG")
            r=subprocess.run(["tesseract","stdin","stdout","-l","eng","--psm","11","tsv"],input=b.getvalue(),capture_output=True,check=True,timeout=75,env={**os.environ,"OMP_THREAD_LIMIT":"1"})
            lines+=lines_from_tsv(r.stdout.decode("utf8",errors="replace"),y)
        # Stylized banner names often disappear in grayscale. If a combined
        # phase heading is detected, try a second, color-isolated heading pass.
        if any("resonatorweaponconvene" in norm(l.text) for l in lines):
            # The palette is inferred from the image, not game version.
            light=float(np.median(np.array(im.convert("L").resize((108,108)))))>115
            for y in range(0,im.height,TILE):
                a=np.asarray(im.crop((0,y,im.width,min(im.height,y+TILE+OVERLAP))).convert("RGB"),dtype=np.int16)
                r,g,b=(a[:,:,i] for i in range(3))
                mask=((r-g>38)&(r-b>34)&(r>85)&(g<175)) if light else ((r>175)&(g>175)&(b>165))
                c=Image.fromarray(np.uint8(255*(~mask)))
                buf=io.BytesIO();c.save(buf,format="PNG")
                rr=subprocess.run(["tesseract","stdin","stdout","-l","eng","--psm","11","tsv"],input=buf.getvalue(),capture_output=True,check=True,timeout=75,env={**os.environ,"OMP_THREAD_LIMIT":"1"})
                lines+=lines_from_tsv(rr.stdout.decode("utf8",errors="replace"),y,True)
            lines+=marker_crops(im,merge(lines))
        return merge(lines)

def load_cache(folder,stem,color_folder=None):
    rows=[]
    for f in sorted(Path(folder).glob(stem+"_*.tsv")):
        rows+=lines_from_tsv(f.read_text(encoding="utf8",errors="replace"),int(f.stem.rsplit("_",1)[1]))
    if color_folder:
        for f in sorted(Path(color_folder).glob(stem+"_*.tsv")):
            rows+=lines_from_tsv(f.read_text(encoding="utf8",errors="replace"),int(f.stem.rsplit("_",1)[1]),True)
    return merge(rows)

def clock(s):return datetime.fromisoformat(s).strftime("%Y-%m-%d %H:%M")

def ranges(lines,version,launch):
    records=[]
    lines=[l for l in lines if not l.mask]
    for i,l in enumerate(lines):
        if not re.search(r"(?:\d{4}-\d\d-\d\d \d\d:\d\d|Version\s+\d+\.\d+\s+update)",l.text,re.I):continue
        # Only nearby OCR fragments to the right of labels, or in the same line.
        extras=[z for z in lines[i+1:i+12] if 0<=z.y-l.y<=100 and z.x>=l.x-25 and z.conf>=50 and not z.mask]
        joined=l.text+" "+" ".join(z.text for z in extras if len(z.text)<100)
        if REGION.search(l.text):continue
        if not RANGE.search(l.text) and REGION.search(joined):continue
        m=RANGE.search(joined)
        if m:
            s,v,e=m.groups()
            if v and v!=version:continue
            try:a,b=launch if v else clock(s),clock(e)
            except ValueError:continue
            if not a or not a<b:continue
            rec={"y":l.y,"x":l.x,"start":a,"end":b,"global_start":bool(v),"precision":"minute"}
        else:
            m=PARTIAL.search(joined)
            if not m:continue
            try:a=clock(m.group(1))
            except ValueError:continue
            rec={"y":l.y,"x":l.x,"start":a,"global_start":False,"end_condition":"before Version "+m.group(2)+" maintenance","precision":"partial"}
        if any(abs(rec["y"]-r["y"])<80 and rec["start"]==r["start"] and rec.get("end")==r.get("end") for r in records):continue
        records.append(rec)
    return records

def catalogue(articles,version,history=(),secondary=()):
    records=official_candidates(articles,version)
    out={k:set() for k in ("banners","activities")}
    out["activities"].update(EVERGREEN)
    out["activities"].update(r["name"] for r in secondary if r.get("name"))
    out["banners"].update(r["name"] for r in history if r.get("name"))
    for r in records:out[r["kind"]].add(r["name"])
    # Extract additional structurally labelled event names from official
    # notices; no reference widget labels are used as extraction input.
    for a in articles:
        if not re.search(r"\bVersion\s+"+re.escape(version)+r"(?![\d.])",a["articleTitle"],re.I):continue
        for m in re.finditer(r"\[([^\]]{3,100})\]\s+(?:Limited-Time (?:Login|Material Double Drop|Echo Double Drop)|Featured (?:Exploration|Commission)|(?:\d+-Day) Login|Leisure|Combat|Photo Collection|Story|Area Exploration|Web|Login|Special|Commission) Event\b",plain(a["articleContent"]),re.I):
            out["activities"].add(m.group(1))
    result={k:sorted(v) for k,v in out.items()}
    types=defaultdict(set)
    for r in history:
        if r.get("banner_type"):types[r["name"]].add(r["banner_type"])
    result["banner_types"]={n:next(iter(v)) for n,v in types.items() if len(v)==1}
    return result

def heading_windows(lines):
    # OCR line windows for name recognition; large headings may span two lines.
    windows=[]
    for i,l in enumerate(lines):
        if l.conf<45 or l.h<18 or len(norm(l.text))<4:continue
        windows.append((l.text,l.y,l.x,l.h,l.conf))
        for z in lines[i+1:i+7]:
            if 10<=z.y-l.y<=125 and abs(z.x-l.x)<100 and z.conf>=45 and z.h>=18:
                windows.append((l.text+" "+z.text,l.y,min(l.x,z.x),max(l.h,z.h),min(l.conf,z.conf)))
    return windows

def title_score(name,txt):
    a,b=norm(name),norm(txt)
    if not a or not b:return 0
    if a in b and (len(a)>=7 or a==b):return 1
    if len(a)<8:return 0
    # Compare windows around a canonical title, allowing only limited OCR noise.
    if len(b)>len(a)+20:return 0
    if len(b)>len(a)+3:
        return max(SequenceMatcher(None,a,b[i:i+len(a)+3]).ratio() for i in range(min(len(b)-len(a)+1,25)))
    return SequenceMatcher(None,a,b).ratio()

def generic_heading(t):
    t=re.sub(r"^[^A-Za-z0-9]+|[^A-Za-z0-9!?'’]+$","",t).strip()
    t=re.sub(r"\s+(?:Limited-Time|Featured|Leisure|Combat|Login|7-Day|Story|Web)\b.*(?:Event|Convene).*$","",t,flags=re.I).strip()
    if not (2<=len(t.split())<=8) or not re.search(r"[A-Za-z]{3}",t):return None
    if re.search(r"\b(?:duration|eligibility|rewards|event details|featured|convene|version|maintenance|bundles?|guarantee|astrite|premium|reward|before|after|server time|double drop event)\b",t,re.I):return None
    words=re.findall(r"[A-Za-z][A-Za-z’']*",t)
    if sum(w[0].isupper() for w in words)<max(1,len(words)//2):return None
    return t

def heading_match(windows,names,lo,hi,require_large=True,min_score=.87):
    out=[]
    for t,y,x,h,c in windows:
        if not lo<=y<hi or (require_large and h<36):continue
        if re.search(r"\d{4}-\d\d|server time|(?:event details|duration|eligibility|rewards)\b",t,re.I):continue
        for n in names:
            score=title_score(n,t)
            if score>=min_score:
                out.append(dict(name=n,y=y,score=round(score,3),ocr_title=t,confidence=round(c,1),h=h))
    return out

def phase_marker(lines,r):
    for l in lines:
        if r["y"]-550<=l.y<=r["y"] and l.conf>=35:
            t=norm(l.text)
            if "resonatorweaponconvene" in t or "reverbconvene" in t:
                return True
    return False

def tentative_banner_matches(lines,wins,cat,lo,hi,accepted):
    """Low-confidence candidates are only surfaced if a typed visual marker
    sits next to a unique historical name approximation. Never auto-eligible."""
    out={}
    known=cat.get("banner_types",{})
    for l in lines:
        if not lo<=l.y<hi or l.x<500 or l.conf<70:continue
        t=norm(l.text)
        category="weapon" if "weaponconvene" in t else "resonator" if "resonatorconvene" in t else None
        if not category or "resonatorweapon" in t:continue
        # A recognized title close to this marker already explains the panel.
        if any(abs(r["y"]-l.y)<240 for r in accepted.values()):continue
        best={}
        for txt,y,x,h,c in wins:
            if not l.y-180<=y<=l.y+100 or x>=l.x-120 or h<36 or c<55:continue
            if len(norm(txt))<9 or re.search(r"convene|duration|rewards|server time",txt,re.I):continue
            for name in cat["banners"]:
                if name in accepted or known.get(name)!=category or len(norm(name))<10:continue
                score=title_score(name,txt)
                if score>=.60 and (name not in best or score>best[name]["score"]):
                    best[name]={"name":name,"score":round(score,3),"y":y,"confidence":round(c,1),"h":h}
        ranked=sorted(best.values(),key=lambda r:r["score"],reverse=True)
        if ranked and ranked[0]["score"]>=.70 and (len(ranked)==1 or ranked[0]["score"]-ranked[1]["score"]>=.09):
            n=ranked[0]["name"]
            if n not in out or ranked[0]["score"]>out[n]["score"]:out[n]=ranked[0]
    return out

def extract(lines,names,version,launch):
    rs=ranges(lines,version,launch)
    wins=heading_windows(lines)
    phases=[i for i,r in enumerate(rs) if phase_marker(lines,r)]
    # In some posters the large phase label is OCR-invisible. Infer a second
    # group only on a known banner poster when multiple catalogue banner titles
    # follow its duration, rather than treating the row as an activity.
    if phases:
        for i,r in enumerate(rs):
            hi=rs[i+1]["y"] if i+1<len(rs) else max((l.y for l in lines),default=r["y"])+1
            hits=heading_match(wins,names["banners"],r["y"]+25,hi,False)
            if len({h["name"] for h in hits})>=2 and i not in phases:phases.append(i)
    # A poster containing two explicit phase windows is treated as a banner
    # poster; other duration rows remain event candidates. An isolated banner
    # marker is also sufficient if it has a combined Resonator/Weapon heading.
    out=[]
    for i,r in enumerate(rs):
        y=r["y"]
        if i in phases:
            hi=rs[i+1]["y"] if i+1<len(rs) else max((l.y for l in lines),default=y)+1
            found=heading_match(wins,names["banners"],y+25,hi,False)
            best={}
            for m in found:
                if m["name"] not in best or m["score"]>best[m["name"]]["score"]:best[m["name"]]=m
            for m in best.values():out.append({**r,**{k:v for k,v in m.items() if k!="y"},"category":"banners","association":"catalogue+OCR within phase section","eligible":False})
            tentative=tentative_banner_matches(lines,wins,names,y+25,hi,best)
            for m in tentative.values():out.append({**r,**{k:v for k,v in m.items() if k!="y"},"category":"banners","association":"tentative typed banner heading","eligible":False})
            if not best and not tentative:out.append({**r,"category":"banners","name":None,"association":"phase duration only","eligible":False})
            continue
        # No name assignment across the previous date. A limit on section length
        # guards against attaching a date to headers from earlier unrelated panels.
        lo=max(rs[i-1]["y"]+70 if i else 0,y-3100)
        matches=heading_match(wins,names["activities"],lo,y-80,True)
        # Prefer the closest recognized prominent exact/fuzzy heading. Do not
        # treat body mentions as headings; 36px is above ordinary copy here.
        # If the display heading is stylized, a readable exact name within a
        # section is useful evidence, but remains a candidate. Do not choose
        # among ambiguous mentions using distance alone.
        weak=False
        if not matches:
            smaller=heading_match(wins,names["activities"],lo,y-20,False)
            exact=[m for m in smaller if m["score"]==1]
            if len({m["name"] for m in exact})==1:
                matches=exact;weak=True
        if matches:
            best=max(matches,key=lambda m:(m["y"]//120,m["score"],m["confidence"]))
            out.append({**r,**{k:v for k,v in best.items() if k!="y"},"category":"activities","association":"catalogue+OCR exact section mention" if weak else "catalogue+OCR preceding heading","eligible":False})
        else:
            possible=[(t,yy,h,c) for t,yy,x,h,c in wins if lo<=yy<y-200 and h>=42 and c>=65 and generic_heading(t)]
            if possible:
                t,yy,h,c=max(possible,key=lambda v:(v[1]//120,v[2],v[3]))
                out.append({**r,"category":"activities","name":generic_heading(t),"ocr_title":t,"association":"unverified visual heading","eligible":False})
            else:out.append({**r,"category":"activities","name":None,"association":"time found; title unresolved","eligible":False})
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--version",required=True)
    p.add_argument("--launch",required=True,help="Official planned launch clock in UTC+8")
    p.add_argument("--articles",nargs="+",required=True)
    p.add_argument("--images",nargs="+",required=True)
    p.add_argument("--cached-tsv",help="Optional local OCR developer cache")
    p.add_argument("--cached-color-tsv",help="Optional local secondary heading cache")
    p.add_argument("--output",required=True)
    args=p.parse_args()
    cat=catalogue([read(a) for a in args.articles],args.version)
    found=[]
    for f in args.images:
        path=Path(f)
        rows=load_cache(args.cached_tsv,path.stem,args.cached_color_tsv) if args.cached_tsv else scan_image(path)
        for e in extract(rows,cat,args.version,clock(args.launch)):
            e.pop("ocr_title",None)
            found.append({**e,"source_image":path.name})
    report={"version":args.version,"publication_allowed":False,"candidates":found,"catalogue":cat,
            "limitations":["Unverified heading matches and date associations are candidates only.","No image layout coordinates or version-specific name lists used.","Unresolved entries and contradictions prevent automatic publication."]}
    with Path(args.output).open("x",encoding="utf8") as f:json.dump(report,f,indent=2,ensure_ascii=False)
    print(len(found),"candidate rows; publication disabled")
if __name__=="__main__":main()
