"""Category rules. Judged from the ETF's name, full name, fund type and tracked index only.
An ETF that matches no rule in a group simply isn't in that group (no forced placement)."""
import re

def _has(text, words):
    for w in words:
        w = w.lower()
        if w.isascii() and re.fullmatch(r"[a-z0-9 &]+", w):
            # ascii keywords match whole words only ("ai" must not hit "taiwan")
            if re.search(r"(?<![a-z])" + re.escape(w.strip()) + r"(?![a-z])", text):
                return True
        elif w in text:
            return True
    return False

# ---- 分類 (structure) ----
STRUCT = [
    ("listed", "上市"), ("otc", "上櫃"), ("equity", "股票型"), ("bond", "債券型"),
    ("active", "主動式"), ("levinv", "槓桿反向"), ("futures", "期貨型"),
    ("balanced", "平衡型"), ("overseas", "海外成分"),
]

# ---- 投資方向 (themes) ---- id, label, keywords (matched against name+fullname+index, lowercase)
THEMES = [
    ("ai", "AI", ["ai", "人工智慧", "智能", "機器人", "robot", "生成式"]),
    ("semi", "半導體", ["半導體", "晶片", "ic設計", "費城", "semiconductor", "sox"]),
    ("tech", "科技", ["科技", "電子", "資訊", "5g", "網路", "雲端", "fang", "nasdaq", "那斯達克", "創新", "數位", "資安", "元宇宙", "tech"]),
    ("power", "電力基建", ["電力", "基建", "基礎建設", "公用", "電網", "infrastructure", "能源基建"]),
    ("fin", "金融", ["金融", "銀行", "保險", "金控", "financial"]),
    ("hidiv", "高股息", ["高股息", "高息", "股息", "優息", "收益", "高殖利率", "dividend", "存股", "息收"]),
    ("esg", "ESG", ["esg", "永續", "公司治理", "低碳", "淨零", "sustainab", "社會責任"]),
    ("ev", "電動車", ["電動車", "電動", "自駕", "鋰電", "智慧車", "未來車", "車用", "ev"]),
    ("bio", "醫療生技", ["生技", "醫療", "醫藥", "健康", "基因", "biotech", "健護", "生醫"]),
    ("green", "綠能", ["綠能", "潔淨能源", "乾淨能源", "太陽能", "風電", "再生能源", "氫能", "clean energy", "新能源"]),
    ("space", "航太衛星", ["航太", "衛星", "太空", "國防", "軍工", "aerospace", "space"]),
    ("reit", "REITs", ["reit", "不動產", "地產"]),
    ("commod", "黃金原物料", ["黃金", "金礦", "原油", "石油", "白銀", "原物料", "商品", "黃豆", "玉米", "銅", "gold", "oil", "commodit"]),
    ("market", "各市場", []),   # sub-tiles below
    ("bondcls", "債券類", []),  # sub-tiles below
    ("pref", "特別股", ["特別股", "preferred"]),
]

MARKETS = [
    ("mk-tw", "台灣", ["台灣", "臺灣", "台股", "taiwan", "富櫃", "櫃買", "tpex", "twse"]),
    ("mk-us", "美國", ["美國", "美股", "標普", "s&p", "nasdaq", "那斯達克", "道瓊", "費城", "美債", "美元", "us "]),
    ("mk-cn", "中國", ["中國", "陸股", "滬深", "上証", "上證", "a股", "深証", "深證", "恒生", "香港", "中概", "china"]),
    ("mk-jp", "日本", ["日本", "日經", "東証", "東證", "japan", "topix"]),
    ("mk-in", "印度", ["印度", "india"]),
    ("mk-vn", "越南", ["越南", "vietnam"]),
    ("mk-eu", "歐洲", ["歐洲", "歐盟", "europe", "德國", "英國"]),
    ("mk-kr", "韓國", ["韓國", "korea"]),
    ("mk-em", "新興市場", ["新興", "emerging", "東協", "亞洲"]),
    ("mk-gl", "全球", ["全球", "global", "世界", "world", "已開發"]),
]

BONDS = [
    ("bd-gov", "公債", ["公債", "政府債", "treasury", "美債", "國庫"]),
    ("bd-ig", "投資級公司債", ["投資級", "公司債", "a級", "bbb", "金融債", "產業債", "科技債", "電信", "醫療債", "公用事業債", "corporate"]),
    ("bd-hy", "非投資級債", ["非投資等級", "高收益", "非投等", "high yield"]),
    ("bd-em", "新興市場債", ["新興", "emerging"]),
    ("bd-short", "短天期債", ["0-1年", "1-3年", "1至3年", "0至1年", "短期", "短天期", "1-5年", "3-5年", "3至5年"]),
    ("bd-mid", "中天期債", ["5-10年", "7-10年", "5至10年", "7至10年", "10年期以下"]),
    ("bd-long", "長天期債", ["20年", "25年", "10年期以上", "10-20年", "20年期以上", "15年期以上"]),
]


def is_bond(e):
    return e["code"].endswith("B") or "債" in e["ftype"] or "債" in e["name"]


def structural(e):
    t = e["_text"]
    tags = []
    tags.append("listed" if e["market"] == "上市" else "otc")
    code = e["code"]
    lev = code.endswith(("L", "R")) or _has(t, ["正2", "反1", "槓桿", "反向", "正向2倍", "反向1倍", "單日正向", "單日反向"])
    fut = "期貨" in e["ftype"] or code.endswith("U") or e["name"].startswith("期") or _has(t, ["期貨"])
    bond = is_bond(e)
    active = code.endswith("A") or "主動" in e["name"] or "主動式" in e["ftype"]
    bal = _has(t, ["平衡", "多重資產", "多資產", "股債"]) or "多重資產" in e["ftype"]
    if bond: tags.append("bond")
    if active: tags.append("active")
    if lev: tags.append("levinv")
    if fut: tags.append("futures")
    if bal: tags.append("balanced")
    if not bond and not fut and not bal:
        tags.append("equity")
    overseas = e.get("foreign") or e.get("navType") in ("2", "3", "4") or _has(e["ftype"], ["國外", "連結式", "跨境"])
    if overseas: tags.append("overseas")
    return tags


def themes(e):
    t = e["_text"]
    tags = []
    for tid, _, words in THEMES:
        if words and _has(t, words):
            tags.append(tid)
    # bond-only themes shouldn't pick up equity words like "收益" in bond names
    if is_bond(e):
        tags = [x for x in tags if x not in ("hidiv",)]
        tags.append("bondcls")
        for bid, _, words in BONDS:
            if _has(t, words):
                tags.append(bid)
    mk = [mid for mid, _, words in MARKETS if _has(t, words)]
    # domestic constituent funds with no market word are Taiwan
    if not mk and not ("overseas" in e.get("_struct", [])) and not is_bond(e) and "期貨" not in e["ftype"]:
        mk = ["mk-tw"]
    if mk:
        tags.append("market"); tags += mk
    return sorted(set(tags))


def bucket(v, edges, labels):
    if v is None:
        return None
    for edge, lab in zip(edges, labels):
        if v < edge:
            return lab
    return labels[-1]
