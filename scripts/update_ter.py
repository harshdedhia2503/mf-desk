#!/usr/bin/env python3
import datetime as dt
import io
import json
import pathlib
import subprocess
import sys

from amfipy import TERClient

OUT = pathlib.Path("data/ter.json")


def financial_year(today):
    start = today.year if today.month >= 4 else today.year - 1
    return f"{start}-{start + 1}"


def load_openpyxl():
    try:
        import openpyxl
    except ImportError:
        subprocess.run([sys.executable, "-m", "pip", "install", "openpyxl", "-q"], check=True)
        import openpyxl
    return openpyxl


def main():
    openpyxl = load_openpyxl()
    client = TERClient()
    year = financial_year(dt.date.today())
    months = client.months(year=year)
    if not months:
        raise SystemExit(f"No TER months listed for {year}; keeping previous data")
    month = months[0]["MonthNumber"]
    raw = client.download_excel(month=month, year=year, mf_id="All", category="-1", fund_type="-1")
    wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    ws = wb[wb.sheetnames[0]]
    table = [list(r) for r in ws.iter_rows(values_only=True)]
    header_at = next(i for i, r in enumerate(table) if sum(1 for c in r if c not in (None, "")) >= 3)
    header = [str(c).strip() if c is not None else f"col{i}" for i, c in enumerate(table[header_at])]
    rows = []
    for r in table[header_at + 1:]:
        if not any(c not in (None, "") for c in r):
            continue
        rows.append({header[i]: r[i] for i in range(min(len(header), len(r)))})
    print("TER month:", month, "| sheet:", wb.sheetnames[0], "| rows:", len(rows))
    print("FIELDS:", header)
    print("FIRST ROW:", json.dumps(rows[0], ensure_ascii=False, default=str)[:800] if rows else "none")
    if len(rows) < 1000:
        raise SystemExit(f"Only {len(rows)} TER rows; keeping previous data")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps({"month": month, "count": len(rows), "fields": header, "rows": rows},
                              ensure_ascii=False, default=str, separators=(",", ":")), encoding="utf-8")
    tmp.replace(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    sys.exit(main())
  
   


