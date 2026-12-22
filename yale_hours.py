#!/usr/bin/env python3
"""读取 Yale Hospitality 官方日历（关门、调整时间、只限本院），给菜单网站用。

菜单系统里关门的餐厅有时不会撤掉菜单，所以以官方日历为准：
    https://hospitality.yale.edu/calendar
单独运行可以查看读到了什么：python3 yale_hours.py
"""
import datetime as dt
import html
import json
import re
import sys
import time
import urllib.request

SITE = "https://hospitality.yale.edu"
CAL_URL = SITE + "/calendar"
LAST_GOOD = "https://jiazhenyale-eng.github.io/yale-menu/menu.json"   # 日历读不到时，用上次成功读到的

RESIDENTIAL = {
    "Benjamin Franklin College": r"franklin", "Berkeley College": r"berkeley", "Branford College": r"branford",
    "Davenport College": r"davenport", "Ezra Stiles College": r"stiles", "Grace Hopper College": r"hopper",
    "Jonathan Edwards College": r"jonathan edwards|\bJE\b", "Morse College": r"\bmorse\b",
    "Pauli Murray College": r"murray", "Pierson College": r"pierson", "Saybrook College": r"saybrook",
    "Silliman College": r"silliman", "Timothy Dwight College": r"timothy dwight|\bTD\b",
    "Trumbull College": r"trumbull"}
SCHWARZMAN = {"Schwarzman · Commons": r"\bcommons\b", "Schwarzman · Elm": r"\belm\b(?! st)",
              "Schwarzman · Ivy": r"\bivy\b", "Schwarzman · The Well": r"\bthe well\b"}
RETAIL = {**SCHWARZMAN, "Steep Café": r"\bsteep\b",
          "Charley's Place (School of Management)": r"charley'?s place|school of management",
          "The Refectory at Divinity": r"refectory|divinity", "West Campus Café": r"west campus caf"}
RETAIL["Café Med"] = r"caf[eé] med\b"
ALL = {**RESIDENTIAL, **RETAIL}
ALLDAY = set(SCHWARZMAN) | {"Steep Café", "Café Med"}          # 不分午餐晚餐、按全天算的地方
# 日历里会出现、但网站本来就没收录的地方
UNTRACKED = re.compile(r"slifka|bow wow|caf[eé] law|mcnay|bakery|catering|kbt|ground caf|good life", re.I)
WINDOW = {"lunch": (690, 810), "dinner": (1020, 1170)}          # 午餐 11:30–13:30，晚餐 17:00–19:30
MONTHS = {m: i for i, m in enumerate("january february march april may june july august september october "
                                     "november december".split(), 1)}
TIME = r"(\d{1,2})(?::(\d\d))?\s*([ap])\.?\s?m\b\.?"
SPAN = re.compile(TIME + r"\s*(?:-|–|—|to|until)\s*" + TIME, re.I)


