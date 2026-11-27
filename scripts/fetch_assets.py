#!/usr/bin/env python3
"""Download fonts and the open-license media listed in data/facts.json into assets/.
No API keys. Run: python scripts/fetch_assets.py"""
import json, os, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
UA = {"User-Agent": "oddcosmos-fact-videos/1.0 (open-source video generator; https://github.com/KhaledDawod88/oddcosmos-fact-videos)"}
GF = "https://raw.githubusercontent.com/google/fonts/main/ofl/"
FONTS = {  # all SIL Open Font License 1.1
    "ArefRuqaa-Bold.ttf": GF + "arefruqaa/ArefRuqaa-Bold.ttf",
    "Tajawal-Bold.ttf": GF + "tajawal/Tajawal-Bold.ttf",
    "Poppins-Bold.ttf": GF + "poppins/Poppins-Bold.ttf",
    "Caveat.ttf": GF + "caveat/Caveat%5Bwght%5D.ttf",
}

def get(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 1000:
        return
    print("downloading", os.path.basename(dest))
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        f.write(r.read())

def main():
    os.makedirs(os.path.join(ASSETS, "fonts"), exist_ok=True)
    os.makedirs(os.path.join(ASSETS, "media"), exist_ok=True)
    for name, url in FONTS.items():
        get(url, os.path.join(ASSETS, "fonts", name))
    data = json.load(open(os.path.join(ROOT, "data", "facts.json"), encoding="utf-8"))
    only = sys.argv[1:]
    for fact in data["facts"]:
        if only and fact["id"] not in only:
            continue
        for m in fact["media"]:
            get(m["url"], os.path.join(ASSETS, "media", m["file"]))

if __name__ == "__main__":
    main()
