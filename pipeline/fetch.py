import time, json, csv, io, requests

S = requests.Session()
S.headers["User-Agent"] = "Mozilla/5.0 (tw-etf-app daily refresh)"
_last = {"t": 0.0}


def _wait(gap):
    d = time.time() - _last["t"]
    if d < gap:
        time.sleep(gap - d)
    _last["t"] = time.time()


def get(url, gap=1.2, tries=3, **kw):
    for i in range(tries):
        _wait(gap)
        try:
            r = S.get(url, timeout=60, **kw)
            if r.status_code == 200:
                return r
            print("HTTP", r.status_code, url)
        except Exception as e:
            print("ERR", url, e)
        time.sleep(4 * (i + 1))
    return None


def post(url, data, gap=1.5, tries=3, referer=None, timeout=60):
    h = {"X-Requested-With": "XMLHttpRequest"}
    if referer:
        h["Referer"] = referer
    for i in range(tries):
        _wait(gap)
        try:
            r = S.post(url, data=data, timeout=timeout, headers=h)
            if r.status_code == 200:
                return r
            print("HTTP", r.status_code, url)
        except Exception as e:
            print("ERR", url, e)
        time.sleep(4 * (i + 1))
    return None


def jget(url, **kw):
    r = get(url, **kw)
    if r is None:
        return None
    try:
        return json.loads(r.content.decode("utf-8-sig"))
    except Exception as e:
        print("JSON fail", url, e, r.text[:200])
        return None


def csvget(url, **kw):
    r = get(url, **kw)
    if r is None:
        return []
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig", "replace"))))


def num(s):
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).replace(",", "").replace("+", "").strip()
    if s in ("", "--", "-", "N/A", "未結出", "X0.00"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def roc2iso(s):
    """'1151211' or '115/12/11' or '115年12月11日' -> '2026-12-11'"""
    if not s:
        return None
    s = str(s).strip()
    for ch in "年月/.-":
        s = s.replace(ch, "|")
    s = s.replace("日", "")
    if "|" in s:
        y, m, d = s.split("|")[:3]
    elif len(s) == 7:
        y, m, d = s[:3], s[3:5], s[5:7]
    elif len(s) == 8:  # western yyyymmdd
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    else:
        return None
    y = int(y)
    if y < 1911:
        y += 1911
    return f"{y:04d}-{int(m):02d}-{int(d):02d}"
