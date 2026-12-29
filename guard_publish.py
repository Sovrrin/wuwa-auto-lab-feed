"""Guarded refresh of the experimental public lab feed only.

Completeness cannot be certified. A new-version calendar without day evidence
or a missing identity blocks replacement; retain the existing experimental JSON.
"""
import argparse,json,re
from pathlib import Path
from export_preview import make_preview

def decide(report,old):
    n=make_preview(report)
    stats=report["reconciled"]["stats"]
    if old.get("schema")!="wuwa-auto-lab/1" or old.get("lab") is not True or old.get("complete") is not False:
        raise ValueError("Refusing to replace non-lab feed")
    if n["t"]<old["t"]:raise ValueError("Older source report")
    version=lambda v:tuple(map(int,v.split(".")))
    if version(n["version"])<version(old["version"]):raise ValueError("Source version regressed")
    if stats["banner_identities_unresolved"] or stats["tentative"]:raise ValueError("Unresolved banner identities or tentative heading")
    # A new arbitrary poster geometry is not proven complete. In particular,
    # keep a previous readable lab feed if the new version's recurring
    # calendar has not yielded evidence for both recurring series.
    modes={"tower of adversity","whimpering wastes"}
    matched={m for m in modes if any(m in r.get("name","").lower() and r.get("status")=="calendar_day_only" for r in report["reconciled"]["rows"])}
    if matched!=modes:raise ValueError("Recurring calendar not confirmed; preserve existing lab feed")
    unresolved=report["reconciled"]["unresolved_evidence"]
    if any(r.get("reason") in ("multiple official clock ranges","partial official timing conflicts with exact record") for r in unresolved):
        raise ValueError("Conflicting official clocks; retain last valid lab feed")
    if n["version"]==old["version"]:
        for kind in ("banners","activities"):
            before={x["name"] for x in old["raw"][kind]}
            after={x["name"] for x in n["raw"][kind]}
            if not before<=after:raise ValueError("Same-version timed event coverage regressed")
        if n["timedCount"]+len(n["unclocked"])<old["timedCount"]+len(old["unclocked"]):
            raise ValueError("Same-version total coverage regressed")
    # Do not create a daily commit for the exact same calendar. The 't' value
    # is the date on which the current displayed schedule was generated.
    a,b=dict(n),dict(old);a.pop("t",None);b.pop("t",None)
    return None if a==b else n

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--diagnostics",required=True);p.add_argument("--existing",required=True)
    p.add_argument("--output",required=True)
    a=p.parse_args()
    if Path(a.existing).name!="events-lab.json" or Path(a.output).name!="events-lab.next.json":
        raise ValueError("Only separate lab data paths allowed")
    r=decide(json.loads(Path(a.diagnostics).read_text()),json.loads(Path(a.existing).read_text()))
    if r is None:
        print("No event changes. Existing lab feed retained.")
        return
    with Path(a.output).open("x",encoding="utf8") as f:json.dump(r,f,ensure_ascii=False,indent=2);f.write("\n")
    print("Guarded experimental feed candidate generated.")
if __name__=="__main__":main()
