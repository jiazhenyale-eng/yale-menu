#!/usr/bin/env python3
"""决定首页放哪个版本。homepage.txt 里写 v1 或 v3，网址都不变。

旧版始终另存一份在 /v1/。写 v3 时，如果 V3 没有正常生成，首页自动留在旧版，不会打不开。
"""
import os
import sys

site = sys.argv[1] if len(sys.argv) > 1 else "site"
here = os.path.dirname(os.path.abspath(__file__))
read = lambda p: open(p, encoding="utf-8").read()


def write(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(s)


want = read(os.path.join(here, "homepage.txt")).strip().lower()
old = read(f"{site}/index.html")
NOINDEX = '<meta name="robots" content="noindex">'
link = ('<p style="margin:0;padding:8px 20px;background:#ffe27a;color:#2b2200;font-size:15px">这是旧版 / Old version · '
        '<a style="color:inherit;font-weight:600" href="../">去新版 / Go to the new version →</a></p>') if want == "v3" else ""
v1 = old.replace("<title>", NOINDEX + "\n<title>", 1)
if link:
    assert v1.count("<header") >= 1, "旧版结构变了，找不到放链接的地方"
    v1 = v1.replace("<header", link + "<header", 1)
write(f"{site}/v1/index.html", v1)

if want == "v3":
    try:
        new = read(f"{site}/v3/index.html")
        ok = len(new) > 60000 and '"recs": [' in new and "/*DATA*/null" not in new and NOINDEX in new
    except OSError:
        ok = False
    if ok:
        write(f"{site}/index.html", new.replace(NOINDEX + "\n", "", 1).replace(" V3 测试版</title>", "</title>", 1))
        print("首页：V3（旧版在 /v1/）")
    else:
        print("::warning::V3 没有正常生成，首页这次仍用旧版")
else:
    print("首页：旧版 V1")
