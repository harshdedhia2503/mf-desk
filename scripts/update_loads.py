#!/usr/bin/env python3
"""
Saves each planner fund's exit load from AMFI's scheme profile to data/loads.json.
AMFI's list gives plain scheme names, so candidates are matched on the plain name,
then confirmed against the full scheme name (Direct / Growth) in the scheme details.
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
    wanted = {}          # full planner name (normalised) -> planner code
    by_plain = set()     # plain names of planner funds
    for s in data["schemes"]:
        n = s.get("name") or ""
        if re.search("direct", n, re.I) and re.search("growth", n, re.I):
            wanted[norm(n)] = s["code"]
            by_plain.add(plain(n))
    print("planner funds to look up:", len(wanted), "| plain names:", len(by_plain), flush=True)

    client = AMFIClient()

    # Step 1: list the candidates (fast)
    candidates = []
    for mf_id in range(1, MAX_AMC_ID + 1):
        try:
            recs = client.other_data.populate_schemes(mf_id=mf_id)
        except Exception as e:
            print(f"amc {mf_id}: error {type(e).__name__}", flush=True)
            continue
        for r in recs or []:
            if plain(r.get("scheme_name")) in by_plain and r.get("scheme_id") is not None:
                candidates.append((mf_id, r["scheme_id"]))
    print("candidate schemes to check:", len(candidates), flush=True)

    # Step 2: confirm each candidate's full name and load (parallel)
    found, detail_names, logged = {}, [], False

    def check(c):
        mf_id, sid = c
        d = client.other_data.scheme_details(mf_id=mf_id, sd_id=sid)
        return mf_id, sid, d

    with cf.ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = [ex.submit(check, c) for c in candidates]
        for n_done, fut in enumerate(cf.as_completed(futures), 1):
            if time.time() - START > MAX_SECONDS:
                print("time limit reached; saving what has been found", flush=True)
                for f in futures:
                    f.cancel()
                break
            try:
                mf_id, sid, d = fut.result()
            except Exception as e:
                continue
            full = d.get("Scheme_Name") or d.get("scheme_name") or ""
            if len(detail_names) < 3 and full:
                detail_names.append(full)
            if not logged:
                print("DETAIL KEYS:", sorted(d.keys()), flush=True)
                logged = True
            key = norm(full)
            if key in wanted and key not in found:
                load = d.get("Scheme_load") or d.get("scheme_load") or ""
                found[key] = {"code": wanted[key], "name": full, "amc_id": mf_id, "load": load}
            if n_done % 200 == 0:
                print(f"checked {n_done} of {len(candidates)}, matched {len(found)}, {int(time.time() - START)}s", flush=True)

    if not found:
        print("No planner fund matched. Sample detail names:", detail_names, flush=True)
        print("Sample planner keys:", list(wanted)[:3], flush=True)
        raise SystemExit("No matches; check the name format in the log")

    with_load = sum(1 for v in found.values() if str(v["load"]).strip())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wanted": len(wanted), "matched": len(found), "with_load_text": with_load,
        "rows": list(found.values()),
    }, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"wrote {OUT}: matched {len(found)} of {len(wanted)}, {with_load} with load text", flush=True)


if __name__ == "__main__":
    sys.exit(main())
