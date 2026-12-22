#!/usr/bin/env python3
"""用旧版首页里的数据生成 V2：python3 v2/build_v2.py site/index.html site/v2/index.html"""
import json, os, re, sys

src, out = sys.argv[1:3]
pagefile = sys.argv[3] if len(sys.argv) > 3 else "page.html"   # V3 用 ../v3/page.html
here = os.path.dirname(os.path.abspath(__file__))
h = open(src, encoding="utf-8").read()
i = h.index("const DATA=") + len("const DATA=")
d = json.JSONDecoder().raw_decode(h[i:])[0]
m = d["meta"]


def clean(n):
    n = re.sub(r"^(ESM|FM|BranSay|Bransay)\s+", "", n)
    return re.sub(r"\s+\d{1,2}[.\-/]\d{1,2}([.\-/]\d{2,4})?$", "", n).strip()


# 食堂系统里有几家坐标不准，改用 OpenStreetMap 的建筑位置（c OpenStreetMap contributors, ODbL）
POS = {"Pauli Murray College": (41.31572, -72.92569), "Benjamin Franklin College": (41.31473, -72.92552),
       "Silliman College": (41.31088, -72.92488), "Timothy Dwight College": (41.31033, -72.92371),
       "Berkeley College": (41.31065, -72.92788), "Trumbull College": (41.31070, -72.92919),
       "Saybrook College": (41.31015, -72.92958), "Branford College": (41.30967, -72.92992),
       "Jonathan Edwards College": (41.30904, -72.93046), "Davenport College": (41.31049, -72.93132),
       "Pierson College": (41.31002, -72.93212), "Ezra Stiles College": (41.31257, -72.93114),
       "Morse College": (41.31273, -72.93005), "Charley's Place (School of Management)": (41.31516, -72.92016)}
places = m.get("places") or {}
for k, (la, ln) in POS.items():
    places.setdefault(k, {"address": ""}).update(lat=la, lng=ln)
places["Caf\u00e9 Med"] = dict(address="367 Cedar Street, New Haven, CT, USA", lat=41.30439, lng=-72.93409)

recs = [dict(d=r["date"], m=r["meal"], s=r["school_name"], n=clean(r["dish"]), c=r["cats"]) for r in d["recs"]]
recs.sort(key=lambda r: (r["d"], r["m"] != "lunch"))
o = dict(generated=m["generated"], dates=m["dates"], schools=m["schools"], halls=m["meal_schools"], open=m["open"],
         places=places, hours=m.get("hours") or {}, menus=m.get("menus") or {}, zh=d.get("zh") or {}, events=d.get("events") or [], retail=d.get("retail") or [], form=d["form"],
         rep=d.get("fbcol") or [], fb={k: [v["up"], v["down"]] for k, v in (d.get("fb") or {}).items()}, recs=recs)
a = h.index("const ICON=") + len("const ICON=")
icon = h[a:h.index("};", a) + 1]
page = open(os.path.join(here, pagefile), encoding="utf-8").read()
for mark, val in (("/*DATA*/null", json.dumps(o, ensure_ascii=False).replace("</", "<\\/")), ("/*ICON*/null", icon),
                  ("/*MAP*/null", open(os.path.join(here, "map.json"), encoding="utf-8").read())):
    assert page.count(mark) == 1, mark
    page = page.replace(mark, val)
os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
open(out, "w", encoding="utf-8").write(page)
print("page:", out, len(page), "bytes,", len(recs), "records")
