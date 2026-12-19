"""Daily build: fetch official public data, update state/, write dist/data/.
Run: python -m pipeline.build [--backfill]"""
import os, sys, json, math, re, html, datetime as dt, hashlib
from pipeline.fetch import get, post, jget, csvget, num, roc2iso
from pipeline import classify as C

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST = os.path.join(ROOT, "state")
OUT = os.path.join(ROOT, "dist", "data")
os.makedirs(ST, exist_ok=True)
os.makedirs(os.path.join(OUT, "d"), exist_ok=True)
NSHARD = 16
NEW_DAYS = 60
TWSE_ETF_REF = "https://www.twse.com.tw/zh/ETFortune/etfInfo/0050"

ISSUERS = ["富蘭克林華美", "中國信託", "華南永昌", "第一金", "大華銀", "元大", "國泰", "富邦", "群益", "復華", "永豐", "統一",
           "凱基", "野村", "台新", "兆豐", "新光", "街口", "摩根", "聯博", "安聯", "貝萊德", "施羅德", "玉山", "合庫", "國票",
           "宏利", "柏瑞", "瀚亞", "保德信", "路博邁", "中租", "日盛", "元大", "鋒裕匯理", "景順", "台中銀", "中信", "PGIM", "uni"]
ISSUER_ALIAS = {"中國信託": "中信", "PGIM": "保德信"}


def load(name, default):
    p = os.path.join(ST, name)
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return default


def save(name, obj):
    with open(os.path.join(ST, name), "w") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def put_series(series, code, row, keep=800):
    """row[0] is ISO date; replace same date, keep sorted."""
    s = series.setdefault(code, [])
    s[:] = [r for r in s if r[0] != row[0]]
    s.append(row)
    s.sort(key=lambda r: r[0])
    del s[:-keep]


def issuer_of(fullname, prod_issuer):
    src = (prod_issuer or "") + "|" + (fullname or "")
    for k in ISSUERS:
        if src.startswith(k) or (prod_issuer and prod_issuer.startswith(k)):
            return ISSUER_ALIAS.get(k, k)
    for k in ISSUERS:
        if (fullname or "").startswith(k):
            return ISSUER_ALIAS.get(k, k)
    if prod_issuer:
        return re.sub(r"(證券投資信託|投信|股份有限公司|期貨信託).*$", "", prod_issuer) or prod_issuer
    return (fullname or "")[:2]


def clean(x):
    x = html.unescape((x or "").strip())
    return re.sub(r"[(（]原名[:：].*?[)）]", "", x).strip()


def prev_weekday(iso, px):
    """trading day before iso: from our price series if we have it, else the previous weekday"""
    ds = [r[0] for r in px if r[0] < iso]
    if ds:
        return ds[-1]
    d = dt.date.fromisoformat(iso) - dt.timedelta(days=1)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d.isoformat()


def nav_chart(c, days, nav, gap=1.5, timeout=60, tries=3):
    end = dt.date.today()
    start = end - dt.timedelta(days=days)
    r = post("https://www.twse.com.tw/zh/ETFortune/ajaxEtfInfoChart",
             {"id": c, "startDate": f"{start:%Y/%m/%d}", "endDate": f"{end:%Y/%m/%d}", "type": "fundPric"},
             gap=gap, tries=tries, timeout=timeout, referer=TWSE_ETF_REF)
    if r is None:
        return False
    try:
        j = r.json()
    except Exception:
        return False
    pm = {x["date"]: x["count"] for x in j.get("atmps", [])}
    n = 0
    for x in j.get("netPrice", []):
        if x.get("count") is not None:
            put_series(nav, c, [x["date"].replace("/", "-"), x["count"], pm.get(x["date"])])
            n += 1
    return n > 0


# ---------------- sources ----------------

def src_basic():
    L = jget("https://openapi.twse.com.tw/v1/opendata/t187ap47_L") or []
    O = csvget("https://mopsfin.twse.com.tw/opendata/t187ap47_O.csv")
    out = {}
    for mkt, rows in (("上市", L), ("上櫃", O)):
        for r in rows:
            c = (r.get("基金代號") or "").strip()
            if not c:
                continue
            out[c] = {
                "market": mkt, "name": clean(r.get("基金簡稱")), "full": clean(r.get("基金中文名稱")),
                "ftype": (r.get("基金類型") or "").strip(), "index": (r.get("標的指數/追蹤指數名稱") or "").strip(),
                "foreign": (r.get("是否包含國外成分股") or "").strip() == "是",
                "est": roc2iso(r.get("成立日期")), "listed": roc2iso(r.get("上市日期")),
                "manager": (r.get("基金經理人") or "").strip(),
                "unitsBasic": num(r.get("發行單位數/轉換數")),
            }
    return out


