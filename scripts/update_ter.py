
    #!/usr/bin/env python3
import datetime as dt
import json
import pathlib
import sys

from amfipy import TERClient

OUT = pathlib.Path("data/ter.json")
CATEGORIES = [
    "Equity Scheme",
    "Debt Scheme",
    "Hybrid Scheme",
    "Other Scheme",
    "Solution Oriented Scheme",
]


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
    rows = []
    for cat in CATEGORIES:
        part = client.fetch(month=month, category=cat, fund_type="-1")
        n = len(part) if isinstance(part, list) else 0
        print(f"{cat}: {n} rows")
        if isinstance(part, list):
            rows.extend(part)
    if len(rows) < 100:
        raise SystemExit(f"Only {len(rows)} TER rows in total; keeping previous data")
    keys = sorted({k for r in rows for k in r.keys()})
    print("TER month:", month, "| total rows:", len(rows))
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
