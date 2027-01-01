#!/usr/bin/env python3
"""
Builds data/schemes.json:
  - latest NAV and scheme list from AMFI's public NAVAll.txt
  - 1, 3, 5, 7 and 10 year returns, since-launch returns, and risk figures for every scheme,
    calculated from its full NAV history on mfapi.in (a free public API), so the browser never has to call it.
"""
import concurrent.futures as cf
import datetime as dt
import json
import pathlib
import re
import time
import urllib.parse
import urllib.request

NAV_LATEST = "https://portal.amfiindia.com/spages/NAVAll.txt"
HISTORY = "https://api.mfapi.in/mf/{}"
SEARCH = "https://api.mfapi.in/mf/search?q={}"
STOP = {"fund", "plan", "growth", "regular", "direct", "option", "scheme", "the", "of", "and"}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
}
OUT = pathlib.Path("data/schemes.json")
MIN_SCHEMES = 5000
PERIODS = (1, 3, 5, 7, 10)
WORKERS = 8
MAX_SECONDS = 4.5 * 3600
DATE_RE = re.compile(r"^\d{2}-[A-Za-z]{3}-\d{4}$")
ISIN_RE = re.compile(r"^INF[A-Z0-9]{9}$")
START = time.time()


def get(url, timeout=30):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def parse_latest(text):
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
            continue
        isin = next((f for f in fields[1:ni] if ISIN_RE.match(f)), "")
        names = [f for f in fields[1:ni] if f and f != "-" and not ISIN_RE.match(f)]
        rows[fields[0]] = {
            "code": fields[0], "isin": isin,
            "name": max(names, key=len) if names else "",
            "amc": amc, "category": category,
            "nav": nav, "navDate": fields[di],
        }
    return rows


def parse_entries(raw):
    out = []
    for e in raw or []:
        try:
            d = dt.datetime.strptime(e["date"], "%d-%m-%Y").date()
            v = float(e["nav"])
            if v > 0:
                out.append((d, v))
        except (KeyError, ValueError):
            continue
    return out


SKIP_PRED = re.compile(r"index|etf|fof|fund of funds|passive|sector|thematic|debt|gilt|bond|liquid|overnight|money|arbitrage|hybrid|balanced|multi asset|dynamic|conservative|gold|silver|international|overseas|nasdaq|fixed|maturity|income", re.I)


def pred_candidate(scheme_name):
    n = (scheme_name or "").lower()
    return ("regular" in n and "growth" in n and "direct" not in n and not SKIP_PRED.search(n))


