#!/usr/bin/env python3
"""
耶鲁食堂硬菜雷达 —— 汇总 Yale Hospitality (Nutrislice) 各学院午餐/晚餐菜单，
找出 鱼 / 虾·海鲜 / 牛 / 羊 在哪个学院、哪一天、午餐还是晚餐出现。

只用 Python 标准库，无需安装任何包：
    python3 yale_menu.py                  # 本周，生成 yale_menu_report.html 并在终端打印
    python3 yale_menu.py --weeks 2        # 本周 + 下周
    python3 yale_menu.py --date 2027-01-20
    python3 yale_menu.py --today          # 终端里只看今天
    python3 yale_menu.py --all            # 连常设菜（每天都有的汉堡等）也算上
    python3 yale_menu.py --open           # 生成后直接用浏览器打开

数据源（公开接口，网页版菜单背后用的就是它）：
    https://yalehospitality.api.nutrislice.com/menu/api/...
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request
import webbrowser
from collections import defaultdict

BASE = "https://yalehospitality.api.nutrislice.com/menu/api"
MEALS = {"lunch": "午餐", "dinner": "晚餐"}

# ---------------------------------------------------------------- 分类规则
# (key, 中文名, 菜名正则, 配料正则)  —— 想加 "鸭" "猪" 之类直接在这里加一行
CATS = [
    ("fish", "鱼",
     r"salmon|\bcod\b|tilapia|haddock|pollock|tuna|swordfish|trout|catfish|halibut|mahi|flounder"
     r"|\bsole\b|snapper|branzino|\bbass\b|\bhake\b|arctic char|mackerel|sardine|\beel\b|unagi|\bfish\b",
     r"salmon|\bcod\b|tilapia|haddock|pollock|tuna|swordfish|trout|catfish|halibut|mahi|flounder"
     r"|\bsole\b|snapper|branzino|\bbass\b|\bhake\b|\bfish\b(?! sauce)"),
    ("shrimp", "虾·海鲜",
     r"shrimp|prawn|scallop|\bcrab|lobster|\bclams?\b|mussel|calamari|squid|octopus|seafood",
     r"shrimp|prawn|scallop|\bcrab|lobster|\bclams?\b|mussel|calamari|squid|octopus"),
    ("beef", "牛",
     r"\bbeef|steak|brisket|short ?rib|sirloin|rib ?eye|flank|skirt|tenderloin|pot roast|stroganoff"
     r"|bulgogi|lomo saltado|birria|carne asada|barbacoa|pastrami|corned|machaca|ropa vieja"
     r"|bolognese|picadillo|galbi|kalbi|bistec",
     r"\bbeef\b(?! (base|broth|stock|bouillon|bone|gelatin))"),
    ("lamb", "羊",
     r"\blamb\b|mutton|\bgoat\b(?! cheese)|gyro",
     r"\blamb\b|mutton|(?<!cheese )\bgoat\b(?! cheese|.?s? milk)"),
]
# 名字里有这些词 = 素食替代品，不算
EXCLUDE = re.compile(
    r"plant[- ]?spired|plant[- ]based|meatless|\bvegan\b|vegetarian|impossible|\bbeyond\b"
    r"|gardein|morningstar|\bnot[- ]|soy[- ]chorizo|fishless|\bfaux\b", re.I)
# 名字看不出肉类、需要看配料的菜（离线模式下标为"待确认"）
AMBIG = re.compile(r"shep+h?[ae]rd|cottage pie|meatball|meatloaf|burger|kofta|kebab|kabob|"
                   r"\bribs?\b|empanada|lasagna|\bragu\b|shawarma|gyro", re.I)
# 名字里已经写明是别的肉/素菜，就不算"待确认"
OTHER = re.compile(r"chicken|turkey|pork|tofu|jackfruit|mushroom|lentil|\bbean|veg|\begg|tempeh|"
                   r"seitan|falafel|cauliflower|eggplant|cheese\b(?!steak)", re.I)
# 这些档口是每天都有的常设区，默认不算
SIDE_STATION = re.compile(r"additional|accompan|condiment|salad|dessert|beverage|bread|deli|"
                          r"daily|toppings|sauces", re.I)

CAT_RE = [(k, n, re.compile(a, re.I), re.compile(b, re.I)) for k, n, a, b in CATS]


def top_ingredients(text, n=2):
    """'Beef Patty Ground (Grass-Fed Beef), Bread Bun (...)' -> ['Beef Patty Ground', 'Bread Bun']"""
    if not text:
        return []
    prev = None
    while prev != text:                      # 去掉（可能嵌套的）括号
        prev, text = text, re.sub(r"\([^()]*\)", "", text)
    return [p.strip() for p in text.split(",") if p.strip()][:n]


def classify(name, ingredients=None, icons=()):
    """返回 (类别列表, 依据)。依据: 'name' / 'ingredients' / 'unknown'"""
    if EXCLUDE.search(name) or {"vegan", "vegetarian"} & set(icons):
        return [], None
    cats = [k for k, _, rn, _ in CAT_RE if rn.search(name)]
    # "Chicken Cheese Steak" 之类：写明是鸡/火鸡、又没写 beef，就不算牛
    if "beef" in cats and re.search(r"chicken|turkey", name, re.I) and not re.search(r"\bbeef", name, re.I):
        cats.remove("beef")
    if cats:
        return cats, "name"
    if ingredients is not None:
        # 配料名形如 "Sauce Fish" "Base Beef"：调味料/高汤不算
        top = " | ".join(i for i in top_ingredients(ingredients, 3)
                         if not re.match(r"(sauce|base|spice|stock|broth|seasoning|oil|dressing|paste|cheese|milk|"
                                         r"butter|cream|yogurt|"
                                         r"bouillon|marinade|glaze|dip|soup base)\b", i, re.I)
                         and not re.search(r"\b(base|broth|stock|bouillon|sauce)\b", i, re.I))
        cats = [k for k, _, _, ri in CAT_RE if ri.search(top)]
        return (cats, "ingredients") if cats else ([], None)
    if AMBIG.search(name) and not OTHER.search(name):
        return ["unknown"], "unknown"
    return [], None


# ---------------------------------------------------------------- 抓数据
def get(path):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "yale-menu-radar/1.0",
                                                      "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def fetch_schools():
    """返回 (有午/晚餐的食堂, 零售餐厅的菜单)"""
    halls, retail = [], []
    for s in get("/schools/"):
        types = s.get("active_menu_types", [])
        meals = [m["slug"] for m in types if m["slug"] in MEALS]
        geo = s.get("geolocation") or {}
        place = {"address": s.get("address") or "", "lat": geo.get("latitude"), "lng": geo.get("longitude")}
        if meals:
            halls.append({"slug": s["slug"], "name": s["name"], "meals": meals, "place": place})
            continue
        for m in types:
            if m["slug"] in ("breakfast",):
                continue
            same_place = re.search(r"offering|available|all day|menu", m["name"], re.I)
            outlet = s["name"] if same_place else f'{s["name"].replace(" Center", "")} · {m["name"]}'
            retail.append({"slug": s["slug"], "menu": m["slug"], "outlet": outlet, "place": place})
    return halls, retail


def fetch_retail_week(r, day):
    try:
        js = get(f"/weeks/school/{r['slug']}/menu-type/{r['menu']}/{day.year}/{day.month:02d}/{day.day:02d}/")
        return r, parse_full_week(js), None
    except Exception as e:
        return r, [], str(e)


def build_retail(rows_by_outlet, dates):
    """{outlet: [rows]} -> [{outlet, open_dates, items:[{dish,cats,src,ing,dates}]}]"""
    dates = set(dates)
    out = []
    for outlet, rows in sorted(rows_by_outlet.items()):
        rows = [r for r in rows if r["date"] in dates]
        open_dates = sorted({r["date"] for r in rows})
        items = {}
        for r in rows:
            cats, src = classify(r["name"], r["ingredients"], r["icons"])
            if not cats:
                continue
            it = items.setdefault(clean_dish(r["name"]), {"dish": clean_dish(r["name"]), "cats": cats, "src": src,
                                                          "ing": " | ".join(top_ingredients(r["ingredients"], 3)),
                                                          "dates": set()})
            it["dates"].add(r["date"])
        lst = [dict(v, dates=sorted(v["dates"])) for v in items.values()]
        lst.sort(key=lambda v: (-len(v["dates"]), v["dish"]))
        out.append({"outlet": outlet, "open_dates": open_dates, "items": lst})
    return out


def parse_full_week(js):
    """完整周菜单 -> [{date, name, station, ingredients, icons}]"""
    rows = []
    for day in js.get("days", []):
        station = ""
        for it in day.get("menu_items", []):
            if it.get("is_station_header") or it.get("is_section_title"):
                station = (it.get("text") or "").strip()
                continue
            f = it.get("food")
            if not f or not f.get("name"):
                continue
            icons = [i.get("slug") for i in (f.get("icons") or {}).get("food_icons", [])]
            rows.append({"date": day["date"], "name": f["name"].strip(), "station": station,
                         "ingredients": f.get("ingredients") or "", "icons": icons})
    return rows


def fetch_one(school, meal, day):
    y, m, d = day.year, day.month, day.day
    digest, full, err = [], [], None
    try:
        digest = get(f"/weeks/digest/school/{school['slug']}/menu-type/{meal}/date/{y}/{m:02d}/{d:02d}")
    except Exception as e:
        err = f"digest: {e}"
    try:
        full = parse_full_week(get(f"/weeks/school/{school['slug']}/menu-type/{meal}/{y}/{m:02d}/{d:02d}/"))
    except Exception as e:
        err = (err + "; " if err else "") + f"full: {e}"
    return school, meal, digest, full, err


def build_records(results, include_all=False):
    """results: [(school, meal, digest, full)] -> 记录列表"""
    recs, seen = [], set()
    for school, meal, digest, full in results:
        mains = {(d["date"], n) for d in digest for n in d.get("menu_items", [])}
        if full:
            # 同一档口同一道菜出现 >=4 天 = 常设菜
            cnt = defaultdict(set)
            for r in full:
                cnt[(r["station"], r["name"])].add(r["date"])
            for r in full:
                staple = len(cnt[(r["station"], r["name"])]) >= 4 or bool(SIDE_STATION.search(r["station"]))
                if staple and not include_all:
                    continue
                cats, src = classify(r["name"], r["ingredients"], r["icons"])
                if cats:
                    recs.append(dict(date=r["date"], meal=meal, school=school["slug"],
                                     school_name=school["name"], dish=r["name"], cats=cats, src=src,
                                     main=(r["date"], r["name"]) in mains, staple=staple,
                                     ing=" | ".join(top_ingredients(r["ingredients"], 3))))
        else:  # 只有摘要（离线/接口失败）
            for d in digest:
                for n in d.get("menu_items", []):
                    cats, src = classify(n)
                    if cats:
                        recs.append(dict(date=d["date"], meal=meal, school=school["slug"],
                                         school_name=school["name"], dish=n, cats=cats, src=src,
                                         main=True, staple=False, ing=""))
    out = []
    for r in recs:  # 去重
        k = (r["date"], r["meal"], r["school"], r["dish"])
        if k not in seen:
            seen.add(k)
            out.append(r)
    out.sort(key=lambda r: (r["date"], r["meal"] != "lunch", r["dish"], r["school_name"]))
    return out



# ---------------------------------------------------------------- 活动里的 free food
LOCALIST = "https://events.yale.edu/api/2/events"
YALECONNECT_ICS = "https://yaleconnect.yale.edu/ical/yale/ical_yale.ics"
FOOD = re.compile(
    r"free food|free (lunch|dinner|breakfast|pizza|boba|coffee|snacks?|food|drinks?|refreshments)"
    r"|(food|lunch|dinner|breakfast|refreshments|snacks|pizza|drinks)( and \w+)? (will be |is |are |)"
    r"(provided|served|available|included)"
    r"|refreshments|light (bites|fare|lunch|dinner|breakfast|refreshments)|\bpizza|\bsnacks?\b"
    r"|catered|cater(ing)? by|reception (to follow|will follow)|followed by (a |an )?(reception|dinner|lunch)"
    r"|bagels|\bboba\b|bubble tea|donuts?|doughnuts|cookies|dumplings|ice cream|hot (cocoa|chocolate|cider)"
    r"|food (and|&) (drinks?|beverages)|appetizers|hors d.?oeuvres|wine and cheese|coffee (hour|and pastries)"
    r"|\bbbq\b|barbecue|study break|brunch|lunch talk|dinner discussion|\btea\b(?! party)",
    re.I)
NOT_FOOD = re.compile(r"potluck|bring (your own|a dish|food|snacks)|food drive|food insecurity talk", re.I)
PAID = re.compile(r"\$\s?\d|tickets? (are|cost)|admission (is )?\$", re.I)


RESTRICT = re.compile(r"members?[- ]only|invitation only|by invitation|invite[- ]only|only open to|open only to|"
                      r"exclusively for|restricted to|for women|women and gender|gender minorit|womxn|"
                      r"first[- ]gen|bipoc|lgbtq|queer|affinity group|\bfor (?:\w+ ){0,3}students only|"
                      r"students only", re.I)
AUD_TAG = re.compile(r"student|postdoc|faculty|staff|class of|first[- ]year|graduate|undergrad|alumni|women|gender|"
                     r"first[- ]gen|low[- ]income|transfer|eli whitney|members|residents|fellows|trainees|"
                     r"medical|nursing|law|divinity|management|public health|engineering|phd|masters?", re.I)


def ny_now():
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        return dt.datetime.now(dt.timezone(dt.timedelta(hours=-5)))


def to_ny(d):
    try:
        from zoneinfo import ZoneInfo
        return d.astimezone(ZoneInfo("America/New_York"))
    except Exception:
        return d.astimezone(dt.timezone(dt.timedelta(hours=-5)))


def strip_html(t):
    t = re.sub(r"<br\s*/?>|</p>|</li>", "\n", t or "", flags=re.I)
    return html.unescape(re.sub(r"<[^>]+>", " ", t))


def food_hit(text):
    if NOT_FOOD.search(text):
        return None
    m = FOOD.search(text)
    if not m:
        return None
    # 截取命中词所在的一小段，当作证据显示
    a = max(text.rfind(".", 0, m.start()), text.rfind("\n", 0, m.start()), m.start() - 140) + 1
    b_candidates = [i for i in (text.find(".", m.end()), text.find("\n", m.end())) if i != -1]
    b = min(b_candidates + [m.end() + 140])
    snip = re.sub(r"\s+", " ", text[a:b + 1]).strip()
    return m.group(0), snip[:260]


def fetch_localist(days=8):
    out, page = [], 1
    while page and page <= 15:
        req = urllib.request.Request(f"{LOCALIST}?days={days}&pp=100&page={page}",
                                     headers={"User-Agent": "yale-menu-radar/1.0"})
        with urllib.request.urlopen(req, timeout=40) as r:
            js = json.load(r)
        for w in js.get("events", []):
            e = w["event"]
            if "Ongoing" in (e.get("keywords") or []):
                continue
            text = (e.get("title") or "") + "\n" + (e.get("description_text") or strip_html(e.get("description")))
            for ins in e.get("event_instances", []):
                i = ins["event_instance"]
                if i.get("all_day"):
                    continue
                st = dt.datetime.fromisoformat(i["start"])
                en = dt.datetime.fromisoformat(i["end"]) if i.get("end") else None
                where = " · ".join(x for x in [e.get("location_name"), e.get("room_number")] if x)
                host = " / ".join(g.get("name", "") for g in (e.get("groups") or []) if g.get("name"))
                aud = [a.get("name", "") for a in ((e.get("filters") or {}).get("event_audience") or [])]
                audience = "对公众开放" if "General Public" in aud else "、".join(aud)
                out.append(dict(title=e.get("title", "").strip(), start=to_ny(st), end=to_ny(en) if en else None,
                                host=host, audience=audience,
                                where=where, url=e.get("localist_url") or "", text=text, src="Yale Events",
                                paid=bool(e.get("ticket_cost")) or bool(PAID.search(text))))
        page = (js.get("page") or {}).get("next_page")
    return out


def parse_ics(raw):
    lines, cur = [], ""
    for ln in raw.splitlines():
        if ln.startswith((" ", "\t")):
            cur += ln[1:]
        else:
            if cur:
                lines.append(cur)
            cur = ln
    if cur:
        lines.append(cur)
    evs, ev = [], None
    for ln in lines:
        if ln == "BEGIN:VEVENT":
            ev = {}
        elif ln == "END:VEVENT":
            if ev is not None:
                evs.append(ev)
            ev = None
        elif ev is not None and ":" in ln:
            q, cut = False, -1
            for idx, ch in enumerate(ln):
                if ch == '"':
                    q = not q
                elif ch == ":" and not q:
                    cut = idx
                    break
            if cut < 0:
                continue
            k, v = ln[:cut], ln[cut + 1:]
            name, *params = re.split(r';(?=(?:[^"]*"[^"]*")*[^"]*$)', k)
            if not re.fullmatch(r"[A-Z][A-Z0-9-]*", name.upper()):
                continue
            v = v.replace("\\n", "\n").replace("\\N", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
            ev[name.upper()] = (v, params)
    return evs


def ics_time(val):
    v, params = val
    tz = next((p.split("=", 1)[1] for p in params if p.upper().startswith("TZID=")), None)
    if re.fullmatch(r"\d{8}", v):
        return None  # 全天活动
    d = dt.datetime.strptime(v[:15], "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        return to_ny(d.replace(tzinfo=dt.timezone.utc))
    try:
        from zoneinfo import ZoneInfo
        return d.replace(tzinfo=ZoneInfo(tz or "America/New_York"))
    except Exception:
        return d.replace(tzinfo=dt.timezone(dt.timedelta(hours=-5)))


def fetch_yaleconnect():
    req = urllib.request.Request(YALECONNECT_ICS, headers={"User-Agent": "yale-menu-radar/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read().decode("utf-8", "replace")
    out = []
    parsed = parse_ics(raw)
    for e in parsed:
        if "DTSTART" not in e:
            continue
        st = ics_time(e["DTSTART"])
        if not st:
            continue
        en = ics_time(e["DTEND"]) if "DTEND" in e else None
        title = e.get("SUMMARY", ("", []))[0].strip()
        desc = strip_html(e.get("DESCRIPTION", ("", []))[0])
        cats = e.get("CATEGORIES", ("", []))[0]
        text = f"{title}\n{cats}\n{desc}"
        where = e.get("LOCATION", ("", []))[0].strip()
        if re.search(r"sign in", where, re.I):
            where = "登录 YaleConnect 查看地点"
        org = e.get("ORGANIZER", ("", []))
        host = next((p.split("=", 1)[1].strip('"') for p in org[1] if p.upper().startswith("CN=")), "")
        m = re.search(r"intended audience\s*:\s*([^\n|]{3,120})", desc, re.I)
        tags = [t.strip() for t in cats.split(",") if t.strip() and AUD_TAG.search(t)]
        audience = m.group(1).strip() if m else "、".join(tags[:5])
        out.append(dict(title=title, start=st, end=en, where=where, host=host, audience=audience,
                        url=e.get("URL", ("", []))[0].strip(), text=text, src="YaleConnect",
                        paid=bool(PAID.search(text))))
    return out


def find_food_events(days=7):
    now = ny_now()
    lo, hi = now - dt.timedelta(hours=2), now + dt.timedelta(days=days)
    evs, errs = [], []
    for fn in (fetch_localist, fetch_yaleconnect):
        try:
            got = fn()
            print(f"  {fn.__name__}: {len(got)} 个活动", file=sys.stderr)
            evs += got
        except Exception as e:
            errs.append(f"{fn.__name__}: {e}")
            print(f"  ! {fn.__name__}: {e}", file=sys.stderr)
    out, seen = [], set()
    for e in sorted(evs, key=lambda e: e["start"]):
        if not (lo <= e["start"] <= hi):
            continue
        hit = food_hit(e["text"])
        if not hit:
            continue
        k = (re.sub(r"\W+", "", e["title"].lower()), e["start"].strftime("%Y%m%d%H%M"))
        if k in seen:
            continue
        seen.add(k)
        out.append(dict(date=e["start"].strftime("%Y-%m-%d"), start=e["start"].strftime("%H:%M"),
                        end=e["end"].strftime("%H:%M") if e["end"] else "", title=e["title"], where=e["where"],
                        url=e["url"], word=hit[0], snippet=hit[1], src=e["src"], paid=e["paid"],
                        host=e.get("host", ""), audience=e.get("audience", ""),
                        limited=bool(RESTRICT.search(" ".join([e.get("host", ""), e.get("audience", ""), e["text"]])))))
    return out, errs


# ---------------------------------------------------------------- 用户评价（Google 表单 → 表格）
FORM_POST = "https://docs.google.com/forms/d/e/1FAIpQLSeSlF6Vo6Cal6DDjCbwDMOMABp_PNdDH9CIJSZQThfV_uQA0Q/formResponse"
FORM_FIELDS = {"college": "entry.680756951", "dish": "entry.611848811", "date": "entry.767895724",
               "meal": "entry.1608575665", "rating": "entry.92639998", "comment": "entry.262574276",
               "device": "entry.207556044"}
FEEDBACK_CSV = os.environ.get("YM_FEEDBACK_CSV",
    "https://docs.google.com/spreadsheets/d/1HvjearkSSmWaqxiJm9-TG7Wmq_m3Zrjtk6ksvoFIbMg/export?format=csv")


def dish_key(college, dish):
    return f"{college}|{clean_dish(dish).lower()}"


def aggregate_feedback(rows):
    """rows: [{college,dish,date,meal,rating,comment,device,ts}] -> (每道菜的统计, 学院口碑)"""
    latest = {}
    for r in rows:
        college, dish = (r.get("college") or "").strip(), (r.get("dish") or "").strip()
        rating = (r.get("rating") or "").strip().lower()
        if not college or not dish or rating not in ("up", "down"):
            continue
        dev = (r.get("device") or "").strip()[:64] or f"anon-{len(latest)}"
        latest[(dev, dish_key(college, dish))] = r | {"rating": rating, "college": college, "dish": dish}
    fb = {}
    for (_, k), r in latest.items():
        x = fb.setdefault(k, {"up": 0, "down": 0, "comments": []})
        x[r["rating"]] += 1
        c = re.sub(r"\s+", " ", (r.get("comment") or "")).strip()[:140]
        if c:
            x["comments"].append({"c": c, "r": r["rating"], "d": (r.get("date") or "")[:10], "ts": r.get("ts", "")})
    for x in fb.values():
        x["comments"] = sorted(x["comments"], key=lambda c: c["ts"], reverse=True)[:5]
        for c in x["comments"]:
            c.pop("ts", None)
    col = defaultdict(lambda: {"up": 0, "down": 0})
    for (_, k), r in latest.items():
        cats, _ = classify(r["dish"])
        for cat in [c for c in cats if c != "unknown"] or ["other"]:
            col[(r["college"], cat)][r["rating"]] += 1
    colsum = [{"college": c, "cat": cat, **v} for (c, cat), v in sorted(col.items())]
    return fb, colsum


def fetch_feedback():
    import csv, io
    req = urllib.request.Request(FEEDBACK_CSV, headers={"User-Agent": "yale-menu-radar/1.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        text = r.read().decode("utf-8-sig", "replace")
    rows = []
    for row in csv.DictReader(io.StringIO(text)):
        low = {(k or "").strip().lower(): v for k, v in row.items()}
        ts = low.get("timestamp") or low.get("时间戳记") or next(iter(row.values()), "")
        rows.append({k: low.get(k, "") for k in FORM_FIELDS} | {"ts": ts})
    return rows

# ---------------------------------------------------------------- 输出
def clean_dish(n):
    return re.sub(r"\s+\d{1,2}\.\d{1,2}(\.\d{2,4})?$", "", re.sub(r"^(ESM|FM|BranSay|Bransay)\s+", "", n)).strip()


def print_console(recs, only_date=None):
    names = {k: n for k, n, *_ in CATS} | {"unknown": "待确认"}
    groups = defaultdict(list)
    for r in recs:
        if only_date and r["date"] != only_date:
            continue
        groups[(r["date"], r["meal"], clean_dish(r["dish"]), "/".join(names[c] for c in r["cats"]))].append(
            r["school_name"].replace(" College", ""))
    if not groups:
        print("没有找到鱼/虾/牛/羊。")
        return
    last = None
    for (d, meal, dish, cat), schools in sorted(groups.items(), key=lambda x: (x[0][0], x[0][1] != "lunch")):
        if (d, meal) != last:
            wd = "一二三四五六日"[dt.date.fromisoformat(d).weekday()]
            print(f"\n== {d} 周{wd} {MEALS[meal]} ==")
            last = (d, meal)
        print(f"  [{cat}] {dish}  —  {', '.join(sorted(set(schools)))}")
    print()
    for k, n, *_ in CATS:
        l = sum(1 for r in recs if k in r["cats"] and r["meal"] == "lunch")
        d = sum(1 for r in recs if k in r["cats"] and r["meal"] == "dinner")
        print(f"{n}: 午餐 {l} 次 · 晚餐 {d} 次 (按 学院×餐次 计)")


def render_html(recs, meta, events=None, fb=None, fbcol=None, retail=None):
    payload = json.dumps({"recs": recs, "meta": meta, "events": events or [], "fb": fb or {}, "fbcol": fbcol or [],
                          "retail": retail or [],
                          "form": {"post": FORM_POST, "fields": FORM_FIELDS},
                          "cats": [{"key": k, "name": n} for k, n, *_ in CATS] + [{"key": "unknown", "name": "待确认"}]},
                         ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("/*__DATA__*/null", payload)


def main():
    ap = argparse.ArgumentParser(description="耶鲁食堂硬菜雷达")
    ap.add_argument("--date", help="哪一周（任一天，YYYY-MM-DD），默认今天")
    ap.add_argument("--weeks", type=int, default=1, help="抓几周，默认 1")
    ap.add_argument("--out", default="yale_menu_report.html")
    ap.add_argument("--all", action="store_true", help="包含常设菜/配菜档口")
    ap.add_argument("--today", action="store_true", help="终端只打印今天")
    ap.add_argument("--open", action="store_true", help="生成后用浏览器打开")
    ap.add_argument("--offline", help="用保存好的 JSON（调试用）")
    ap.add_argument("--json", help="另存原始结果为 JSON")
    ap.add_argument("--no-events", action="store_true", help="不找活动里的 free food")
    a = ap.parse_args()

    base = dt.date.fromisoformat(a.date) if a.date else dt.date.today()
    results = []
    retail_rows = defaultdict(list)
    retail_menus = []
    if a.offline:
        js = json.load(open(a.offline, encoding="utf-8"))
        for s in js["schools"]:
            for meal, digest in s["meals"].items():
                results.append((s, meal, digest, s.get("full", {}).get(meal, [])))
        source = "offline"
    else:
        print("读取学院列表…", file=sys.stderr)
        schools, retail_menus = fetch_schools()
        jobs = [(s, m, base + dt.timedelta(weeks=w)) for w in range(a.weeks) for s in schools for m in s["meals"]]
        print(f"抓取 {len(schools)} 个餐厅 × 午/晚餐 × {a.weeks} 周 = {len(jobs)} 份菜单…", file=sys.stderr)
        with cf.ThreadPoolExecutor(8) as ex:
            for i, (s, m, dg, fu, err) in enumerate(ex.map(lambda j: fetch_one(*j), jobs), 1):
                if err:
                    print(f"  ! {s['name']} {m}: {err}", file=sys.stderr)
                results.append((s, m, dg, fu))
            rjobs = [(r, base + dt.timedelta(weeks=w)) for w in range(a.weeks) for r in retail_menus]
            print(f"抓取零售餐厅 {len(retail_menus)} 份菜单 × {a.weeks} 周…", file=sys.stderr)
            for r, rows, err in ex.map(lambda j: fetch_retail_week(*j), rjobs):
                if err:
                    print(f"  ! {r['outlet']}: {err}", file=sys.stderr)
                retail_rows[r["outlet"]].extend(rows)
        source = "live"

    recs = build_records(results, a.all)
    dates, open_keys, meal_schools = set(), set(), defaultdict(set)
    for s, m, dg, fu in results:
        meal_schools[m].add(s["name"])
        for d in dg or []:
            dates.add(d["date"])
            if d.get("menu_items"):
                open_keys.add(f'{d["date"]}|{m}|{s["name"]}')
        for r in fu or []:
            dates.add(r["date"])
            open_keys.add(f'{r["date"]}|{m}|{s["name"]}')
    retail = build_retail(retail_rows, dates) if retail_rows else []
    places = {}
    for sch, *_ in results:
        if sch.get("place"):
            places[sch["name"]] = sch["place"]
    for r in (retail_menus if not a.offline else []):
        places.setdefault(r["outlet"], r["place"])
    events, ev_errs = [], []
    if not a.offline and not a.no_events:
        print("在 Yale 活动日历和 YaleConnect 里找 free food…", file=sys.stderr)
        events, ev_errs = find_food_events()
    meta = {"generated": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "source": source,
            "today": dt.date.today().isoformat(), "dates": sorted(dates),
            "schools": sorted({s["name"] for s, *_ in results}), "include_all": a.all,
            "open": sorted(open_keys), "meal_schools": {k: sorted(v) for k, v in meal_schools.items()},
            "events_ok": not a.offline and not a.no_events and len(ev_errs) < 2,
            "places": places}
    if a.json:
        json.dump({"meta": meta, "recs": recs, "events": events}, open(a.json, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    fb, fbcol = {}, []
    if not a.offline:
        try:
            rows = fetch_feedback()
            fb, fbcol = aggregate_feedback(rows)
            print(f"读取评价 {len(rows)} 条", file=sys.stderr)
        except Exception as e:
            print(f"  ! 读取评价失败: {e}", file=sys.stderr)
    meta["fb_ok"] = bool(fb) or not a.offline
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(render_html(recs, meta, events, fb, fbcol, retail))
    print_console(recs, dt.date.today().isoformat() if a.today else None)
    for o in retail:
        if o["items"]:
            print(f"\n== 零售 {o['outlet']}（开门 {len(o['open_dates'])} 天）==")
            for it in o["items"]:
                print(f"  [{'/'.join(it['cats'])}] {it['dish']}  {'每天' if len(it['dates']) >= len(o['open_dates']) else ','.join(it['dates'])}")
    if events:
        print("\n== 有吃的活动 ==")
        for e in events:
            print(f"  {e['date']} {e['start']}  {e['title']}  | 主办: {e['host']} | 面向: {e['audience']}"
                  f"{' | 可能限定人群' if e['limited'] else ''}  [{e['word']}]  ({e['src']})")
    print(f"\n网页报告: {os.path.abspath(a.out)}", file=sys.stderr)
    if a.open:
        webbrowser.open("file://" + os.path.abspath(a.out))


TEMPLATE = r'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>耶鲁食堂硬菜雷达</title>
<meta name="claude:search" content="A weekly digest of Yale residential college dining menus that shows where and when fish, shrimp and seafood, beef and lamb dishes are served. Filter by protein, lunch or dinner, and college; see a day-by-day timeline and a college-by-day grid. Looks like a clean dining-hall timetable in Yale blue.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@100..125,400..800&family=Noto+Sans+SC:wght@400;600;800&display=swap" rel="stylesheet">
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#0d1117);--ink:light-dark(#111,#e9edf2);--mut:light-dark(#5b6470,#9aa4b0);--line:light-dark(#e3e6ea,#262c35);--blue:#00356b;--band:light-dark(#00356b,#0a2a52);--card:light-dark(#f5f7fa,#151b23);
--fish:light-dark(#1769aa,#5aa9e6);--shrimp:light-dark(#e2553d,#ff8a70);--beef:light-dark(#8e1b2c,#e0596d);--lamb:light-dark(#8a6d00,#e0bf4a);--unknown:light-dark(#7a7f87,#8d949e)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Noto Sans SC","Archivo",system-ui,sans-serif;overflow-x:clip}
.wrap{max-width:1240px;margin:0 auto;padding:0 20px}
h1,h2,h3{font-family:"Archivo","Noto Sans SC",sans-serif;font-stretch:112%;margin:0;line-height:1.05}
.scroll{overflow-x:auto}
button,select{font:inherit;font-size:15px;min-height:44px;border-radius:999px;cursor:pointer}
:focus-visible{outline:3px solid var(--shrimp);outline-offset:2px}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>
</head>
<body>

<style>
header{background:var(--band);color:#fff;padding:36px 0 30px}
header h1{font-size:clamp(34px,6vw,52px);font-weight:800}
header .sub{opacity:.8;margin-top:10px;font-size:15px}
#finding{font-size:clamp(19px,2.6vw,24px);font-weight:600;margin:22px 0 24px;max-width:900px;line-height:1.4}
#board{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:2px;background:rgba(255,255,255,.18);border:2px solid rgba(255,255,255,.18)}
#board .c{background:var(--band);padding:14px 16px}
#board .n{font-family:Archivo;font-stretch:112%;font-weight:800;font-size:17px;display:flex;gap:10px;align-items:center}
#board .dot{width:12px;height:12px;border-radius:50%}
#board .row{display:grid;grid-template-columns:3em minmax(0,1fr) 2.2em;align-items:center;gap:8px;margin-top:10px;font-size:14px}
#board .bar{height:12px;background:rgba(255,255,255,.12)}
#board .bar i{display:block;height:100%}
#board .v{font-family:Archivo;font-weight:800;font-size:20px;text-align:right}
#foodlink{display:inline-flex;align-items:center;gap:10px;margin-top:18px;background:#ffd54a;color:#1d1d1d;font-weight:700;padding:10px 16px;border-radius:999px;text-decoration:none;font-size:16px}
#foodlink .ic{width:26px;height:26px}#foodlink:empty{display:none}
#jump{display:flex;flex-wrap:wrap;gap:6px 18px;margin-top:16px;font-size:15px}
#jump a{color:#fff;opacity:.85;text-decoration:underline;text-underline-offset:4px;text-decoration-color:rgba(255,255,255,.4)}
#jump a:hover{opacity:1}
html{scroll-padding-top:90px}
.pl{color:inherit;text-decoration:underline dotted;text-underline-offset:3px}
.pl:hover{color:var(--ink);text-decoration-style:solid}
.maplink{font-size:13px;font-weight:600;margin-left:8px;color:var(--fish);text-decoration:none;white-space:nowrap}
@media(max-width:720px){#board{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
<header><div class="wrap">
  <h1 id="h1">本周硬菜在哪儿</h1>
  <div class="sub" id="sub"></div>
  <p id="finding"></p>
  <div id="board"></div>
  <a id="foodlink" href="#food"></a>
  <nav id="jump" aria-label="页面跳转"><a href="#menu">菜单</a><a href="#retail">零售餐厅</a><a href="#food">Free food</a><a href="#rep">学院口碑</a><a href="#grid">按学院看</a></nav>
</div></header>

<style>
#ctl{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line)}
#ctl .wrap{display:flex;flex-wrap:wrap;gap:8px;align-items:center;padding-block:12px}
.chip{border:2px solid var(--line);background:transparent;color:var(--ink);padding:0 16px;display:inline-flex;align-items:center;gap:8px}
.chip .dot{width:10px;height:10px;border-radius:50%}
.chip[aria-pressed=true]{border-color:var(--ink);background:var(--ink);color:var(--bg)}
.sep{width:1px;height:28px;background:var(--line);margin:0 4px}
select{border:2px solid var(--line);background:var(--bg);color:var(--ink);padding:0 14px}
@media(min-width:900px){#ctl{position:sticky}}
@media(max-width:899px){#ctl{position:static}.sep{display:none}}
</style>
<nav id="ctl"><div class="wrap">
  <span id="catbtn"></span>
  <span class="sep"></span>
  <span id="mealbtn"></span>
  <span class="sep"></span>
  <select id="college" aria-label="学院"><option value="">全部学院</option></select>
  <span id="rangebtn"></span>
</div></nav>

<style>
main.wrap{padding-top:36px;padding-bottom:10px}
.day{display:grid;grid-template-columns:150px minmax(0,1fr) minmax(0,1fr);gap:0 24px;border-top:3px solid var(--ink);padding:16px 0 22px}
.day.today{border-top-color:var(--shrimp)}
.day.one{grid-template-columns:150px minmax(0,1fr)}
.dh .d{font-family:Archivo;font-stretch:115%;font-weight:800;font-size:40px;line-height:1}
.dh .w{color:var(--mut);font-size:15px;margin-top:4px}
.day.today .dh .w::after{content:" · 今天";color:var(--shrimp);font-weight:600}
.meal h3{font-size:14px;color:var(--mut);font-weight:600;font-family:"Noto Sans SC";margin-bottom:8px}
.dish{background:var(--card);padding:10px 12px;margin-bottom:8px}
.dish .t{line-height:1.45}
.tag{display:inline-flex;align-items:center;gap:4px;margin-right:8px;vertical-align:-4px;font-size:13px;font-weight:700;white-space:nowrap}
.ic{display:inline-block;width:22px;height:22px;flex:none}.ic svg{width:100%;height:100%;display:block}.ic.big{width:30px;height:30px}.ic.cell{width:30px;height:30px;margin:1px}
.dish b{font-weight:600}
.dish .s{color:var(--mut);font-size:13.5px;margin-top:3px}
.dish .s em{font-style:normal;color:var(--ink)}
.none{color:var(--mut);font-size:14px;padding:10px 0}
.fbr{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin-top:7px}
.vb{min-height:34px;border:1.5px solid var(--line);background:var(--bg);color:var(--ink);border-radius:999px;padding:0 11px;font-size:14px;cursor:pointer}
.vb[aria-pressed=true]{border-color:var(--ink);font-weight:700}
.vb:hover{border-color:var(--mut)}
.lc{font-size:13px;color:var(--mut);flex:1 1 180px}
#sheet{position:fixed;inset:0;background:rgba(0,0,0,.45);display:none;align-items:flex-end;justify-content:center;z-index:50}
#sheet.on{display:flex}
#sheet .box{background:var(--bg);color:var(--ink);width:min(560px,100%);border-radius:16px 16px 0 0;padding:20px 20px 24px;box-shadow:0 -8px 30px rgba(0,0,0,.25)}
@media(min-width:700px){#sheet{align-items:center}#sheet .box{border-radius:16px}}
#sheet h3{font-size:20px;margin:0 0 4px;font-family:"Noto Sans SC"}
#sheet .sub{color:var(--mut);font-size:14px;margin-bottom:14px}
#sheet .lbl{font-size:13px;color:var(--mut);margin:12px 0 6px}
#sheet .row{display:flex;flex-wrap:wrap;gap:8px}
#sheet input[type=text]{width:100%;font:inherit;font-size:16px;padding:10px 12px;border:2px solid var(--line);border-radius:10px;background:var(--bg);color:var(--ink)}
#sheet .act{display:flex;gap:10px;justify-content:flex-end;margin-top:16px}
#sheet .go{background:var(--blue);color:#fff;border:0;padding:0 20px}
#sheet .no{background:transparent;border:2px solid var(--line);color:var(--ink);padding:0 16px}
#toast{position:fixed;left:50%;bottom:24px;transform:translateX(-50%);background:#111;color:#fff;padding:10px 16px;border-radius:999px;font-size:14px;z-index:60;display:none}
#toast.on{display:block}
.closed{display:inline-block;font-weight:700;font-size:13px;letter-spacing:.02em;color:var(--mut);border:1.5px dashed var(--line);padding:6px 12px;border-radius:6px}
.cl{color:var(--mut);font-size:13px;margin-top:2px}.cl b{font-weight:600}
td .cx{font-size:11px;font-weight:700;color:var(--mut);opacity:.75}
@media(max-width:720px){.day{grid-template-columns:minmax(0,1fr)}.dh{display:flex;gap:12px;align-items:baseline;margin-bottom:10px}.meal{margin-bottom:10px}}
</style>
<main class="wrap" id="menu">
  <h2 style="font-size:30px;margin-bottom:18px">逐日 · 午餐 vs 晚餐</h2>
  <div id="days"></div>
</main>

<style>
#retail{padding-top:8px;padding-bottom:20px}
.rgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:14px}
.rcard{background:var(--card);padding:14px 16px}
.rcard h3{font-size:18px;margin:0 0 2px;font-family:"Noto Sans SC"}
.rcard .rs{font-size:13px;color:var(--mut);margin-bottom:8px}
.ri{padding:8px 0;border-top:1px solid var(--line)}
.ri .when{font-size:12.5px;color:var(--mut);margin-top:2px}
.ri .when b{color:var(--ink);font-weight:600}
</style>
<section id="retail" class="wrap">
  <h2 style="font-size:30px;margin-bottom:6px">零售餐厅</h2>
  <p class="legend" id="retsub"></p>
  <div class="rgrid" id="retlist"></div>
</section>

<style>
#food{padding-top:8px;padding-bottom:20px}
#food h2 .ic{width:40px;height:40px;vertical-align:-8px;margin-right:6px}
.fday{display:grid;grid-template-columns:150px minmax(0,1fr);gap:0 24px;border-top:3px solid var(--ink);padding:14px 0 16px}
.fday.today{border-top-color:var(--shrimp)}
.ev{display:grid;grid-template-columns:7.5em minmax(0,1fr);gap:4px 14px;padding:10px 0;border-bottom:1px solid var(--line)}
.ev:last-child{border-bottom:0}
.ev .tm{font-family:Archivo;font-weight:700;font-size:15px}
.ev a{color:var(--ink);font-weight:600;text-decoration-color:var(--line);text-underline-offset:3px}
.ev .w{color:var(--mut);font-size:13.5px}
.ev q{display:block;quotes:none;font-size:14px;margin-top:4px;color:var(--ink);opacity:.85}
.ev mark{background:#ffd54a;color:#1d1d1d;padding:0 3px;border-radius:3px}
.ev .src{font-size:12px;color:var(--mut);margin-left:6px}
.ev .paid{font-size:12px;color:var(--shrimp);font-weight:700;margin-left:6px}
.ev .host{font-size:14px;margin-top:2px}.ev .host b{font-weight:700}
.ev .aud{font-size:13px;color:var(--mut)}
.ev .lim{display:inline-block;font-size:12px;font-weight:700;color:#fff;background:#8e1b2c;padding:1px 8px;border-radius:999px;margin-left:6px;vertical-align:1px}
@media(max-width:720px){.fday{grid-template-columns:minmax(0,1fr)}.fday .dh{display:flex;gap:12px;align-items:baseline;margin-bottom:6px}.ev{grid-template-columns:minmax(0,1fr)}}
</style>
<section id="food" class="wrap">
  <h2 style="font-size:30px;margin-bottom:6px" id="foodh"></h2>
  <p class="legend" id="foodsub"></p>
  <div id="foodlist"></div>
</section>

<style>
#rep{padding-top:8px;padding-bottom:20px}
#rep td.r{font-family:Archivo;font-weight:700}
#rep .bar{display:inline-block;height:8px;border-radius:4px;vertical-align:middle;margin-right:6px}
</style>
<section id="rep" class="wrap">
  <h2 style="font-size:30px;margin-bottom:6px">学院口碑</h2>
  <p class="legend" id="repsub"></p>
  <div class="scroll"><table id="reptbl"></table></div>
</section>
<div id="sheet" role="dialog" aria-modal="true" aria-labelledby="shh"><div class="box">
  <h3 id="shh"></h3><div class="sub" id="shsub"></div>
  <div class="lbl">你的评价</div><div class="row" id="shv"></div>
  <div class="lbl" id="shcl">在哪个学院吃的？</div><div class="row" id="shc"></div>
  <div class="lbl">一句短评（可不填，最多 140 字）</div><input type="text" id="shtxt" maxlength="140" placeholder="比如：很嫩 / 太咸 / 肉有点柴">
  <div class="act"><button class="no" id="shno">取消</button><button class="go" id="shgo">提交</button></div>
</div></div>
<div id="toast" role="status"></div>

<style>
#grid{padding-top:20px;padding-bottom:40px}
table{border-collapse:collapse;width:100%;font-size:14px}
th,td{border-bottom:1px solid var(--line);padding:8px 6px;text-align:left;vertical-align:top}
thead th{font-weight:600;color:var(--mut);font-size:13px;white-space:nowrap}
tbody th{font-weight:600;white-space:nowrap;position:sticky;left:0;background:var(--bg)}
td.dn{border-left:1px solid var(--line)}
.legend{color:var(--mut);font-size:14px;margin:6px 0 14px}
</style>
<section id="grid" class="wrap">
  <h2 style="font-size:30px;margin-bottom:6px">按学院看</h2>
  <p class="legend">每格的小头像是该学院当天这一餐出现的硬菜：鱼、虾、牛头、羊头；灰色问号是待确认。鼠标悬停看菜名，点学院名字打开地图导航。</p>
  <div class="scroll"><table id="tbl"></table></div>
</section>

<style>
footer.wrap{border-top:1px solid var(--line);color:var(--mut);font-size:13.5px;padding-top:18px;padding-bottom:40px}
footer p{margin:4px 0;max-width:900px}
</style>
<footer class="wrap" id="foot"></footer>

<script>
{
const DATA=/*__DATA__*/null;
const $=s=>document.querySelector(s);
const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const CATS=DATA.cats.filter(c=>c.key!=="unknown"||DATA.recs.some(r=>r.cats.includes("unknown")));
const CN=Object.fromEntries(DATA.cats.map(c=>[c.key,c.name]));
const OPEN=DATA.meta.open?new Set(DATA.meta.open):null;
const EVS=DATA.events||[];
const MEAL={lunch:"午餐",dinner:"晚餐",retail:"零售"};
const WD="日一二三四五六";
const short=n=>n.replace(/ College$/,"").replace(/^Charley's Place \(School of Management\)$/,"SOM Charley's");
const clean=n=>n.replace(/^(ESM|FM|BranSay|Bransay)\s+/,"").replace(/\s+\d{1,2}\.\d{1,2}(\.\d{2,4})?$/,"").trim();
const pd=s=>{const [y,m,d]=s.split("-").map(Number);return new Date(y,m-1,d)};
const tday=(()=>{const t=new Date();return `${t.getFullYear()}-${String(t.getMonth()+1).padStart(2,"0")}-${String(t.getDate()).padStart(2,"0")}`})();
const st={cats:new Set(CATS.map(c=>c.key)),meal:"all",college:"",range:"week"};
try{const s=JSON.parse(localStorage.getItem("yale-menu-filter")||"null");if(s){st.cats=new Set(s.cats.filter(k=>CN[k]));st.meal=s.meal||"all";st.college=s.college||"";}}catch(e){}
const save=()=>{try{localStorage.setItem("yale-menu-filter",JSON.stringify({cats:[...st.cats],meal:st.meal,college:st.college}))}catch(e){}};
const col=k=>`var(--${k})`;
const ICON={
fish:`<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M22 16l8-7v14z" fill="#2a6fb0"/><ellipse cx="14" cy="16" rx="11" ry="8" fill="#3d93dd"/><path d="M8 20q6 3 14-1" stroke="#9fd0f5" stroke-width="2" fill="none" stroke-linecap="round"/><path d="M15 10q3 6 0 12" stroke="#2a6fb0" stroke-width="1.6" fill="none"/><circle cx="8.5" cy="14" r="2.6" fill="#fff"/><circle cx="8.2" cy="14" r="1.3" fill="#111"/></svg>`,
shrimp:`<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M23 7q5-5 8-3M23 8q5-1 8 3" stroke="#d9462e" stroke-width="1.3" fill="none" stroke-linecap="round"/><path d="M22 8C13 8 7 13 7 19c0 4 3 6 6 6" stroke="#f47c56" stroke-width="8" fill="none" stroke-linecap="round"/><path d="M14 9.5l1.5 6M10 13l4 4M8 18.5l5 1" stroke="#d9462e" stroke-width="1.4" stroke-linecap="round"/><path d="M12 24l-6 6 1-8z" fill="#d9462e"/><circle cx="21.5" cy="7.5" r="1.7" fill="#111"/></svg>`,
beef:`<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M9 9Q4 5 6 1q1 4 5 6zM23 9q5-4 3-8q-1 4-5 6z" fill="#efe1c0"/><ellipse cx="5" cy="13" rx="4.5" ry="2.4" fill="#7a4a30"/><ellipse cx="27" cy="13" rx="4.5" ry="2.4" fill="#7a4a30"/><rect x="7" y="6" width="18" height="22" rx="9" fill="#8f5b3d"/><path d="M13 6h6l-1 8h-4z" fill="#fff"/><circle cx="12" cy="14" r="1.8" fill="#111"/><circle cx="20" cy="14" r="1.8" fill="#111"/><ellipse cx="16" cy="23" rx="8" ry="5.2" fill="#f3b3a2"/><ellipse cx="13" cy="23" rx="1.3" ry="1.8" fill="#8a3c2e"/><ellipse cx="19" cy="23" rx="1.3" ry="1.8" fill="#8a3c2e"/></svg>`,
lamb:`<svg viewBox="0 0 32 32" aria-hidden="true"><g fill="#f6f0e2" stroke="#d6cbb2" stroke-width="1"><circle cx="9" cy="9" r="5"/><circle cx="16" cy="6.5" r="5"/><circle cx="23" cy="9" r="5"/><circle cx="6.5" cy="15" r="4.5"/><circle cx="25.5" cy="15" r="4.5"/></g><ellipse cx="4.5" cy="17" rx="4" ry="2" fill="#4a3f3a"/><ellipse cx="27.5" cy="17" rx="4" ry="2" fill="#4a3f3a"/><ellipse cx="16" cy="19" rx="7" ry="9" fill="#4a3f3a"/><circle cx="16" cy="9" r="4" fill="#f6f0e2"/><circle cx="13" cy="17" r="1.9" fill="#fff"/><circle cx="19" cy="17" r="1.9" fill="#fff"/><circle cx="13" cy="17.4" r="1" fill="#111"/><circle cx="19" cy="17.4" r="1" fill="#111"/><path d="M14 24q2 1.6 4 0" stroke="#e8b4a8" stroke-width="1.4" fill="none" stroke-linecap="round"/></svg>`,
food:`<svg viewBox="0 0 32 32" aria-hidden="true"><path d="M4 7Q16 1 28 7L16 30z" fill="#f4b942"/><path d="M4 7Q16 1 28 7l-2 3.5Q16 5.5 6 10.5z" fill="#c9792f"/><circle cx="13" cy="13" r="2.4" fill="#d6452f"/><circle cx="19" cy="15" r="2.2" fill="#d6452f"/><circle cx="16" cy="21" r="2" fill="#d6452f"/><circle cx="11.5" cy="17.5" r=".9" fill="#3f7d2c"/><circle cx="20.5" cy="10.5" r=".9" fill="#3f7d2c"/></svg>`,
unknown:`<svg viewBox="0 0 32 32" aria-hidden="true"><circle cx="16" cy="16" r="13" fill="#9aa1aa"/><text x="16" y="22" text-anchor="middle" font-size="17" font-weight="800" fill="#fff" font-family="Arial,sans-serif">?</text></svg>`};
const ic=(k,cls="ic")=>`<span class="${cls}" role="img" aria-label="${esc(CN[k]||(k==="food"?"free food":k))}">${ICON[k]||ICON.unknown}</span>`;


/* header */
const ds=DATA.meta.dates;
const fmt=s=>{const d=pd(s);return `${d.getMonth()+1}月${d.getDate()}日`};
const TMR=ds.find(d=>d>tday)||"";
st.range=ds.includes(tday)?(new Date().getHours()>=20&&TMR?"tomorrow":"today"):"week";
const inRange=d=>st.range==="today"?d===tday:st.range==="tomorrow"?d===TMR:d>=tday||!ds.some(x=>x>=tday);
const real=CATS.filter(c=>c.key!=="unknown");
function renderHeader(){
  const rs=DATA.recs.filter(r=>inRange(r.date));
  const cnt=(k,m)=>rs.filter(r=>r.cats.includes(k)&&r.meal===m).length;
  const max=Math.max(1,...real.flatMap(c=>[cnt(c.key,"lunch"),cnt(c.key,"dinner")]));
  const dayName=st.range==="today"?"今天":st.range==="tomorrow"?"明天":"这几天";
  $("#h1").textContent=`${dayName}硬菜在哪儿`;
  const rangeTxt=st.range==="week"?(ds.length?`${fmt(ds.find(d=>inRange(d))||ds[0])} – ${fmt(ds[ds.length-1])}`:""):fmt(st.range==="today"?tday:TMR)+" 周"+WD[pd(st.range==="today"?tday:TMR).getDay()];
  $("#sub").textContent=ds.length?`${rangeTxt} · ${DATA.meta.schools.length} 个餐厅 · 每小时自动更新（上次 ${DATA.meta.generated.slice(5)}）`:"没有菜单数据";
  $("#board").innerHTML=real.map(c=>`<div class="c"><div class="n">${ic(c.key,"ic big")}${esc(c.name)}</div>${["lunch","dinner"].map(m=>`<div class="row"><span>${MEAL[m]}</span><span class="bar"><i style="width:${cnt(c.key,m)/max*100}%;background:${col(c.key)}"></i></span><span class="v">${cnt(c.key,m)}</span></div>`).join("")}</div>`).join("");
  if(st.range==="week"){
    const parts=real.map(c=>{const l=cnt(c.key,"lunch"),d=cnt(c.key,"dinner");if(!l&&!d)return `没有${c.name}`;if(d>=2*l)return `${c.name}主要在晚餐`;if(l>=2*d)return `${c.name}主要在午餐`;return `${c.name}午晚都有`;});
    $("#finding").textContent=parts.join("，")+"。数字是“学院 × 餐次”出现的次数。";
  }else{
    const seg=["lunch","dinner"].map(m=>{const p=real.map(c=>{const n=new Set(rs.filter(r=>r.meal===m&&r.cats.includes(c.key)).map(r=>r.school_name)).size;return n?`${c.name} ${n} 家`:""}).filter(Boolean);return p.length?`${MEAL[m]}：${p.join("、")}`:`${MEAL[m]}没有硬菜`});
    $("#finding").textContent=rs.length?`${dayName}${seg.join("；")}。下面按学院列出具体菜名。`:`${dayName}食堂没有鱼、虾、牛、羊（或者关门）。可以切到「未来 7 天」看看。`;
  }
}

/* controls */
$("#catbtn").innerHTML=CATS.map(c=>`<button class="chip" data-c="${c.key}" aria-pressed="${st.cats.has(c.key)}">${ic(c.key)}${esc(c.name)}</button>`).join(" ");
$("#mealbtn").innerHTML=[["all","全部"],["lunch","午餐"],["dinner","晚餐"]].map(([k,n])=>`<button class="chip" data-m="${k}" aria-pressed="${st.meal===k}">${n}</button>`).join(" ");
const sel=$("#college");
DATA.meta.schools.forEach(n=>{const o=document.createElement("option");o.value=n;o.textContent=short(n);sel.appendChild(o)});
sel.value=st.college;

const FB=DATA.fb||{},FORM=DATA.form,PL=DATA.meta.places||{};
const mapUrl=n=>{const p=PL[n];if(!p)return "";const q=p.address?`${n.replace(/ · /," ")}, ${p.address}`:(p.lat&&p.lng?`${p.lat},${p.lng}`:"");return q?"https://www.google.com/maps/search/?api=1&query="+encodeURIComponent(q):""};
const place=n=>{const u=mapUrl(n);return u?`<a class="pl" href="${esc(u)}" target="_blank" rel="noopener" title="在地图上打开 ${esc(n)}">${esc(short(n))}</a>`:esc(short(n))};
const clean0=n=>n.replace(/^(ESM|FM|BranSay|Bransay)\s+/,"").replace(/\s+\d{1,2}\.\d{1,2}(\.\d{2,4})?$/,"").trim();
const fkey=(c,dish)=>`${c}|${clean0(dish).toLowerCase()}`;
let DEV="";try{DEV=localStorage.getItem("ym-dev")||"";if(!DEV){DEV=(crypto.randomUUID?crypto.randomUUID():String(Math.random()).slice(2));localStorage.setItem("ym-dev",DEV)}}catch(e){DEV="nostore-"+String(Math.random()).slice(2)}
let MINE={};try{MINE=JSON.parse(localStorage.getItem("ym-votes")||"{}")}catch(e){}
function fbRow(dish,cols,d,m){
  let up=0,down=0,cm=[];const per=[];
  cols.forEach(c=>{const x=FB[fkey(c,dish)];if(x){up+=x.up;down+=x.down;per.push(`${short(c)}：👍${x.up} 👎${x.down}`);x.comments.forEach(k=>cm.push({...k,c2:c}))}});
  const mine=cols.map(c=>MINE[fkey(c,dish)]).find(Boolean);
  const top=cm[0];
  const a=`data-dish="${esc(dish)}" data-cols="${esc(cols.join("||"))}" data-d="${esc(d)}" data-m="${esc(m)}"`;
  return `<div class="fbr" title="${esc(per.join("\n")||"还没有人评价")}"><button class="vb" data-v="up" ${a} aria-pressed="${mine==="up"}">👍 ${up||""}</button><button class="vb" data-v="down" ${a} aria-pressed="${mine==="down"}">👎 ${down||""}</button>${top?`<span class="lc">“${esc(top.c)}” — ${esc(short(top.c2))}</span>`:""}</div>`;
}
let SH=null;
function openSheet(b){
  const cols=b.dataset.cols.split("||");SH={dish:b.dataset.dish,cols,d:b.dataset.d,m:b.dataset.m,v:b.dataset.v,c:cols.length===1?cols[0]:(st.college&&cols.includes(st.college)?st.college:"")};
  $("#shh").textContent=SH.dish;$("#shsub").textContent=`${SH.d} · ${MEAL[SH.m]||""}`;$("#shtxt").value="";
  drawSheet();$("#sheet").classList.add("on");setTimeout(()=>$("#shgo").focus(),30);
}
function drawSheet(){
  $("#shv").innerHTML=[["up","👍 好吃"],["down","👎 踩雷"]].map(([k,n])=>`<button class="chip" data-sv="${k}" aria-pressed="${SH.v===k}">${n}</button>`).join("");
  $("#shcl").hidden=$("#shc").hidden=SH.cols.length<2;
  $("#shc").innerHTML=SH.cols.map(c=>`<button class="chip" data-sc="${esc(c)}" aria-pressed="${SH.c===c}">${esc(short(c))}</button>`).join("");
}
function toast(t){const e=$("#toast");e.textContent=t;e.classList.add("on");clearTimeout(toast.h);toast.h=setTimeout(()=>e.classList.remove("on"),3200)}
async function submitSheet(){
  if(!SH.c){toast("先选一下是在哪个学院吃的");return}
  const p=new URLSearchParams();const F=FORM.fields;
  p.set(F.college,SH.c);p.set(F.dish,SH.dish);p.set(F.date,SH.d);p.set(F.meal,SH.m);p.set(F.rating,SH.v);p.set(F.comment,$("#shtxt").value.trim().slice(0,140));p.set(F.device,DEV);
  $("#shgo").disabled=true;
  try{await fetch(FORM.post,{method:"POST",mode:"no-cors",body:p});
    MINE[fkey(SH.c,SH.dish)]=SH.v;try{localStorage.setItem("ym-votes",JSON.stringify(MINE))}catch(e){}
    $("#sheet").classList.remove("on");toast("谢谢！评价会在 1 小时内计入");render();
  }catch(e){toast("提交失败，检查一下网络再试")}
  $("#shgo").disabled=false;
}
function renderRetail(){
  const R=(DATA.retail||[]);
  $("#retsub").textContent="Schwarzman Center（Commons / Ivy / Elm / The Well）和 Steep Café 的菜单大多每天一样，所以单独列出：「每天都有」是这段时间每个开门日都供应的，其余标出具体哪几天。Café Med、Café Law、McNay 等没有在线菜单（官网写的是到店看），暂时收录不了。";
  if(!R.length){$("#retlist").innerHTML=`<p class="none">这一版没有读取零售餐厅（只在网站自动更新时读取）。</p>`;return}
  const days=new Set(ds.filter(inRange));
  const fmtd=d=>{const x=pd(d);return `${x.getMonth()+1}/${x.getDate()} 周${WD[x.getDay()]}`};
  $("#retlist").innerHTML=R.map(o=>{
    const od=o.open_dates.filter(d=>days.has(d));
    const its=o.items.map(it=>({...it,dd:it.dates.filter(d=>days.has(d))})).filter(it=>it.dd.length&&it.cats.some(k=>st.cats.has(k)));
    const status=od.length?`开门 ${od.length} 天：${od.map(fmtd).join("、")}`:"";
    return `<div class="rcard"><h3>${esc(o.outlet)}${mapUrl(o.outlet)?`<a class="maplink" href="${esc(mapUrl(o.outlet))}" target="_blank" rel="noopener">📍 地图</a>`:""}</h3><div class="rs">${od.length?esc(status):'<span class="closed">Closed · 这段时间不开</span>'}</div>${od.length?(its.length?its.map(it=>`<div class="ri"${it.ing?` title="${esc("主要配料："+it.ing)}"`:""}><div>${it.cats.map(k=>`<span class="tag" style="color:${col(k)}">${ic(k)}${esc(CN[k])}</span>`).join("")}<b>${esc(it.dish)}</b></div><div class="when">${(()=>{const miss=od.filter(d=>!it.dd.includes(d));return !miss.length?"<b>每天都有</b>":(miss.length<=2&&it.dd.length>miss.length)?`<b>基本每天都有</b>（${miss.map(fmtd).map(esc).join("、")} 没有）`:"只在 "+it.dd.map(d=>`<b>${esc(fmtd(d))}</b>`).join("、")})()}</div>${fbRow(it.dish,[o.outlet],it.dd[0],"retail")}</div>`).join(""):'<p class="none">没有符合筛选的硬菜</p>'):""}</div>`;
  }).join("");
}

function renderRep(){
  const rows=DATA.fbcol||[];const cats=[...DATA.cats.filter(c=>c.key!=="unknown").map(c=>c.key),"other"];
  const nm=k=>k==="other"?"其他":CN[k];
  if(!rows.length){$("#repsub").textContent="还没有评价。在上面的菜单里点 👍 或 👎，积累多了这里会显示每个学院做各类菜的好评率。";$("#reptbl").innerHTML="";return}
  $("#repsub").textContent="按大家的 👍/👎 统计：每格是好评率和评价数（同一台设备对同一道菜只算最后一次）。";
  const cols=[...new Set(rows.map(r=>r.college))].sort();
  const get=(c,k)=>rows.find(r=>r.college===c&&r.cat===k);
  $("#reptbl").innerHTML=`<thead><tr><th>学院</th>${cats.map(k=>`<th>${k==="other"?"其他":ic(k)+" "+esc(nm(k))}</th>`).join("")}</tr></thead><tbody>`+cols.map(c=>`<tr><th>${esc(short(c))}</th>${cats.map(k=>{const x=get(c,k);if(!x)return "<td></td>";const n=x.up+x.down,p=Math.round(x.up/n*100);return `<td class="r"><span class="bar" style="width:${Math.max(4,p*.5)}px;background:${p>=60?"#2e8b57":p>=40?"#c9a227":"#c0392b"}"></span>${p}% <span style="color:var(--mut);font-weight:400">(${n})</span></td>`}).join("")}</tr>`).join("")+"</tbody>";
}

function vis(r){return r.cats.some(k=>st.cats.has(k))&&(st.meal==="all"||r.meal===st.meal)&&(!st.college||r.school_name===st.college)&&inRange(r.date)}

function render(){
  document.querySelectorAll("[data-c]").forEach(b=>b.setAttribute("aria-pressed",st.cats.has(b.dataset.c)));
  document.querySelectorAll("[data-m]").forEach(b=>b.setAttribute("aria-pressed",st.meal===b.dataset.m));
  $("#rangebtn").innerHTML=[["today",`今天 ${pd(tday).getMonth()+1}/${pd(tday).getDate()}`],["tomorrow",TMR?`明天 ${pd(TMR).getMonth()+1}/${pd(TMR).getDate()}`:""],["week","未来 7 天"]].filter(([k,n])=>n&&(k==="week"||ds.includes(k==="today"?tday:TMR))).map(([k,n])=>`<button class="chip" data-r="${k}" aria-pressed="${st.range===k}">${n}</button>`).join(" ");
  renderHeader();
  const recs=DATA.recs.filter(vis);
  const meals=st.meal==="all"?["lunch","dinner"]:[st.meal];
  const days=ds.filter(inRange);
  $("#days").innerHTML=days.map(d=>{
    const dt=pd(d);
    const cols=meals.map(m=>{
      const g=new Map();
      recs.filter(r=>r.date===d&&r.meal===m).forEach(r=>{const k=clean(r.dish);if(!g.has(k))g.set(k,{cats:r.cats,s:new Set(),src:r.src,ing:r.ing});g.get(k).s.add(r.school_name)});
      const items=[...g.entries()].sort((a,b)=>b[1].s.size-a[1].s.size);
      const ms=(DATA.meta.meal_schools&&DATA.meta.meal_schools[m]||DATA.meta.schools).filter(s=>!st.college||s===st.college);
      const shut=OPEN?ms.filter(s=>!OPEN.has(`${d}|${m}|${s}`)):[];
      if(OPEN&&ms.length&&shut.length===ms.length)return `<div class="meal"><h3>${MEAL[m]}</h3><span class="closed">${st.college?"Closed":"Closed · 全部关门"}</span></div>`;
      const shutHtml=shut.length?`<div class="cl"><b>Closed：</b>${shut.map(s=>esc(short(s))).join(" · ")}</div>`:"";
      return `<div class="meal"><h3>${MEAL[m]}</h3>${shutHtml}${items.length?items.map(([n,v])=>`<div class="dish"${v.ing?` title="${esc("主要配料："+v.ing)}"`:""}><div class="t">${v.cats.map(k=>`<span class="tag" style="color:${col(k)}">${ic(k)}${esc(CN[k])}</span>`).join("")}<b>${esc(n)}</b></div><div class="s">${v.s.size===DATA.meta.schools.length?"<em>全部学院</em>":[...v.s].sort().map(place).join(" · ")}${v.src==="ingredients"?" · 按配料识别":""}</div>${fbRow(n,[...v.s],d,m)}</div>`).join(""):`<div class="none">—</div>`}</div>`;
    }).join("");
    return `<div class="day${d===tday?" today":""}${meals.length<2?" one":""}"><div class="dh"><div class="d">${dt.getMonth()+1}/${dt.getDate()}</div><div class="w">周${WD[dt.getDay()]}</div></div>${cols}</div>`;
  }).join("")||`<p class="none">没有符合条件的菜。</p>`;

  /* grid */
  const schools=st.college?[st.college]:DATA.meta.schools;
  const head=`<thead><tr><th>学院</th>${days.map(d=>meals.map((m,i)=>`<th class="${i?"":"dn"}">${pd(d).getMonth()+1}/${pd(d).getDate()} ${MEAL[m][0]}</th>`).join("")).join("")}</tr></thead>`;
  const body=schools.map(s=>`<tr><th>${place(s)}</th>${days.map(d=>meals.map((m,i)=>{const rs=recs.filter(r=>r.school_name===s&&r.date===d&&r.meal===m);const off=OPEN&&!OPEN.has(`${d}|${m}|${s}`);if(off)return `<td class="${i?"":"dn"}"><span class="cx">${(DATA.meta.meal_schools&&DATA.meta.meal_schools[m]&&!DATA.meta.meal_schools[m].includes(s))?"":"Closed"}</span></td>`;const ks=[...new Set(rs.flatMap(r=>r.cats))].filter(k=>st.cats.has(k));return `<td class="${i?"":"dn"}" title="${esc(rs.map(r=>clean(r.dish)).join("\n"))}">${ks.map(k=>ic(k,"ic cell")).join("")}</td>`}).join("")).join("")}</tr>`).join("");
  $("#tbl").innerHTML=head+"<tbody>"+body+"</tbody>";
  renderRetail();
  renderFood();
  renderRep();
  save();
}

function renderFood(){
  const evs=EVS.filter(e=>st.range==="week"||inRange(e.date));
  $("#foodh").innerHTML=`${ICON.food.replace("<svg",'<svg class="ic"')}Free food 雷达`;
  $("#foodh svg").style.cssText="width:40px;height:40px;vertical-align:-8px;margin-right:6px";
  if(!DATA.meta.events_ok&&!EVS.length){$("#foodsub").textContent="这一版没有读取活动日历（只在网站自动更新时读取）。";$("#foodlist").innerHTML="";$("#foodlink").textContent="";return}
  $("#foodsub").textContent="从 Yale 官方活动日历和 YaleConnect 里找出介绍中写了提供食物的活动（free food、pizza、refreshments、lunch provided 等）。每条都标了主办组织和面向人群；红色「可能限定人群」表示主办方或介绍里提到只面向特定群体（如某个院系、性别或身份），去之前先确认自己符不符合。黄色是写到食物的原文。";
  $("#foodlink").innerHTML=evs.length?`${ic("food")}${st.range==="today"?"今天":st.range==="tomorrow"?"明天":"未来 7 天"}有 ${evs.length} 场活动有吃的 ↓`:"";
  const days=[...new Set(evs.map(e=>e.date))].sort();
  const hl=(s,w)=>{const i=s.toLowerCase().indexOf(w.toLowerCase());return i<0?esc(s):esc(s.slice(0,i))+"<mark>"+esc(s.slice(i,i+w.length))+"</mark>"+esc(s.slice(i+w.length))};
  $("#foodlist").innerHTML=days.length?days.map(d=>{const dt=pd(d);return `<div class="fday${d===tday?" today":""}"><div class="dh"><div class="d">${dt.getMonth()+1}/${dt.getDate()}</div><div class="w">周${WD[dt.getDay()]}</div></div><div>${evs.filter(e=>e.date===d).map(e=>`<div class="ev"><div class="tm">${esc(e.start)}${e.end?"–"+esc(e.end):""}</div><div>${e.url&&/^https?:\/\//.test(e.url)?`<a href="${esc(e.url)}">${esc(e.title)}</a>`:`<b>${esc(e.title)}</b>`}<span class="src">${esc(e.src)}</span>${e.paid?`<span class="paid">可能收费</span>`:""}<div class="host">主办：<b>${esc(e.host||"未注明")}</b>${e.limited?`<span class="lim">可能限定人群</span>`:""}</div>${e.audience?`<div class="aud">面向：${esc(e.audience)}</div>`:""}<div class="w">${esc(e.where||"地点见活动页")}</div><q>${hl(e.snippet,e.word)}</q></div></div>`).join("")}</div></div>`}).join(""):`<p class="none">${st.range==="today"?"今天":st.range==="tomorrow"?"明天":"未来 7 天"}的活动介绍里没找到提供食物的说明${st.range==="week"?"。假期期间活动会少很多":"，可以切到「未来 7 天」看看"}。</p>`;
}

document.addEventListener("click",e=>{
  const vb=e.target.closest(".vb");if(vb){openSheet(vb);return}
  const sv=e.target.closest("[data-sv]");if(sv){SH.v=sv.dataset.sv;drawSheet();return}
  const sc=e.target.closest("[data-sc]");if(sc){SH.c=sc.dataset.sc;drawSheet();return}
  if(e.target.id==="shno"||e.target.id==="sheet"){$("#sheet").classList.remove("on");return}
  if(e.target.id==="shgo"){submitSheet();return}
  const c=e.target.closest("[data-c]"),m=e.target.closest("[data-m]");
  if(c){const k=c.dataset.c;if(st.cats.has(k)&&st.cats.size>1)st.cats.delete(k);else st.cats.add(k);render()}
  if(m){st.meal=m.dataset.m;render()}
  const rb=e.target.closest("[data-r]");if(rb){st.range=rb.dataset.r;render()}
});
sel.addEventListener("change",()=>{st.college=sel.value;render()});
addEventListener("keydown",e=>{if(e.key==="Escape")$("#sheet").classList.remove("on")});

$("#foot").innerHTML=`<p>数据来自 Yale Hospitality 的 Nutrislice 菜单接口，生成于 ${esc(DATA.meta.generated)}${DATA.meta.source==="offline"?"（本页只用了每餐的主菜摘要，没有读配料）":""}。</p><p>判断方法：先看菜名里的关键词（salmon、shrimp、beef、lamb 等），菜名看不出来时再看排在最前面的两种配料；名字带 vegan、meatless、plant-spired、Impossible、Gardein 之类的素食替代品不算${DATA.meta.include_all?"":"；每天都有的常设菜（比如汉堡档口）默认不算"}。“待确认”是名字看不出用什么肉的菜（如 Shepherd's Pie、汉堡），用脚本实时抓取时会按配料自动归类。</p><p>“Closed”表示食堂系统里这一餐没有菜单，通常是关门（假期、周末），也可能是菜单还没发布。</p><p>食堂可能临时换菜，以现场为准。</p>`;

render();
addEventListener("claude:export",e=>e.detail.setRows("#tbl",DATA.recs.filter(vis).map(r=>({日期:r.date,餐次:MEAL[r.meal],学院:short(r.school_name),菜:clean(r.dish),类别:r.cats.map(k=>CN[k]).join("/")}))));
}
</script>
</body>
</html>
'''

if __name__ == "__main__":
    main()
