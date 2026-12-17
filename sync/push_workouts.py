"""Send upcoming runs from plan/plan.json to intervals.icu, which forwards them to Garmin Connect
and on to the watch (intervals.icu Settings > Garmin > "Upload planned workouts" must be on).

Needs the environment variable INTERVALS_API_KEY (intervals.icu > Settings > Developer Settings).
Run:  python sync/push_workouts.py                 next 14 days
      python sync/push_workouts.py --only 2026-12-17   one day (for testing)
      python sync/push_workouts.py --dry-run           print what would be sent, send nothing
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
API = "https://intervals.icu/api/v1/athlete/0"
PREFIX = "miami-plan-"

TIME = re.compile(r"(\d+):(\d{2})")


def secs(m: re.Match) -> int:
    return int(m.group(1)) * 60 + int(m.group(2))


def mmss(s: int) -> str:
    return f"{s // 60}:{s % 60:02d}"


def pace_target(p: str) -> str:
    """'9:00–9:45' -> '9:45-9:00/mi Pace' (slower first), '8:35' -> '8:35/mi Pace', '9:45+' -> '10:30-9:45/mi Pace'."""
    t = [secs(m) for m in TIME.finditer(str(p))]
    if not t:
        return "Z2 Pace"
    if len(t) == 1 and "+" in str(p):
        t = [t[0], t[0] + 45]
    if len(t) == 1:
        return f"{mmss(t[0])}/mi Pace"
    lo, hi = min(t), max(t)
    return f"{mmss(hi)}-{mmss(lo)}/mi Pace"


def rest_secs(text: str) -> int:
    m = re.search(r"(\d+)\s*(sec|s\b|min)", str(text))
    if not m:
        return 90
    return int(m.group(1)) * (60 if m.group(2) == "min" else 1)


def mi(x: float) -> str:
    return f"{x:g}mi"


def description(run: dict) -> str:
    lines = []
    for st in run.get("steps", []):
        label = re.sub(r"[^\w &+./-]", "", st["label"]).strip()
        if st.get("kind") == "stride":
            n = st.get("reps", 4)
            lines += ["", f"Strides {n}x", "- Stride 20s 7:00-6:30/mi Pace", f"- Walk or jog {rest_secs(st.get('rest'))}s 12:00-10:00/mi Pace"]
        elif st.get("reps"):
            lines += ["", f"Main set {st['reps']}x", f"- Rep {mi(st['rep_miles'])} {pace_target(st['pace'])}",
                      f"- Easy jog {rest_secs(st.get('rest'))}s 11:00-9:45/mi Pace"]
        else:
            lines += ["", label, f"- {mi(st['miles'])} {pace_target(st['pace'])}"]
    note = run.get("details", "")
    return (note + "\n" if note else "") + "\n".join(lines).strip() + "\n"


def events(days: list[dict]) -> list[dict]:
    out = []
    for d in days:
        r = d.get("run")
        if not r:
            continue
        out.append({
            "category": "WORKOUT",
            "type": "Run",
            "start_date_local": f"{d['date']}T00:00:00",
            "name": r["title"].title() if r["title"].isupper() else r["title"],
            "description": description(r),
            "external_id": PREFIX + d["date"],
        })
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--only", help="send just this date (YYYY-MM-DD)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", help="show how intervals.icu parsed the workout on this date (YYYY-MM-DD)")
    a = ap.parse_args()

    if a.check:
        return check(a.check)
    plan = json.loads((ROOT / "plan" / "plan.json").read_text())
    today = datetime.now(ZoneInfo("America/New_York")).date()
    if a.only:
        window = [d for d in plan["days"] if d["date"] == a.only]
    else:
        end = today + timedelta(days=a.days)
        window = [d for d in plan["days"] if today.isoformat() <= d["date"] <= end.isoformat()]
    evs = events(window)
    stale = [{"external_id": PREFIX + d["date"]} for d in window if not d.get("run")]

    if a.dry_run:
        for e in evs:
            print(f"--- {e['start_date_local'][:10]}  {e['name']}\n{e['description']}")
        print(f"{len(evs)} workouts, {len(stale)} rest days to clear")
        return

    key = os.environ.get("INTERVALS_API_KEY")
    if not key:
        sys.exit("INTERVALS_API_KEY is not set")
    import requests
    s = requests.Session()
    s.auth = ("API_KEY", key)
    if evs:
        r = s.post(f"{API}/events/bulk", params={"upsert": "true"}, json=evs, timeout=60)
        if not r.ok:
            sys.exit(f"intervals.icu refused the workouts ({r.status_code}): {r.text[:300]}")
        print(f"sent {len(evs)} workouts: " + ", ".join(f"{e['start_date_local'][:10]} {e['name']}" for e in evs))
    if stale:
        r = s.put(f"{API}/events/bulk-delete", json=stale, timeout=60)
        print(f"cleared rest days: {r.status_code}")


def check(day: str):
    key = os.environ.get("INTERVALS_API_KEY")
    if not key:
        sys.exit("INTERVALS_API_KEY is not set")
    import requests
    r = requests.get(f"{API}/events", params={"oldest": day, "newest": day, "resolve": "true"}, auth=("API_KEY", key), timeout=60)
    r.raise_for_status()
    for e in r.json():
        doc = e.get("workout_doc") or {}
        print(f"{e.get('name')}  type={e.get('type')}  external_id={e.get('external_id')}")
        for st in doc.get("steps", []):
            pace = st.get("pace") or {}
            print(f"  step: distance={st.get('distance')} m  duration={st.get('duration')} s  reps={st.get('reps')}  "
                  f"pace={pace}  text={st.get('text')}")
            for sub in st.get("steps", []) or []:
                print(f"     sub: distance={sub.get('distance')}  duration={sub.get('duration')}  pace={sub.get('pace')}")
        if not doc.get("steps"):
            print("  no structured steps found")
        print(f"  moving_time={e.get('moving_time')}  distance={e.get('distance')}")


if __name__ == "__main__":
    main()
