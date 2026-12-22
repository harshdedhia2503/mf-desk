#!/usr/bin/env python3
"""
Turns data/ter.json (AMFI's expense ratios) into data/expense.json, which the planner reads.
Uses the regular plan expense ratio, because the planner only recommends regular plans.
"""
import json
import pathlib
import re

SRC = pathlib.Path("data/ter.json")
OUT = pathlib.Path("data/expense.json")


def norm(s):
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())).strip()


def base(s):
    return norm(re.split(r"\s-\s", s or "")[0])


def main():
    t = json.loads(SRC.read_text(encoding="utf-8"))
    out = {}
    for r in t["rows"]:
        if r.get("Scheme Type") != "Open Ended":
            continue
        try:
            v = float(r.get("Regular Plan - Total TER (%)"))
        except (TypeError, ValueError):
            continue
        if v <= 0:
            continue
        out.setdefault(base(r.get("Scheme Name")), v)
    if len(out) < 1000:
        raise SystemExit(f"only {len(out)} expense ratios found; keeping previous file")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"month": t.get("month"), "rows": [[k, v] for k, v in out.items()]},
                              separators=(",", ":")), encoding="utf-8")
    print(f"wrote {OUT}: {len(out)} regular plan expense ratios for month {t.get('month')}")


if __name__ == "__main__":
    main()
