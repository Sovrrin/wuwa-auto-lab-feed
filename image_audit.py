"""Day-only OCR helpers for the official landscape calendar."""
from datetime import date
import os,re,subprocess,tempfile
from pathlib import Path
ROTATIONS={
 "Tower of Adversity: Hazard Revisited/1":(963,742,1034,760),
 "Tower of Adversity: Hazard Revisited/2":(1145,742,1225,760),
 "Whimpering Wastes/1":(971,789,1020,796),
 "Whimpering Wastes/2":(1353,781,1440,798),
 "Endstate Matrix/1":(1063,865,1165,882),
}

def ocr(im, psm=11, whitelist=None):
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/"input.png";im.save(f)
        args=["tesseract",str(f),"stdout","-l","eng","--psm",str(psm)]
        if whitelist:args+=["-c","tessedit_char_whitelist="+whitelist]
        r=subprocess.run(args,check=True,capture_output=True,text=True,timeout=60,
                         env={**os.environ,"OMP_THREAD_LIMIT":"1"})
        return r.stdout
def days(text,launch):
    # The narrow date-only crops contain MM.DD~MM.DD. Allow a missing
    # period only when four digits are recognized; never repair a wrong digit.
    t=text.strip().lstrip("+")
    m=re.fullmatch(r"(\d{2})\.?(\d{2})\s*~\s*(\d{2})\.?(\d{2})",t)
    if not m:return None
    a,b,c,d=map(int,m.groups())
    ly=launch.year
    try:
        # Calendar 4.0 spans year-end, prior rotations may precede launch.
        y=ly+int(a<launch.month-6)
        z=y+int(c<a)
        s,e=date(y,a,b),date(z,c,d)
        if not s<e:return None
    except ValueError:return None
    return dict(start_day=s.isoformat(),end_day=e.isoformat(),precision="day",global_start=None,end_zone=None)
