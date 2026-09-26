#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
topic_map.py — 主題詞 → 文章對應分析（唯讀）

輸入：fetch_gsc.py 產出的 page,query CSV
輸出：
  1. 指定主題詞組（A~F）各自對應哪些頁面、合計曝光/點擊/加權排名、變體明細
  2. 「潛在遺漏」清單：不含店名、排名 3.0–15.0、曝光 >= 20 的查詢（依曝光排序前 40）
  3. 各組對應頁面的現行 SEO title / meta description（--fetch 才連網）

用法：
    python3 topic_map.py reports/gsc_page-query_90d_2026-08-07.csv [--fetch]

本腳本不修改任何檔案，除了寫出 reports/topic_map_*.csv 報表。
"""

import csv
import re
import sys
from collections import defaultdict
from urllib.parse import unquote

from analyze_gsc import BRAND_TOKENS, norm, has_brand, short  # 共用既有 stop-list

# ── 主題詞組定義 ──────────────────────────────────────
# 比對方式：查詢正規化（小寫、剝空白與分隔符）後做「包含」比對。
# 樣式刻意放寬到「地名/核心詞」層級，才抓得到使用者沒列出的變體，
# 例如樣式「莊敬路」可同時吃到「莊敬路火鍋」「桃園莊敬路火鍋吃到飽」「莊敬路 火鍋店」。
GROUPS = [
    ("A", "莊敬路火鍋", ["莊敬路"]),
    ("B", "太平美食", ["太平美食"]),
    ("C", "串燒/烤串吃到飽", ["串燒吃到飽", "烤串吃到飽", "串燒 吃到飽"]),
    ("D", "永和鐵板燒 / 宵夜鐵板燒", ["永和鐵板燒", "宵夜鐵板燒", "鐵板燒宵夜"]),
    ("E", "龜山咖啡廳推薦", ["龜山咖啡"]),
    ("F", "三峽老街美食", ["三峽老街"]),
]

NORM_GROUPS = [(k, name, [norm(p) for p in pats]) for k, name, pats in GROUPS]

GAP_POS_MIN, GAP_POS_MAX, GAP_IMP_MIN, GAP_TOP_N = 3.0, 15.0, 20, 40

# ── 潛在遺漏的二次過濾（既有 stop-list 抓不到的殘留雜訊）──────
# 實測：套完既有 stop-list 後，前 40 名仍混進兩類非主題詞——
#   (1) 品牌「錯拼／同音字」：使用者記錯店名打進來的（牙屋/呀嗚/丹秋/丹邱/饗鍋點…）
#   (2) 純地址查詢：「民生北路113號」這種，屬導航意圖，不是可經營的主題詞
# 這兩類不加回 analyze_gsc.BRAND_TOKENS，避免污染既有分類統計，只在本清單二次剔除。
BRAND_TYPO = ["牙屋", "呀嗚", "呀鳴", "丹秋", "丹邱", "丹丘", "饗鍋點", "餐點鍋",
              "響點鍋", "哈尼", "遼寧街來來", "蒙古白湯", "蒙虎", "來來鵝肉"]
_ADDR = re.compile(r"(\d+\s*號|\d+\s*巷|\d+\s*段.*\d)")


def load(path):
    rows = []
    with open(path, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            rows.append({
                "page": r["page"],
                "query": r["query"],
                "imp": int(r["曝光"]),
                "clk": int(r["點擊"]),
                "pos": float(r["平均排名"]),
                "anchor": "#" in r["page"],
            })
    return rows


def group_of(query):
    n = norm(query)
    for k, name, pats in NORM_GROUPS:
        if any(p in n for p in pats):
            return k, name
    return None, None


def wpos(rows):
    """曝光加權平均排名"""
    i = sum(r["imp"] for r in rows)
    return sum(r["pos"] * r["imp"] for r in rows) / i if i else 0.0


# ── 前台 SEO 標籤抓取（唯讀 GET，不帶登入）───────────────
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)
_DESC = re.compile(
    r'<meta[^>]+name=["\']description["\'][^>]*content=["\'](.*?)["\']', re.S | re.I)
_DESC2 = re.compile(
    r'<meta[^>]+content=["\'](.*?)["\'][^>]*name=["\']description["\']', re.S | re.I)


def fetch_seo(url):
    import html
    import requests
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=25)
    except Exception as e:
        return {"status": f"連線失敗（{type(e).__name__}）", "title": "", "desc": ""}
    if r.status_code != 200:
        note = "需從瀏覽器取得" if r.status_code in (403, 503, 429) else f"HTTP {r.status_code}"
        return {"status": note, "title": "", "desc": ""}
    body = r.text
    if "cf-browser-verification" in body or "Just a moment" in body:
        return {"status": "需從瀏覽器取得（Cloudflare 挑戰）", "title": "", "desc": ""}
    t = _TITLE.search(body)
    d = _DESC.search(body) or _DESC2.search(body)
    clean = lambda m: html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    return {"status": "OK", "title": clean(t), "desc": clean(d) or "（無 meta description）"}


def main():
    if len(sys.argv) < 2:
        sys.exit("用法：python3 topic_map.py <csv路徑> [--fetch]")
    path = sys.argv[1]
    do_fetch = "--fetch" in sys.argv
    rows = load(path)

    print("=" * 96)
    print(f"主題詞對應分析　來源：{path}　共 {len(rows):,} 列 page×query")
    print("=" * 96)

    # ── 一、各主題詞組 ─────────────────────────────────
    by_group = defaultdict(list)
    for r in rows:
        k, _ = group_of(r["query"])
        if k:
            by_group[k].append(r)

    group_pages = {}
    detail_out = []
    for k, name, pats in GROUPS:
        g = by_group.get(k, [])
        print(f"\n{'=' * 96}\n【{k}】{name}　比對樣式：{' / '.join(pats)}\n{'=' * 96}")
        if not g:
            print("　（90 天內無任何曝光 —— 這組詞目前完全沒有版位）")
            continue

        gi = sum(r["imp"] for r in g)
        gc = sum(r["clk"] for r in g)
        print(f"合計曝光 {gi:,}　合計點擊 {gc:,}　CTR {gc/gi*100:.2f}%　"
              f"加權平均排名 {wpos(g):.1f}　變體 {len({r['query'] for r in g})} 個")

        # 對應頁面
        pg = defaultdict(list)
        for r in g:
            pg[r["page"]].append(r)
        print(f"\n對應頁面（{len(pg)} 個 URL）：")
        print(f"  {'曝光':>7}{'點擊':>6}{'排名':>7}  頁面")
        print("  " + "-" * 92)
        ranked_pages = sorted(pg.items(), key=lambda x: -sum(r["imp"] for r in x[1]))
        for p, rs in ranked_pages:
            pi = sum(r["imp"] for r in rs)
            pc = sum(r["clk"] for r in rs)
            print(f"  {pi:>7,}{pc:>6}{wpos(rs):>7.1f}  {unquote(p)}")
        group_pages[k] = [p for p, _ in ranked_pages]

        # 變體明細
        vq = defaultdict(list)
        for r in g:
            vq[r["query"]].append(r)
        print(f"\n變體明細：")
        print(f"  {'查詢字':<40}{'曝光':>7}{'點擊':>6}{'排名':>7}  對應頁面")
        print("  " + "-" * 92)
        for q, rs in sorted(vq.items(), key=lambda x: -sum(r["imp"] for r in x[1])):
            qi = sum(r["imp"] for r in rs)
            qc = sum(r["clk"] for r in rs)
            top_p = max(rs, key=lambda r: r["imp"])["page"]
            print(f"  {q[:38]:<40}{qi:>7,}{qc:>6}{wpos(rs):>7.1f}  {short(top_p)[:40]}")
            detail_out.append([k, name, q, qi, qc, round(wpos(rs), 1), unquote(top_p)])

    # ── 二、潛在遺漏 ──────────────────────────────────
    print(f"\n{'=' * 96}")
    print(f"潛在遺漏　不含店名 × 排名 {GAP_POS_MIN}–{GAP_POS_MAX} × 曝光 >= {GAP_IMP_MIN}"
          f"（依曝光排序前 {GAP_TOP_N}）")
    print("=" * 96)

    agg = defaultdict(list)
    for r in rows:
        if not has_brand(r["query"]):
            agg[r["query"]].append(r)

    gaps = []
    for q, rs in agg.items():
        qi = sum(r["imp"] for r in rs)
        if qi < GAP_IMP_MIN:
            continue
        p = wpos(rs)
        if not (GAP_POS_MIN <= p <= GAP_POS_MAX):
            continue
        gaps.append({
            "query": q, "imp": qi, "clk": sum(r["clk"] for r in rs), "pos": p,
            "page": max(rs, key=lambda r: r["imp"])["page"],
            "grp": group_of(q)[0] or "",
        })
    gaps.sort(key=lambda g: -g["imp"])
    print(f"符合條件共 {len(gaps)} 個查詢字，合計曝光 "
          f"{sum(g['imp'] for g in gaps):,}、點擊 {sum(g['clk'] for g in gaps):,}\n")
    print(f"{'#':>3} {'查詢字':<38}{'曝光':>7}{'點擊':>6}{'排名':>7} {'組':>3}  主要對應頁面")
    print("-" * 108)
    for n, g in enumerate(gaps[:GAP_TOP_N], 1):
        print(f"{n:>3} {g['query'][:36]:<38}{g['imp']:>7,}{g['clk']:>6}"
              f"{g['pos']:>7.1f} {g['grp']:>3}  {short(g['page'])[:44]}")

    # 二次過濾：扣掉已屬 A~F 的詞、品牌錯拼、純地址查詢
    def is_noise(g):
        n = norm(g["query"])
        return (g["grp"] or any(t in n for t in BRAND_TYPO) or _ADDR.search(g["query"]))

    clean = [g for g in gaps if not is_noise(g)]
    print(f"\n{'-' * 96}")
    print(f"↑ 上表扣掉「已屬 A~F」「品牌錯拼（牙屋/丹邱/饗鍋點…）」「純地址查詢」後，"
          f"真正未經營的通用詞共 {len(clean)} 個：")
    print(f"{'#':>3} {'查詢字':<38}{'曝光':>7}{'點擊':>6}{'排名':>7}  主要對應頁面")
    print("-" * 104)
    for n, g in enumerate(clean[:GAP_TOP_N], 1):
        print(f"{n:>3} {g['query'][:36]:<38}{g['imp']:>7,}{g['clk']:>6}"
              f"{g['pos']:>7.1f}  {short(g['page'])[:44]}")

    with open("reports/topic_map_gaps.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["查詢", "曝光", "點擊", "加權排名", "已屬組別", "二次過濾", "主要對應頁面"])
        for g in gaps:
            w.writerow([g["query"], g["imp"], g["clk"], round(g["pos"], 1),
                        g["grp"], "雜訊" if is_noise(g) else "可經營", unquote(g["page"])])
    with open("reports/topic_map_groups.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["組別", "主題", "查詢", "曝光", "點擊", "加權排名", "主要對應頁面"])
        w.writerows(detail_out)
    print("\n（明細已存 reports/topic_map_groups.csv、reports/topic_map_gaps.csv）")

    # ── 四、現行 SEO title / meta description ─────────
    print(f"\n{'=' * 96}")
    print("各組對應頁面的現行 SEO title / meta description")
    print("=" * 96)
    if not do_fetch:
        print("（未加 --fetch，略過連網抓取）")
        return
    seen = {}
    for k, name, _ in GROUPS:
        pages = group_pages.get(k, [])
        if not pages:
            continue
        print(f"\n【{k}】{name}")
        for p in pages:
            base = p.split("#")[0]
            if base not in seen:
                seen[base] = fetch_seo(base)
            s = seen[base]
            print(f"  URL   : {unquote(p)}")
            print(f"  狀態  : {s['status']}")
            if s["status"] == "OK":
                print(f"  title : {s['title']}")
                print(f"  desc  : {s['desc']}")
            print()


if __name__ == "__main__":
    main()
