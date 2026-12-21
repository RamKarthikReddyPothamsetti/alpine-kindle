#!/usr/bin/env python3
# Wikimedia Commons: search files, or show licence + URL for named files.
# usage: python3 -I commons.py search "query" [n]   |   python3 -I commons.py info "File:Name.jpg" ...
import json, sys, urllib.request, urllib.parse, re

UA = {"User-Agent": "art-fetch/1.0 (generic client)"}
API = "https://commons.wikimedia.org/w/api.php?"

def get(params):
    url = API + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)

def strip(s):
    return re.sub(r"<[^>]+>", "", s or "").strip()[:100]

def info(titles):
    d = get({"action": "query", "titles": "|".join(titles), "prop": "imageinfo", "format": "json",
             "iiprop": "url|size|extmetadata"})
    for p in d["query"]["pages"].values():
        ii = (p.get("imageinfo") or [{}])[0]; md = ii.get("extmetadata", {})
        g = lambda k: strip(md.get(k, {}).get("value"))
        print(p["title"], "|", ii.get("width"), "x", ii.get("height"), "|", g("LicenseShortName"), "|",
              g("Artist"), "|", g("DateTimeOriginal"), "|", ii.get("url"), "|", ii.get("descriptionurl"))

if sys.argv[1] == "search":
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    d = get({"action": "query", "list": "search", "srnamespace": 6, "format": "json", "srlimit": n, "srsearch": sys.argv[2]})
    info([r["title"] for r in d["query"]["search"]])
else:
    info(sys.argv[2:])