def src_quotes():
    q = {}
    day = None
    for r in jget("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL") or []:
        d = roc2iso(r.get("Date"))
        day = max(day or d, d)
        q[r["Code"].strip()] = {"d": d, "close": num(r.get("ClosingPrice")), "vol": num(r.get("TradeVolume")),
                                "chg": num(r.get("Change")), "mkt": "上市"}
    for r in jget("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes") or []:
        c = (r.get("SecuritiesCompanyCode") or "").strip()
        d = roc2iso(r.get("Date"))
        q[c] = {"d": d, "close": num(r.get("Close")), "vol": num(r.get("TradingShares")),
                "chg": num(r.get("Change")), "mkt": "上櫃"}
    # The open-data feeds above can lag a day behind. When the exchanges' own daily
    # close pages already have today's (Taipei) session, use those instead.
    now = (dt.datetime.utcnow() + dt.timedelta(hours=8)).date()
    for back in range(5):            # newest session first, back to the feed's own day
        t = now - dt.timedelta(days=back)
        if (day or "") >= t.isoformat():
            break
        if t.weekday() >= 5:
            continue
        n = _today_twse(t, q)
        if n:
            n += _today_tpex(t, q)
            day = t.isoformat()
            print("newer quotes from exchange pages:", n, "codes for", day)
            break
    return q, day


def _sign(s):
    s = re.sub(r"<[^>]+>", "", str(s or "")).strip()
    return -1 if "-" in s else (1 if "+" in s else 0)


