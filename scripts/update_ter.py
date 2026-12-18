#!/usr/bin/env python3
"""
Saves AMFI's expense ratio (TER) records for open-ended mutual fund schemes to data/ter.json.
Step 1 only: keeps the records exactly as AMFI returns them, and logs the field names,
so the planner can be mapped to them with confirmed names.
"""
import datetime as dt
import json
import pathlib
import sys

from amfipy import TERClient

OUT = pathlib.Path("data/ter.json")


def financial_year(today):
    start = today.year if today.month >= 4 else today.year - 1
    return f"{start}-{start + 1}"


def main():
    client = TERClient()
    year = financial_year(dt.date.today())
    months = client.months(year=year)
    if not months:
        raise SystemExit(f"No TER months listed for {year}; keeping previous data")
    month = months[0]["MonthNumber"]
    rows = client.fetch(month=month, fund_type="Open Ended")
    if not isinstance(rows, list) or len(rows) < 1000:
        raise SystemExit(f"Only {len(rows) if isinstance(rows, list) else 'no'} TER rows for {month}; keeping previous data")
    keys = sorted({k for r in rows for k in r.keys()})
    print("TER month:", month, "| rows:", len(rows))
    print("FIELDS:", keys)
    print("FIRST ROW:", json.dumps(rows[0], ensure_ascii=False)[:800])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"month": month, "count": len(rows), "fields": keys, "rows": rows},
                              ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    sys.exit(main())
