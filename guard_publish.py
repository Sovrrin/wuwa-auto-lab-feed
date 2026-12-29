"""Guarded refresh of the experimental public lab feed only.

Completeness cannot be certified. A new-version calendar without day evidence
or a missing identity blocks replacement; retain the existing experimental JSON.
"""
import argparse,json,re
from pathlib import Path
from datetime import datetime,timezone,timedelta,date
from export_preview import make_preview,minute
from reconcile import canonical


def utc_clock(s,offset=0):
    return minute(s).replace(tzinfo=timezone.utc)-timedelta(hours=offset)

def clock_key(e):
    return (e["name"],e["startDate"],e["endDate"],e["isCstStart"])

def day_key(e):
    return (e["name"],e["startDay"],e["endDay"])

def day_windows(payload):
    return {day_key(e) for e in payload["unclocked"] if "startDay" in e and "endDay" in e}

def day_or_upgraded_windows(payload):
    # Exact-clock upgrades are allowed if both printed calendar dates and
    # the event identity agree. Never use inferred clocks to fill a gap.
    return day_windows(payload)|{(e["name"],e["startDate"][:10],e["endDate"][:10]) for e in payload["raw"]["activities"]}

def latest_end(e):
    # America (UTC-5) is the latest end among supported game server clocks.
    # Allow the entire printed minute for this conservative protection.
    return utc_clock(e["endDate"],-5)+timedelta(minutes=1)

def text_coverage(report):
    """Every explicitly timed current official notice must survive export.
    This does not prove that OCR found every unannounced/image-only event."""
    rows=report["reconciled"]["rows"]
    actual={(r["kind"],canonical(r["kind"],r["name"]),r["start"],r["end"],r["global_start"])
            for r in rows if r.get("start") and r.get("end")}
    expected={(r["kind"],canonical(r["kind"],r["name"]),r["start"],r["end"],r["global_start"])
              for r in report.get("text_facts",[]) if r.get("kind") in ("banners","activities")
              and r.get("name") and r.get("start") and r.get("end") and isinstance(r.get("global_start"),bool)}
    if expected-actual:raise ValueError("An explicitly timed official notice is missing from the candidate")

def rollover_guard(report,old,new):
    # Official planned update maintenance time is published in UTC+8.
    launch=utc_clock(report.get("planned_launch"),8)
    now=datetime.fromisoformat(report["time_utc"]).astimezone(timezone.utc)
    if now<launch:raise ValueError("New version not yet launched; preserve current version")
    earliest_local_launch=(launch-timedelta(hours=5)).date()
    earliest_local_now=(now-timedelta(hours=5)).date()
    # A previous active cycle must not vanish just because a different cycle
    # of the same series was detected. Require matching day evidence or an
    # exact-clock upgrade for the printed dates.
    carry_days={day_key(e) for e in old["unclocked"] if "startDay" in e and "endDay" in e
                and date.fromisoformat(e["endDay"])>=earliest_local_now}
    if not carry_days<=day_or_upgraded_windows(new):
        raise ValueError("Still-active recurring calendar window missing at rollover")
    for kind in ("banners","activities"):
        carry_clocks={clock_key(e) for e in old["raw"][kind] if latest_end(e)>now}
        if not carry_clocks<={clock_key(e) for e in new["raw"][kind]}:
            raise ValueError("Still-active timed event missing at rollover")
        # Old events ending before the new launch are not carried into its
        # calendar. If the extractor proposes such rows, stop for inspection.
        if any(latest_end(e)<=launch for e in new["raw"][kind]):
            raise ValueError("Candidate contains timed event expired before the new version")
    if any(date.fromisoformat(e["endDay"])<earliest_local_launch for e in new["unclocked"] if "endDay" in e):
        raise ValueError("Candidate contains calendar window expired before the new version")

def decide(report,old):
    if report.get("test_only") or report.get("replay_only"):
        raise ValueError("Test/historical replay reports may never be published")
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
    text_coverage(report)
    if version(n["version"])>version(old["version"]):
        rollover_guard(report,old,n)
    if n["version"]==old["version"]:
        if not day_windows(old)<=day_or_upgraded_windows(n):
            raise ValueError("Same-version recurring calendar window disappeared")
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
