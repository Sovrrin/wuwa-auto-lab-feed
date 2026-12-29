"""Recover day-only recurring cycles. Never assert an unprinted reset hour.

Known 4.0 layout is retained as a strictly article/dimension-gated profile.
Future landscape layouts get an independent title/row/date detector; it
returns nothing for ambiguous or missing dates so the publish guard stops.
"""
from datetime import date,timedelta
import io,re,os,subprocess
from PIL import Image,ImageOps
from adaptive_ocr import lines_from_tsv,heading_windows,title_score
from image_audit import ROTATIONS,ocr,days

NAMES=("Tower of Adversity","Whimpering Wastes")
DATE_PAIR=re.compile(r"(?<!\d)(\d{2})[.]?(\d{2})\s*[~–—-]\s*(\d{2})[.]?(\d{2})(?!\d)")

def row_facts(raw,name,launch):
    out={}
    for m in DATE_PAIR.finditer(raw):
        s=f"{m[1]}.{m[2]}~{m[3]}.{m[4]}"
        d=days(s,date.fromisoformat(launch[:10]))
        if not d:continue
        a,b=map(date.fromisoformat,(d["start_day"],d["end_day"]))
        # Known ordinary recurring mode length; if the publisher changes the
        # cycle duration, fail closed rather than guessing.
        if (b-a).days!=28 or not -40<=(a-date.fromisoformat(launch[:10])).days<=80:continue
        out[(a,b)]=d
    windows=sorted(out)
    if not windows or len(windows)>5 or any(windows[i][1]!=windows[i+1][0] for i in range(len(windows)-1)):
        return []
    return list(out.values())

def row_ocr(c):
    b=io.BytesIO();c.save(b,format="PNG")
    r=subprocess.run(["tesseract","stdin","stdout","-l","eng","--psm","11","tsv"],input=b.getvalue(),capture_output=True,check=True,timeout=60,env={**os.environ,"OMP_THREAD_LIMIT":"1"})
    return lines_from_tsv(r.stdout.decode("utf8",errors="replace"))

def generic_calendar(im,article_id,launch):
    if not 1.3<=im.width/im.height<=2.6 or im.width<1000:return []
    im=im.resize((3400,round(im.height*3400/im.width))).convert("RGB")
    # The title region may extend across the canvas; split the full landscape
    # into wide overlapping horizontal strips, and seek both recurring labels.
    lines=[]
    for y in range(0,im.height,620):
        c=ImageOps.autocontrast(ImageOps.grayscale(im.crop((0,y,im.width,min(im.height,y+100+620)))))
        for l in row_ocr(c):
            l.y+=y
            if l.conf>=50:lines.append(l)
    obs=heading_windows(sorted(lines,key=lambda l:(l.y,l.x)))
    positions={}
    for name in NAMES:
        hits=[(t,y,x,h,c) for t,y,x,h,c in obs if title_score(name,t)>=.90 and c>=60 and x<im.width*.55]
        if not hits:return []
        # Multiple labels far apart are ambiguous layout evidence.
        if max(y for _,y,_,_,_ in hits)-min(y for _,y,_,_,_ in hits)>120:return []
        positions[name]=max(hits,key=lambda r:(title_score(name,r[0]),r[4]))
    if abs(positions[NAMES[0]][1]-positions[NAMES[1]][1])<55:return []
    found=[]
    for name,(_,y,x,h,c) in positions.items():
        # Restrict to the visual label's row, and never overlap the other label.
        other=positions[NAMES[1] if name==NAMES[0] else NAMES[0]][1]
        boundary=(y+other)//2
        top=max(0,y-70,boundary if other<y else 0)
        bottom=min(im.height,y+max(110,h+60),boundary if other>y else im.height)
        if bottom-top<30:return []
        row=ImageOps.autocontrast(ImageOps.grayscale(im.crop((min(im.width-1,x+100),top,im.width,bottom))))
        # Scan both original and inverse row contrast. Accept only coherent
        # 28-day ranges, and only when the two OCR passes do not disagree.
        variants=[]
        for src in (row,ImageOps.invert(row)):
            txt=ocr(src.resize((src.width*2,src.height*2)),11)
            v=row_facts(txt,name,launch)
            if v:variants.append(v)
        if not variants:return []
        pairs=lambda rs:{(r["start_day"],r["end_day"]) for r in rs}
        if len(variants)==2 and pairs(variants[0])!=pairs(variants[1]):return []
        for d in variants[0]:
            found.append({"kind":"activities","name":name+(": Hazard Revisited" if name==NAMES[0] else ""),
                "start_day":d["start_day"],"end_day":d["end_day"],"status":"calendar_day_only",
                "source_article_id":str(article_id),"sources":["official_calendar_day"],"precision":"day",
                "note":"Adaptive title/row evidence; exact server reset clock not present in the calendar image."})
    return found

def calendar_days(path,article_id,version,launch):
    out=[]
    with Image.open(path) as im:
        if str(article_id)=="6015" and version=="4.0" and im.size==(3500,1969):
            for label,b in ROTATIONS.items():
                if label.startswith("Endstate Matrix"):continue
                crop=im.crop(tuple(round(x*im.width/1700) for x in b)).convert("L")
                crop=ImageOps.autocontrast(crop).resize((crop.width*4,crop.height*4))
                d=days(ocr(ImageOps.invert(crop),7,"0123456789.-+~"),date.fromisoformat(launch[:10]))
                if d:
                    out.append({"kind":"activities","name":label.rsplit("/",1)[0],
                        "start_day":d["start_day"],"end_day":d["end_day"],
                        "status":"calendar_day_only","source_article_id":str(article_id),
                        "sources":["official_calendar_day"],"precision":"day",
                        "note":"Exact server reset clock not present in the calendar image."})
            return out
        return generic_calendar(im,article_id,launch)