def same_fund_history(ents_old, ents_cur):
    """Two histories are the same fund only if their NAVs agree on the days both have (within 0.5%), and they overlap by enough days."""
    old = dict(ents_old)
    common = [(old[d], v) for d, v in ents_cur if d in old]
    if len(common) < 10:
        return False
    ratios = sorted(abs(a / b - 1) for a, b in common)
    return ratios[len(ratios) // 2] <= 0.005


def find_predecessor(scheme_name, code, cur_start, cur_entries):
    """Finds an earlier scheme code for the same fund (regular growth, same name), whose record runs into the current one.
    Returns (start_date, code, entries) or None."""
    toks = [t for t in re.findall(r"[a-z0-9]+", (scheme_name or "").lower()) if t not in STOP]
    if len(toks) < 2:
        return None
    try:
        res = json.loads(get(SEARCH.format(urllib.parse.quote(" ".join(toks[:3])))))
    except Exception:
        return None
    best = None
    for item in res or []:
        nm = (item.get("schemeName") or "").lower()
        c = str(item.get("schemeCode"))
        if c == str(code) or "regular" not in nm or "growth" not in nm or "direct" in nm:
            continue
        if re.search(r"idcw|dividend|bonus|payout|reinvest", nm) or not all(t in nm for t in toks):
            continue
        try:
            ents = parse_entries(json.loads(get(HISTORY.format(c))).get("data", []))
        except Exception:
            continue
        if not ents:
            continue
        start = min(d for d, _ in ents)
        end = max(d for d, _ in ents)
        if start < cur_start - dt.timedelta(days=180):
            overlap_ok = end >= cur_start - dt.timedelta(days=30) and same_fund_history(ents, cur_entries)
            adjacent_ok = cur_start - dt.timedelta(days=60) <= end <= cur_start + dt.timedelta(days=30)
            if (overlap_ok or adjacent_ok) and (best is None or start < best[0]):
                best = (start, c, ents)
                print(f"  linked {code} ({scheme_name[:45]}) to earlier code {c} [{nm[:60]}] via {'overlap' if overlap_ok else 'adjacent dates'}", flush=True)
    return best


def years_before(d, y):
    try:
        return d.replace(year=d.year - y)
    except ValueError:
        return d.replace(year=d.year - y, day=28)


def cagr_pct(now, then, years):
    if not then or then <= 0 or not now:
        return None
    return round(((now / then) ** (1 / years) - 1) * 100, 2)


def month_end_navs(entries):
    """Last available NAV of each calendar month, oldest first. entries: [(date, nav)] newest first."""
    by_month = {}
    for d, v in sorted(entries):  # oldest first
        by_month[(d.year, d.month)] = v  # later days overwrite earlier ones
    return [by_month[k] for k in sorted(by_month)]


def risk_stats(entries, latest_date, years=5):
    """Annualised volatility (%) and maximum fall (%) of month-end NAVs over the last `years` years."""
    start = years_before(latest_date, years)
    window = [(d, v) for d, v in entries if start <= d <= latest_date]
    navs = month_end_navs(window)
    if len(navs) < 24:  # need at least two years of monthly points
        return {"vol5": None, "mdd5": None}
    rets = [b / a - 1 for a, b in zip(navs, navs[1:]) if a > 0]
    n = len(rets)
    mean = sum(rets) / n
    var = sum((r - mean) ** 2 for r in rets) / (n - 1)
    vol = round(var ** 0.5 * (12 ** 0.5) * 100, 2)
    peak, mdd = navs[0], 0.0
    for v in navs:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    return {"vol5": vol, "mdd5": round(mdd * 100, 2)}


def avail_stats(entries, latest_date, latest_nav):
    """Risk and return over whatever history exists (up to 5 years), for funds too new for a 3-year figure.
    Needs at least 12 month-end points. Returns None values if there is less than one year."""
    empty = {"vol_avail": None, "mdd_avail": None, "since_years": None, "r_since": None}
    start = years_before(latest_date, 5)
    window = sorted([(d, v) for d, v in entries if start <= d <= latest_date])
    if not window:
        return empty
    navs = month_end_navs(window)
    if len(navs) < 12:
        return empty
    first_date, first_nav = window[0]
    since = (latest_date - first_date).days / 365.25
    rets = [b / a - 1 for a, b in zip(navs, navs[1:]) if a > 0]
    n = len(rets)
    mean = sum(rets) / n
    var = sum((r - mean) ** 2 for r in rets) / (n - 1)
    vol = round(var ** 0.5 * (12 ** 0.5) * 100, 2)
    peak, mdd = navs[0], 0.0
    for v in navs:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    r_since = cagr_pct(latest_nav, first_nav, since) if since >= 1 else None
    return {"vol_avail": vol, "mdd_avail": round(mdd * 100, 2),
            "since_years": round(since, 2), "r_since": r_since}


def inception_stats(entries, latest_nav, latest_date):
    """Annualised return since the first NAV on record, and how many years that covers."""
    if not entries:
        return {"r_inc": None, "inc_years": None}
    first_date, first_nav = min(entries)
    years = (latest_date - first_date).days / 365.25
    if years < 1:
        return {"r_inc": None, "inc_years": round(years, 2)}
    return {"r_inc": cagr_pct(latest_nav, first_nav, years), "inc_years": round(years, 2)}


def months_before(d, m):
    idx = d.year * 12 + (d.month - 1) - m
    y, mo = divmod(idx, 12)
    return dt.date(y, mo + 1, min(d.day, 28))


def nav_on_or_before(entries, day):
    return next((v for d, v in entries if d <= day), None)


def returns_for(code, latest_nav, latest_date):
    empty = {**{f"r{y}": None for y in PERIODS}, "vol5": None, "mdd5": None, "r3_12": None, "r3_24": None, "vol_avail": None, "mdd_avail": None, "since_years": None, "r_since": None, "r_inc": None, "inc_years": None, "fullName": ""}
    if time.time() - START > MAX_SECONDS:
        return empty
    for attempt in range(2):
        try:
            data = json.loads(get(HISTORY.format(code)))
            entries = []
            for e in data.get("data", []):
                try:
                    d = dt.datetime.strptime(e["date"], "%d-%m-%Y").date()
                    v = float(e["nav"])
                    if v > 0:
                        entries.append((d, v))
                except (KeyError, ValueError):
                    continue
            entries.sort(reverse=True)
            pred_code = None
            cur_start = min((d for d, _ in entries), default=None)
            meta_now = (data.get("meta") or {}).get("scheme_name") or ""
            # Only active equity regular growth funds at least 3 years old under this code are checked
            if cur_start and years_before(latest_date, 5) + dt.timedelta(days=60) < cur_start <= years_before(latest_date, 3) and pred_candidate(meta_now):
                pred = find_predecessor(meta_now, code, cur_start, entries)
                if pred:
                    pred_code = pred[1]
                    merged = {d: v for d, v in pred[2]}
                    merged.update({d: v for d, v in entries})
                    entries = sorted(merged.items(), reverse=True)
            out = {}
            for y in PERIODS:
                target = years_before(latest_date, y)
                then = next((v for d, v in entries if d <= target), None)
                out[f"r{y}"] = cagr_pct(latest_nav, then, y)
            out.update(risk_stats(entries, latest_date))
            out.update(avail_stats(entries, latest_date, latest_nav))
            out.update(inception_stats(entries, latest_nav, latest_date))
            # Rolling 3-year returns ending 12, 24, 36 and 48 months ago
            for lag in (12, 24, 36, 48):
                end = months_before(latest_date, lag)
                v_end = nav_on_or_before(entries, end)
                v_start = nav_on_or_before(entries, years_before(end, 3))
                out[f"r3_{lag}"] = cagr_pct(v_end, v_start, 3)
            meta_name = (data.get("meta") or {}).get("scheme_name") or ""
            out["fullName"] = meta_name.strip()
            out["predecessorCode"] = pred_code
            return out
        except Exception:
            if attempt == 1:
                return empty
            time.sleep(2)
    return empty


def main():
    text = get(NAV_LATEST)
    now = parse_latest(text)
    if len(now) < MIN_SCHEMES:
        raise SystemExit(f"latest file has only {len(now)} schemes; keeping previous data")
    d_now = dt.datetime.strptime(next(iter(now.values()))["navDate"], "%d-%b-%Y").date()
    print(f"{len(now)} schemes, NAV date {d_now}")

    codes = list(now)
    results = {}
    done = 0
    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = {ex.submit(returns_for, c, now[c]["nav"], d_now): c for c in codes}
        for f in cf.as_completed(futures):
            results[futures[f]] = f.result()
            done += 1
            if done % 1000 == 0:
                print(f"progress: {done} of {len(codes)} processed, {int(time.time() - START)}s elapsed")
    with_r1 = sum(1 for r in results.values() if r.get("r1") is not None)
    with_r3 = sum(1 for r in results.values() if r.get("r3") is not None)
    with_r10 = sum(1 for r in results.values() if r.get("r10") is not None)
    linked = sum(1 for r in results.values() if r.get("predecessorCode"))
    print(f"returns available: 1y for {with_r1}, 3y for {with_r3}, 10y for {with_r10} of {len(codes)} schemes")
    print(f"funds linked to an earlier scheme code: {linked}")

    schemes = []
    for code, row in now.items():
        item = {k: row[k] for k in ("code", "name", "amc", "category", "isin", "nav", "navDate")}
        res = results.get(code, {**{f"r{y}": None for y in PERIODS}, "vol5": None, "mdd5": None, "r3_12": None, "r3_24": None, "vol_avail": None, "mdd_avail": None, "since_years": None, "r_since": None, "r_inc": None, "inc_years": None, "fullName": ""})
        full = res.pop("fullName", "")
        if full:
            item["name"] = full
        item.update(res)
        schemes.append(item)
    schemes.sort(key=lambda s: (s["amc"], s["name"]))
    data = {
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "navDate": str(d_now),
        "count": len(schemes),
        "returnsFrom": {str(y): str(years_before(d_now, y)) for y in PERIODS},
        "schemes": schemes,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    tmp.replace(OUT)
    print(f"wrote {len(schemes)} schemes to {OUT} in {int(time.time() - START)}s")


if __name__ == "__main__":
    main()
