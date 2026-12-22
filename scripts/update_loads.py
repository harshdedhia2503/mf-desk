#!/usr/bin/env python3
"""
Saves each planner fund's exit load from AMFI's scheme profile to data/loads.json.
AMFI's list gives plain scheme names, so candidates are matched on the plain name,
then confirmed against the full scheme name (Direct / Growth) in the scheme details.
"""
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


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def plain(s):
    return norm(re.split(r"\s-\s", s or "")[0])


def main():
    data = json.loads(SCHEMES.read_text(encoding="utf-8"))
    wanted = {}          # full planner name (normalised) -> planner code
    by_plain = {}        # plain name (normalised) -> list of full planner names
    for s in data["schemes"]:
        n = s.get("name") or ""
        if re.search("direct", n, re.I) and re.search("growth", n, re.I):
            wanted[norm(n)] = s["code"]
            by_plain.setdefault(plain(n), []).append(norm(n))
    print("planner funds to look up:", len(wanted), "| plain names:", len(by_plain))

    client = AMFIClient()
    found, detail_names, logged_keys = {}, [], False
    for mf_id in range(1, MAX_AMC_ID + 1):
        try:
            recs = client.other_data.populate_schemes(mf_id=mf_id)
        except Exception as e:
            print(f"amc {mf_id}: error {type(e).__name__}")
            continue
        if not recs:
            continue
        if not logged_keys:
            print("SCHEME KEYS:", sorted(recs[0].keys()))
            logged_keys = True
        for r in recs:
            pk = plain(r.get("scheme_name"))
            if pk not in by_plain:
                continue
            sid = r.get("scheme_id")
            if sid is None:
                continue
            try:
                d = client.other_data.scheme_details(mf_id=mf_id, sd_id=sid)
            except Exception as e:
                print(f"detail error: {type(e).__name__}")
                continue
            full = d.get("Scheme_Name") or d.get("scheme_name") or ""
            if len(detail_names) < 3 and full:
                detail_names.append(full)
            key = norm(full)
            if key in wanted and key not in found:
                load = d.get("Scheme_load") or d.get("scheme_load") or ""
                found[key] = {"code": wanted[key], "name": full, "amc_id": mf_id, "load": load}
                if len(found) == 1:
                    print("DETAIL KEYS:", sorted(d.keys()))
                    print("SAMPLE LOAD:", str(load)[:400])
            time.sleep(0.1)
        print(f"amc {mf_id}: {len(recs)} schemes, matched so far {len(found)}")

    if not found:
        print("No planner fund matched. Sample detail names:", detail_names)
        print("Sample planner keys:", list(wanted)[:3])
        raise SystemExit("No matches; check the name format in the log")

    with_load = sum(1 for v in found.values() if str(v["load"]).strip())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "wanted": len(wanted), "matched": len(found), "with_load_text": with_load,
        "rows": list(found.values()),
    }, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"wrote {OUT}: matched {len(found)} of {len(wanted)}, {with_load} with load text")


if __name__ == "__main__":
    sys.exit(main())
