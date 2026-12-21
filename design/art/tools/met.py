#!/usr/bin/env python3
# Search The Met Open Access API and print public-domain hits with images.
# usage: python3 -I met.py "query" [limit]     |  python3 -I met.py --id 45434
import json, sys, urllib.request, urllib.parse

UA = {"User-Agent": "art-fetch/1.0 (generic client)"}
BASE = "https://collectionapi.metmuseum.org/public/collection"

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.load(r)

def show(oid):
    d = get(f"{BASE}/v1/objects/{oid}")
    print(oid, "|", d.get("title", "")[:90], "|", d.get("artistDisplayName"), "|", d.get("objectDate"),
          "| PD" if d.get("isPublicDomain") else "| NOT-PD", "|", d.get("primaryImage"), "|", d.get("objectURL"))

if sys.argv[1] == "--id":
    for oid in sys.argv[2:]:
        show(oid)
else:
    lim = int(sys.argv[2]) if len(sys.argv) > 2 else 8
    q = urllib.parse.quote(sys.argv[1])
    ids = get(f"{BASE}/v1.1/search?hasImages=true&q={q}&limit={lim}").get("objectIDs") or []
    for oid in ids:
        try:
            show(oid)
        except Exception as e:
            print(oid, "error", e)
