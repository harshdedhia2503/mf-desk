#!/usr/bin/env python3
"""
Saves each planner fund's exit load from AMFI's scheme profile to data/loads.json.
AMFI's records give the plain fund name only, not the plan, so each fund is looked up
once by its plain name. Direct and regular plans of a fund normally share an exit load.
Requests run eight at a time and the run stops after 40 minutes, saving what it has.
"""
import concurrent.futures as cf
import datetime as dt
import json
import pathlib
import re
import sys
import time

from amfipy import AMFIClient

SCHEMES = pathlib.Path("data/schemes.json")
OUT = pathlib.Path("data/loads.json")
MAX_AMC_ID = 200
MAX_SECONDS = 40 * 60
WORKERS = 8
START = time.time()


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def plain(s):
    return norm(re.split(r"\s-\s", s or "")[0])


def main():
    data = json.loads(SCHEMES.read_text(encoding="utf-8"))
    planner = []         # (code, full name, plain name) for each planner fund
    for s in data["schemes"]:
        n = s.get("name") or ""
        if re.search("direct", n, re.I) and re.search("growth", n, re.I):
            planner.append((s["code"], n, plain(n)))
    plain_names = {p for _, _, p in planner}
    print("planner funds:", len(planner), "| distinct fund names:", len(plain_names), flush=True)

    client = AMFIClient()

    # Step 1: list AMFI's records for those fund names, one candidate per name
    first = {}
    for mf_id in range(1, MAX_AMC_ID + 1):
        try:
            recs = client.other_data.populate_schemes(mf_id=mf_id)
        except Exception as e:
            print(f"amc {mf_id}: error {type(e).__name__}", flush=True)
            continue
        for r in recs or []:
            k = plain(r.get("scheme_name"))
            if k in plain_names and k not in first and r.get("scheme_id") is not None:
                first[k] = (mf_id, r["scheme_id"])
    print("fund names found at AMFI:", len(first), "of", len(plain_names), flush=True)

    # Step 2: load for each name (parallel)
    loads = {}

    def check(item):
        k, (mf_id, sid) = item
        d = client.other_data.scheme_details(mf_id=mf_id, sd_id=sid)
        return k, mf_id, d

    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = [ex.submit(check, it) for it in first.items()]
        for n_done, fut in enumerate(cf.as_completed(futures), 1):
            if time.time() - START > MAX_SECONDS:
                print("time limit reached; saving what has been found", flush=True)
                for f in futures:
                    f.cancel()
                break
            try:
                k, mf_id, d = fut.result()
            except Exception:
                continue
            loads[k] = {
                "amfi_name": d.get("Scheme_Name") or "",
                "amc_id": mf_id,
                "load": d.get("Scheme_load") or "",
            }
            if n_done % 200 == 0:
                print(f"checked {n_done} of {len(first)}, {int(time.time() - START)}s", flush=True)

    if not loads:
        raise SystemExit("No loads were returned; check the log")

    rows = []
    for code, full, k in planner:
        if k in loads:
            rows.append({"code": code, "name": full, **loads[k]})
    with_load = sum(1 for r in rows if str(r["load"]).strip())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "planner_funds": len(planner), "matched": len(rows), "with_load_text": with_load,
        "rows": rows,
    }, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"wrote {OUT}: matched {len(rows)} of {len(planner)} planner funds, {with_load} with load text", flush=True)


if __name__ == "__main__":
    sys.exit(main())