def _today_twse(t, q):
    try:
        j = jget(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={t:%Y%m%d}&type=ALLBUT0999&response=json", gap=3)
    except Exception as e:
        print("MI_INDEX fail", e); return 0
    if not j or j.get("stat") != "OK":
        return 0
    n = 0
    for tb in j.get("tables", []):
        if "每日收盤行情" not in (tb.get("title") or "") or not tb.get("data"):
            continue
        f = tb["fields"]
        try:
            ic, iv, ip, isg, idf = f.index("證券代號"), f.index("成交股數"), f.index("收盤價"), f.index("漲跌(+/-)"), f.index("漲跌價差")
        except ValueError:
            return 0
        for r in tb["data"]:
            p = num(r[ip])
            if p is None:
                continue
            d = num(r[idf])
            q[r[ic].strip()] = {"d": t.isoformat(), "close": p, "vol": num(r[iv]),
                                "chg": (d * _sign(r[isg])) if d is not None else None, "mkt": "上市"}
            n += 1
    return n


def _today_tpex(t, q):
    try:
        j = jget(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={t:%Y/%m/%d}&type=AL&response=json", gap=3)
    except Exception as e:
        print("tpex otc fail", e); return 0
    if not j:
        return 0
    n = 0
    for tb in j.get("tables", []):
        for r in tb.get("data") or []:
            p = num(r[2])
            if p is None:
                continue
            q[r[0].strip()] = {"d": t.isoformat(), "close": p, "vol": num(r[7]), "chg": num(r[3]), "mkt": "上櫃"}
            n += 1
    return n


def src_allnav():
    j = jget("https://mis.twse.com.tw/stock/data/all_etf.txt") or {}
    out = {}
    for blk in j.get("a1", []):
        for m in blk.get("msgArray") or []:
            out[m["a"].strip()] = {"units": num(m.get("c")), "nav": num(m.get("h")), "est": num(m.get("f")),
                                   "prem": num(m.get("g")), "price": num(m.get("e")), "date": roc2iso(m.get("i")),
                                   "k": str(m.get("k") or ""), "fullname": m.get("b") or "", "ref": blk.get("refURL") or ""}
    return out


def src_products():
    r = post("https://www.twse.com.tw/zh/ETFortune/ajaxProductsResult", "", referer="https://www.twse.com.tw/zh/ETFortune/products")
    out = {}
    try:
        for x in r.json().get("data", []):
            out[x["stockNo"]] = {"aum": num(x.get("totalAv")), "holders": num(x.get("holders")), "issuer": x.get("issuer"),
                                 "index": x.get("indexName")}
    except Exception as e:
        print("products fail", e)
    return out


def src_insti_today(day, insti, codes):
    ymd = day.replace("-", "")
    j = jget(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={ymd}&selectType=0099P&response=json", gap=3)
    parse_t86(j, day, insti, codes)
    rows = jget("https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading") or []
    for r in rows:
        c = (r.get("SecuritiesCompanyCode") or "").strip()
        if c not in codes:
            continue
        d = roc2iso(r.get("Date"))
        # find fields by name fragment (TPEx keys are inconsistent)
        def pick(key):
            for k, v in r.items():
                if k.replace(" ", "").lower() == key:
                    return num(v)
            return None
        f = pick("foreigninvestorsincludemainlandareainvestors(foreigndealersexcluded)-difference")
        t = pick("securitiesinvestmenttrustcompanies-difference")
        dl = pick("dealers-difference")
        tot = pick("totaldifference")
        if f is None and t is None:
            continue
        put_series(insti, c, [d, f or 0, t or 0, dl or 0, tot if tot is not None else (f or 0) + (t or 0) + (dl or 0)], keep=250)


def parse_t86(j, day, insti, codes):
    if not j or j.get("stat") != "OK":
        return 0
    fields = j.get("fields", [])
    def idx(frag):
        for i, f in enumerate(fields):
            if f.strip() == frag:
                return i
        for i, f in enumerate(fields):
            if f.startswith(frag):
                return i
        return None
    i_f = idx("外陸資買賣超股數(不含外資自營商)")
    i_t = idx("投信買賣超股數")
    i_d = idx("自營商買賣超股數")
    i_tot = idx("三大法人買賣超股數")
    n = 0
    for row in j.get("data", []):
        c = row[0].strip()
        if c not in codes:
            continue
        g = lambda i: num(row[i]) if i is not None and i < len(row) else None
        put_series(insti, c, [day, g(i_f) or 0, g(i_t) or 0, g(i_d) or 0, g(i_tot) or 0], keep=250)
        n += 1
    return n


def parse_tpex_insti_hist(j, day, insti, codes):
    if not j:
        return 0
    n = 0
    for t in j.get("tables", []):
        for row in t.get("data", []):
            c = row[0].strip()
            if c not in codes:
                continue
            # columns: 外資(不含自營) 3, 外資自營 3, 外資合計 3, 投信 3, 自營(自行) 3, 自營(避險) 3, 自營合計 3, 三大法人合計 1
            g = lambda i: num(row[i]) if i < len(row) else None
            f, tr, dl, tot = g(4), g(13), g(22), g(len(row) - 1)
            put_series(insti, c, [day, f or 0, tr or 0, dl or 0, tot or 0], keep=250)
            n += 1
    return n


def src_divs(divs, codes, years_back=1):
    today = dt.date.today()
    for y in range(today.year - years_back, today.year + 1):
        j = jget(f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={y}0101&endDate={y}1231&response=json", gap=3)
        if not j or j.get("stat") != "OK":
            continue
        f = j.get("fields", [])
        i_d = f.index("資料日期") if "資料日期" in f else 0
        i_c = f.index("股票代號") if "股票代號" in f else 1
        i_v = next((i for i, x in enumerate(f) if "權值+息值" in x or x == "權值+息值"), 5)
        i_k = next((i for i, x in enumerate(f) if "權/息" in x), 6)
        for row in j.get("data", []):
            c = row[i_c].strip()
            if c not in codes or "息" not in row[i_k]:
                continue
            add_div(divs, c, roc2iso(row[i_d]), num(row[i_v]))
    for y in range(today.year - years_back, today.year + 1):
        j = jget(f"https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate={y}/01/01&endDate={y}/12/31&response=json", gap=3)
        for t in (j or {}).get("tables", []):
            f = t.get("fields") or []
            i_v = f.index("息值") if "息值" in f else 6
            i_k = f.index("權/息") if "權/息" in f else 8
            for row in t.get("data", []):
                c = row[1].strip()
                if c in codes and "息" in row[i_k]:
                    add_div(divs, c, roc2iso(row[0]), num(row[i_v]))
    for r in jget("https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL") or []:
        c = (r.get("Code") or "").strip()
        if c in codes and "息" in (r.get("Exdividend") or ""):
            add_div(divs, c, roc2iso(r.get("Date")), num(r.get("CashDividend")))
    for r in jget("https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost") or []:
        c = (r.get("SecuritiesCompanyCode") or "").strip()
        if c in codes and "息" in (r.get("ExRrightsExDividend") or ""):
            add_div(divs, c, roc2iso(r.get("ExRrightsExDividendDate")), num(r.get("CashDividend")))
    for r in jget("https://www.tpex.org.tw/openapi/v1/tpex_exright_daily") or []:
        c = (r.get("SecuritiesCompanyCode") or "").strip()
        if c in codes:
            v = num(r.get("CashDividend")) or num(r.get("CashDivdend"))
            if v:
                add_div(divs, c, roc2iso(r.get("Date")), v)


def add_div(divs, c, d, v):
    if not d or not v:
        return
    s = divs.setdefault(c, [])
    s[:] = [x for x in s if x[0] != d]
    s.append([d, round(v, 6)])
    s.sort()


def src_tdcc(tdcc, codes):
    rows = csvget("https://opendata.tdcc.com.tw/getOD.ashx?id=1-5", gap=2)
    by = {}
    for r in rows:
        c = (r.get("證券代號") or "").strip()
        if c not in codes:
            continue
        lvl = int(num(r.get("持股分級")) or 0)
        by.setdefault(c, {})[lvl] = (num(r.get("人數")) or 0, num(r.get("股數")) or 0, num(r.get("占集保庫存數比例%")) or 0)
        by[c]["_d"] = r.get("資料日期")
    for c, t in by.items():
        d = t.pop("_d")
        d = f"{d[:4]}-{d[4:6]}-{d[6:8]}"
        total_people = sum(v[0] for k, v in t.items() if 1 <= k <= 15)
        p400 = sum(t.get(k, (0, 0, 0))[0] for k in (12, 13, 14, 15))
        r400 = sum(t.get(k, (0, 0, 0))[2] for k in (12, 13, 14, 15))
        p1000 = t.get(15, (0, 0, 0))[0]
        r1000 = t.get(15, (0, 0, 0))[2]
        small = sum(t.get(k, (0, 0, 0))[2] for k in range(1, 4))   # tiers 1-3 = up to 10張
        put_series(tdcc, c, [d, int(total_people), int(p400), round(r400, 2), int(p1000), round(r1000, 2), round(small, 2)], keep=110)


def src_yearend(state, codesL, codesO):
    """closing price on the last trading day of each past year (for 整年殖利率)"""
    ye = state["meta"].setdefault("yearend", {})
    this = dt.date.today().year
    for y in range(this - 6, this):
        if str(y) in ye.get("_done", []):
            continue
        got = False
        for day in range(31, 22, -1):
            d = dt.date(y, 12, day)
            if d.weekday() >= 5:
                continue
            j = jget(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=0099P&response=json", gap=3)
            rows = []
            if j and j.get("stat") == "OK":
                for t in j.get("tables", []):
                    if "ETF" in (t.get("title") or "") and t.get("data"):
                        f = t["fields"]
                        rows += [(r[f.index("證券代號")].strip(), num(r[f.index("收盤價")])) for r in t["data"]]
            j2 = jget(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d:%Y/%m/%d}&type=EW&response=json", gap=3)
            for t in (j2 or {}).get("tables", []):
                rows += [(r[0].strip(), num(r[2])) for r in t.get("data", [])]
            rows = [(c, v) for c, v in rows if v and (c in codesL or c in codesO)]
            if rows:
                for c, v in rows:
                    ye.setdefault(c, {})[str(y)] = v
                got = True
                break
        if got:
            ye.setdefault("_done", []).append(str(y))


# ---------------- backfill ----------------

def trading_days_back(n):
    d = dt.date.today()
    out = []
    while len(out) < n:
        d -= dt.timedelta(days=1)
        if d.weekday() < 5:
            out.append(d)
    return out


def backfill(state, codes, codesL, codesO, budget_min=300):
    import time
    t0 = time.time()
    prices, insti, nav = state["prices"], state["insti"], state["nav"]
    done = state["meta"].setdefault("bf_done", {})
    days = trading_days_back(275)
    for d in days:
        if time.time() - t0 > budget_min * 60:
            print("backfill budget reached"); break
        iso = d.isoformat()
        if not done.get("px:" + iso):
            j = jget(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=0099P&response=json", gap=3)
            okL = False
            if j and j.get("stat") == "OK":
                for t in j.get("tables", []):
                    if "ETF" in (t.get("title") or "") and t.get("data"):
                        f = t["fields"]
                        ic, iv, ip = f.index("證券代號"), f.index("成交股數"), f.index("收盤價")
                        for row in t["data"]:
                            c = row[ic].strip()
                            if c in codesL and num(row[ip]) is not None:
                                put_series(prices, c, [iso, num(row[ip]), num(row[iv]) or 0])
                        okL = True
            j2 = jget(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d:%Y/%m/%d}&type=EW&response=json", gap=3)
            okO = False
            if j2:
                for t in j2.get("tables", []):
                    for row in t.get("data", []):
                        c = row[0].strip()
                        if c in codesO and num(row[2]) is not None:
                            put_series(prices, c, [iso, num(row[2]), num(row[7]) or 0]); okO = True
            if okL or okO or (j and j.get("stat") != "OK"):
                done["px:" + iso] = 1
        if len([k for k in done if k.startswith("in:")]) < 80 and not done.get("in:" + iso):
            j = jget(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={d:%Y%m%d}&selectType=0099P&response=json", gap=3)
            parse_t86(j, iso, insti, codesL)
            j2 = jget(f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=EW&date={d:%Y/%m/%d}&response=json", gap=3)
            parse_tpex_insti_hist(j2, iso, insti, codesO)
            done["in:" + iso] = 1
    # NAV history for listed ETFs from TWSE e添富 chart (1 year)
    for c in sorted(codesL):
        if time.time() - t0 > budget_min * 60:
            break
        if not done.get("nav:" + c) and nav_chart(c, 370, nav):
            done["nav:" + c] = 1
    save_state(state)


# ---------------- metrics ----------------

def pct(a, b):
    if a is None or b in (None, 0):
        return None
    return round((a / b - 1) * 100, 2)


def price_on_or_before(series, iso):
    best = None
    for r in series:
        if r[0] <= iso:
            best = r
        else:
            break
    return best[1] if best else None


def metrics(e, px, navs, dv, today, ye=None):
    m = {}
    last = px[-1] if px else None
    close = e.get("close") or (last[1] if last else None)
    m["close"] = close
    tod = dt.date.fromisoformat(today)
    for key, days in (("r1m", 30), ("r3m", 91), ("r1y", 365)):
        base = price_on_or_before(px, (tod - dt.timedelta(days=days)).isoformat())
        first = px[0][0] if px else None
        m[key] = pct(close, base) if base and first and first <= (tod - dt.timedelta(days=days - 3)).isoformat() else None
    v20 = [r[2] for r in px[-20:] if r[2] is not None]
    m["vol20"] = round(sum(v20) / len(v20) / 1000) if v20 else None   # 張
    rets = [math.log(px[i][1] / px[i - 1][1]) for i in range(max(1, len(px) - 250), len(px)) if px[i][1] and px[i - 1][1]]
    m["sigma"] = round(statistics_std(rets) * math.sqrt(250) * 100, 1) if len(rets) >= 60 else None
    yr_ago = (tod - dt.timedelta(days=365)).isoformat()
    last12 = [x for x in dv if yr_ago < x[0] <= today]
    m["div12"] = round(sum(x[1] for x in last12), 4) if last12 else 0.0
    m["dl"] = [[x[0], round(x[1], 4)] for x in sorted(last12)]
    m["yld"] = round(m["div12"] / close * 100, 2) if close and last12 else (0.0 if close else None)
    n = len(last12)
    name = e["name"] + e["full"]
    if "月配" in name or n >= 10:
        m["freq"] = "月配"
    elif "雙月" in name or 5 <= n <= 7:
        m["freq"] = "雙月配"
    elif "季配" in name or 3 <= n <= 4:
        m["freq"] = "季配"
    elif n == 2:
        m["freq"] = "半年配"
    elif n == 1:
        m["freq"] = "年配"
    else:
        m["freq"] = "不配息" if not dv and e.get("listed") and e["listed"] < yr_ago else "近一年未配息"
    # annual yield by calendar year: dividends in year / year-end close (current year: latest close)
    years = {}
    for d, v in dv:
        years.setdefault(d[:4], 0.0)
        years[d[:4]] += v
    ann = []
    for y in sorted(years):
        pe = ((ye or {}).get(y) or price_on_or_before(px, f"{y}-12-31")) if y < today[:4] else close
        ann.append([y, round(years[y], 4), round(years[y] / pe * 100, 2) if pe else None])
    m["annual"] = ann
    return m


def statistics_std(xs):
    if len(xs) < 2:
        return 0.0
    mu = sum(xs) / len(xs)
    return math.sqrt(sum((x - mu) ** 2 for x in xs) / (len(xs) - 1))


# ---------------- main ----------------

def load_state():
    return {"prices": load("prices.json", {}), "nav": load("nav.json", {}), "insti": load("insti.json", {}),
            "divs": load("divs.json", {}), "tdcc": load("tdcc.json", {}), "seen": load("seen.json", {}),
            "meta": load("meta.json", {})}


def save_state(s):
    for k in ("prices", "nav", "insti", "divs", "tdcc", "seen", "meta"):
        save(k + ".json", s[k])


def main():
    do_backfill = "--backfill" in sys.argv
    state = load_state()
    basic = src_basic()
    quotes, day = src_quotes()
    allnav = src_allnav()
    prods = src_products()
    if not day:
        print("no quotes; abort"); sys.exit(1)
    # universe: fund-basic ETFs that are quoted on their market today (delisted ones drop out)
    etfs = {}
    for c, b in basic.items():
        q = quotes.get(c)
        if q and q["mkt"] == b["market"]:
            etfs[c] = dict(b, code=c, close=q["close"], chg=q["chg"], volToday=q["vol"], qdate=q["d"])
    codes = set(etfs)
    codesL = {c for c in codes if etfs[c]["market"] == "上市"}
    codesO = codes - codesL
    print("universe", len(codes), "listed", len(codesL), "otc", len(codesO), "day", day)
    seen = state["seen"]
    for c in codes:
        s = seen.setdefault(c, {"first": day})
        s["last"] = day
        s.pop("gone", None)
    for c, s in seen.items():
        if c not in codes and "gone" not in s:
            s["gone"] = day
    # daily appends
    for c, e in etfs.items():
        if e["close"] is not None and e["qdate"]:
            put_series(state["prices"], c, [e["qdate"], e["close"], e["volToday"] or 0])
        a = allnav.get(c)
        if a and a["nav"] is not None and a["date"]:
            # all_etf 'h' is the previous trading day's official NAV, for listed and OTC ETFs alike.
            # Listed ETFs get same-day NAV from TWSE below; a stored TWSE value is never overwritten.
            nd = prev_weekday(a["date"], state["prices"].get(c, []))
            if e["market"] == "上市" and any(r[0] == nd for r in state["nav"].get(c, [])):
                continue
            px_prev = price_on_or_before(state["prices"].get(c, []), nd)
            prem = round((px_prev / a["nav"] - 1) * 100, 2) if px_prev and a["nav"] and px_prev != e["close"] else None
            put_series(state["nav"], c, [nd, a["nav"], prem])
    # same-day NAV: ask TWSE one ETF at a time, only for listed ETFs that don't have it yet
    need = [c for c in sorted(codesL) if not any(r[0] == day for r in state["nav"].get(c, []))]
    print("listed NAV: per-ETF fetch for", len(need), "of", len(codesL), "missing", day)
    for c in need:
        nav_chart(c, 12, state["nav"], gap=1.0, timeout=20, tries=2)
    src_insti_today(day, state["insti"], codes)
    src_divs(state["divs"], codes, years_back=6 if do_backfill or not state["meta"].get("div_bf2") else 0)
    state["meta"]["div_bf2"] = 1
    src_tdcc(state["tdcc"], codes)
    src_yearend(state, codesL, codesO)
    if do_backfill:
        backfill(state, codes, codesL, codesO)
    save_state(state)
    write_dist(etfs, allnav, prods, state, day)
    try:
        from pipeline import stocks
        stocks.run(quotes, day, do_backfill="--stocks-backfill" in sys.argv)
    except Exception:
        import traceback
        traceback.print_exc()
        print("stock update failed; ETF data was still written")


def write_dist(etfs, allnav, prods, state, day):
    today = day
    out = []
    shards = {i: {} for i in range(NSHARD)}
    for c, e in sorted(etfs.items()):
        a = allnav.get(c, {})
        p = prods.get(c, {})
        e["navType"] = a.get("k")
        full_wo_issuer = re.sub(r"^.*傘型證券投資信託基金之", "", e["full"])
        full_wo_issuer = re.sub(r"^(中國信託|中信|兆豐|國泰|富邦|元大|群益|復華|台新|凱基|永豐|野村|統一|第一金|富蘭克林華美|大華銀|貝萊德|聯博|玉山|摩根|安聯|街口|華南永昌|聯邦|施羅德|新光|合庫|國票|宏利|保德信|路博邁|中租|鋒裕匯理|景順|台中銀)", "", full_wo_issuer)
        e["_text"] = (e["name"] + " " + full_wo_issuer + " " + (e["index"] if e["index"] not in ("不適用",) else "") + " " + (p.get("index") or "")).lower()
        st = C.structural(e)
        e["_struct"] = st
        th = C.themes(e)
        px = state["prices"].get(c, [])
        nv = state["nav"].get(c, [])
        dv = state["divs"].get(c, [])
        m = metrics(e, px, nv, dv, today, state["meta"].get("yearend", {}).get(c))
        units = a.get("units") or e.get("unitsBasic")
        navv = nv[-1][1] if nv else a.get("nav")
        aum = round(units * navv / 1e8, 2) if units and navv else p.get("aum")
        listed = e.get("listed") or state["seen"].get(c, {}).get("first")
        age = None
        if e.get("est") or listed:
            age = round((dt.date.fromisoformat(today) - dt.date.fromisoformat(e.get("est") or listed)).days / 365.25, 1)
        is_new = bool(listed) and (dt.date.fromisoformat(today) - dt.date.fromisoformat(listed)).days <= NEW_DAYS
        row = {
            "c": c, "n": e["name"], "m": e["market"], "f": e["full"], "t": e["ftype"],
            "ix": e["index"] if e["index"] not in ("不適用", "") else (p.get("index") or ""),
            "is": issuer_of(e["full"], p.get("issuer")), "mg": e["manager"], "es": e.get("est"), "ls": listed,
            "p": m["close"], "ch": e.get("chg"), "nav": navv, "nd": nv[-1][0] if nv else None,
            "pr": nv[-1][2] if nv and nv[-1][0] == e.get("qdate") and nv[-1][2] is not None else None,
            "en": a.get("est"), "ep": a.get("prem"),
            "aum": aum, "ho": p.get("holders"), "v20": m["vol20"], "r1m": m["r1m"], "r3m": m["r3m"], "r1y": m["r1y"],
            "sg": m["sigma"], "d12": m["div12"], "y": m["yld"], "fq": m["freq"], "dl": m["dl"], "ay": [a[2] for a in m["annual"][-4:] if a[2] is not None], "ag": age, "new": is_new,
            "s": st, "th": th,
        }
        out.append(row)
        sh = sum(ord(ch) for ch in c) % NSHARD   # same formula in index.html
        shards[sh][c] = {
            "px": [[r[0], r[1], r[2]] for r in px[-260:]],
            "nav": [[r[0], r[1], r[2]] for r in nv[-260:]],
            "in": state["insti"].get(c, [])[-250:],
            "dv": dv, "an": m["annual"],
            "td": state["tdcc"].get(c, [])[-52:],
        }
    meta = {
        "updated": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d %H:%M"),
        "day": day, "count": len(out), "shards": NSHARD,
        "coverage": {
            "nav_hist_days_min": min((len(state["nav"].get(r["c"], [])) for r in out), default=0),
            "otc_nav_note": "上櫃 ETF 淨值歷史從開始每日抓取後累積",
        },
        "gone": sorted([c for c, s in state["seen"].items() if s.get("gone")]),
    }
    with open(os.path.join(OUT, "etfs.json"), "w") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "meta.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    for i, d in shards.items():
        with open(os.path.join(OUT, "d", f"{i:02d}.json"), "w") as f:
            json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    print("wrote", len(out), "etfs")


if __name__ == "__main__":
    main()
