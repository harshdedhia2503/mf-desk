#!/usr/bin/env python3
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.request

NAV_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?frmdt={}"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; mf-desk-data/1.0)",
    "Referer": "https://www.amfiindia.com/",
}
OUT = pathlib.Path("data/schemes.json")
MIN_SCHEMES = 5000
PERIODS = (1, 3, 5)


def fmt_date(d):
    return d.strftime("%d-%b-%Y")


def fetch_text(d, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(NAV_URL.format(fmt_date(d)), headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"fetch failed for {fmt_date(d)}: {last}")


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


def fetch_nearest(d, back=7):
    for k in range(back + 1):
        day = d - dt.timedelta(days=k)
        try:
            rows = parse(fetch_text(day, tries=2))
        except RuntimeError:
            continue
        if rows:
            return day, rows
    raise RuntimeError(f"no usable NAV file within {back} days before {d}")


def years_before(d, y):
    try:
        return d.replace(year=d.year - y)
    except ValueError:
        return d.replace(year=d.year - y, day=28)


def cagr_pct(now, then, years):
    if not then or then <= 0 or not now:
        return None
    return round(((now / then) ** (1 / years) - 1) * 100, 2)


def build(today, fetch=fetch_nearest):
    d_now, now = fetch(today)
    if len(now) < MIN_SCHEMES:
        raise SystemExit(f"latest file has only {len(now)} schemes; keeping previous data")
    past = {}
    for y in PERIODS:
        try:
            _, past[y] = fetch(years_before(d_now, y))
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
    data = build(dt.date.today())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    tmp.replace(OUT)
    print(f"wrote {data['count']} schemes for NAV date {data['navDate']} to {OUT}")


if __name__ == "__main__":
    main()#!/usr/bin/env python3
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.request

NAV_URL = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?frmdt={}"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; mf-desk-data/1.0)",
    "Referer": "https://www.amfiindia.com/",
}
OUT = pathlib.Path("data/schemes.json")
MIN_SCHEMES = 5000
PERIODS = (1, 3, 5)


def fmt_date(d):
    return d.strftime("%d-%b-%Y")


def fetch_text(d, tries=3):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(NAV_URL.format(fmt_date(d)), headers=HEADERS)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:
            last = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"fetch failed for {fmt_date(d)}: {last}")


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


def fetch_nearest(d, back=7):
    for k in range(back + 1):
        day = d - dt.timedelta(days=k)
        try:
            rows = parse(fetch_text(day, tries=2))
        except RuntimeError:
            continue
        if rows:
            return day, rows
    raise RuntimeError(f"no usable NAV file within {back} days before {d}")


def years_before(d, y):
    try:
        return d.replace(year=d.year - y)
    except ValueError:
        return d.replace(year=d.year - y, day=28)


def cagr_pct(now, then, years):
    if not then or then <= 0 or not now:
        return None
    return round(((now / then) ** (1 / years) - 1) * 100, 2)


def build(today, fetch=fetch_nearest):
    d_now, now = fetch(today)
    if len(now) < MIN_SCHEMES:
        raise SystemExit(f"latest file has only {len(now)} schemes; keeping previous data")
    past = {}
    for y in PERIODS:
        try:
            _, past[y] = fetch(years_before(d_now, y))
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
    data = build(dt.date.today())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    tmp.replace(OUT)
    print(f"wrote {data['count']} schemes for NAV date {data['navDate']} to {OUT}")


if __name__ == "__main__":
    main()
