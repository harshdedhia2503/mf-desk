#!/usr/bin/env python3
"""
Builds data/schemes.json from AMFI's public NAV files.
"""
import datetime as dt
import json
import pathlib
import re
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
DATE_RE = re.compile(r"^\d{2}-[A-Za-z]{3}-\d{4}$")
ISIN_RE = re.compile(r"^INF[A-Z0-9]{9}$")
SKIPPED = []


def fmt_date(d):
    return d.strftime("%d-%b-%Y")


def get(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read().decode("utf-8", errors="replace")
        print(f"GET {url} -> HTTP {r.status}, {len(body)} characters")
    return body


def parse(text):
    text = text.lstrip("\ufeff")
    rows, amc, category = {}, "", ""
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        fields = [f.strip() for f in re.split(r"[;|\t]", line)]
        if len(fields) == 1:
            if "Scheme" in line:
                category = line
            elif "Mutual Fund" in line:
                amc = line
            continue
        if not fields[0].isdigit():
            continue
        di = None
        for i, f in enumerate(fields):
            if DATE_RE.match(f):
                di = i
        if di is None:
            if len(SKIPPED) < 6:
                SKIPPED.append(("no date", line[:160]))
            continue
        nav, ni = None, None
        for j in range(di - 1, 0, -1):
            try:
                nav = float(fields[j])
                ni = j
                break
            except ValueError:
                continue
        if nav is None:
            if len(SKIPPED) < 6:
                SKIPPED.append(("no NAV", line[:160]))
            continue
        isin = next((f for f in fields[1:ni] if ISIN_RE.match(f)), "")
        names = [f for f in fields[1:ni] if f and f not in ("-",) and not ISIN_RE.match(f)]
        name = max(names, key=len) if names else ""
        rows[fields[0]] = {
            "code": fields[0],
            "isin": isin,
            "name": name,
            "amc": amc,
            "category": category,
            "nav": nav,
            "navDate": fields[di],
        }
    return rows


def sample(text, n=5):
    lines = [l for l in text.lstrip("\ufeff").splitlines() if l.strip()][:n]
    for l in lines:
        print("  RAW:", repr(l[:200]))


def fetch_latest():
    try:
        text = get(NAV_LATEST)
        rows = parse(text)
        if len(rows) >= MIN_SCHEMES:
            nd = next(iter(rows.values()))["navDate"]
            return dt.datetime.strptime(nd, "%d-%b-%Y").date(), rows
        print(f"NAVAll.txt parsed only {len(rows)} schemes")
        sample(text)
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
                except Exception:
                    if attempt == 1:
                        raise
                    time.sleep(3)
            rows = parse(text)
            if rows:
                print(f"using NAV file for {day} (wanted {d}): {len(rows)} schemes")
                return day, rows
            print(f"{day}: no rows parsed")
            sample(text)
            errors.append(f"{day}: no rows parsed")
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
        SKIPPED.clear()
        try:
            _, past[y] = fetch_past(years_before(d_now, y))
        except RuntimeError as e:
            print(f"warning: no {y}y NAV file: {e}", file=sys.stderr)
            past[y] = {}
        matched = sum(1 for c in now if c in past[y])
        print(f"matched {y}y: {matched} of {len(now)} current schemes; old file had {len(past[y])} schemes")
        if SKIPPED:
            print(f"skipped examples for {y}y: {SKIPPED[:6]}")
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
