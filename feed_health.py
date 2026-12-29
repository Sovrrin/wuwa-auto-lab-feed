"""Create a compact optional health record for the retained/published feed.

This file is independent of the calendar. Never change event data here.
"""
import argparse,json,re,time
from pathlib import Path

def health_record(feed, collect_result, guard_outcome, now=None):
    stamp=int(time.time()*1000) if now is None else now
    if (feed.get("schema")!="wuwa-auto-lab/1" or type(feed.get("t")) is not int or
        not 0<feed["t"]<=stamp+86400000 or not re.fullmatch(r"\d+\.\d+",str(feed.get("version","")))):
        raise ValueError("Invalid retained schedule identity")
    status="failed" if collect_result!="success" else "ok" if guard_outcome=="success" else "blocked"
    return {"schema":"wuwa-auto-health/1","checkedAt":stamp,"status":status,
            "version":feed["version"],"dataT":feed["t"]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--feed",default="events-lab.json");p.add_argument("--output",default="feed-health.next.json")
    p.add_argument("--collect-result",required=True);p.add_argument("--guard-outcome",required=True)
    a=p.parse_args()
    if Path(a.feed).name not in ("events-lab.json","events-lab.next.json") or Path(a.output).name!="feed-health.next.json":
        raise ValueError("Only dedicated lab health paths allowed")
    feed=json.loads(Path(a.feed).read_text(encoding="utf8"))
    result=health_record(feed,a.collect_result,a.guard_outcome)
    with Path(a.output).open("x",encoding="utf8") as f:json.dump(result,f,indent=2);f.write("\n")
    print("Collector health:",result["status"])
if __name__=="__main__":main()
