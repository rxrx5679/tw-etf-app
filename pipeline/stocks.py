"""Listed (上市) and OTC (上櫃) common stocks: daily official data, history, metrics, signals.
Called from pipeline.build after the ETF part. State is columnar (one shared date axis) to stay small.
Units: volumes and institutional net buys in 張 (1,000 shares), prices in NT$."""
import os, json, math, bisect, time, datetime as dt
from pipeline.fetch import jget, csvget, num, roc2iso

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST = os.path.join(ROOT, "state")
OUT = os.path.join(ROOT, "dist", "data")
NSH = 64            # stock shards: data/s/00..63.json (same formula in index.html)
KEEP_PX = 260
KEEP_IN = 250
NEW_DAYS = 60
SIG_H = [21, 63]
SIG_RECENT = 5

IND = {"01": "水泥工業", "02": "食品工業", "03": "塑膠工業", "04": "紡織纖維", "05": "電機機械", "06": "電器電纜",
       "08": "玻璃陶瓷", "09": "造紙工業", "10": "鋼鐵工業", "11": "橡膠工業", "12": "汽車工業", "14": "建材營造",
       "15": "航運業", "16": "觀光餐旅", "17": "金融保險", "18": "貿易百貨", "19": "綜合", "20": "其他",
       "21": "化學工業", "22": "生技醫療", "23": "油電燃氣", "24": "半導體", "25": "電腦及週邊設備", "26": "光電",
       "27": "通信網路", "28": "電子零組件", "29": "電子通路", "30": "資訊服務", "31": "其他電子", "32": "文化創意",
       "33": "農業科技", "34": "電子商務", "35": "綠能環保", "36": "數位雲端", "37": "運動休閒", "38": "居家生活",
       "80": "管理股票", "91": "存託憑證"}


def lot(v):
    return None if v is None else int(round(v / 1000))


def ld(name, default):
    p = os.path.join(ST, name)
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return default