def fetch(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "yale-menu-radar/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def mins(h, m, ap):
    return (int(h) % 12 + (12 if ap.lower() == "p" else 0)) * 60 + int(m or 0)


def span(text):
    m = SPAN.search(text)
    return (mins(*m.groups()[:3]), mins(*m.groups()[3:])) if m else None


def fmt(s):
    f = lambda v: f"{(v // 60 + 11) % 12 + 1}:{v % 60:02d}"
    a, b = ("AM" if v < 720 else "PM" for v in s)
    return f"{f(s[0])}{'' if a == b else ' ' + a}–{f(s[1])} {b}"


def overlap(s, meal):
    a, b = WINDOW[meal]
    return max(0, min(s[1], b) - max(s[0], a)) / (b - a)


def find_places(text):
    """这句话说的是哪些餐厅"""
    m = re.search(r"\b(except|with the exception of|other than)\b(.*)", text, re.I)
    if m:
        keep = find_places(m.group(2))
        return find_places(text[:m.start()]) - keep
    if re.search(r"\ball (yale )?hospitality locations|\ball (dining|yale) locations", text, re.I):
        return set(ALL)
    out = {n for n, p in ALL.items() if re.search(p, text, re.I)}
    if re.search(r"\ball (of the )?(residential|dining halls)|\bresidential (college )?dining halls", text, re.I):
        out |= set(RESIDENTIAL)
    if re.search(r"\ball (of the )?retail", text, re.I):
        out |= set(RETAIL)
    if re.search(r"\ball (of the )?schwarzman|schwarzman center (is|will be) closed", text, re.I):
        out |= set(SCHWARZMAN)
    return out


def parse_event(page, url=""):
    """详情页 -> {title, desc, days:[date], time:(分,分)|None, url}"""
    for raw in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(e, dict) or e.get("@type") != "Event" or not e.get("startDate"):
            continue
        a, b = e["startDate"], e.get("endDate") or e["startDate"]
        d0, d1 = dt.date.fromisoformat(a[:10]), dt.date.fromisoformat(b[:10])
        days = {d0 + dt.timedelta(i) for i in range(min(200, (d1 - d0).days + 1))}
        body = re.search(r"<main.*?</main>", page, re.S)
        for d in re.findall(r'datetime="(\d{4}-\d\d-\d\d)', body.group(0) if body else ""):
            days.add(dt.date.fromisoformat(d))                    # 重复活动的每一天
        clock = lambda s: int(s[11:13]) * 60 + int(s[14:16])
        tm = (clock(a), clock(b)) if "T" in a and "T" in b else None
        if tm and (tm[1] <= tm[0] or tm == (0, 1439)):
            tm = None
        tidy = lambda s: re.sub(r"\s+", " ", html.unescape(s or "").replace("’", "'").replace("\u00a0", " ")).strip()
        return dict(title=tidy(e.get("name")), desc=tidy(e.get("description")), days=sorted(days), time=tm, url=url)
    return None


def apply_event(e, out):
    """把一条活动变成 关门 / 时间调整 / 只限本院"""
    title, desc = e["title"], e["desc"]
    days = list(e["days"])
    both = title + " . " + desc
    if not re.search(r"clos|modif|delay|early|hours|grab|transfer", title, re.I):
        return
    m = re.search(r"through (?:\w+day,? )?(" + "|".join(MONTHS) + r") (\d{1,2})", desc, re.I)
    if m:                                                          # “closed through January 3”
        mo = MONTHS[m.group(1).lower()]
        try:
            end = dt.date(days[0].year + (mo < days[0].month), mo, int(m.group(2)))
            days = sorted(set(days) | {days[0] + dt.timedelta(i) for i in range(min(60, (end - days[0]).days + 1))})
        except ValueError:
            pass

    def put(kind, places, meals, val=None):
        for p in places:
            for ml in (("retail",) if p in ALLDAY else meals):
                for d in days:
                    k = f"{d}|{ml}|{p}"
                    out["closed"].add(k) if kind == "closed" else out[kind].__setitem__(k, val)

    if re.search(r"transfer", title, re.I):
        for ml in WINDOW:
            if not e["time"] or overlap(e["time"], ml) > 0:
                put("transfers", find_places(both), [ml], 1)
        return
    hit, opened = False, set()
    go = bool(re.search(r"grab.?(and|&|n).?go", both, re.I))
    sents = [s for s in re.split(r"(?<=[).;])\s*(?=[A-Z])", desc) if s.strip()]
    titled = find_places(title)
    for s in sents + [None]:
        if s is None:                                              # 正文没写清楚，再看标题
            if hit:
                break
            s = title
        here = find_places(s)
        others = re.search(r"\ball other\b", s, re.I)
        if others:
            here = (set(RETAIL) if re.search("retail", s, re.I) else set(RESIDENTIAL)) - opened
        listed = re.findall(r"(breakfast|brunch|lunch|dinner)[^,(;]{0,20}\(([^)]*)\)", s, re.I)
        sp = span(s)
        if re.search(r"\bopen\b", s, re.I) and not re.search(r"\bclosed\b", s, re.I):
            here = here or titled
            opened |= here
            served = {("lunch" if a.lower() == "brunch" else a.lower()): span(b) for a, b in listed}
            if not served and re.search(r"\bopen (only )?for\b", s, re.I):
                served = {("lunch" if a.lower() == "brunch" else a.lower()): sp
                          for a in re.findall(r"\b(breakfast|brunch|lunch|dinner)\b", s, re.I)}
            for ml in WINDOW:
                if served:
                    if ml not in served:
                        put("closed", here - ALLDAY, [ml])
                    elif served[ml]:
                        put("notes", here, [ml], (served[ml], False))
                elif sp:
                    if overlap(sp, ml) > 0:
                        put("notes", here, [ml], (sp, go))
                    elif here:
                        put("closed", here - ALLDAY, [ml])
            hit = hit or bool(here and (served or sp))
        elif re.search(r"\bclosed\b", s, re.I):
            if not here and not UNTRACKED.search(s):
                here = titled
            when = sp or e["time"]
            named = {("lunch" if a.lower() == "brunch" else a.lower())
                     for a in re.findall(r"\bclosed (?:for|during|at) (?:\w+ )?(brunch|lunch|dinner)\b", s, re.I)}
            meals = [ml for ml in WINDOW if (ml in named if named else not when or others or overlap(when, ml) >= .5)]
            if when and not others and not named:                   # 零售餐厅只关一部分时间，不算整天关门
                part = here & ALLDAY
                here = here - part
                if part:
                    out["notices"].append(dict(title=title, url=e["url"], **{"from": str(days[0]), "to": str(days[-1])}))
            put("closed", here, meals)
            hit = hit or bool(here) or bool(when) or bool(UNTRACKED.search(s))
            if here and not when and not named and len(days) > 1:
                for g, names in (("res", RESIDENTIAL), ("ret", RETAIL)):
                    if set(names) <= here:
                        out["breaks"].append([g, str(days[0]), str(days[-1])])
        elif re.search(r"close[sd]? after lunch", s, re.I):
            put("closed", here, ["dinner"])
            hit = hit or bool(here) or bool(UNTRACKED.search(s))
    if not hit and titled and e["time"]:                           # 只给了活动时间，比如 “Commons | Delayed Opening”
        for ml in WINDOW:
            if overlap(e["time"], ml) > 0:
                put("notes", titled, [ml], (e["time"], go))
        hit = True
    if not hit and not UNTRACKED.search(both):                     # 程序看不懂的通知，原样放到网页上
        out["notices"].append(dict(title=title, url=e["url"], **{"from": str(days[0]), "to": str(days[-1])}))


# ---------------- 常规开放时间，抄自 https://hospitality.yale.edu/hours-locations （2026-12-22 核对）
EARLY = ["Benjamin Franklin College", "Berkeley College", "Branford College", "Grace Hopper College",
         "Pauli Murray College", "Saybrook College", "Silliman College"]
STILES_MORSE = ["Ezra Stiles College", "Morse College"]
# 餐厅: [(星期几, 开, 关)]，周一=0
STD_RETAIL = {
    "Schwarzman · Commons": [("0123", 660, 900)], "Schwarzman · Elm": [("01234", 480, 1200)],
    "Schwarzman · Ivy": [("01234", 720, 1260)], "Schwarzman · The Well": [("234", 1020, 1380)],
    "Steep Café": [("0123", 480, 1080), ("4", 480, 900)], "Café Med": [("01234", 450, 1140)],
    "Charley's Place (School of Management)": [("01234", 660, 810)],
    "The Refectory at Divinity": [("0123", 480, 1020), ("4", 480, 900)], "West Campus Café": [("01234", 480, 900)]}
# 官网上的原文；哪天对不上了，说明常规时间改过，要重新核对上面的表
STD_CHECK = ["11:30 AM–1:30 PM (Hopper until 2:30 PM Fri)", "12:00–2:00 PM", "5:00–7:30 PM (5:00–7:00 PM Fri)",
             "5:30–8:00 PM (5:00–7:00 PM Fri)", "5:00–8:00 PM", "11:00 AM - 3:00 PM (Monday - Thursday)",
             "8:00 AM - 8:00 PM (Monday - Friday)", "12:00 PM - 9:00 PM (Monday - Friday)",
             "8:00 AM - 6:00 PM (Monday - Thursday)", "7:30 AM - 7:00 PM (Monday - Friday)",
             "11:00 AM - 1:30 PM (Monday - Friday)", "8:00 AM - 5:00 PM (Monday - Thursday)",
             "5:00 PM - 11:00 PM (Wednesday, Thursday, Friday)", "8:00 AM - 3:00 PM (Monday - Friday)"]


def standard(today, end):
    """{日期|餐次|餐厅: [开, 关]}（分钟）"""
    out = {}
    for i in range((end - today).days + 1):
        d = today + dt.timedelta(i)
        w = d.weekday()
        for c in RESIDENTIAL:
            if w > 4:
                lunch, dinner = (660, 810), (1020, 1140)
            else:
                first = c in EARLY or c in STILES_MORSE
                lunch = (690, 870 if w == 4 and c == "Grace Hopper College" else 810) if first else (720, 840)
                dinner = ((1020, 1200) if c in STILES_MORSE else (1020, 1140) if w == 4
                          else (1020, 1170) if first else (1050, 1200))
            out[f"{d}|lunch|{c}"], out[f"{d}|dinner|{c}"] = list(lunch), list(dinner)
        for p, rows in STD_RETAIL.items():
            for days, a, b in rows:
                if str(w) in days:
                    out[f"{d}|{'retail' if p in ALLDAY else 'lunch'}|{p}"] = [a, b]
    return out


def weekly_own(today, end):
    """每周固定只限本院的时段（closed to transfers）"""
    out = {}
    for i in range((end - today).days + 1):
        d = today + dt.timedelta(i)
        w = d.weekday()
        for c in RESIDENTIAL:
            v = ((1020, 1140) if w == 6 else (1020, 1095) if c in STILES_MORSE and w < 5
                 or c == "Berkeley College" and w in (0, 2) else None)
            if v:
                out[f"{d}|dinner|{c}"] = fmt(v)
    return out


def standard_ok():
    """官网的常规时间表还和上面一致吗"""
    norm = lambda s: re.sub(r"[\s\u2013\u2014-]+", "", s).lower()
    page = norm(html.unescape(re.sub(r"<[^>]+>", "", fetch(SITE + "/hours-locations"))))
    bad = [x for x in STD_CHECK if norm(x) not in page]
    if bad:
        print("  ! 官网常规时间可能改了，对不上:", bad, file=sys.stderr)
    return not bad


def summarize(events, today, end):
    out = {"closed": set(), "notes": {}, "transfers": {}, "breaks": [], "notices": []}
    for e in events:
        apply_event(e, out)
    lo, hi = str(today), str(end)
    keep = lambda k: lo <= k[:10] <= hi
    merged = []
    for g, a, b in sorted(out["breaks"]):
        if merged and merged[-1][0] == g and a <= str(dt.date.fromisoformat(merged[-1][2]) + dt.timedelta(1)):
            merged[-1][2] = max(merged[-1][2], b)
        else:
            merged.append([g, a, b])
    closed = {k for k in out["closed"] if keep(k)}
    return {"closed": sorted(closed),
            "notes": {k: fmt(v[0]) + ("|go" if v[1] else "") for k, v in sorted(out["notes"].items())
                      if keep(k) and k not in closed},
            "times": {**{k: v for k, v in standard(today, end).items() if k not in closed},
                      **{k: list(v[0]) for k, v in out["notes"].items() if keep(k) and k not in closed}},
            "own": {k: v for k, v in weekly_own(today, end).items() if k not in closed},
            "transfers": sorted(k for k in out["transfers"] if keep(k) and k not in closed),
            "breaks": [dict(who=g, **{"from": a, "to": b}) for g, a, b in merged if b >= lo and a <= hi],
            "notices": [n for n in out["notices"] if n["to"] >= lo and n["from"] <= hi]}


def fetch_events(end):
    link = re.compile(r'href="(/hours-locations/20\d\d-[^"#?]+)"')
    urls = dict.fromkeys(link.findall(fetch(CAL_URL)))
    page = fetch(CAL_URL + "/calendar-list")
    pager = re.search(r'href="(\?page=(?:%2C|,)*)\d+"', page)
    n = 1
    while True:
        found = link.findall(page)
        urls.update(dict.fromkeys(found))
        dates = re.findall(r"/hours-locations/(\d{4}-\d\d-\d\d)", " ".join(found))
        if not found or not pager or n >= 8 or (dates and max(dates) > str(end)):
            break
        page = fetch(CAL_URL + "/calendar-list" + pager.group(1).replace(",", "%2C") + str(n))
        n += 1
    if not urls:
        raise ValueError("日历里没有找到任何活动，网页结构可能变了")
    evs = []
    for u in urls:
        if u[17:27] > str(end):
            continue
        e = parse_event(fetch(SITE + u), SITE + u)
        if e:
            evs.append(e)
    if not evs:
        raise ValueError("活动详情页读不出来，网页结构可能变了")
    return evs


def get_hours(today, end):
    """返回 {ok, url, closed, notes, transfers, breaks, notices, checked}"""
    base = {"url": CAL_URL}
    try:
        evs = fetch_events(end)
        r = summarize(evs, today, end)
        print(f"官方日历：{len(evs)} 条活动，{len(r['closed'])} 个餐次关门，{len(r['notes'])} 个调整时间，"
              f"{len(r['notices'])} 条没看懂", file=sys.stderr)
        for x in r["notices"]:
            print("  ? 没看懂的通知:", x["title"], x["url"], file=sys.stderr)
        try:
            r["std_ok"] = standard_ok()
        except Exception as ex:
            print(f"  ! 没能核对常规时间: {ex}", file=sys.stderr)
            r["std_ok"] = True
        print("常规时间核对：" + ("一致" if r["std_ok"] else "不一致"), file=sys.stderr)
        return {**base, **r, "ok": True, "checked": str(today)}
    except Exception as ex:
        print(f"  ! 读官方日历失败: {ex}", file=sys.stderr)
    try:
        old = json.loads(fetch(LAST_GOOD))["meta"]["hours"]
        if old.get("checked"):
            print(f"  改用 {old['checked']} 读到的日历", file=sys.stderr)
            return {**old, "ok": False}
    except Exception as ex:
        print(f"  ! 也没有上次的日历: {ex}", file=sys.stderr)
    return {**base, "ok": False, "checked": "", "closed": [], "notes": {}, "transfers": [], "breaks": [], "notices": []}


if __name__ == "__main__":
    t = dt.date.today()
    print(json.dumps(get_hours(t, t + dt.timedelta(14)), ensure_ascii=False, indent=1))
