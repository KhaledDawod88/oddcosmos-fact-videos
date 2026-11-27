#!/usr/bin/env python3
"""Quality gate. Fails if a fact has no source URL, no check date, a stale check date,
missing language text, or media without an allowed open license/credit.
Run: python scripts/check_facts.py"""
import json, os, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED = ("Public domain", "CC0", "CC BY", "CC BY-SA", "Pexels License", "Pixabay License")
MAX_AGE_DAYS = 365
LANGS = ("ar", "en")

def main():
    data = json.load(open(os.path.join(ROOT, "data", "facts.json"), encoding="utf-8"))
    errs, today = [], datetime.date.today()
    seen = set()
    for f in data["facts"]:
        i = f.get("id", "?")
        if i in seen: errs.append(f"{i}: duplicate id")
        seen.add(i)
        if f.get("category") not in data["categories"]: errs.append(f"{i}: unknown category")
        s = f.get("source", {})
        if not str(s.get("url", "")).startswith("https://"): errs.append(f"{i}: source url missing")
        try:
            age = (today - datetime.date.fromisoformat(s.get("checked", ""))).days
            if age > MAX_AGE_DAYS: errs.append(f"{i}: source check is {age} days old, re-verify")
        except ValueError:
            errs.append(f"{i}: source.checked must be YYYY-MM-DD")
        if not f.get("claims"): errs.append(f"{i}: 'claims' (what the source supports) is empty")
        for l in LANGS:
            if not f.get("lines", {}).get(l): errs.append(f"{i}: lines.{l} missing")
        if len(f.get("hooks", {})) < 1 or f.get("default_hook") not in f.get("hooks", {}):
            errs.append(f"{i}: hooks/default_hook invalid")
        for h in f.get("hooks", {}).values():
            for l in LANGS:
                if not h.get(l): errs.append(f"{i}: hook text for {l} missing")
        if not f.get("media"): errs.append(f"{i}: no media")
        for m in f.get("media", []):
            if not m.get("license", "").startswith(ALLOWED): errs.append(f"{i}: {m.get('file')} license not allowed")
            if not m.get("credit") or not m.get("page"): errs.append(f"{i}: {m.get('file')} needs credit and page")
    for e in errs: print("FAIL", e)
    print(f"{len(data['facts'])} facts checked, {len(errs)} problems")
    sys.exit(1 if errs else 0)

if __name__ == "__main__":
    main()