def sv(name, obj):
    with open(os.path.join(ST, name), "w") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def wr(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


# ---------- columnar store: {"D": [dates], field: {code: [v aligned to D]}} ----------

def col_new(fields):
    return {"D": [], **{f: {} for f in fields}}


def col_put(store, fields, date, vals, keep):
    """vals: {field: {code: v}}; inserts the date column if missing, then trims to `keep` latest dates"""
    D = store["D"]
    if date in D:
        i = D.index(date)
    else:
        i = bisect.bisect(D, date)
        D.insert(i, date)
        for f in fields:
            for a in store[f].values():
                a.insert(i, None)
    for f, m in vals.items():
        S = store[f]
        for c, v in m.items():
            a = S.get(c)
            if a is None:
                a = S[c] = [None] * len(D)
            a[i] = v
    extra = len(D) - keep
    if extra > 0:
        del D[:extra]
        for f in fields:
            for c in list(store[f]):
                a = store[f][c]
                del a[:extra]
                if all(v is None for v in a):
                    del store[f][c]


# ---------- sources ----------

def src_basic():
    out = {}
    for r in jget("https://openapi.twse.com.tw/v1/opendata/t187ap03_L") or []:
        c = (r.get("公司代號") or "").strip()
        if c:
            out[c] = {"m": "上市", "n": (r.get("公司簡稱") or "").strip(), "f": (r.get("公司名稱") or "").strip(),
                      "ic": (r.get("產業別") or "").strip(), "ls": roc2iso(r.get("上市日期")),
                      "sh": num(r.get("已發行普通股數或TDR原股發行股數"))}
    for r in csvget("https://mopsfin.twse.com.tw/opendata/t187ap03_O.csv"):
        c = (r.get("公司代號") or "").strip()
        if c:
            out[c] = {"m": "上櫃", "n": (r.get("公司簡稱") or "").strip(), "f": (r.get("公司名稱") or "").strip(),
                      "ic": (r.get("產業別") or "").strip(), "ls": roc2iso(r.get("上櫃日期")),
                      "sh": num(r.get("已發行普通股數或TDR原股發行股數"))}
    return out


def insti_twse(d):
    """T86 all securities for one day -> {code: (foreign, trust, dealer, total)} in 張"""
    j = jget(f"https://www.twse.com.tw/rwd/zh/fund/T86?date={d:%Y%m%d}&selectType=ALLBUT0999&response=json", gap=3)
    if not j or j.get("stat") != "OK":
        return None
    f = [x.strip() for x in j.get("fields", [])]
    def ix(name):
        return f.index(name) if name in f else None
    i_f, i_t, i_d, i_a = ix("外陸資買賣超股數(不含外資自營商)"), ix("投信買賣超股數"), ix("自營商買賣超股數"), ix("三大法人買賣超股數")
    out = {}
    for r in j.get("data", []):
        g = lambda i: num(r[i]) if i is not None and i < len(r) else None
        out[r[0].strip()] = (lot(g(i_f) or 0), lot(g(i_t) or 0), lot(g(i_d) or 0), lot(g(i_a) or 0))
    return out


def insti_tpex(d):
    j = jget(f"https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade?type=Daily&sect=AL&date={d:%Y/%m/%d}&response=json", gap=3)
    if not j:
        return None
    out = {}
    for t in j.get("tables", []):
        for r in t.get("data") or []:
            g = lambda i: num(r[i]) if i < len(r) else None
            out[r[0].strip()] = (lot(g(4) or 0), lot(g(13) or 0), lot(g(22) or 0), lot(g(len(r) - 1) or 0))
    return out or None


def quotes_twse(d):
    j = jget(f"https://www.twse.com.tw/rwd/zh/afterTrading/MI_INDEX?date={d:%Y%m%d}&type=ALLBUT0999&response=json", gap=3)
    if not j:
        return None, None
    if j.get("stat") != "OK":
        return {}, j.get("stat")      # holiday / no data
    out = {}
    for t in j.get("tables", []):
        if "每日收盤行情" in (t.get("title") or "") and t.get("data"):
            f = t["fields"]
            ic, iv, ip = f.index("證券代號"), f.index("成交股數"), f.index("收盤價")
            for r in t["data"]:
                p = num(r[ip])
                if p is not None:
                    out[r[ic].strip()] = (p, lot(num(r[iv]) or 0))
    return out, "OK"


def quotes_tpex(d):
    j = jget(f"https://www.tpex.org.tw/www/zh-tw/afterTrading/otc?date={d:%Y/%m/%d}&type=AL&response=json", gap=3)
    if not j:
        return None
    out = {}
    for t in j.get("tables", []):
        for r in t.get("data") or []:
            p = num(r[2])
            if p is not None:
                out[r[0].strip()] = (p, lot(num(r[7]) or 0))
    return out


def src_divs(divs, codes, years):
    """divs: {code: [[exdate, cash or None, adjustment]]}; adjustment = 權值+息值 (for total return)"""
    def put(c, d, cash, adj, force=False):
        if not d or c not in codes:
            return
        s = divs.setdefault(c, [])
        old = next((x for x in s if x[0] == d), None)
        if old:
            if cash is not None and (old[1] is None or force):
                old[1] = round(cash, 6)
            if adj and not old[2]:
                old[2] = round(adj, 6)
            return
        if not (cash or adj):
            return
        s.append([d, None if cash is None else round(cash, 6), round(adj or cash or 0, 6)])
        s.sort(key=lambda x: x[0])
    today = dt.date.today()
    for y in years:
        j = jget(f"https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate={y}0101&endDate={y}1231&response=json", gap=3)
        if j and j.get("stat") == "OK":
            f = j["fields"]
            i_v = next((i for i, x in enumerate(f) if "權值+息值" in x), 5)
            i_k = next((i for i, x in enumerate(f) if "權/息" in x), 6)
            for r in j.get("data", []):
                k = r[i_k].strip()
                if "息" not in k and "權" not in k:
                    continue
                v = num(r[i_v])
                put(r[1].strip(), roc2iso(r[0]), v if k == "息" else (0.0 if k == "權" else None), v)
        j = jget(f"https://www.tpex.org.tw/www/zh-tw/bulletin/exDailyQ?startDate={y}/01/01&endDate={y}/12/31&response=json", gap=3)
        for t in (j or {}).get("tables", []):
            f = t.get("fields") or []
            i_t = f.index("權值+息值") if "權值+息值" in f else 7
            i_c = f.index("現金股利") if "現金股利" in f else None
            i_x = f.index("息值") if "息值" in f else 6
            for r in t.get("data", []):
                cash = num(r[i_c]) if i_c is not None else num(r[i_x])
                put(r[1].strip(), roc2iso(r[0]), cash if cash is not None else 0.0, num(r[i_t]))
    # upcoming ex-dates carry the cash amount separately (fills cash for 權息 going forward)
    for r in jget("https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL") or []:
        c = (r.get("Code") or "").strip()
        cash = num(r.get("CashDividend"))
        if cash:
            put(c, roc2iso(r.get("Date")), cash, None, force=True)
    for r in jget("https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost") or []:
        cash = num(r.get("CashDividend"))
        if cash:
            put((r.get("SecuritiesCompanyCode") or "").strip(), roc2iso(r.get("ExRrightsExDividendDate")), cash, None, force=True)
    # this year's 權息 rows on TWSE whose cash part is still unknown: the board's declared cash dividend (t187ap45_L)
    unknown = {c for c, s in divs.items() for x in s if x[1] is None and x[0][:4] == str(today.year)}
    if unknown:
        decl = {}
        for r in jget("https://openapi.twse.com.tw/v1/opendata/t187ap45_L") or []:
            c = (r.get("公司代號") or "").strip()
            if c not in unknown or (r.get("股利所屬年(季)度") or "").strip() != "年度":
                continue
            cash = sum(num(r.get(k)) or 0 for k in r if k.startswith("股東配發-") and "現金" in k and "元/股" in k)
            yr = int(num(r.get("股利年度")) or 0) + 1911
            decl[c] = (yr, cash)
        for c in unknown:
            if c in decl and decl[c][0] == today.year - 1:
                for x in divs[c]:
                    if x[1] is None and x[0][:4] == str(today.year):
                        x[1] = round(decl[c][1], 6)


def src_tdcc(td, codes):
    rows = csvget("https://opendata.tdcc.com.tw/getOD.ashx?id=1-5", gap=2)
    by = {}
    for r in rows:
        c = (r.get("證券代號") or "").strip()
        if c not in codes:
            continue
        lvl = int(num(r.get("持股分級")) or 0)
        by.setdefault(c, {})[lvl] = (num(r.get("人數")) or 0, num(r.get("占集保庫存數比例%")) or 0)
        by[c]["_d"] = r.get("資料日期")
    for c, t in by.items():
        d = t.pop("_d")
        d = f"{d[:4]}-{d[4:6]}-{d[6:8]}"
        g = lambda k, i: t.get(k, (0, 0))[i]
        row = [d, int(sum(g(k, 0) for k in range(1, 16))), int(sum(g(k, 0) for k in (12, 13, 14, 15))),
               round(sum(g(k, 1) for k in (12, 13, 14, 15)), 2), int(g(15, 0)), round(g(15, 1), 2),
               round(sum(g(k, 1) for k in range(1, 4)), 2)]
        s = td.setdefault(c, [])
        s[:] = [x for x in s if x[0] != d] + [row]
        s.sort(key=lambda x: x[0])
        del s[:-60]


def src_ratios():
    out = {}
    for r in jget("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL") or []:
        out[(r.get("Code") or "").strip()] = (num(r.get("PEratio")), num(r.get("PBratio")))
    for r in jget("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis") or []:
        out[(r.get("SecuritiesCompanyCode") or "").strip()] = (num(r.get("PriceEarningRatio")), num(r.get("PriceBookRatio")))
    return out


def src_yearend(meta, codes):
    ye = meta.setdefault("yearend", {})
    done = ye.setdefault("_done", [])
    this = dt.date.today().year
    for y in range(this - 6, this):
        if str(y) in done:
            continue
        for day in range(31, 22, -1):
            d = dt.date(y, 12, day)
            if d.weekday() >= 5:
                continue
            L, stat = quotes_twse(d)
            O = quotes_tpex(d) or {}
            rows = {**(L or {}), **O}
            rows = {c: v[0] for c, v in rows.items() if c in codes}
            if len(rows) > 200:
                for c, p in rows.items():
                    ye.setdefault(c, {})[str(y)] = p
                done.append(str(y))
                break


# ---------- backfill ----------

def backfill(px, ins, meta, codesL, codesO, budget_min):
    t0 = time.time()
    done = meta.setdefault("bf", {})
    d = dt.date.today()
    days = []
    while len(days) < KEEP_PX + 5:
        d -= dt.timedelta(days=1)
        if d.weekday() < 5:
            days.append(d)
    for n, d in enumerate(days):
        if time.time() - t0 > budget_min * 60:
            print("stock backfill budget reached"); break
        iso = d.isoformat()
        if not done.get("px:" + iso):
            L, stat = quotes_twse(d)
            O = quotes_tpex(d)
            if L is not None and O is not None:
                if L or O:
                    P = {c: v[0] for c, v in {**L, **O}.items() if c in codesL or c in codesO}
                    V = {c: v[1] for c, v in {**L, **O}.items() if c in codesL or c in codesO}
                    if len(P) > 200:
                        col_put(px, ("P", "V"), iso, {"P": P, "V": V}, KEEP_PX)
                done["px:" + iso] = 1
        if n < KEEP_IN and not done.get("in:" + iso):
            a, b = insti_twse(d), insti_tpex(d)
            if a is not None or b is not None:
                m = {c: v for c, v in {**(b or {}), **(a or {})}.items() if c in codesL or c in codesO}
                if len(m) > 200:
                    col_put(ins, ("F", "T", "L", "A"), iso, {k: {c: v[i] for c, v in m.items()} for i, k in enumerate("FTLA")}, KEEP_IN)
                done["in:" + iso] = 1
    print("stock backfill: px days", len(px["D"]), "insti days", len(ins["D"]))


# ---------- metrics ----------

def std(xs):
    if len(xs) < 2:
        return 0.0
    mu = sum(xs) / len(xs)
    return math.sqrt(sum((x - mu) ** 2 for x in xs) / (len(xs) - 1))


def series(px, c):
    """[(date, close, vol)] for one code, skipping empty days"""
    P, V = px["P"].get(c), px["V"].get(c)
    if not P:
        return []
    return [(d, P[i], (V[i] if V else None)) for i, d in enumerate(px["D"]) if P[i] is not None]


def adj_returns(s, adj):
    """daily total returns: (close + 權值+息值 on ex-date) / previous close - 1; |r| >= 30% treated as a data break"""
    out = []
    for i in range(1, len(s)):
        p0, p1 = s[i - 1][1], s[i][1]
        r = (p1 + adj.get(s[i][0], 0)) / p0 - 1 if p0 and p1 else None
        out.append(None if r is None or abs(r) >= 0.3 else r)
    return out


def metrics(b, s, dv, today, ye):
    m = {}
    close = s[-1][1] if s else None
    tod = dt.date.fromisoformat(today)
    adj = {}
    for d, cash, a in dv:
        adj[d] = adj.get(d, 0) + (a or 0)
    rets = adj_returns(s, adj)
    def at(days):
        t = (tod - dt.timedelta(days=days)).isoformat()
        if not s or s[0][0] > (tod - dt.timedelta(days=days - 3)).isoformat():
            return None
        return max((i for i, x in enumerate(s) if x[0] <= t), default=None)
    for key, days in (("r1m", 30), ("r3m", 91), ("r1y", 365)):
        k = at(days)
        m[key] = round((close / s[k][1] - 1) * 100, 2) if k is not None and s[k][1] else None
    k = at(365)
    if k is not None:
        g = 1.0
        for r in rets[k:]:
            g *= 1 + (r or 0)
        m["tr"] = round((g - 1) * 100, 2)
    else:
        m["tr"] = None
    v20 = [x[2] for x in s[-20:] if x[2] is not None]
    m["v20"] = round(sum(v20) / len(v20)) if v20 else None
    lr = [math.log(1 + r) for r in rets[-250:] if r is not None]
    m["sg"] = round(std(lr) * math.sqrt(250) * 100, 1) if len(lr) >= 60 else None
    yr_ago = (tod - dt.timedelta(days=365)).isoformat()
    l12 = [x for x in dv if yr_ago < x[0] <= today and (x[1] is None or x[1] > 0)]
    m["dl"] = [[x[0], round(x[1], 4)] for x in l12 if x[1]]
    m["d12"] = round(sum(x[1] for x in l12 if x[1]), 4)
    m["yx"] = 1 if any(x[1] is None for x in l12) else 0      # some cash amounts unknown (含配股)
    m["y"] = round(m["d12"] / close * 100, 2) if close else None
    n = len(l12)
    m["fq"] = "月配" if n >= 10 else "季配" if 3 <= n <= 5 else "半年配" if n == 2 else "年配" if n == 1 else "近一年未配息"
    years = {}
    for d, cash, a in dv:
        if cash:
            years[d[:4]] = years.get(d[:4], 0) + cash
    ann = []
    for y in sorted(years):
        pe = (ye or {}).get(y) if y < today[:4] else close
        if pe is None and y < today[:4]:
            pe = next((x[1] for x in reversed(s) if x[0] <= f"{y}-12-31"), None)
        ann.append([y, round(years[y], 4), round(years[y] / pe * 100, 2) if pe else None])
    m["an"] = ann
    m["ay"] = [a[2] for a in ann[-4:] if a[2] is not None]
    m["rets"] = rets
    return m


# ---------- signals (same rules as the ETF list in index.html, minus 轉為折價) ----------

def signals(per_code, in_store, td, Dpx):
    """per_code: {code: (series s, adj dict)}; returns stats, good, list"""
    base = [dict() for _ in SIG_H]
    per = {}
    in_days, td_weeks = len(in_store["D"]), 0
    for c, (s, adj, row) in per_code.items():
        n = len(s)
        if n < 30:
            continue
        dates = [x[0] for x in s]
        pi = {d: i for i, d in enumerate(dates)}
        cl = [x[1] for x in s]
        vol = [x[2] or 0 for x in s]
        tri = [1.0] * n
        for i in range(1, n):
            r = (cl[i] + adj.get(dates[i], 0)) / cl[i - 1] - 1 if cl[i - 1] and cl[i] else 0
            if abs(r) >= 0.3:
                r = 0
            tri[i] = tri[i - 1] * (1 + r)
        fwd = []
        for hi, hz in enumerate(SIG_H):
            f = [None] * n
            for i in range(n - hz):
                f[i] = tri[i + hz] / tri[i] - 1
                b = base[hi].setdefault(dates[i], [0.0, 0])
                b[0] += f[i]; b[1] += 1
            fwd.append(f)
        csum = [0.0]
        for v in vol:
            csum.append(csum[-1] + v)
        avgV = lambda i: (csum[i] - csum[max(0, i - 20)]) / (i - max(0, i - 20)) if i > 0 else 0
        ev, last = {}, {}
        def add(k, i):
            if i < 0 or (k in last and i - last[k] < SIG_RECENT):
                return
            last[k] = i
            ev.setdefault(k, []).append(i)
        F, T = in_store["F"].get(c), in_store["T"].get(c)
        ins = [(d, F[j] if F else None, T[j] if T else None) for j, d in enumerate(in_store["D"]) if d in pi]
        for k, col in (("fb", 1), ("tb", 2)):
            run = 0
            for j in range(len(ins)):
                run = run + 1 if (ins[j][col] or 0) > 0 else 0
                if run >= 3:
                    i = pi[ins[j][0]]
                    sm = ins[j][col] + ins[j - 1][col] + ins[j - 2][col]
                    if sm >= 0.2 * avgV(i):
                        add(k, i)
        s60 = 0.0
        for i in range(n):
            s60 += cl[i]
            if i >= 60:
                s60 -= cl[i - 60]
            if i >= 20 and avgV(i) > 0 and vol[i] >= 2.5 * avgV(i) and cl[i] > cl[i - 1]:
                add("vs", i)
            if i >= 60:
                ma, pm = s60 / 60, (s60 - cl[i] + cl[i - 60]) / 60
                if cl[i] > ma and cl[i - 1] <= pm:
                    add("ma", i)
                if cl[i] > max(cl[i - 60:i]):
                    add("hi", i)
        t = td.get(c, [])
        td_weeks = max(td_weeks, len(t))
        for j in range(1, len(t)):
            if t[j][3] - t[j - 1][3] >= 0.3:
                k = max([i for i, d in enumerate(dates) if d <= t[j][0]] or [-1])
                add("bh", k)
        per[c] = (row, ev, dates, fwd, n)
    bm = [{d: v[0] / v[1] for d, v in b.items()} for b in base]
    keys = ["fb", "tb", "vs", "ma", "hi", "bh"]
    stats = {}
    for k in keys:
        out = []
        for hi in range(len(SIG_H)):
            xs, byD, sr, hit = [], {}, 0.0, 0
            for c, (row, ev, dates, fwd, n) in per.items():
                for i in ev.get(k, []):
                    r = fwd[hi][i]
                    if r is None:
                        continue
                    x = r - bm[hi][dates[i]]
                    xs.append(x); sr += r; hit += x > 0
                    byD.setdefault(dates[i], []).append(x)
            if not xs:
                out.append({"n": 0}); continue
            dm = [sum(a) / len(a) for a in byD.values()]
            nd = len(dm); mu = sum(dm) / nd
            sd = math.sqrt(sum((v - mu) ** 2 for v in dm) / (nd - 1)) if nd > 1 else 0
            out.append({"n": len(xs), "nd": nd, "r": round(sr / len(xs) * 100, 2), "ex": round(sum(xs) / len(xs) * 100, 2),
                        "hit": round(hit / len(xs) * 100, 1), "t": round(mu / sd * math.sqrt(nd), 2) if sd > 0 else 0})
        stats[k] = out
    good = [k for k in keys if stats[k][0].get("n", 0) >= 30 and stats[k][0].get("nd", 0) >= 5 and stats[k][0]["ex"] > 0 and stats[k][0]["hit"] > 50]
    lst = []
    for c, (row, ev, dates, fwd, n) in per.items():
        hits = []
        for k, ii in ev.items():
            i = ii[-1]
            if i >= n - SIG_RECENT:
                hits.append([k, dates[i]])
        if hits:
            hits.sort(key=lambda h: h[1], reverse=True)
            lst.append([c, hits, sum(1 for h in hits if h[0] in good), row.get("mc") or 0])
    lst.sort(key=lambda x: (-x[2], -len(x[1]), -x[3]))
    return {"stats": stats, "good": good, "list": [x[:3] for x in lst], "inDays": in_days, "tdWeeks": td_weeks, "uni": len(per)}


# ---------- main entry ----------

def run(quotes, day, do_backfill=False, budget_min=150):
    meta = ld("s_meta.json", {})
    px = ld("s_px.json", col_new(("P", "V")))
    ins = ld("s_in.json", col_new(("F", "T", "L", "A")))
    divs = ld("s_divs.json", {})
    td = ld("s_td.json", {})
    seen = ld("s_seen.json", {})
    basic = src_basic()
    stk = {}
    for c, b in basic.items():
        q = quotes.get(c)
        if q and q["mkt"] == b["m"]:
            p = q["close"]
            if p is None:   # no trade today: keep the last close we have
                P = px["P"].get(c) or []
                p = next((v for v in reversed(P) if v is not None), None)
            if p is not None:
                stk[c] = dict(b, c=c, p=p, ch=q["chg"] if q["close"] is not None else 0, vol=q["vol"], qd=q["d"], traded=q["close"] is not None)
    codes = set(stk)
    codesL = {c for c in codes if stk[c]["m"] == "上市"}
    codesO = codes - codesL
    print("stocks", len(codes), "listed", len(codesL), "otc", len(codesO))
    if len(codes) < 1000:
        print("too few stocks quoted; skip stock update"); return
    for c in codes:
        s = seen.setdefault(c, {"first": day}); s["last"] = day; s.pop("gone", None)
    for c, s in seen.items():
        if c not in codes and "gone" not in s:
            s["gone"] = day
    qd = max(stk[c]["qd"] for c in codes)
    today_codes = [c for c in codes if stk[c]["qd"] == qd and stk[c]["traded"]]
    col_put(px, ("P", "V"), qd, {"P": {c: stk[c]["p"] for c in today_codes},
                                  "V": {c: lot(stk[c]["vol"] or 0) for c in today_codes}}, KEEP_PX)
    d = dt.date.fromisoformat(qd)
    a, b = insti_twse(d), insti_tpex(d)
    m = {c: v for c, v in {**(b or {}), **(a or {})}.items() if c in codes}
    if len(m) > 200:
        col_put(ins, ("F", "T", "L", "A"), qd, {k: {c: v[i] for c, v in m.items()} for i, k in enumerate("FTLA")}, KEEP_IN)
    this = dt.date.today().year
    yrs = range(this - 6, this + 1) if not meta.get("div_bf") else range(this, this + 1)
    src_divs(divs, codes, yrs)
    meta["div_bf"] = 1
    src_tdcc(td, codes)
    src_yearend(meta, codes)
    ratios = src_ratios()
    if do_backfill:
        backfill(px, ins, meta, codesL, codesO, budget_min)
    sv("s_meta.json", meta); sv("s_px.json", px); sv("s_in.json", ins); sv("s_divs.json", divs); sv("s_td.json", td); sv("s_seen.json", seen)
    write_dist(stk, px, ins, divs, td, meta, seen, ratios, day)


def write_dist(stk, px, ins, divs, td, meta, seen, ratios, day):
    today = day
    rows, shards, per_code = [], [dict() for _ in range(NSH)], {}
    Dpx, Din = px["D"], ins["D"]
    ret_D = Dpx[-251:]
    RET = {}
    for c in sorted(stk):
        b = stk[c]
        s = series(px, c)
        dv = divs.get(c, [])
        mt = metrics(b, s, dv, today, meta.get("yearend", {}).get(c))
        ls = b.get("ls") or seen.get(c, {}).get("first")
        ag = round((dt.date.fromisoformat(today) - dt.date.fromisoformat(ls)).days / 365.25, 1) if ls else None
        mc = round(b["sh"] * b["p"] / 1e8, 1) if b.get("sh") and b.get("p") else None
        F, T = ins["F"].get(c) or [], ins["T"].get(c) or []
        pe, pb = ratios.get(c, (None, None))
        row = {"c": c, "n": b["n"], "m": b["m"], "ind": IND.get(b["ic"], "其他"),
               "p": b["p"], "ch": b["ch"], "r1m": mt["r1m"], "r3m": mt["r3m"], "r1y": mt["r1y"], "tr": mt["tr"],
               "sg": mt["sg"], "v20": mt["v20"], "d12": mt["d12"], "y": mt["y"], "fq": mt["fq"], "dl": mt["dl"],
               "ay": mt["ay"], "ag": ag, "mc": mc, "pe": pe if pe else None, "pb": pb,
               "f5": sum(v or 0 for v in F[-5:]), "t5": sum(v or 0 for v in T[-5:]),
               "new": bool(ls) and (dt.date.fromisoformat(today) - dt.date.fromisoformat(ls)).days <= NEW_DAYS}
        if mt["yx"]:
            row["yx"] = 1
        # candidates for the lump-sum planner: a year of history, liquid, not a managed stock or a depositary receipt
        nret = sum(1 for r in mt["rets"][-250:] if r is not None)
        if (ag or 0) >= 1 and (mt["v20"] or 0) >= 300 and (mc or 0) >= 30 and b["ic"] not in ("80", "91") and nret >= 200 and mt["tr"] is not None:
            row["bu"] = 1
            pos = {x[0]: i for i, x in enumerate(s)}
            arr = []
            for dd in ret_D[1:]:
                i = pos.get(dd)
                r = mt["rets"][i - 1] if i else None
                arr.append(None if r is None else int(round(r * 1e4)))
            RET[c] = arr
        rows.append(row)
        adj = {}
        for x in dv:
            adj[x[0]] = adj.get(x[0], 0) + (x[2] or 0)
        per_code[c] = (s, adj, row)
        P, V = px["P"].get(c) or [], px["V"].get(c) or []
        sh = sum(ord(ch) for ch in c) % NSH
        shards[sh][c] = {"c": P, "v": V, "f": F, "t": T, "l": ins["L"].get(c) or [], "a": ins["A"].get(c) or [],
                         "dv": dv, "an": mt["an"], "td": td.get(c, [])[-52:], "fn": b["f"], "ls": ls}
    sig = signals(per_code, ins, td, Dpx)
    inds = {}
    for r in rows:
        inds[r["ind"]] = inds.get(r["ind"], 0) + 1
    smeta = {"day": day, "count": len(rows), "shards": NSH, "D": Dpx, "I": Din, "ind": sorted(inds.items(), key=lambda x: -x[1]),
             "gone": sorted(c for c, s in seen.items() if s.get("gone")), "bu": len(RET)}
    wr(os.path.join(OUT, "stocks.json"), {"meta": smeta, "rows": rows})
    for i, sd in enumerate(shards):
        wr(os.path.join(OUT, "s", f"{i:02d}.json"), {"D": Dpx, "I": Din, "x": sd})
    wr(os.path.join(OUT, "s", "sig.json"), sig)
    wr(os.path.join(OUT, "s", "ret.json"), {"D": ret_D[1:], "R": RET})
    print("wrote", len(rows), "stocks;", len(RET), "planner candidates;", len(sig["list"]), "on the watchlist")
