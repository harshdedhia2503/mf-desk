#!/usr/bin/env python3
"""
Builds data/schemes.json from AMFI's public NAV files.
Prints the reason for every failed download so problems are visible in the log.
"""
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.request

NAV_LATEST = "https://portal.amfiindia.com/spages/NAVAll.txt"
NAV_DATED = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?frmdt={}"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "text/plain,*/*",
    "Referer": "https://www.amfiindia.com/",
}
OUT = pathlib.Path("data/schemes.json")
MIN_SCHEMES = 5000
PERIODS = (1, 3, 5)


def fmt_date(d):
    return d.strftime("%d-%b-%Y")


def get(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read().decode("utf-8", errors="replace")
        print(f"GET {url} -> HTTP {r.status}, {len(body)} characters")
    return body


def parse(text):
    rows, amc, category = {}, "", ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if ";" not in line:
            if "Scheme" in line:
                category = line
            elif "Mutual Fund" in line:
                amc = line
            continue
        parts = [p.strip() for p in line.split(";")]
        if len(parts) < 6 or not parts[0].isdigit():
            continue
        try:
            nav = float(parts[4])
        except ValueError:
            continue
        isin = parts[1] if parts[1] not in ("", "-") else parts[2]
        rows[parts[0]] = {
            "code": parts[0],
            "isin": isin if isin not in ("", "-") else "",
            "name": parts[3],
            "amc": amc,
            "category": category,
            "nav": nav,
            "navDate": parts[5],
        }
    return rows


def fetch_latest():
    try:
        rows = parse(get(NAV_LATEST))
        if len(rows) >= MIN_SCHEMES:
            nd = next(iter(rows.values()))["navDate"]
            return dt.datetime.strptime(nd, "%d-%b-%Y").date(), rows
        print(f"NAVAll.txt parsed only {len(rows)} schemes")
    except Exception as e:
        print(f"NAVAll.txt failed: {type(e).__name__}: {e}")
    return fetch_nearest(dt.date.today())


def fetch_nearest(d, back=7):
    errors = []
    for k in range(back + 1):
        day = d - dt.timedelta(days=k)
        try:
            text = None
            for attempt in range(2):
                try:
                    text = get(NAV_DATED.format(fmt_date(day)))
                    break
                except Exception as e:
                    if attempt == 1:
                        raise
                    time.sleep(3)
            rows = parse(text)
            if rows:
                return day, rows
            errors.append(f"{day}: file had no scheme rows")
        except Exception as e:
            errors.append(f"{day}: {type(e).__name__}: {e}")
    raise RuntimeError("no usable NAV file. Reasons: " + " | ".join(errors))


def years_before(d, y):
    try:
        return d.replace(year=d.year - y)
    except ValueError:
        return d.replace(year=d.year - y, day=28)


def cagr_pct(now, then, years):
    if not then or then <= 0 or not now:
        return None
    return round(((now / then) ** (1 / years) - 1) * 100, 2)


def build(fetch_now=fetch_latest, fetch_past=fetch_nearest):
    d_now, now = fetch_now()
    if len(now) < MIN_SCHEMES:
        raise SystemExit(f"latest file has only {len(now)} schemes; keeping previous data")
    past = {}
    for y in PERIODS:
        try:
            _, past[y] = fetch_past(years_before(d_now, y))
        except RuntimeError as e:
            print(f"warning: no {y}y NAV file: {e}", file=sys.stderr)
            past[y] = {}
    schemes = []
    for code, row in now.items():
        item = {
            "code": code,
            "name": row["name"],
            "amc": row["amc"],
            "category": row["category"],
            "isin": row["isin"],
            "nav": row["nav"],
            "navDate": row["navDate"],
        }
        for y in PERIODS:
            then = past[y].get(code)
            item[f"r{y}"] = cagr_pct(row["nav"], then["nav"], y) if then else None
        schemes.append(item)
    schemes.sort(key=lambda s: (s["amc"], s["name"]))
    return {
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "navDate": str(d_now),
        "count": len(schemes),
        "returnsFrom": {str(y): str(years_before(d_now, y)) for y in PERIODS},
        "schemes": schemes,
    }


def main():
    data = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    tmp.replace(OUT)
    print(f"wrote {data['count']} schemes for NAV date {data['navDate']} to {OUT}")


if __name__ == "__main__":
    main()
