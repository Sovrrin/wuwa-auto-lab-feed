"""Optional content-addressed cache for raw tall-poster OCR observations.

Only OCR lines are cached; every run still downloads/verifies images and
re-runs title matching, timetable reconciliation and publication guards.
Cache corruption is a miss, never a reason to publish a speculative schedule.
"""
from dataclasses import asdict
import hashlib,json,math,os,subprocess,tempfile
from pathlib import Path
from PIL import __version__ as pillow_version
import numpy
from adaptive_ocr import Line

MAX_CACHE_BYTES=8*1024*1024
MAX_LINES=50000
CACHE_LIMIT_BYTES=64*1024*1024
CACHE_LIMIT_FILES=128

def scanner_fingerprint():
    src=Path(__file__).with_name("adaptive_ocr.py").read_bytes()
    engine=subprocess.run(["tesseract","--version"],capture_output=True,check=True,timeout=10).stdout
    return hashlib.sha256(src+engine+pillow_version.encode()+numpy.__version__.encode()).hexdigest()

def valid_lines(rows):
    if not isinstance(rows,list) or len(rows)>MAX_LINES:raise ValueError("invalid OCR lines")
    out=[]
    for r in rows:
        if not isinstance(r,dict) or set(r)!={"text","x","y","w","h","conf","mask"}:raise ValueError("invalid OCR observation")
        if not isinstance(r["text"],str) or len(r["text"])>4000 or not isinstance(r["mask"],bool):raise ValueError("invalid OCR text")
        if any(type(r[k]) is not int or not 0<=r[k]<=100000 for k in ("x","y","w","h")):raise ValueError("invalid OCR geometry")
        if type(r["conf"]) not in (int,float) or not math.isfinite(r["conf"]) or not 0<=r["conf"]<=100:raise ValueError("invalid OCR confidence")
        out.append(Line(**r))
    return out

class OcrCache:
    def __init__(self,directory,fingerprint=None):
        self.root=Path(directory);self.root.mkdir(parents=True,exist_ok=True)
        self.fingerprint=fingerprint or scanner_fingerprint()
        self.hits=0;self.misses=0
    def scan(self,data,path,scan):
        digest=hashlib.sha256(data).hexdigest()
        key=hashlib.sha256((self.fingerprint+":"+digest).encode()).hexdigest()
        target=self.root/(key+".json")
        try:
            if target.stat().st_size>MAX_CACHE_BYTES:raise ValueError("oversized OCR cache")
            record=json.loads(target.read_text(encoding="utf8"))
            if record.get("imageSha256")!=digest or record.get("scanner")!=self.fingerprint:raise ValueError("cache identity mismatch")
            lines=valid_lines(record["lines"])
            self.hits+=1
            try:os.utime(target,None)
            except OSError:pass
            return lines
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            pass
        self.misses+=1
        lines=scan(path)
        try:
            rows=[asdict(line) for line in lines]
            valid_lines(rows)
            # Do not cache empty OCR output; transient OCR failures can recover.
            if rows:
                raw=json.dumps({"imageSha256":digest,"scanner":self.fingerprint,"lines":rows},ensure_ascii=False).encode()
                if len(raw)<=MAX_CACHE_BYTES:
                    with tempfile.NamedTemporaryFile(dir=self.root,delete=False) as f:
                        tmp=Path(f.name);f.write(raw)
                    try:os.replace(tmp,target)
                    finally:tmp.unlink(missing_ok=True)
                    self.prune()
        except (OSError,ValueError,TypeError):
            pass
        return lines

    def prune(self):
        # Bound the cache across versions; prune only our hash-named records.
        try:
            files=[]
            for path in self.root.glob("*.json"):
                if len(path.stem)!=64 or any(c not in "0123456789abcdef" for c in path.stem):continue
                st=path.stat();files.append((st.st_mtime,st.st_size,path))
            files.sort(reverse=True);used=0
            for i,(_,size,path) in enumerate(files):
                if i>=CACHE_LIMIT_FILES or used+size>CACHE_LIMIT_BYTES:path.unlink(missing_ok=True)
                else:used+=size
        except OSError:pass
